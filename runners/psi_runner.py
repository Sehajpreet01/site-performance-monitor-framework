"""
Track 4 — Google PageSpeed Insights API runner.

Runs mobile + desktop PSI audits in parallel for every URL in a dealer config,
saves a 10-day rolling history per dealer, and returns enriched results
(current scores + history) ready for the report generator.

Requires:  PSI_API_KEY in .env  (free key from Google Cloud Console)
           Without a key the API still works but is heavily rate-limited.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

import requests

PSI_ENDPOINT      = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
PSI_CATEGORIES    = ["performance", "accessibility", "best_practices", "seo"]
PSI_HISTORY_DIR   = Path(__file__).parent.parent / "reports" / "psi-history"
HISTORY_DAYS      = 10


# ── API call ──────────────────────────────────────────────────────────────────
def _fetch(url: str, strategy: str, api_key: str | None) -> tuple:
    params = {
        "url":      url,
        "strategy": strategy,
        "category": ["performance", "accessibility", "best_practices", "seo"],
    }
    if api_key:
        params["key"] = api_key
    try:
        r = requests.get(PSI_ENDPOINT, params=params, timeout=90)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)


def _parse(data: dict) -> dict:
    cats   = data.get("lighthouseResult", {}).get("categories", {})
    audits = data.get("lighthouseResult", {}).get("audits", {})

    def score(key):
        s = cats.get(key, {}).get("score")
        return round(s * 100) if s is not None else None

    def metric(key):
        a = audits.get(key, {})
        return {"value": a.get("displayValue", "N/A"), "score": a.get("score")}

    return {
        "performance":   score("performance"),
        "accessibility": score("accessibility"),
        "best_practices": score("best-practices"),   # PSI key uses hyphen
        "seo":           score("seo"),
        "fcp":           metric("first-contentful-paint"),
        "lcp":           metric("largest-contentful-paint"),
        "cls":           metric("cumulative-layout-shift"),
        "tbt":           metric("total-blocking-time"),
        "si":            metric("speed-index"),
        "error":         False,
    }


def _error_result() -> dict:
    empty = {"value": "Error", "score": None}
    return {
        "performance": None, "accessibility": None,
        "best_practices": None, "seo": None,
        "fcp": empty, "lcp": empty, "cls": empty, "tbt": empty, "si": empty,
        "error": True,
    }


# ── History ───────────────────────────────────────────────────────────────────
def _history_path(dealer_name: str, environment: str) -> Path:
    PSI_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    safe = dealer_name.replace("/", "-").replace(" ", "_")
    return PSI_HISTORY_DIR / f"{safe}_{environment}.json"


def _load_history(dealer_name: str, environment: str) -> dict:
    path = _history_path(dealer_name, environment)
    if not path.exists():
        return {"dealer_name": dealer_name, "environment": environment, "urls": {}}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"dealer_name": dealer_name, "environment": environment, "urls": {}}


def _save_history(dealer_name: str, environment: str, data: dict):
    path = _history_path(dealer_name, environment)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _purge(entries: list) -> list:
    cutoff = (datetime.now() - timedelta(days=HISTORY_DAYS)).isoformat()
    return [e for e in entries if e.get("timestamp", "") >= cutoff]


# ── Public runner ─────────────────────────────────────────────────────────────
def run_psi_for_dealer(dealer: dict, api_key: str | None = None, workers: int = 10) -> list:
    """
    Run PSI (mobile + desktop) for all URLs of a dealer in parallel.
    Saves results to rolling 10-day history.
    Returns a list of result dicts — one per URL — with history attached.
    """
    dealer_name = dealer.get("dealer_name") or dealer.get("dealer_id", "unknown")
    environment = dealer.get("environment", "prod")
    urls        = dealer["urls"]

    # Without an API key Google allows ~2 req/s; cap workers to avoid mass 429s
    if not api_key and workers > 1:
        workers = 1
        print(f"  Track 4 — PSI  [{dealer_name}]  {len(urls)} URL(s)  "
              f"(no PSI_API_KEY — running sequentially to avoid rate-limit)")
    else:
        print(f"  Track 4 — PSI  [{dealer_name}]  {len(urls)} URL(s)")

    # Build task list: (url, strategy)
    tasks = [(url, strategy) for url in urls for strategy in ("mobile", "desktop")]

    # url → {mobile: ..., desktop: ...}
    url_data: dict[str, dict] = {url: {} for url in urls}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_fetch, url, strategy, api_key): (url, strategy)
            for url, strategy in tasks
        }
        for future in as_completed(futures):
            url, strategy = futures[future]
            try:
                raw, err = future.result()
            except Exception as e:
                raw, err = None, str(e)

            if err or raw is None:
                print(f"    [{strategy}] {url}  ERROR: {err}")
                url_data[url][strategy] = _error_result()
            else:
                url_data[url][strategy] = _parse(raw)
                m = url_data[url][strategy]
                print(f"    [{strategy}] {url}  "
                      f"P:{m['performance']}  A:{m['accessibility']}  "
                      f"BP:{m['best_practices']}  SEO:{m['seo']}")

    # Build results list
    results = [
        {
            "dealer_name": dealer_name,
            "environment": environment,
            "url":         url,
            "mobile":      url_data[url].get("mobile",  _error_result()),
            "desktop":     url_data[url].get("desktop", _error_result()),
        }
        for url in urls
    ]

    # Save to history and attach history to each result
    timestamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    history   = _load_history(dealer_name, environment)

    for r in results:
        url = r["url"]
        history["urls"].setdefault(url, [])
        history["urls"][url].append({
            "timestamp": timestamp,
            "mobile":    r["mobile"],
            "desktop":   r["desktop"],
        })
        history["urls"][url] = _purge(history["urls"][url])
        r["history"] = history["urls"][url]

    _save_history(dealer_name, environment, history)
    return results
