<div align="center">

# Web Performance Framework

**A multi-track CLI tool for measuring real-world web performance across browsers, caching layers, and deployment branches — no external dashboard required.**

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776ab?logo=python&logoColor=white)](https://python.org)
[![Playwright](https://img.shields.io/badge/Playwright-1.40%2B-2ead33?logo=playwright&logoColor=white)](https://playwright.dev)
[![Lighthouse](https://img.shields.io/badge/Lighthouse-CLI-f5820d?logo=lighthouse&logoColor=white)](https://developer.chrome.com/docs/lighthouse)
[![Google PSI](https://img.shields.io/badge/Google_PSI-API_v5-4285F4?logo=google&logoColor=white)](https://developers.google.com/speed/docs/insights/v5/get-started)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/your-username/web-perf-framework/pulls)

</div>

---

## Features

| # | Track | Tool | What it measures |
|---|-------|------|-----------------|
| 0 | **Summary** *(auto)* | Generated | KPI cards · score distribution chart · site scoreboard · trend lines · key findings |
| 1 | **Lighthouse** | Lighthouse CLI | FCP · LCP · CLS · TBT · Speed Index · Performance score — mobile & desktop |
| 2 | **Playwright** | Playwright | Navigation Timing Level 2 — cold start / server cached / fully cached |
| 3 | **Load Testing** | Locust *(coming soon)* | Concurrent user simulation |
| 4 | **PSI at Scale** | Google PageSpeed Insights API | Performance · Accessibility · Best Practices · SEO + CWV — 10-day history, scales to 400+ sites |

**Additional capabilities:**

| Feature | Description |
|---------|-------------|
| 🔁 Branch Comparison | Run Lighthouse + Playwright across N iterations on two branches; generate an annotated Excel comparison sheet |
| 📊 Excel Reports | Mean, delta, % change + conditional formatting across all metric columns |
| 📁 File-lock Recovery | If Excel is open when saving, results buffer to `.pending/`; re-run to apply without re-testing |
| ⚡ Parallel PSI | Configurable thread-pool — test 400+ pages in one run with a free Google API key |
| 🌐 Auto-open Report | Combined multi-tab HTML report (self-contained, no CDN) opens in the browser automatically |

---

## Project Structure

```
web-perf-framework/
├── run.py                      ← Main CLI entry point
├── compare.py                  ← Branch comparison tool
├── requirements.txt
├── .env.example                ← Environment variable template
├── config/
│   ├── dealers.json            ← Sites for tracks 1, 2, and --all
│   └── live_dealers.json       ← Sites for track 4 standalone
├── runners/
│   ├── lighthouse_runner.py    ← Track 1: Lighthouse CLI wrapper
│   ├── playwright_runner.py    ← Track 2: Navigation Timing (3 cache scenarios)
│   ├── psi_runner.py           ← Track 4: Google PSI API with concurrency
│   ├── summary_generator.py    ← Track 0: Auto-generated summary tab
│   ├── report_generator.py     ← Builds combined multi-tab HTML report
│   └── comparison_report.py    ← Branch comparison Excel builder
└── reports/                    ← Generated output (gitignored)
    ├── report_YYYYMMDD_HHMMSS.html
    ├── psi-history/            ← Rolling 10-day PSI JSON history
    └── branch-comparisons/     ← Excel comparison files + .pending/ buffer
```

---

## Quick Start

```bash
pip install -r requirements.txt && python -m playwright install chromium && npm install -g lighthouse
cp .env.example .env   # fill in your API keys
python run.py --all
```

---

## Setup

### Prerequisites

| Tool | Version | Install |
|------|---------|---------|
| Python | ≥ 3.9 | [python.org](https://python.org) |
| Node.js | ≥ 18 LTS | [nodejs.org](https://nodejs.org) |
| Google Chrome | any stable | [google.com/chrome](https://google.com/chrome) |
| PSI API Key | free / optional | Google Cloud Console → *PageSpeed Insights API* → Credentials |

> **Note:** Track 4 runs without a PSI API key but is rate-limited to ~2 req/s. The framework automatically caps concurrency to 1 in that case.

### Step-by-step

**1. Clone the repository**

```bash
# macOS / Linux
git clone https://github.com/your-username/web-perf-framework.git && cd web-perf-framework

# Windows (PowerShell)
git clone https://github.com/your-username/web-perf-framework.git; cd web-perf-framework
```

**2. Create and activate a virtual environment**

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Expected output:
```
(.venv) $
```

> **Windows note:** If you see a `cannot be loaded because running scripts is disabled` error, run
> `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once, then retry.

**3. Install Python dependencies**

```bash
pip install -r requirements.txt
```

**4. Install Playwright browsers**

```bash
python -m playwright install chromium
```

**5. Install Lighthouse**

```bash
npm install -g lighthouse
lighthouse --version     # verify: 12.x.x
```

**6. Configure environment variables**

```bash
# macOS / Linux
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

Open `.env` and fill in your values — see the [Configuration](#configuration) section below.

**7. Add the sites you want to test**

Edit `config/dealers.json` with your target URLs (see [Configuration](#configuration)).

---

## Running / Usage

### Run all tracks

```bash
python run.py --all
```

Reports are saved to `reports/report_<timestamp>.html` and open automatically in the browser.

### Run a single track

```bash
python run.py --track 1          # Lighthouse (FCP, LCP, CLS, TBT, Speed Index)
python run.py --track 2          # Playwright (cold start / server-cached / fully-cached)
python run.py --track 4          # Google PSI — reads live_dealers.json
```

### Filter to one site

```bash
python run.py --all --dealer demo-dealer-001
python run.py --track 4 --dealer demo-live-dealer
```

### Control PSI concurrency

```bash
python run.py --track 4 --workers 20    # default: 10
```

### Branch comparison

```bash
# Step 1 — test the baseline branch
python compare.py --branch main --dealer demo-dealer-001 --env dev --iterations 5

# Step 2 — deploy your feature branch, then test it
python compare.py --branch feature/perf-fix --dealer demo-dealer-001 --env dev --iterations 5
```

An Excel file is created on step 1. Step 2 appends results and calculates mean, delta, % change, and conditional formatting. If the dealer has multiple URLs, all sheets are written atomically.

| Flag | Default | Description |
|------|---------|-------------|
| `--branch` | required | Branch name (e.g. `main`, `feature/perf-fix`) |
| `--dealer` | required | Site ID from `dealers.json` |
| `--env` | `dev` | Environment: `dev` or `prod` |
| `--iterations` | `5` | Test iterations per URL (more = more reliable averages) |

---

## Architecture

<details>
<summary><strong>Multi-track runner design</strong></summary>

Each track is an isolated Python module in `runners/` with a single public function. `run.py` orchestrates which tracks to run based on CLI flags, collects typed result lists, and passes everything to `report_generator.py` once all tracks finish. This means tracks are independently testable and adding a new one (e.g. Track 3 Locust) requires no changes to the report layer.

</details>

<details>
<summary><strong>Track 2 — Three-layer caching model</strong></summary>

For each URL, Playwright measures three distinct scenarios in sequence:

1. **Cold Start** — purges server cache via API, opens a fresh browser context (no CDN cache, no browser cache).
2. **Server Cached** — fresh browser context, server cache warm from step 1 (isolates CDN/server benefit).
3. **Fully Cached** — same browser session revisits the URL (isolates browser-cache benefit).

The three numbers together reveal exactly where time is being spent: the origin server, the network transfer, or the browser itself. Results use the Navigation Timing Level 2 API, matching what real users experience.

</details>

<details>
<summary><strong>Track 4 — PSI at scale with rolling history</strong></summary>

PSI results are appended to per-site JSON files in `reports/psi-history/` with a rolling 10-day window. The history drives two features: sparkline trend charts per site in the HTML report, and trend arrows (↑ ↓ →) in the scoreboard showing whether scores are improving or declining. With a free PSI API key and `--workers 20`, the framework can test 400+ pages in a single run without triggering Google's rate limits.

</details>

<details>
<summary><strong>Branch comparison — file-lock recovery</strong></summary>

The Excel file for a comparison pair is created on the first branch run and extended on the second. If Excel is open when the script tries to save, results are written to a `.pending/` JSON file instead of being lost. Re-running the exact same command picks up those results and applies them — no re-testing needed. For multi-URL sites, all sheets are written in a single atomic `openpyxl` call so the file is never left in a partial state.

</details>

<details>
<summary><strong>HTML report — self-contained output</strong></summary>

The report is a single `.html` file with no external CDN dependencies. Each track contributes one tab; Track 0 (Summary) is always rendered first but generated last — after all tracks have run — so it has access to the full dataset. Charts are rendered with Plotly and embedded inline, meaning the report works offline and can be shared as a single file attachment.

</details>

---

## Configuration

### `.env` — API credentials

```bash
# ── Track 2 — Playwright cache purge API ──────────────────────────────────────
# Base URL of your API (used to call the cache-purge endpoint before cold-start timing)
DEV_API_BASE_URL=https://your-dev-api.example.com

# Auth token sent in the X-Purge-Token header
DEV_CACHE_PURGE_TOKEN=your-dev-token-here
PROD_CACHE_PURGE_TOKEN=your-prod-token-here

# ── Track 4 — Google PageSpeed Insights ───────────────────────────────────────
# Free key: Google Cloud Console → Enable "PageSpeed Insights API" → Credentials
# Without a key: ~2 req/s limit, concurrency auto-capped to 1
PSI_API_KEY=your-google-psi-api-key-here
```

### `config/dealers.json` — Sites for tracks 1, 2, and `--all`

```json
{
  "dealers": [
    {
      "dealer_id": "my-site-dev",
      "environment": "dev",
      "urls": [
        "https://staging.example.com/page-to-test/"
      ]
    },
    {
      "dealer_id": "my-site-prod",
      "environment": "prod",
      "urls": [
        "https://www.example.com/",
        "https://www.example.com/inventory/"
      ]
    }
  ]
}
```

`"environment"` must be `"dev"` or `"prod"` — controls which `DEV_`/`PROD_` API base URL is used for cache purging in Track 2.

### `config/live_dealers.json` — Sites for track 4 standalone

```json
{
  "dealers": [
    {
      "dealer_name": "example-live",
      "environment": "prod",
      "urls": [
        "https://www.example.com/",
        "https://www.example.com/inventory/"
      ]
    }
  ]
}
```

---

## Tech Stack

| Tool | Purpose | Version |
|------|---------|---------|
| [Python](https://python.org) | Core language | ≥ 3.9 |
| [Playwright](https://playwright.dev) | Browser automation + Navigation Timing Level 2 | ≥ 1.40 |
| [Lighthouse CLI](https://developer.chrome.com/docs/lighthouse) | Core Web Vitals audit (FCP, LCP, CLS, TBT, SI) | global CLI |
| [Google PSI API](https://developers.google.com/speed/docs/insights/v5/get-started) | PageSpeed scores at scale | v5 |
| [Plotly](https://plotly.com/python/) | Interactive charts embedded in the HTML report | ≥ 5.0 |
| [openpyxl](https://openpyxl.readthedocs.io) | Excel generation + conditional formatting | ≥ 3.1 |
| [pandas](https://pandas.pydata.org) | Data aggregation and delta calculation | ≥ 2.0 |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | `.env` file loading | ≥ 1.0 |
| [requests](https://requests.readthedocs.io) | Cache-purge API calls + PSI API requests | ≥ 2.31 |

---

<div align="center">

Built with Python · Playwright · Lighthouse · Google PSI

[Report an issue](https://github.com/your-username/web-perf-framework/issues) &nbsp;·&nbsp; [Open a PR](https://github.com/your-username/web-perf-framework/pulls)

</div>
