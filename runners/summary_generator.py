"""
Track 0 — Summary page generator.

Aggregates results from all tracks into a leadership-friendly overview:
  - KPI cards
  - PSI score distribution (plotly)
  - Dealer scoreboard with trend vs previous run (PSI only)
  - Performance trend chart (plotly, PSI history ≥ 2 points)
  - Load time highlights (Playwright)
  - Auto-generated Key Findings
"""
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime


# ── Data builders ──────────────────────────────────────────────────────────────
def _psi_df(psi_results):
    rows = []
    for r in (psi_results or []):
        name = r.get("dealer_name") or r.get("dealer_id", "unknown")
        for strategy in ("mobile", "desktop"):
            d = r.get(strategy) or {}
            rows.append({
                "dealer":         name,
                "url":            r["url"],
                "strategy":       strategy,
                "performance":    d.get("performance"),
                "accessibility":  d.get("accessibility"),
                "best_practices": d.get("best_practices"),
                "seo":            d.get("seo"),
            })
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _lh_df(lh_results):
    rows = []
    for r in (lh_results or []):
        for strategy in ("mobile", "desktop"):
            d = r.get(strategy) or {}
            rows.append({
                "dealer":      r.get("dealer_id", "unknown"),
                "url":         r["url"],
                "strategy":    strategy,
                "performance": d.get("performance_score"),
            })
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _pw_df(pw_results):
    rows = []
    for r in (pw_results or []):
        sc = r.get("scenarios") or {}
        rows.append({
            "dealer":     r.get("dealer_id", "unknown"),
            "url":        r["url"],
            "cold_start": (sc.get("cold_start")   or {}).get("product_visible"),
            "cached":     (sc.get("fully_cached") or {}).get("product_visible"),
        })
    return pd.DataFrame(rows) if rows else pd.DataFrame()


# ── KPI cards ──────────────────────────────────────────────────────────────────
def _perf_color(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "#9AA0A6"
    v = float(val)
    if v >= 90: return "#0CCE6B"
    if v >= 75: return "#7DC242"
    if v >= 50: return "#FFA400"
    return "#FF4E42"


def _kpi_cards(psi_df, lh_df, pw_df, dealer_count, duration):
    cards = []
    cards.append(("Dealers Tested",  str(dealer_count),    "#6366f1"))

    all_urls = set()
    for df in (psi_df, lh_df, pw_df):
        if not df.empty and "url" in df.columns:
            all_urls.update(df["url"].dropna().unique())
    cards.append(("URLs Analyzed", str(len(all_urls)), "#0ea5e9"))

    if not psi_df.empty:
        mob = psi_df[psi_df["strategy"] == "mobile"]
        avg = mob["performance"].dropna().mean()
        if not pd.isna(avg):
            cards.append(("Avg PSI Perf", f"{avg:.0f}", _perf_color(avg)))

    if not lh_df.empty:
        mob = lh_df[lh_df["strategy"] == "mobile"] if "strategy" in lh_df.columns else lh_df
        avg = mob["performance"].dropna().mean()
        if not pd.isna(avg):
            cards.append(("Avg LH Perf", f"{avg:.0f}", _perf_color(avg)))

    cards.append(("Run Duration", duration, "#64748b"))

    inner = "".join(
        f'<div class="sum-kpi-card">'
        f'<div class="sum-kpi-val" style="color:{color}">{value}</div>'
        f'<div class="sum-kpi-label">{label}</div>'
        f'</div>'
        for label, value, color in cards
    )
    return f'<div class="sum-kpi-row">{inner}</div>'


# ── Score distribution chart ───────────────────────────────────────────────────
def _score_distribution_chart(psi_df):
    if psi_df.empty:
        return ""

    mob = psi_df[psi_df["strategy"] == "mobile"]
    cat_keys   = ["performance", "accessibility", "best_practices", "seo"]
    cat_labels = ["Performance", "Accessibility", "Best Practices", "SEO"]

    buckets = [
        ("Excellent (90–100)", 90, 101, "#0CCE6B"),
        ("Good (75–89)",       75,  90, "#7DC242"),
        ("Needs Work (50–74)", 50,  75, "#FFA400"),
        ("Poor (0–49)",         0,  50, "#FF4E42"),
    ]

    # If all PSI calls errored, every score is NaN → nothing to chart
    if mob[cat_keys].dropna(how="all").empty:
        return ""

    fig = go.Figure()
    for label, lo, hi, color in buckets:
        counts = [
            int(((mob[c] >= lo) & (mob[c] < hi)).sum()) if c in mob.columns else 0
            for c in cat_keys
        ]
        fig.add_trace(go.Bar(
            name=label,
            x=counts,
            y=cat_labels,
            orientation="h",
            marker_color=color,
            hovertemplate=f"<b>{label}</b><br>%{{y}}: %{{x}} URL(s)<extra></extra>",
        ))

    fig.update_layout(
        barmode="stack",
        title=dict(text="PSI Score Distribution (Mobile)", font=dict(size=13, color="#1e293b")),
        xaxis=dict(title="URLs", showgrid=True, gridcolor="#e2e8f0", zeroline=False),
        yaxis=dict(showgrid=False),
        height=210,
        margin=dict(l=0, r=0, t=38, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Calibri, -apple-system, sans-serif", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.08,
                    xanchor="right", x=1, font=dict(size=11)),
        template="plotly_white",
    )

    return fig.to_html(full_html=False, include_plotlyjs=False)


# ── Dealer scoreboard ──────────────────────────────────────────────────────────
def _score_cell(val):
    if pd.isna(val):
        return '<td class="sb-score" style="color:#9AA0A6">—</td>'
    v = int(val)
    return f'<td class="sb-score" style="color:{_perf_color(v)}">{v}</td>'


def _trend_cell(curr, prev):
    if curr is None or prev is None:
        return '<td class="sb-trend sb-flat">—</td>'
    diff = round(curr - prev)
    if diff > 2:
        return f'<td class="sb-trend sb-up">+{diff}</td>'
    if diff < -2:
        return f'<td class="sb-trend sb-dn">{diff}</td>'
    return '<td class="sb-trend sb-flat">—</td>'


def _dealer_scoreboard(psi_df, psi_results):
    if psi_df.empty:
        return ""

    mob = psi_df[psi_df["strategy"] == "mobile"].copy()
    summary = (
        mob.groupby("dealer")[["performance", "accessibility", "best_practices", "seo"]]
        .mean().round(0).reset_index()
        .sort_values("performance", ascending=False, na_position="last")
    )

    # Previous-run performance per dealer (from PSI history)
    prev_map = {}
    for r in (psi_results or []):
        name = r.get("dealer_name") or r.get("dealer_id", "unknown")
        hist = r.get("history", [])
        if len(hist) >= 2 and name not in prev_map:
            curr = (hist[-1].get("mobile") or {}).get("performance")
            prev = (hist[-2].get("mobile") or {}).get("performance")
            prev_map[name] = (curr, prev)

    rows_html = ""
    for i, row in enumerate(summary.itertuples(), 1):
        curr_p, prev_p = prev_map.get(row.dealer, (None, None))
        rows_html += (
            f'<tr>'
            f'<td class="sb-rank">{i}</td>'
            f'<td class="sb-dealer">{row.dealer}</td>'
            + _score_cell(row.performance)
            + _score_cell(row.accessibility)
            + _score_cell(row.best_practices)
            + _score_cell(row.seo)
            + _trend_cell(curr_p, prev_p)
            + '</tr>'
        )

    return (
        '<div class="sum-section-title">Dealer Scoreboard — PSI (Mobile avg)</div>'
        '<div class="sb-wrap">'
        '<table class="sb-table">'
        '<thead><tr>'
        '<th>#</th><th style="text-align:left">Dealer</th>'
        '<th>Performance</th><th>Accessibility</th>'
        '<th>Best Practices</th><th>SEO</th><th>Trend</th>'
        '</tr></thead>'
        f'<tbody>{rows_html}</tbody>'
        '</table></div>'
    )


# ── Performance trend chart ────────────────────────────────────────────────────
def _trend_chart(psi_results):
    if not psi_results:
        return ""

    # dealer → date → [scores]
    dealer_dates = {}
    for r in psi_results:
        name = r.get("dealer_name") or r.get("dealer_id", "unknown")
        for entry in r.get("history", []):
            ts = entry.get("timestamp", "")
            try:
                date = datetime.fromisoformat(ts).strftime("%Y-%m-%d")
            except Exception:
                continue
            perf = (entry.get("mobile") or {}).get("performance")
            if perf is None:
                continue
            dealer_dates.setdefault(name, {}).setdefault(date, []).append(perf)

    # Need ≥ 2 unique dates per at least one dealer to draw a meaningful trend
    has_trend = any(len(v) >= 2 for v in dealer_dates.values())
    if not dealer_dates or not has_trend:
        return ""

    # Too many dealers → keep top-5 and bottom-5 by latest score
    latest = {
        d: sum(dates[max(dates)]) / len(dates[max(dates)])
        for d, dates in dealer_dates.items()
    }
    if len(latest) > 10:
        ranked = sorted(latest, key=lambda x: latest[x])
        keep   = set(ranked[:5] + ranked[-5:])
        dealer_dates = {k: v for k, v in dealer_dates.items() if k in keep}

    fig = go.Figure()
    for dealer, dates in sorted(dealer_dates.items()):
        sorted_dates = sorted(dates.keys())
        scores = [round(sum(dates[d]) / len(dates[d]), 1) for d in sorted_dates]
        fig.add_trace(go.Scatter(
            x=sorted_dates,
            y=scores,
            mode="lines+markers",
            name=dealer,
            hovertemplate=f"<b>{dealer}</b><br>%{{x}}<br>Score: %{{y:.0f}}<extra></extra>",
        ))

    fig.update_layout(
        title=dict(text="PSI Performance Trend — Mobile (avg per dealer)",
                   font=dict(size=13, color="#1e293b")),
        xaxis=dict(title="Date", showgrid=True, gridcolor="#e2e8f0", zeroline=False),
        yaxis=dict(title="Score", range=[0, 100],
                   showgrid=True, gridcolor="#e2e8f0", zeroline=False),
        height=280,
        margin=dict(l=0, r=0, t=38, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Calibri, -apple-system, sans-serif", size=12),
        hovermode="x unified",
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.05, font=dict(size=11)),
    )

    return (
        '<div class="sum-section-title">Performance Trend (PSI History)</div>'
        f'<div class="sum-chart">{fig.to_html(full_html=False, include_plotlyjs=False)}</div>'
    )


# ── Load time highlights ───────────────────────────────────────────────────────
def _load_time_highlights(pw_df):
    if pw_df.empty or "cold_start" not in pw_df.columns:
        return ""
    valid = pw_df.dropna(subset=["cold_start"]).copy()
    if valid.empty:
        return ""

    valid["cold_s"] = valid["cold_start"] / 1000

    def rows(subset, cls):
        return "".join(
            f'<tr class="{cls}">'
            f'<td class="lt-url">{r["url"]}</td>'
            f'<td class="lt-val">{r["cold_s"]:.2f}s</td>'
            f'</tr>'
            for _, r in subset.iterrows()
        )

    fast = valid.nsmallest(3, "cold_start")
    slow = valid.nlargest(3, "cold_start")

    return (
        '<div class="sum-lt-wrap">'
        '<div class="sum-lt-col">'
        '<div class="sum-section-title lt-title-fast">Fastest Cold Start</div>'
        f'<table class="lt-table"><tbody>{rows(fast, "lt-fast")}</tbody></table>'
        '</div>'
        '<div class="sum-lt-col">'
        '<div class="sum-section-title lt-title-slow">Slowest Cold Start</div>'
        f'<table class="lt-table"><tbody>{rows(slow, "lt-slow")}</tbody></table>'
        '</div>'
        '</div>'
    )


# ── Auto Key Findings ──────────────────────────────────────────────────────────
def _conclusions(psi_df, psi_results, lh_df, pw_df):
    items = []   # (level, text)  level: "good" | "warn" | "critical" | "info"

    if not psi_df.empty:
        mob        = psi_df[psi_df["strategy"] == "mobile"]
        total      = len(mob)
        perf_valid = mob["performance"].dropna()
        avg        = perf_valid.mean()
        error_count = total - len(perf_valid)

        if error_count == total:
            items.append(("critical",
                f"All {total} PSI request(s) failed — no API key set or rate-limited. "
                f"Add PSI_API_KEY to .env or run with --workers 1"))
            return (
                '<div class="sum-section-title">Key Findings</div>'
                f'<div class="concl-list">'
                + "".join(
                    f'<div class="concl-item concl-{level}">'
                    f'<span class="concl-icon">!!</span>'
                    f'<span class="concl-text">{text}</span>'
                    f'</div>'
                    for level, text in items
                )
                + '</div>'
            )

        poor = int((perf_valid < 50).sum())
        exc  = int((perf_valid >= 90).sum())

        items.append(("info",
            f"Analyzed {len(perf_valid)} URL(s) across {mob['dealer'].nunique()} "
            f"dealer(s) via PSI (mobile)"
            + (f" — {error_count} URL(s) errored" if error_count else "")))

        if not pd.isna(avg):
            lvl = "good" if avg >= 75 else ("warn" if avg >= 50 else "critical")
            items.append((lvl, f"Average Performance score: {avg:.0f}"))

        if poor:
            items.append(("critical",
                f"{poor} URL(s) ({poor/total*100:.0f}%) scored below 50 "
                f"on Performance — needs immediate attention"))
        if exc:
            items.append(("good", f"{exc} URL(s) scored 90+ on Performance"))

        # Per-URL trend vs previous run (PSI history)
        for r in (psi_results or []):
            hist = r.get("history", [])
            if len(hist) >= 2:
                curr = (hist[-1].get("mobile") or {}).get("performance")
                prev = (hist[-2].get("mobile") or {}).get("performance")
                if curr is not None and prev is not None and abs(curr - prev) > 2:
                    diff = curr - prev
                    sign = "+" if diff > 0 else ""
                    lvl  = "good" if diff > 0 else "warn"
                    items.append((lvl,
                        f"{r['url']} Performance {sign}{diff} pts vs previous run"))

    if not lh_df.empty:
        mob = lh_df[lh_df["strategy"] == "mobile"] if "strategy" in lh_df.columns else lh_df
        avg = mob["performance"].dropna().mean()
        if not pd.isna(avg):
            lvl = "good" if avg >= 75 else ("warn" if avg >= 50 else "critical")
            items.append((lvl, f"Lighthouse avg Performance (mobile): {avg:.0f}"))

    if not pw_df.empty:
        valid = pw_df.dropna(subset=["cold_start"]) if "cold_start" in pw_df.columns else pd.DataFrame()
        if not valid.empty:
            avg_cs = valid["cold_start"].mean() / 1000
            items.append(("info", f"Average cold start (Playwright): {avg_cs:.2f}s"))

    if not items:
        return ""

    _ICON = {"good": "✓", "warn": "!", "critical": "!!", "info": "i"}
    rows_html = "".join(
        f'<div class="concl-item concl-{level}">'
        f'<span class="concl-icon">{_ICON[level]}</span>'
        f'<span class="concl-text">{text}</span>'
        f'</div>'
        for level, text in items
    )
    return (
        '<div class="sum-section-title">Key Findings</div>'
        f'<div class="concl-list">{rows_html}</div>'
    )


# ── Public ─────────────────────────────────────────────────────────────────────
def generate_summary(lh_results, pw_results, psi_results,
                     dealer_count: int, duration: str) -> str:
    """Return full HTML for the Summary tab pane."""
    psi_df = _psi_df(psi_results)
    lh_df  = _lh_df(lh_results)
    pw_df  = _pw_df(pw_results)

    if psi_df.empty and lh_df.empty and pw_df.empty:
        return (
            '<div class="no-data">'
            'No data yet — run any track to see the summary'
            '</div>'
        )

    dist  = _score_distribution_chart(psi_df)
    board = _dealer_scoreboard(psi_df, psi_results)
    trend = _trend_chart(psi_results)
    lt    = _load_time_highlights(pw_df)
    concl = _conclusions(psi_df, psi_results, lh_df, pw_df)

    dist_block = (
        '<div class="sum-section-title">Score Distribution</div>'
        f'<div class="sum-chart">{dist}</div>'
    ) if dist else ""

    lt_block = (
        '<div class="sum-section-title">Load Time Highlights</div>' + lt
    ) if lt else ""

    return (
        _kpi_cards(psi_df, lh_df, pw_df, dealer_count, duration)
        + concl
        + dist_block
        + board
        + trend
        + lt_block
    )
