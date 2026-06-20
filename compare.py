"""
Branch Performance Comparison Tool

Deploy a branch, then run this script. It auto-manages the file:
- Run 1 (branch A)  -> creates new file, one sheet per URL
- Run 2 (branch B)  -> appends to same file + calculates findings per sheet
- Run 3 (new pair)  -> automatically creates a new file

If Excel is open when saving, results are stored in a temporary pending file.
Re-run the exact same command after closing Excel — no re-testing needed.

Usage:
  python compare.py --branch main       --dealer demo-dealer-001 --env dev --iterations 5
  python compare.py --branch feature/x  --dealer demo-dealer-001 --env dev --iterations 5
  python compare.py --branch main       --dealer demo-dealer-002 --env prod --iterations 3
"""
import argparse
import json
import platform
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
load_dotenv()

from openpyxl import load_workbook
from runners.lighthouse_runner import run_lighthouse_for_dealer
from runners.playwright_runner import run_playwright_for_url
from runners.comparison_report import save_to_excel, save_batch_to_excel, get_branch_count

COMPARISON_DIR = Path(__file__).parent / "reports" / "branch-comparisons"
PENDING_DIR    = COMPARISON_DIR / ".pending"
COMPARISON_DIR.mkdir(parents=True, exist_ok=True)
PENDING_DIR.mkdir(parents=True, exist_ok=True)

OS = platform.system()


# ── Dealer config ─────────────────────────────────────────────────────────────
def _load_dealer(dealer_id: str, environment: str) -> dict:
    dealers_path = Path(__file__).parent / "config" / "dealers.json"
    data = json.loads(dealers_path.read_text())
    for d in data["dealers"]:
        if d["dealer_id"] == dealer_id and d["environment"] == environment:
            return d
    return None


def _url_slug(url: str) -> str:
    parts = [p for p in urlparse(url).path.strip("/").split("/") if p]
    slug = parts[-1] if parts else "page"
    return slug[:25]


# ── Pending save/restore ──────────────────────────────────────────────────────
def _save_pending(target_file: Path, branch: str, sheet_name: str, results: list):
    safe_branch = branch.replace("/", "-").replace("\\", "-")
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    pending_path = PENDING_DIR / f"{sheet_name}_{safe_branch}_{ts}.json"
    pending_path.write_text(json.dumps({
        "target_file": str(target_file),
        "branch":      branch,
        "sheet_name":  sheet_name,
        "results":     results,
    }, indent=2))
    print(f"  Results saved temporarily to: .pending/{pending_path.name}")


def _find_pending(target_file: Path, branch: str, sheet_name: str):
    """Return (pending_path, results) if a matching pending file exists."""
    for p in sorted(PENDING_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text())
            if (data["target_file"] == str(target_file)
                    and data["branch"] == branch
                    and data["sheet_name"] == sheet_name):
                return p, data["results"]
        except Exception:
            pass
    return None, None


def _apply_pending(target_file: Path, branch: str, sheet_name: str) -> bool:
    """Apply pending results to Excel if found. Returns True if applied."""
    pending_path, results = _find_pending(target_file, branch, sheet_name)
    if not pending_path:
        return False

    print(f"  Found pending results for [{sheet_name}] — applying without re-testing...")
    try:
        save_to_excel(target_file, branch, results, sheet_name=sheet_name)
        pending_path.unlink()
        print(f"  Applied. Pending file removed.")
        return True
    except PermissionError:
        print(f"  ERROR: File still locked. Close it and re-run.")
        sys.exit(1)


# ── Excel path resolution ─────────────────────────────────────────────────────
def _new_comparison_path() -> Path:
    return COMPARISON_DIR / f"comparison_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"


def _branch_exists_in_file(path: Path, url_slugs: list, branch: str) -> bool:
    wb = None
    try:
        wb = load_workbook(path, read_only=True)
        for slug in url_slugs:
            avgs_name = f"Avgs_{slug}"[:31]
            if avgs_name in wb.sheetnames:
                ws = wb[avgs_name]
                for row in ws.iter_rows(min_row=2, max_col=1, values_only=True):
                    if row[0] == branch:
                        return True
    except Exception:
        pass
    finally:
        if wb:
            wb.close()
    return False


def _get_excel_path(url_slugs: list, branch: str) -> tuple:
    """
    Returns (path, is_new).
    - No file yet / empty file      -> new file
    - Branch already in file        -> new file (re-run)
    - All sheets have 2 branches    -> new file (comparison complete)
    - Otherwise                     -> append (second branch)
    """
    existing = sorted(
        COMPARISON_DIR.glob("comparison_*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not existing:
        return _new_comparison_path(), True

    latest = existing[0]
    counts = [get_branch_count(latest, slug) for slug in url_slugs]

    if all(c == 0 for c in counts):
        return _new_comparison_path(), True

    if _branch_exists_in_file(latest, url_slugs, branch):
        return _new_comparison_path(), True

    if min(counts) >= 2:
        return _new_comparison_path(), True

    return latest, False


# ── Test runner ───────────────────────────────────────────────────────────────
def _ms_to_sec(ms):
    return round(ms / 1000, 3) if ms is not None else None


def _run_iteration(dealer_id: str, url: str, environment: str, n: int) -> dict:
    print(f"\n    Iteration {n}...")

    lh = run_lighthouse_for_dealer(dealer_id, url, environment)
    pw = run_playwright_for_url(dealer_id, url, environment)

    def pw_sc(scenario, key):
        sc = pw.get("scenarios", {}).get(scenario)
        return sc.get(key) if sc else None

    result = {
        "iteration":  n,
        "cold_start": _ms_to_sec(pw_sc("cold_start",   "product_visible")),
        "cached":     _ms_to_sec(pw_sc("fully_cached", "product_visible")),
        "lh_desktop": lh.get("desktop", {}).get("performance_score"),
        "lh_mobile":  lh.get("mobile",  {}).get("performance_score"),
        "os":         OS,
        "env":        environment.upper(),
    }

    print(
        f"      Cold: {result['cold_start']}s  "
        f"Cached: {result['cached']}s  "
        f"LH Desktop: {result['lh_desktop']}  "
        f"LH Mobile: {result['lh_mobile']}"
    )
    return result


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Branch performance comparison tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--branch",     required=True, help="Branch name (e.g. main, feature/perf-fix)")
    parser.add_argument("--dealer",     required=True, help="Dealer ID from dealers.json")
    parser.add_argument("--env",        default="dev",  help="Environment: dev or prod (default: dev)")
    parser.add_argument("--iterations", type=int, default=5, help="Number of test iterations per URL (default: 5)")
    args = parser.parse_args()

    dealer = _load_dealer(args.dealer, args.env)
    if not dealer:
        print(f"ERROR: No dealer found with id={args.dealer} env={args.env} in config/dealers.json")
        sys.exit(1)

    urls      = dealer["urls"]
    url_slugs = [_url_slug(u) for u in urls]

    excel_path, is_new = _get_excel_path(url_slugs, args.branch)

    print(f"\nBranch Comparison")
    print(f"  Branch    : {args.branch}")
    print(f"  Dealer    : {args.dealer} ({args.env})")
    print(f"  URLs      : {len(urls)}")
    print(f"  Iterations: {args.iterations}")
    print(f"  OS        : {OS}")
    print(f"  File      : {excel_path.name}")
    print(f"  Mode      : {'New file' if is_new else 'Appending to existing'}\n")

    if len(urls) == 1:
        # ── Single URL ────────────────────────────────────────────────────────
        url, slug = urls[0], url_slugs[0]
        print(f"\n  [{slug}] {url}")

        if not _apply_pending(excel_path, args.branch, slug):
            results = []
            for i in range(1, args.iterations + 1):
                row = _run_iteration(args.dealer, url, args.env, i)
                row["branch"] = args.branch
                results.append(row)

            try:
                save_to_excel(excel_path, args.branch, results, sheet_name=slug)
                print(f"  Saved -> sheet '{slug}' in {excel_path.name}")
            except PermissionError:
                _save_pending(excel_path, args.branch, slug, results)
                print("  Close the Excel file and re-run the same command to apply.")

    else:
        # ── Multiple URLs: collect all, save atomically ───────────────────────
        all_results   = {}
        pending_files = {}

        for url, slug in zip(urls, url_slugs):
            print(f"\n  [{slug}] {url}")
            p_path, p_results = _find_pending(excel_path, args.branch, slug)
            if p_results is not None:
                print(f"  Found pending results — will apply without re-testing.")
                all_results[slug]   = p_results
                pending_files[slug] = p_path
            else:
                results = []
                for i in range(1, args.iterations + 1):
                    row = _run_iteration(args.dealer, url, args.env, i)
                    row["branch"] = args.branch
                    results.append(row)
                all_results[slug] = results

        print()
        try:
            save_batch_to_excel(excel_path, args.branch, all_results)
            for slug, p_path in pending_files.items():
                p_path.unlink(missing_ok=True)
                print(f"  [{slug}] Pending applied and removed.")
            print(f"  Saved all {len(urls)} sheets -> {excel_path.name}")
        except PermissionError:
            for slug, results in all_results.items():
                _save_pending(excel_path, args.branch, slug, results)
            print("  Excel is locked. Close it and re-run the same command.")

    print(f"\nDone! {excel_path}")


if __name__ == "__main__":
    main()
