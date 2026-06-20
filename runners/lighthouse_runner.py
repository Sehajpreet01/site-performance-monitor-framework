"""
Track 1 — Lighthouse audit runner.

Runs the Lighthouse CLI (must be installed globally via npm) for a given URL,
once in mobile emulation and once in desktop preset, and returns the raw
performance score plus the five Core Web Vital metrics for each.
"""
import shutil
import subprocess
import json
import os
import uuid
from pathlib import Path

_REPORTS_DIR = Path(__file__).parent.parent / "reports"


def _lighthouse_cmd():
    cmd = shutil.which("lighthouse")
    if cmd:
        return cmd
    try:
        npm = shutil.which("npm") or "npm"
        result = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, timeout=10)
        npm_root = result.stdout.strip()
        candidate = os.path.join(os.path.dirname(npm_root), "lighthouse.cmd")
        if os.path.exists(candidate):
            return candidate
    except Exception:
        pass
    return None


def _run_once(lh, url, form_factor, lh_tmp, chrome_profile):
    """Run Lighthouse once for the given form_factor ('mobile' or 'desktop')."""
    output_path = str(_REPORTS_DIR / f"_lh_tmp_{uuid.uuid4().hex}.json")

    env = os.environ.copy()
    env["TEMP"] = str(lh_tmp)
    env["TMP"] = str(lh_tmp)
    env["TMPDIR"] = str(lh_tmp)

    cmd = [
        lh, url,
        "--output=json",
        f"--output-path={output_path}",
        f"--chrome-flags=--headless --no-sandbox --disable-gpu --user-data-dir={chrome_profile!s}",
        "--quiet",
        "--no-enable-error-reporting",
    ]
    if form_factor == "desktop":
        cmd.append("--preset=desktop")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)

        # On Windows, chrome-launcher's cleanup (rmSync) raises EPERM after the test
        # completes. The output file is already written at that point — check it before
        # treating as failure.
        output_written = os.path.exists(output_path) and os.path.getsize(output_path) > 0
        if result.returncode != 0 and not output_written:
            return None, f"exit {result.returncode}: {result.stderr[:150]}"

        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data, None

    except subprocess.TimeoutExpired:
        return None, "timed out"
    except Exception as e:
        return None, str(e)
    finally:
        if os.path.exists(output_path):
            try:
                os.unlink(output_path)
            except OSError:
                pass


def run_lighthouse_for_dealer(dealer_id, url, environment):
    print(f"    Lighthouse: {url}")

    lh = _lighthouse_cmd()
    if not lh:
        print("    Lighthouse not found. Install with: npm install -g lighthouse")
        return _error_result(dealer_id, url, environment)

    lh_tmp = Path.home() / ".lh_work"
    lh_tmp.mkdir(parents=True, exist_ok=True)
    chrome_profile = lh_tmp / "chrome_profile"
    chrome_profile.mkdir(parents=True, exist_ok=True)

    results = {}
    for form_factor in ("mobile", "desktop"):
        print(f"      [{form_factor}] running...")
        data, err = _run_once(lh, url, form_factor, lh_tmp, chrome_profile)
        if err:
            print(f"      [{form_factor}] error: {err}")
            results[form_factor] = _parse_error()
        else:
            results[form_factor] = _parse_data(data)

    return {
        "dealer_id":   dealer_id,
        "url":         url,
        "environment": environment,
        "mobile":      results["mobile"],
        "desktop":     results["desktop"],
    }


def _parse_data(data):
    categories = data.get("categories", {})
    audits = data.get("audits", {})

    def metric(key):
        a = audits.get(key, {})
        return {"value": a.get("displayValue", "N/A"), "score": a.get("score")}

    perf = categories.get("performance", {}).get("score")
    return {
        "error":             False,
        "performance_score": round(perf * 100) if perf is not None else None,
        "lcp":               metric("largest-contentful-paint"),
        "fcp":               metric("first-contentful-paint"),
        "cls":               metric("cumulative-layout-shift"),
        "tbt":               metric("total-blocking-time"),
        "si":                metric("speed-index"),
    }


def _parse_error():
    empty = {"value": "Error", "score": None}
    return {
        "error": True, "performance_score": None,
        "lcp": empty, "fcp": empty, "cls": empty, "tbt": empty, "si": empty,
    }


def _error_result(dealer_id, url, environment):
    err = _parse_error()
    return {"dealer_id": dealer_id, "url": url, "environment": environment,
            "mobile": err, "desktop": err}
