"""
Web Performance Testing Framework

Usage:
  python run.py --track 1                   # Lighthouse only (all dealers)
  python run.py --track 2                   # Playwright only (all dealers)
  python run.py --track 4                   # PSI only (all live dealers)
  python run.py --all                       # Tracks 1 + 2 + 4 (dealers.json)
  python run.py --track 1 --dealer <id>     # Lighthouse for one dealer
  python run.py --all --dealer <id>         # All tracks for one dealer
  python run.py --track 4 --dealer <name>   # PSI for one live dealer

Tracks:
  1 — Lighthouse  (FCP, LCP, CLS, TBT, SI + Performance score)
  2 — Playwright  (Navigation Timing: cold start, server cached, fully cached)
  3 — Locust      (coming soon)
  4 — PSI         (Google PageSpeed Insights API — scalable to 400+ sites)
"""
import argparse
import json
import os
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from runners.lighthouse_runner import run_lighthouse_for_dealer
from runners.playwright_runner import run_playwright_for_url
from runners.psi_runner import run_psi_for_dealer
from runners.report_generator import generate_report
from runners.summary_generator import generate_summary

CONFIG      = Path(__file__).parent / "config" / "dealers.json"
LIVE_CONFIG = Path(__file__).parent / "config" / "live_dealers.json"
REPORTS_DIR = Path(__file__).parent / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def load_dealers(dealer_filter=None):
    with open(CONFIG, encoding="utf-8") as f:
        dealers = json.load(f)["dealers"]
    if dealer_filter:
        dealers = [d for d in dealers if d["dealer_id"] == dealer_filter]
    return dealers


def load_live_dealers(dealer_filter=None):
    if not LIVE_CONFIG.exists():
        print("ERROR: config/live_dealers.json not found.")
        sys.exit(1)
    with open(LIVE_CONFIG, encoding="utf-8") as f:
        dealers = json.load(f)["dealers"]
    if dealer_filter:
        dealers = [d for d in dealers if d["dealer_name"] == dealer_filter]
    return dealers


def filter_by_env(dealers, env):
    if not env:
        return dealers
    return [d for d in dealers if d["environment"] == env]


def main():
    parser = argparse.ArgumentParser(
        description="Web Performance Testing Framework",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--track", type=int, choices=[1, 2, 4], metavar="N",
                       help="Track to run: 1=Lighthouse  2=Playwright  4=PSI")
    group.add_argument("--all", action="store_true",
                       help="Run Tracks 1 + 2 + 4 (from dealers.json)")
    parser.add_argument("--dealer", metavar="ID",
                        help="dealer_id (tracks 1/2) or dealer_name (track 4)")
    parser.add_argument("--env", choices=["dev", "prod"], help="Filter by environment")
    parser.add_argument("--workers", type=int, default=10, metavar="N",
                        help="Parallel workers for Track 4 PSI (default: 10)")
    args = parser.parse_args()

    run_lh  = args.all or args.track == 1
    run_pw  = args.all or args.track == 2
    run_psi = args.all or args.track == 4

    # Track 4 standalone → live_dealers.json; everything else → dealers.json
    use_live = (args.track == 4) and not args.all

    if use_live:
        psi_dealers  = load_live_dealers(args.dealer)
        main_dealers = []
    else:
        main_dealers = filter_by_env(load_dealers(args.dealer), args.env)
        psi_dealers  = main_dealers if run_psi else []

    if not main_dealers and not psi_dealers:
        msg = "No dealers found"
        if args.dealer: msg += f" matching '{args.dealer}'"
        if args.env:    msg += f" in env '{args.env}'"
        print(f"Error: {msg}")
        sys.exit(1)

    lh_results  = [] if run_lh  else None
    pw_results  = [] if run_pw  else None
    psi_results = [] if run_psi else None

    tracks_label = " + ".join(filter(None, [
        "Track 1 (Lighthouse)" if run_lh  else "",
        "Track 2 (Playwright)" if run_pw  else "",
        "Track 4 (PSI)"        if run_psi else "",
    ]))

    print(f"\nWeb Performance Testing — {tracks_label}")
    if main_dealers:
        print(f"Dealers: {len(main_dealers)}\n")

    started_at = datetime.now()

    # ── Tracks 1 & 2 ─────────────────────────────────────────────────────────
    for dealer in main_dealers:
        did = dealer["dealer_id"]
        env = dealer["environment"]
        print(f"[{did}] env={env}")

        if run_lh:
            print("  Track 1 — Lighthouse")
            for url in dealer["urls"]:
                lh_results.append(run_lighthouse_for_dealer(did, url, env))

        if run_pw:
            print("  Track 2 — Playwright")
            for url in dealer["urls"]:
                pw_results.append(run_playwright_for_url(did, url, env))

        print()

    # ── Track 4 — PSI ────────────────────────────────────────────────────────
    if run_psi:
        api_key = os.getenv("PSI_API_KEY")
        if not api_key:
            print("  WARNING: PSI_API_KEY not set in .env — running without key (rate-limited).\n")

        if use_live:
            print(f"Live dealers: {len(psi_dealers)}\n")

        for dealer in psi_dealers:
            results = run_psi_for_dealer(dealer, api_key=api_key, workers=args.workers)
            psi_results.extend(results)
            print()

    now     = datetime.now()
    elapsed = (now - started_at).total_seconds()
    mins, secs = divmod(int(elapsed), 60)
    duration = f"{mins}m {secs}s" if mins else f"{secs}s"

    report_path  = REPORTS_DIR / f"report_{now.strftime('%Y%m%d_%H%M%S')}.html"
    d_count      = len(main_dealers) or len(psi_dealers)
    summary_html = generate_summary(lh_results, pw_results, psi_results,
                                    dealer_count=d_count, duration=duration)
    generate_report(
        lighthouse_results=lh_results,
        playwright_results=pw_results,
        psi_results=psi_results,
        summary_html=summary_html,
        output_path=report_path,
        timestamp=now.strftime("%Y-%m-%d %H:%M:%S"),
        duration=duration,
        dealer_count=d_count,
    )

    print(f"Completed in {duration}")
    print(f"Report saved: {report_path}")
    webbrowser.open(report_path.as_uri())


if __name__ == "__main__":
    main()
