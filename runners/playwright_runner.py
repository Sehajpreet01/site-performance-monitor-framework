"""
Track 2 — Playwright Navigation Timing runner.

Runs three scenarios for each URL to capture real-browser load performance
at every caching layer:

  1. Cold Start      — purges server cache + fresh browser context (no cache at all)
  2. Server Cached   — fresh browser context, server cache already warm from step 1
  3. Fully Cached    — same browser session revisits URL (browser + server both warm)

Timing comes from the Navigation Timing Level 2 API, extended with a
wall-clock measurement of when the user-visible content first appears.
"""
from __future__ import annotations

import os
import time
import requests
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

# Configure these via .env — see .env.example
DEV_API_BASE_URL       = os.getenv("DEV_API_BASE_URL",  "https://your-dev-api.example.com")
PROD_API_BASE_URL      = os.getenv("PROD_API_BASE_URL", "https://your-prod-api.example.com")
DEV_CACHE_PURGE_TOKEN  = os.getenv("DEV_CACHE_PURGE_TOKEN",  "")
PROD_CACHE_PURGE_TOKEN = os.getenv("PROD_CACHE_PURGE_TOKEN", "")

# URL path segments that indicate a product/inventory listing page.
# Adjust these to match your site's URL structure.
PRODUCT_PAGE_KEYWORDS = {"inventory", "stock", "showroom", "rental"}


def _is_product_page(url: str) -> bool:
    """True if the URL path contains a product/inventory keyword."""
    parts = set(urlparse(url).path.lower().strip("/").split("/"))
    return bool(parts & PRODUCT_PAGE_KEYWORDS)


def _api_base(environment: str) -> str:
    return PROD_API_BASE_URL if environment == "prod" else DEV_API_BASE_URL


def _purge_token(environment: str) -> str:
    return PROD_CACHE_PURGE_TOKEN if environment == "prod" else DEV_CACHE_PURGE_TOKEN


def _purge_cache(api_base: str, dealer_id: str, token: str) -> bool:
    """POST to the cache purge endpoint. Returns True on success."""
    url = f"{api_base.rstrip('/')}/api/v1/showrooms/purge_cache"
    try:
        resp = requests.post(
            url,
            json={"dealer_id": dealer_id},
            headers={"Content-Type": "application/json", "X-Purge-Token": token},
            timeout=30,
        )
        if resp.status_code == 200:
            print("      Server cache purged.")
            return True
        print(f"      Cache purge failed: HTTP {resp.status_code} — {resp.text[:100]}")
        return False
    except Exception as e:
        print(f"      Cache purge error: {e}")
        return False


def _nav_timing(page) -> dict:
    """Extract Navigation Timing Level 2 metrics from the page."""
    return page.evaluate("""() => {
        const t = performance.getEntriesByType('navigation')[0];
        if (!t) return null;
        return {
            redirect:            Math.round(t.redirectEnd - t.redirectStart),
            dns:                 Math.round(t.domainLookupEnd - t.domainLookupStart),
            connect:             Math.round(t.connectEnd - t.connectStart),
            request:             Math.round(t.responseStart - t.requestStart),
            response:            Math.round(t.responseEnd - t.responseStart),
            dom_parse:           Math.round(t.domInteractive - t.responseEnd),
            dom_execute_scripts: Math.round(t.domContentLoadedEventStart - t.domInteractive),
            dom_content_loaded:  Math.round(t.domContentLoadedEventEnd - t.domContentLoadedEventStart),
            dom_sub_resources:   Math.round(t.loadEventStart - t.domContentLoadedEventEnd),
            load_event:          Math.round(t.loadEventEnd - t.loadEventStart),
            total:               Math.round(t.loadEventEnd - t.startTime)
        };
    }""")


def _open(page, url: str, is_product: bool) -> dict:
    """Navigate to url and measure wall-clock time until content is visible."""
    t_start = time.perf_counter()

    page.goto(url, wait_until="domcontentloaded", timeout=90000)

    if is_product:
        # Wait for product cards — this is what the user actually sees
        try:
            page.wait_for_selector("text=View Details", timeout=25000)
        except Exception:
            try:
                page.wait_for_selector(
                    "[class*='product'], [class*='item-card'], [class*='listing']",
                    timeout=10000,
                )
            except Exception:
                pass
    else:
        try:
            page.wait_for_load_state("load", timeout=30000)
        except Exception:
            pass

    content_visible_ms = round((time.perf_counter() - t_start) * 1000)

    # Wait for full network idle (all background XHR / API calls finish)
    try:
        page.wait_for_load_state("networkidle", timeout=60000)
    except Exception:
        pass

    network_idle_ms = round((time.perf_counter() - t_start) * 1000)

    timing = _nav_timing(page) or {}
    nav_total = timing.get("total", 0)
    timing["product_visible"] = content_visible_ms
    timing["total"]           = network_idle_ms
    timing["dynamic_content"] = max(0, network_idle_ms - nav_total)
    return timing


def run_playwright_for_url(dealer_id: str, url: str, environment: str) -> dict:
    """Run all 3 Playwright scenarios for a single URL."""
    api_base   = _api_base(environment)
    token      = _purge_token(environment)
    is_product = _is_product_page(url)
    scenarios  = {}

    with sync_playwright() as p:

        # ── Scenario 1: Cold Start ──────────────────────────────────────────────
        print(f"    [1/3] Cold Start — purging server cache + new browser...")
        _purge_cache(api_base, dealer_id, token)
        browser = p.chromium.launch(headless=True)
        ctx  = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        try:
            scenarios["cold_start"] = _open(page, url, is_product)
        except Exception as e:
            print(f"      Cold start FAILED: {type(e).__name__}: {e}")
            scenarios["cold_start"] = None
        finally:
            ctx.close()
            browser.close()

        # ── Scenario 2: Server Cached, Browser Cold ─────────────────────────────
        print(f"    [2/3] Server Cached, Browser Cold — new browser, no purge...")
        browser = p.chromium.launch(headless=True)
        ctx  = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        try:
            scenarios["server_cached"] = _open(page, url, is_product)

            # ── Scenario 3: Fully Cached — same session, revisit ────────────────
            print(f"    [3/3] Fully Cached — same browser session, revisiting URL...")
            scenarios["fully_cached"] = _open(page, url, is_product)

        except Exception as e:
            print(f"      Scenario error: {e}")
            scenarios.setdefault("server_cached", None)
            scenarios.setdefault("fully_cached",  None)
        finally:
            ctx.close()
            browser.close()

    return {
        "dealer_id":       dealer_id,
        "url":             url,
        "environment":     environment,
        "is_product_page": is_product,
        "scenarios":       scenarios,
    }
