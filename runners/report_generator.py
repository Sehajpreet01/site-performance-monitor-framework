from pathlib import Path

_METRIC_INFO = {
    "lcp": {
        "name": "Largest Contentful Paint",
        "desc": "Marks the point when the largest text block or image is visible on screen. Key measure of loading performance.",
        "thresh": "Good: < 2.5s  |  Needs improvement: 2.5s–4s  |  Poor: > 4s",
    },
    "fcp": {
        "name": "First Contentful Paint",
        "desc": "Time from navigation start until the first text or image is rendered.",
        "thresh": "Good: < 1.8s  |  Needs improvement: 1.8s–3s  |  Poor: > 3s",
    },
    "cls": {
        "name": "Cumulative Layout Shift",
        "desc": "Measures visual stability. Quantifies how much visible content unexpectedly shifts during load.",
        "thresh": "Good: < 0.1  |  Needs improvement: 0.1–0.25  |  Poor: > 0.25",
    },
    "tbt": {
        "name": "Total Blocking Time",
        "desc": "Total time the main thread was blocked long enough to prevent input responsiveness.",
        "thresh": "Good: < 200ms  |  Needs improvement: 200ms–600ms  |  Poor: > 600ms",
    },
    "si": {
        "name": "Speed Index",
        "desc": "Measures how quickly page content is visually populated. Lower is better.",
        "thresh": "Good: < 3.4s  |  Needs improvement: 3.4s–5.8s  |  Poor: > 5.8s",
    },
}


def _score_cls(score):
    if score is None: return "m-err"
    if score >= 0.9:  return "m-good"
    if score >= 0.5:  return "m-ok"
    return "m-poor"


def _perf_color(score):
    if score is None: return "#9AA0A6"
    if score >= 90:   return "#0CCE6B"
    if score >= 50:   return "#FFA400"
    return "#FF4E42"


def _timing_cls(ms):
    if ms is None:   return ""
    if ms < 3000:    return "t-good"
    if ms < 8000:    return "t-ok"
    return "t-poor"


def _fmt(ms):
    if ms is None: return "N/A"
    return f"{ms / 1000:.2f}s" if ms >= 1000 else f"{ms}ms"


def _env_badge(env):
    color = "#10b981" if env == "prod" else "#3b82f6"
    return f'<span class="badge" style="background:{color}">{env.upper()}</span>'


def _dealer_header(dealer_id, environment, url):
    return f"""
    <div class="d-head">
      <div class="d-meta">
        <code class="d-id">{dealer_id}</code>
        {_env_badge(environment)}
      </div>
      <a class="d-url" href="{url}" target="_blank" rel="noopener">{url}</a>
    </div>"""


# ─── Track 1: Lighthouse ──────────────────────────────────────────────────────

def _lh_panel(form_data, label, icon):
    score = form_data["performance_score"]
    color = _perf_color(score)
    pct = score if score is not None else 0
    circ = 2 * 3.14159 * 40
    filled = circ * pct / 100
    score_display = str(score) if score is not None else "&#8212;"

    metrics = ""
    for key in ("lcp", "fcp", "cls", "tbt", "si"):
        m = form_data[key]
        info = _METRIC_INFO[key]
        metrics += f"""
            <div class="m-card {_score_cls(m['score'])}">
              <div class="m-top">
                <span class="m-key">{key.upper()}</span>
                <button class="info-btn"
                  data-name="{info['name']}"
                  data-desc="{info['desc']}"
                  data-thresh="{info['thresh']}">&#9432;</button>
              </div>
              <div class="m-val">{m['value']}</div>
            </div>"""

    return f"""
    <div class="lh-panel">
      <div class="lh-panel-label"><span class="ff-dot ff-{label.lower()}"></span>{label}</div>
      <div class="lh-body">
        <div class="score-wrap">
          <svg viewBox="0 0 100 100" class="score-svg">
            <circle cx="50" cy="50" r="40" fill="none" stroke="#e2e8f0" stroke-width="10"/>
            <circle cx="50" cy="50" r="40" fill="none" stroke="{color}" stroke-width="10"
              stroke-dasharray="{filled:.1f} {circ:.1f}" stroke-linecap="round"
              transform="rotate(-90 50 50)"/>
            <text x="50" y="50" text-anchor="middle" dominant-baseline="central"
              fill="{color}" font-size="22" font-weight="700">{score_display}</text>
          </svg>
          <p class="score-lbl">Performance</p>
        </div>
        <div class="metrics-grid">{metrics}</div>
      </div>
    </div>"""


def _lh_section(results):
    if results is None:
        return '<div class="no-data">No data available — run with <code>--track 1</code> or <code>--all</code></div>'
    if not results:
        return '<div class="no-data">No results collected.</div>'

    html = ""
    for r in results:
        m_score = r["mobile"]["performance_score"]
        d_score = r["desktop"]["performance_score"]
        m_color = _perf_color(m_score)
        d_color = _perf_color(d_score)
        m_disp = str(m_score) if m_score is not None else "—"
        d_disp = str(d_score) if d_score is not None else "—"

        html += f"""
        <details class="dealer-accordion">
          <summary class="dealer-summary">
            <div class="d-sum-left">
              <code class="d-id">{r['dealer_id']}</code>
              {_env_badge(r['environment'])}
              <a class="d-url" href="{r['url']}" target="_blank" rel="noopener"
                onclick="event.stopPropagation()">{r['url']}</a>
            </div>
            <div class="d-sum-scores">
              <span class="d-sum-tag">M</span>
              <span class="d-sum-num" style="color:{m_color}">{m_disp}</span>
              <span class="d-sum-sep">|</span>
              <span class="d-sum-tag">D</span>
              <span class="d-sum-num" style="color:{d_color}">{d_disp}</span>
              <span class="d-sum-arrow">&#9660;</span>
            </div>
          </summary>
          <div class="lh-panels">
            {_lh_panel(r['mobile'],  'Mobile',  '')}
            <div class="lh-divider"></div>
            {_lh_panel(r['desktop'], 'Desktop', '')}
          </div>
        </details>"""

    return html


# ─── Track 2: Playwright ──────────────────────────────────────────────────────

_TIMING_ROWS = [
    ("product_visible",   "User Saw Products",            "product"),
    ("total",             "Network Idle (Total)",          True),
    ("dynamic_content",   "↳ Dynamic Content (JS / API)", "dynamic"),
    ("request",           "Request (TTFB)",               False),
    ("response",          "Response",                     False),
    ("dns",               "DNS",                          False),
    ("connect",           "Connect",                      False),
    ("dom_parse",         "DOM — Parse",                  False),
    ("dom_sub_resources", "DOM — Sub Resources",          False),
]

_SCENARIO_LABELS = {
    "cold_start":    "Cold Start",
    "server_cached": "Server Cached",
    "fully_cached":  "Fully Cached",
}


def _pw_section(results):
    if results is None:
        return '<div class="no-data">No data available — run with <code>--track 2</code> or <code>--all</code></div>'
    if not results:
        return '<div class="no-data">No results collected.</div>'

    html = ""
    for r in results:
        sc = r["scenarios"]
        is_product_page = r.get("is_product_page", True)
        rows = ""
        for key, label, is_total in _TIMING_ROWS:
            if key == "product_visible":
                label = "User Saw Products" if is_product_page else "Page Loaded"
            is_dynamic = is_total == "dynamic"
            is_product = is_total == "product"
            row_cls = ("row-product" if is_product else
                       "row-total"   if is_total is True else
                       "row-dynamic" if is_dynamic else "")
            lbl_cls = "bold" if (is_total is True or is_product) else ""
            cells = f'<td class="row-lbl {lbl_cls}">{label}</td>'
            for sc_key in ("cold_start", "server_cached", "fully_cached"):
                data = sc.get(sc_key)
                if data is None:
                    cells += '<td class="t-cell">N/A</td>'
                else:
                    val = data.get(key)
                    extra = _timing_cls(val) if (is_total is True or is_product) else ""
                    cells += f'<td class="t-cell {extra}">{_fmt(val)}</td>'
            rows += f'<tr class="{row_cls}">{cells}</tr>'

        def _val(sc_key, metric):
            d = sc.get(sc_key)
            return _fmt(d.get(metric)) if d else "N/A"

        cold_prod    = _val("cold_start",    "product_visible")
        server_prod  = _val("server_cached", "product_visible")
        cached_prod  = _val("fully_cached",  "product_visible")
        cold_total   = _val("cold_start",    "total")
        server_total = _val("server_cached", "total")
        cached_total = _val("fully_cached",  "total")

        html += f"""
        <details class="dealer-accordion">
          <summary class="dealer-summary">
            <div class="d-sum-left">
              <code class="d-id">{r['dealer_id']}</code>
              {_env_badge(r['environment'])}
              <a class="d-url" href="{r['url']}" target="_blank" rel="noopener"
                onclick="event.stopPropagation()">{r['url']}</a>
            </div>
            <div class="d-sum-scores">
              <span class="d-sum-tag">Cold</span>
              <span class="d-sum-num pw-prod">{cold_prod}</span>
              <span class="d-sum-idle">/ {cold_total}</span>
              <span class="d-sum-sep">|</span>
              <span class="d-sum-tag">Svr</span>
              <span class="d-sum-num pw-prod">{server_prod}</span>
              <span class="d-sum-idle">/ {server_total}</span>
              <span class="d-sum-sep">|</span>
              <span class="d-sum-tag">Full</span>
              <span class="d-sum-num pw-prod">{cached_prod}</span>
              <span class="d-sum-idle">/ {cached_total}</span>
              <span class="d-sum-arrow">&#9660;</span>
            </div>
          </summary>
          <div class="pw-body">
            <table class="pw-table">
              <colgroup>
                <col class="col-metric">
                <col class="col-val">
                <col class="col-val">
                <col class="col-val">
              </colgroup>
              <thead>
                <tr>
                  <th class="th-metric">Metric</th>
                  {"".join(f'<th class="th-val">{_SCENARIO_LABELS[k]}</th>' for k in ("cold_start","server_cached","fully_cached"))}
                </tr>
              </thead>
              <tbody>{rows}</tbody>
            </table>
          </div>
        </details>"""

    return html


# ─── Track 4: PSI ────────────────────────────────────────────────────────────

def _psi_grade(score):
    if score is None:  return "N/A", "#9AA0A6"
    if score >= 90:    return "A",   "#0CCE6B"
    if score >= 75:    return "B",   "#7DC242"
    if score >= 60:    return "C",   "#FFA400"
    if score >= 50:    return "D",   "#FF6D00"
    return                    "F",   "#FF4E42"


def _psi_score_badge(score, label):
    grade, color = _psi_grade(score)
    display = str(score) if score is not None else "—"
    return (
        f'<div class="psi-badge">'
        f'<div class="psi-num" style="background:{color}">{display}</div>'
        f'<div class="psi-grade" style="color:{color}">{grade}</div>'
        f'<div class="psi-label">{label}</div>'
        f'</div>'
    )


def _psi_history_rows(history, strategy):
    if not history:
        return ('<tr><td colspan="10" class="hist-empty">'
                'No history yet — run again to build history</td></tr>')
    rows = ""
    for entry in reversed(history):
        ts = entry.get("timestamp", "")
        try:
            from datetime import datetime as _dt
            display_ts = _dt.fromisoformat(ts).strftime("%b %d %Y  %H:%M")
        except Exception:
            display_ts = ts

        d = entry.get(strategy) or {}

        def sc(key):
            v = d.get(key)
            return (str(v) if v is not None else "—"), _perf_color(v)

        def mv(key):
            m = d.get(key) or {}
            return m.get("value", "—") if isinstance(m, dict) else "—"

        p_v, p_c = sc("performance")
        a_v, a_c = sc("accessibility")
        b_v, b_c = sc("best_practices")
        s_v, s_c = sc("seo")

        rows += (
            f'<tr class="history-row">'
            f'<td class="hist-date">{display_ts}</td>'
            f'<td class="hist-score" style="color:{p_c}">{p_v}</td>'
            f'<td class="hist-score" style="color:{a_c}">{a_v}</td>'
            f'<td class="hist-score" style="color:{b_c}">{b_v}</td>'
            f'<td class="hist-score" style="color:{s_c}">{s_v}</td>'
            f'<td class="hist-metric">{mv("fcp")}</td>'
            f'<td class="hist-metric">{mv("lcp")}</td>'
            f'<td class="hist-metric">{mv("cls")}</td>'
            f'<td class="hist-metric">{mv("tbt")}</td>'
            f'<td class="hist-metric">{mv("si")}</td>'
            f'</tr>'
        )
    return rows


def _psi_strategy_panel(form_data, history, strategy, uid, active):
    scores = (
        _psi_score_badge(form_data.get("performance"),    "Performance")   +
        _psi_score_badge(form_data.get("accessibility"),  "Accessibility") +
        _psi_score_badge(form_data.get("best_practices"), "Best Practices") +
        _psi_score_badge(form_data.get("seo"),            "SEO")
    )
    cwv_parts = []
    for k in ("fcp", "lcp", "cls", "tbt", "si"):
        metric = form_data.get(k) or {"value": "N/A", "score": None}
        info   = _METRIC_INFO[k]
        cwv_parts.append(
            f'<div class="m-card {_score_cls(metric.get("score"))}">'
            f'<div class="m-top">'
            f'<span class="m-key">{k.upper()}</span>'
            f'<button class="info-btn"'
            f' data-name="{info["name"]}"'
            f' data-desc="{info["desc"]}"'
            f' data-thresh="{info["thresh"]}">&#9432;</button>'
            f'</div>'
            f'<div class="m-val">{metric.get("value", "N/A")}</div>'
            f'</div>'
        )
    cwv = "".join(cwv_parts)
    hist_rows = _psi_history_rows(history, strategy)
    active_cls = "active" if active else ""

    return (
        f'<div class="psi-panel {active_cls}" data-uid="{uid}" data-strategy="{strategy}">'
        f'<div class="psi-scores">{scores}</div>'
        f'<div class="psi-section-label">Core Web Vitals</div>'
        f'<div class="metrics-grid psi-cwv">{cwv}</div>'
        f'<div class="psi-section-label">Historical Results '
        f'<span class="psi-hist-sub">(last 10 days)</span></div>'
        f'<div class="psi-hist-wrap">'
        f'<table class="hist-table">'
        f'<thead><tr>'
        f'<th style="text-align:left">Date</th>'
        f'<th>Perf</th><th>Access.</th><th>Best Prac.</th><th>SEO</th>'
        f'<th>FCP</th><th>LCP</th><th>CLS</th><th>TBT</th><th>SI</th>'
        f'</tr></thead>'
        f'<tbody>{hist_rows}</tbody>'
        f'</table></div>'
        f'</div>'
    )


def _psi_url_card(r, uid):
    url     = r["url"]
    history = r.get("history", [])
    mobile  = r.get("mobile")  or {}
    desktop = r.get("desktop") or {}

    mob_panel  = _psi_strategy_panel(mobile,  history, "mobile",  uid, active=True)
    desk_panel = _psi_strategy_panel(desktop, history, "desktop", uid, active=False)

    return (
        f'<div class="psi-url-section">'
        f'<div class="psi-url-bar">'
        f'<a class="d-url" href="{url}" target="_blank" rel="noopener">{url}</a>'
        f'<div class="psi-stabs">'
        f'<button class="psi-stab active" data-uid="{uid}" data-strategy="mobile">Mobile</button>'
        f'<button class="psi-stab"        data-uid="{uid}" data-strategy="desktop">Desktop</button>'
        f'</div></div>'
        f'{mob_panel}{desk_panel}'
        f'</div>'
    )


def _psi_section(results):
    if results is None:
        return ('<div class="no-data">No data — run with '
                '<code>--track 4</code> or <code>--all</code></div>')
    if not results:
        return '<div class="no-data">No results collected.</div>'

    from collections import OrderedDict
    dealers = OrderedDict()
    for r in results:
        key = (r.get("dealer_name") or r.get("dealer_id", "unknown"), r["environment"])
        dealers.setdefault(key, []).append(r)

    html = ""
    for idx, ((dealer_name, env), url_list) in enumerate(dealers.items()):
        first_m = url_list[0].get("mobile") or {}
        first_d = url_list[0].get("desktop") or {}
        m_perf  = first_m.get("performance")
        d_perf  = first_d.get("performance")
        m_col   = _perf_color(m_perf)
        d_col   = _perf_color(d_perf)
        m_disp  = str(m_perf) if m_perf is not None else "—"
        d_disp  = str(d_perf) if d_perf is not None else "—"
        n_urls  = len(url_list)

        url_cards = "".join(
            _psi_url_card(r, f"psi{idx}u{i}")
            for i, r in enumerate(url_list)
        )

        html += f"""
        <details class="dealer-accordion">
          <summary class="dealer-summary">
            <div class="d-sum-left">
              <code class="d-id">{dealer_name}</code>
              {_env_badge(env)}
              <span style="font-size:11px;color:var(--text-faint)">{n_urls} URL{"s" if n_urls != 1 else ""}</span>
            </div>
            <div class="d-sum-scores">
              <span class="d-sum-tag">M</span>
              <span class="d-sum-num" style="color:{m_col}">{m_disp}</span>
              <span class="d-sum-sep">|</span>
              <span class="d-sum-tag">D</span>
              <span class="d-sum-num" style="color:{d_col}">{d_disp}</span>
              <span class="d-sum-arrow">&#9660;</span>
            </div>
          </summary>
          <div class="psi-body">{url_cards}</div>
        </details>"""

    return html


# ─── Full report ──────────────────────────────────────────────────────────────

def generate_report(lighthouse_results, playwright_results, output_path: Path,
                    timestamp: str, duration: str = "—", dealer_count: int = 0,
                    psi_results=None, summary_html: str = ""):
    lh_html  = _lh_section(lighthouse_results)
    pw_html  = _pw_section(playwright_results)
    psi_html = _psi_section(psi_results)

    active = ("active", "", "", "", "")

    html = f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Web Performance Report</title>
<style>
/* ── Theme tokens ─────────────────────────────────────────── */
:root{{
  --bg:#f1f5f9;--surface:#fff;--surface2:#f8fafc;--surface3:#f1f5f9;
  --border:#e2e8f0;--border2:#f1f5f9;
  --text:#1e293b;--text-muted:#64748b;--text-faint:#94a3b8;
  --header-bg:#0f172a;--header-text:#fff;--header-muted:#94a3b8;
  --tab-bg:#fff;--tab-border:#e2e8f0;
  --accent:#6366f1;--accent-hover:#4f46e5;
  --mono:ui-monospace,monospace;
}}
[data-theme="dark"]{{
  --bg:#0f172a;--surface:#1e293b;--surface2:#1e293b;--surface3:#0f172a;
  --border:#334155;--border2:#334155;
  --text:#f1f5f9;--text-muted:#94a3b8;--text-faint:#64748b;
  --header-bg:#020617;--header-text:#f1f5f9;--header-muted:#64748b;
  --tab-bg:#1e293b;--tab-border:#334155;
  --accent:#818cf8;--accent-hover:#6366f1;
  --mono:ui-monospace,monospace;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  background:var(--bg);color:var(--text);transition:background .2s,color .2s}}
a{{color:var(--accent)}}
header{{background:var(--header-bg);color:var(--header-text);padding:18px 32px;
  display:flex;justify-content:space-between;align-items:center;gap:16px}}
header h1{{font-size:18px;font-weight:600;letter-spacing:-.3px}}
.header-right{{display:flex;align-items:center;gap:20px}}
.header-stats{{display:flex;align-items:center;gap:0}}
.hstat{{text-align:center;padding:0 20px}}
.hstat-label{{display:block;font-size:10px;font-weight:600;color:var(--header-muted);
  text-transform:uppercase;letter-spacing:.7px;margin-bottom:3px}}
.hstat-val{{display:block;font-size:15px;font-weight:600;color:var(--header-text)}}
.hstat-divider{{width:1px;height:32px;background:rgba(255,255,255,.1)}}
.theme-btn{{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.15);
  color:var(--header-text);padding:6px 14px;border-radius:20px;cursor:pointer;
  font-size:12px;font-weight:500;letter-spacing:.3px;transition:background .2s;white-space:nowrap}}
.theme-btn:hover{{background:rgba(255,255,255,.15)}}
.tabs{{background:var(--tab-bg);border-bottom:1px solid var(--tab-border);
  padding:0 32px;display:flex;transition:background .2s}}
.tab{{padding:13px 22px;font-size:13px;font-weight:500;cursor:pointer;border:none;
  background:none;color:var(--text-muted);border-bottom:3px solid transparent;
  transition:color .15s,border-color .15s}}
.tab:hover{{color:var(--text)}}
.tab.active{{color:var(--accent);border-bottom-color:var(--accent)}}
.pane{{display:none;padding:28px 32px;max-width:1140px;margin:0 auto}}
.pane.active{{display:block}}
.no-data{{text-align:center;padding:64px 20px;color:var(--text-faint);font-size:15px;
  background:var(--surface);border-radius:10px;border:2px dashed var(--border)}}
.no-data code{{background:var(--surface3);padding:2px 6px;border-radius:4px;font-size:13px}}
.dealer-accordion{{background:var(--surface);border-radius:10px;border:1px solid var(--border);
  margin-bottom:16px;overflow:hidden;transition:background .2s,border-color .2s}}
.dealer-summary{{display:flex;align-items:center;justify-content:space-between;
  flex-wrap:wrap;gap:8px;padding:12px 18px;cursor:pointer;list-style:none;
  user-select:none;background:var(--surface2);border-bottom:1px solid var(--border2);
  transition:background .15s}}
.dealer-summary:hover{{background:var(--surface3)}}
.dealer-summary::-webkit-details-marker{{display:none}}
.d-sum-left{{display:flex;align-items:center;gap:8px;flex:1;flex-wrap:wrap;min-width:0}}
.d-id{{font-size:13px;font-weight:600;color:var(--text);font-family:var(--mono)}}
.badge{{font-size:10px;font-weight:700;color:#fff;padding:2px 8px;border-radius:20px;
  letter-spacing:.5px;flex-shrink:0}}
.d-url{{font-size:12px;color:var(--accent);text-decoration:none;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:500px}}
.d-url:hover{{text-decoration:underline}}
.d-sum-scores{{display:flex;align-items:center;gap:5px;flex-shrink:0}}
.d-sum-tag{{font-size:10px;font-weight:700;color:var(--text-faint);
  text-transform:uppercase;letter-spacing:.5px}}
.d-sum-num{{font-size:16px;font-weight:700}}
.d-sum-sep{{color:var(--border);font-size:12px;margin:0 2px}}
.d-sum-arrow{{font-size:10px;color:var(--text-faint);margin-left:8px;transition:transform .2s}}
.dealer-accordion[open] .d-sum-arrow{{transform:rotate(180deg)}}
.lh-panels{{display:flex;flex-direction:column}}
.lh-panel{{padding:16px 20px 20px;transition:background .2s}}
.lh-panel+.lh-panel{{border-top:1px solid var(--border2)}}
.lh-panel-label{{font-size:10px;font-weight:700;color:var(--text-faint);
  text-transform:uppercase;letter-spacing:.8px;margin-bottom:14px;
  display:flex;align-items:center;gap:8px}}
.ff-dot{{display:inline-block;width:8px;height:8px;border-radius:50%;flex-shrink:0}}
.ff-dot.ff-mobile{{background:#6366f1}}
.ff-dot.ff-desktop{{background:#10b981}}
.lh-divider{{display:none}}
.lh-body{{display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap}}
.score-wrap{{text-align:center;min-width:100px}}
.score-svg{{width:96px;height:96px}}
.score-lbl{{font-size:11px;color:var(--text-faint);margin-top:5px}}
.metrics-grid{{display:flex;gap:10px;flex-wrap:wrap;flex:1}}
.m-card{{background:var(--surface2);border-radius:8px;padding:11px 14px;
  min-width:100px;flex:1;border:1px solid var(--border);border-left-width:4px;
  transition:background .2s,border-color .2s}}
.m-good{{border-left-color:#0CCE6B}}
.m-ok{{border-left-color:#FFA400}}
.m-poor{{border-left-color:#FF4E42}}
.m-err{{border-left-color:#9AA0A6}}
.m-top{{display:flex;justify-content:space-between;align-items:center;margin-bottom:5px}}
.m-key{{font-size:10px;font-weight:700;color:var(--text-muted);letter-spacing:.5px}}
.m-val{{font-size:17px;font-weight:600;color:var(--text)}}
.info-btn{{background:none;border:none;cursor:pointer;color:var(--text-faint);
  font-size:14px;padding:0;line-height:1;transition:color .15s}}
.info-btn:hover{{color:var(--accent)}}
.pw-body{{padding:16px 18px 18px;overflow-x:auto}}
.pw-table{{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}}
.col-metric{{width:210px}}
.th-metric{{background:var(--surface2);padding:9px 14px;text-align:left;font-size:11px;
  font-weight:600;color:var(--text-muted);border-bottom:2px solid var(--border);white-space:nowrap}}
.th-val{{background:var(--surface2);padding:9px 14px;text-align:right;font-size:11px;
  font-weight:600;color:var(--text-muted);border-bottom:2px solid var(--border);white-space:nowrap}}
.pw-table td{{padding:9px 14px;border-bottom:1px solid var(--border2);transition:background .2s}}
.pw-table tr:last-child td{{border-bottom:none}}
.pw-table tbody tr:hover td{{background:var(--surface2)}}
.row-product td{{background:#f0fdf4;font-weight:700;border-bottom:2px solid #bbf7d0!important}}
.row-product .row-lbl{{color:#059669}}
.row-product .t-cell{{color:#059669}}
.row-total td{{background:var(--surface2);font-weight:700}}
.row-dynamic td{{background:var(--surface2);border-bottom:1px solid var(--border)!important}}
.row-dynamic .row-lbl{{color:#6366f1;font-size:12px;padding-left:22px}}
.row-dynamic .t-cell{{color:#6366f1;font-size:12px}}
.pw-prod{{color:#059669;font-size:14px;font-weight:700}}
.d-sum-idle{{font-size:11px;color:var(--text-faint);margin-right:4px}}
.row-lbl{{color:var(--text-muted);white-space:nowrap;text-align:left}}
.row-lbl.bold{{color:var(--text)}}
.t-cell{{font-family:var(--mono);text-align:right;color:var(--text)}}
.t-good{{color:#059669 !important}}
.t-ok{{color:#d97706 !important}}
.t-poor{{color:#dc2626 !important}}
/* PSI */
.psi-body{{padding:0}}
.psi-url-section{{padding:16px 18px 20px;border-top:1px solid var(--border2)}}
.psi-url-section:first-child{{border-top:none}}
.psi-url-bar{{display:flex;justify-content:space-between;align-items:center;
  gap:12px;flex-wrap:wrap;margin-bottom:14px}}
.psi-stabs{{display:flex;background:var(--surface2);border:1px solid var(--border);
  border-radius:8px;padding:3px;gap:2px;flex-shrink:0}}
.psi-stab{{background:none;border:none;padding:5px 14px;border-radius:6px;
  font-size:12px;font-weight:600;color:var(--text-muted);cursor:pointer;transition:all .15s}}
.psi-stab.active{{background:var(--surface);color:var(--accent);box-shadow:0 1px 3px rgba(0,0,0,.1)}}
.psi-panel{{display:none}}
.psi-panel.active{{display:block}}
.psi-scores{{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:4px}}
.psi-badge{{text-align:center}}
.psi-num{{font-size:26px;font-weight:800;color:#fff;border-radius:10px;
  padding:8px 16px;display:inline-block;min-width:64px}}
.psi-grade{{font-size:16px;font-weight:700;margin-top:4px}}
.psi-label{{font-size:10px;color:var(--text-faint);font-weight:600;
  text-transform:uppercase;letter-spacing:.5px;margin-top:2px;white-space:nowrap}}
.psi-section-label{{font-size:11px;font-weight:700;color:var(--text-faint);
  text-transform:uppercase;letter-spacing:.8px;margin:16px 0 10px}}
.psi-hist-sub{{font-weight:400;letter-spacing:0;text-transform:none;font-size:10px}}
.psi-cwv{{margin-bottom:4px}}
.psi-hist-wrap{{overflow-x:auto}}
.hist-table{{width:100%;border-collapse:collapse;font-size:12px;min-width:700px}}
.hist-table th{{background:var(--surface2);padding:8px 12px;text-align:center;
  font-size:10px;font-weight:700;color:var(--text-muted);
  border-bottom:2px solid var(--border);white-space:nowrap}}
.hist-table td{{padding:8px 12px;border-bottom:1px solid var(--border2)}}
.hist-table tr:last-child td{{border-bottom:none}}
.history-row:hover td{{background:var(--surface2)}}
.hist-empty{{text-align:center;color:var(--text-faint);padding:16px}}
.hist-date{{color:var(--text-muted);white-space:nowrap;font-size:11px}}
.hist-score{{text-align:center;font-weight:700;font-size:13px}}
.hist-metric{{text-align:center;font-family:var(--mono);color:var(--text);font-size:11px}}
/* Summary */
.sum-kpi-row{{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:24px}}
.sum-kpi-card{{background:var(--surface);border:1px solid var(--border);border-radius:12px;
  padding:16px 22px;min-width:130px;text-align:center;flex:1}}
.sum-kpi-val{{font-size:28px;font-weight:800;margin-bottom:4px}}
.sum-kpi-label{{font-size:11px;color:var(--text-faint);font-weight:600;
  text-transform:uppercase;letter-spacing:.5px}}
.sum-section-title{{font-size:12px;font-weight:700;color:var(--text-muted);
  text-transform:uppercase;letter-spacing:.7px;margin:24px 0 10px}}
.sum-chart{{background:var(--surface);border:1px solid var(--border);
  border-radius:10px;padding:12px 16px;margin-bottom:4px;overflow:hidden}}
.sb-wrap{{overflow-x:auto;background:var(--surface);border:1px solid var(--border);border-radius:10px}}
.sb-table{{width:100%;border-collapse:collapse;font-size:13px}}
.sb-table th{{background:var(--surface2);padding:9px 14px;text-align:center;
  font-size:11px;font-weight:600;color:var(--text-muted);
  border-bottom:2px solid var(--border);white-space:nowrap}}
.sb-table td{{padding:8px 14px;border-bottom:1px solid var(--border2)}}
.sb-table tr:last-child td{{border-bottom:none}}
.sb-table tbody tr:hover td{{background:var(--surface2)}}
.sb-rank{{text-align:center;color:var(--text-faint);font-size:12px;width:36px}}
.sb-dealer{{font-weight:600;font-family:var(--mono);font-size:12px}}
.sb-score{{text-align:center;font-weight:700;font-size:13px}}
.sb-trend{{text-align:center;font-weight:700;font-size:13px}}
.sb-up{{color:#0CCE6B}}.sb-dn{{color:#FF4E42}}.sb-flat{{color:var(--text-faint)}}
.sum-lt-wrap{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.sum-lt-col{{background:var(--surface);border:1px solid var(--border);border-radius:10px;overflow:hidden}}
.lt-title-fast{{color:#059669;margin:12px 14px 6px}}.lt-title-slow{{color:#dc2626;margin:12px 14px 6px}}
.lt-table{{width:100%;border-collapse:collapse;font-size:12px}}
.lt-table td{{padding:7px 14px;border-bottom:1px solid var(--border2)}}
.lt-table tr:last-child td{{border-bottom:none}}
.lt-url{{color:var(--text-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:320px}}
.lt-val{{text-align:right;font-family:var(--mono);font-weight:700;white-space:nowrap;padding-left:16px}}
.lt-fast .lt-val{{color:#059669}}.lt-slow .lt-val{{color:#dc2626}}
.concl-list{{display:flex;flex-direction:column;gap:6px;margin-bottom:4px}}
.concl-item{{display:flex;align-items:flex-start;gap:10px;padding:9px 14px;
  border-radius:8px;font-size:13px;border:1px solid transparent}}
.concl-good{{background:#f0fdf4;border-color:#bbf7d0}}
.concl-warn{{background:#fffbeb;border-color:#fde68a}}
.concl-critical{{background:#fff1f2;border-color:#fecdd3}}
.concl-info{{background:var(--surface2);border-color:var(--border)}}
.concl-icon{{font-weight:800;width:20px;text-align:center;flex-shrink:0;font-size:12px;margin-top:1px}}
.concl-good .concl-icon{{color:#059669}}.concl-warn .concl-icon{{color:#d97706}}
.concl-critical .concl-icon{{color:#dc2626}}.concl-info .concl-icon{{color:var(--text-faint)}}
.concl-text{{color:var(--text);line-height:1.5}}
[data-theme="dark"] .concl-good{{background:#052e16;border-color:#166534}}
[data-theme="dark"] .concl-warn{{background:#1c1400;border-color:#92400e}}
[data-theme="dark"] .concl-critical{{background:#1c0000;border-color:#991b1b}}
/* Coming soon */
.coming-soon{{text-align:center;padding:72px 20px;background:var(--surface);
  border-radius:10px;border:1px solid var(--border)}}
.cs-badge{{display:inline-block;background:var(--surface2);border:1px solid var(--border);
  color:var(--text-muted);font-size:11px;font-weight:600;letter-spacing:.8px;
  text-transform:uppercase;padding:5px 14px;border-radius:20px;margin-bottom:20px}}
.cs-title{{font-size:18px;font-weight:600;color:var(--text);margin-bottom:8px}}
.cs-sub{{font-size:14px;color:var(--text-muted)}}
/* Modal */
.overlay{{display:none;position:fixed;inset:0;background:rgba(0,0,0,.5);
  z-index:200;align-items:center;justify-content:center}}
.overlay.open{{display:flex}}
.modal{{background:var(--surface);border-radius:12px;padding:24px;max-width:360px;
  width:92%;box-shadow:0 24px 64px rgba(0,0,0,.25);border:1px solid var(--border)}}
.mo-tag{{font-size:10px;font-weight:700;color:var(--accent);text-transform:uppercase;
  letter-spacing:.8px;margin-bottom:6px}}
.mo-title{{font-size:15px;font-weight:700;color:var(--text);margin-bottom:10px}}
.mo-desc{{font-size:13px;color:var(--text-muted);line-height:1.65;margin-bottom:12px}}
.mo-thresh{{font-size:12px;color:var(--text-faint);background:var(--surface2);
  padding:8px 12px;border-radius:6px;border:1px solid var(--border)}}
.mo-close{{margin-top:14px;width:100%;background:var(--accent);color:#fff;border:none;
  padding:9px;border-radius:7px;font-size:14px;cursor:pointer;transition:background .15s}}
.mo-close:hover{{background:var(--accent-hover)}}
</style>
<script src="https://cdn.plot.ly/plotly-2.26.0.min.js"></script>
</head>
<body>

<header>
  <h1>Web Performance Report</h1>
  <div class="header-right">
    <div class="header-stats">
      <div class="hstat">
        <span class="hstat-label">Dealers</span>
        <span class="hstat-val">{dealer_count}</span>
      </div>
      <div class="hstat-divider"></div>
      <div class="hstat">
        <span class="hstat-label">Duration</span>
        <span class="hstat-val">{duration}</span>
      </div>
      <div class="hstat-divider"></div>
      <div class="hstat">
        <span class="hstat-label">Generated</span>
        <span class="hstat-val">{timestamp}</span>
      </div>
    </div>
    <button class="theme-btn" id="theme-btn">Dark Mode</button>
  </div>
</header>

<nav class="tabs">
  <button class="tab {active[0]}" data-pane="pane-summary">Summary</button>
  <button class="tab {active[1]}" data-pane="pane-lh">Track 1 — Lighthouse</button>
  <button class="tab {active[2]}" data-pane="pane-pw">Track 2 — Playwright</button>
  <button class="tab {active[3]}" data-pane="pane-locust">Track 3 — Locust</button>
  <button class="tab {active[4]}" data-pane="pane-psi">Track 4 — PSI</button>
</nav>

<div id="pane-summary" class="pane {active[0]}">
  {summary_html}
</div>

<div id="pane-lh" class="pane {active[1]}">
  {lh_html}
</div>

<div id="pane-pw" class="pane {active[2]}">
  {pw_html}
</div>

<div id="pane-locust" class="pane {active[3]}">
  <div class="coming-soon">
    <div class="cs-badge">Coming Soon</div>
    <div class="cs-title">Locust Load Testing</div>
    <div class="cs-sub">Locust reports will be integrated in a future release</div>
  </div>
</div>

<div id="pane-psi" class="pane {active[4]}">
  {psi_html}
</div>

<div class="overlay" id="overlay">
  <div class="modal">
    <div class="mo-tag" id="mo-tag"></div>
    <div class="mo-title" id="mo-title"></div>
    <div class="mo-desc" id="mo-desc"></div>
    <div class="mo-thresh" id="mo-thresh"></div>
    <button class="mo-close">Close</button>
  </div>
</div>

<script>
(function(){{
  document.querySelectorAll('.tab').forEach(function(t){{
    t.addEventListener('click', function(){{
      document.querySelectorAll('.tab').forEach(function(x){{x.classList.remove('active')}});
      document.querySelectorAll('.pane').forEach(function(x){{x.classList.remove('active')}});
      t.classList.add('active');
      document.getElementById(t.dataset.pane).classList.add('active');
    }});
  }});
  var ov = document.getElementById('overlay');
  document.querySelectorAll('.info-btn').forEach(function(btn){{
    btn.addEventListener('click', function(e){{
      e.stopPropagation();
      var card = btn.closest('.m-card');
      document.getElementById('mo-tag').textContent = card.querySelector('.m-key').textContent;
      document.getElementById('mo-title').textContent = btn.dataset.name;
      document.getElementById('mo-desc').textContent = btn.dataset.desc;
      document.getElementById('mo-thresh').textContent = btn.dataset.thresh;
      ov.classList.add('open');
    }});
  }});
  ov.addEventListener('click', function(e){{ if(e.target===ov) ov.classList.remove('open'); }});
  document.querySelector('.mo-close').addEventListener('click', function(){{ ov.classList.remove('open'); }});
  document.querySelectorAll('.psi-stab').forEach(function(btn){{
    btn.addEventListener('click', function(){{
      var uid = btn.dataset.uid, strat = btn.dataset.strategy;
      document.querySelectorAll('.psi-stab[data-uid="'+uid+'"]').forEach(function(b){{
        b.classList.toggle('active', b.dataset.strategy === strat);
      }});
      document.querySelectorAll('.psi-panel[data-uid="'+uid+'"]').forEach(function(p){{
        p.classList.toggle('active', p.dataset.strategy === strat);
      }});
    }});
  }});
  var btn = document.getElementById('theme-btn');
  var root = document.documentElement;
  var dark = false;
  btn.addEventListener('click', function(){{
    dark = !dark;
    root.setAttribute('data-theme', dark ? 'dark' : 'light');
    btn.textContent = dark ? 'Light Mode' : 'Dark Mode';
  }});
}})();
</script>
</body>
</html>"""

    output_path.write_text(html, encoding="utf-8")
    return output_path
