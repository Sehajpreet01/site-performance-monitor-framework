"""
Excel branch comparison report builder.

Fixed row layout (ITERATIONS = 5):
  Row  1 : Column headers
  Row  2 : Branch 1 sub-header
  Rows 3-7: Branch 1 data
  Row  8 : Branch 1 average  [=AVERAGE(B3:B7)]
  Row  9 : blank
  Row 10 : Branch 2 sub-header
  Rows 11-15: Branch 2 data
  Row 16 : Branch 2 average  [=AVERAGE(B11:B15)]
  Row 17 : blank
  Rows 18-21: Findings section
  Row 26+: Charts

To change iteration count update ITERATIONS only — everything else derives from it.
"""
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import DataBarRule, ColorScaleRule, FormulaRule
from openpyxl.chart import BarChart, Reference

# ── Layout constants ───────────────────────────────────────────────────────────
ITERATIONS = 5

_B1_SUB   = 2
_B1_START = 3
_B1_AVG   = _B1_START + ITERATIONS      # 8
_B2_SUB   = _B1_AVG + 2                # 10
_B2_START = _B2_SUB + 1                # 11
_B2_AVG   = _B2_START + ITERATIONS     # 16
_FINDINGS = _B2_AVG + 2                # 18
_CHARTS   = _FINDINGS + 8              # 26
_CHART_HELPER_ROW = 100                # helper table for chart refs (invisible)

# ── Column definitions ─────────────────────────────────────────────────────────
HEADERS    = ["Branch", "Cold Start (sec)", "Cached (sec)", "Iteration",
              "LH Desktop", "LH Mobile", "OS", "ENV"]
COL_WIDTHS = [22, 20, 18, 10, 16, 16, 12, 8]
DATA_KEYS  = ["branch", "cold_start", "cached", "iteration",
              "lh_desktop", "lh_mobile", "os", "env"]
UNIT_LABELS = ["", "(sec)", "(sec)", "", "(score)", "(score)", "", ""]

_COL = {k: i + 1 for i, k in enumerate(DATA_KEYS)}   # key → 1-based col index

# Frequently-used column letters
_B = get_column_letter(_COL["cold_start"])   # "B"
_C = get_column_letter(_COL["cached"])       # "C"
_E = get_column_letter(_COL["lh_desktop"])   # "E"
_F = get_column_letter(_COL["lh_mobile"])    # "F"

# ── Palette ────────────────────────────────────────────────────────────────────
def _fill(hex_):
    return PatternFill("solid", fgColor=hex_)

HDR_FILL   = _fill("2F5496")   # navy — main header
B1_FILL    = _fill("1F3864")   # dark navy — branch 1 sub-header
B2_FILL    = _fill("843C00")   # dark orange — branch 2 sub-header
AVG_FILL   = _fill("D6DCE4")   # cool grey — average rows
SECT_FILL  = _fill("BDD7EE")   # light blue — findings section header
WHITE      = _fill("FFFFFF")
ALT_FILL   = _fill("F2F2F2")   # alternating row stripe
GREEN_FILL = _fill("C6EFCE")
RED_FILL   = _fill("FFC7CE")

_SIDE  = Side(style="thin", color="BFBFBF")
BORDER = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)


def _font(bold=False, size=10, color="000000"):
    return Font(bold=bold, name="Calibri", size=size, color=color)


CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT   = Alignment(horizontal="left",   vertical="center")


def _cell(ws, row, col, value="", bold=False, fill=WHITE, align=CENTER, fc="000000"):
    c = ws.cell(row=row, column=col, value=value)
    c.font      = _font(bold, color=fc)
    c.fill      = fill
    c.alignment = align
    c.border    = BORDER
    return c


def _lh_fill(val):
    if not isinstance(val, (int, float)):
        return None
    if val >= 90: return _fill("C6EFCE")
    if val >= 50: return _fill("FFEB9C")
    return _fill("FFC7CE")


def _avgs_sheet_name(sheet_name: str) -> str:
    return f"Avgs_{sheet_name}"[:31]


# ── Public helpers ─────────────────────────────────────────────────────────────
def get_branch_count(path: Path, sheet_name: str = "Sheet1") -> int:
    """Number of branches recorded for this URL sheet (0 if unknown)."""
    try:
        wb = load_workbook(path, read_only=True)
        avgs_name = _avgs_sheet_name(sheet_name)
        count = max(0, wb[avgs_name].max_row - 1) if avgs_name in wb.sheetnames else 0
        wb.close()
        return count
    except Exception:
        return 0


# ── Column headers ─────────────────────────────────────────────────────────────
def _write_header(ws):
    for col, (h, w) in enumerate(zip(HEADERS, COL_WIDTHS), 1):
        _cell(ws, 1, col, h, bold=True, fill=HDR_FILL, align=CENTER, fc="FFFFFF")
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"


# ── Branch block ───────────────────────────────────────────────────────────────
def _write_branch_block(ws, branch, results, branch_num):
    """
    Write sub-header, ITERATIONS data rows, and formula average row.
    branch_num: 1 → rows 2-8;  2 → rows 10-16.
    """
    if branch_num == 1:
        sub_row    = _B1_SUB
        data_start = _B1_START
        sub_fill   = B1_FILL
    else:
        sub_row    = _B2_SUB
        data_start = _B2_START
        sub_fill   = B2_FILL

    data_end = data_start + ITERATIONS - 1
    avg_row  = data_end + 1

    # Sub-header row
    for col, label in enumerate(UNIT_LABELS, 1):
        val = branch if col == _COL["branch"] else label
        _cell(ws, sub_row, col, val,
              bold=(col == _COL["branch"]),
              fill=sub_fill,
              align=LEFT if col == _COL["branch"] else CENTER,
              fc="FFFFFF")
    ws.row_dimensions[sub_row].height = 18

    # Data rows — ITERATIONS fixed slots (pad with empty if fewer results)
    for i in range(ITERATIONS):
        row = data_start + i
        alt = WHITE if i % 2 == 0 else ALT_FILL
        r   = results[i] if i < len(results) else {}
        for col, key in enumerate(DATA_KEYS, 1):
            if key == "branch":
                _cell(ws, row, col, "", fill=alt, align=LEFT)
            else:
                val = r.get(key) if r else None
                if key in ("cold_start", "cached"):
                    display = val if val is not None else "N/A"
                elif key == "iteration":
                    display = val if val is not None else (i + 1)
                else:
                    display = val if val is not None else ""
                fill = _lh_fill(val) if key in ("lh_desktop", "lh_mobile") else alt
                _cell(ws, row, col, display, fill=fill, align=CENTER)
        ws.row_dimensions[row].height = 15

    # Average row — Excel formulas (AVERAGE ignores text "N/A" automatically)
    for col, key in enumerate(DATA_KEYS, 1):
        ltr = get_column_letter(col)
        if key == "branch":
            _cell(ws, avg_row, col, "Average", bold=True, fill=AVG_FILL, align=LEFT)
        elif key == "iteration":
            _cell(ws, avg_row, col, "—", bold=True, fill=AVG_FILL, align=CENTER)
        elif key in ("os", "env"):
            _cell(ws, avg_row, col, "", fill=AVG_FILL)
        elif key in ("cold_start", "cached"):
            c = _cell(ws, avg_row, col,
                      f"=AVERAGE({ltr}{data_start}:{ltr}{data_end})",
                      bold=True, fill=AVG_FILL, align=CENTER)
            c.number_format = "0.000"
        elif key in ("lh_desktop", "lh_mobile"):
            c = _cell(ws, avg_row, col,
                      f"=AVERAGE({ltr}{data_start}:{ltr}{data_end})",
                      bold=True, fill=AVG_FILL, align=CENTER)
            c.number_format = "0"
        else:
            _cell(ws, avg_row, col, "", fill=AVG_FILL)
    ws.row_dimensions[avg_row].height = 18


# ── Findings section ───────────────────────────────────────────────────────────
def _write_findings(ws):
    """Write findings using Excel formulas referencing _B1_AVG and _B2_AVG rows."""
    r1, r2 = _B1_AVG, _B2_AVG

    def pct(col):
        return (f'=IFERROR(TEXT(ABS(({col}{r2}-{col}{r1})/{col}{r1}*100),"0.00")&"%","N/A")')

    def timing_dir(col):
        return f'=IF({col}{r2}<{col}{r1},"Faster","Slower")'

    def score_dir(col):
        return f'=IF({col}{r2}>{col}{r1},"Improved","Dropped")'

    row = _FINDINGS

    # Section header
    for col in range(1, 9):
        _cell(ws, row, col, fill=SECT_FILL)
    _cell(ws, row, 2, "Playwright Findings",       bold=True, fill=SECT_FILL, align=LEFT)
    _cell(ws, row, 5, "Lighthouse Final Findings", bold=True, fill=SECT_FILL, align=LEFT)
    ws.row_dimensions[row].height = 16
    row += 1

    # Sub-header
    _cell(ws, row, 1, "",        fill=WHITE)
    _cell(ws, row, 2, "Metric",  bold=True, fill=AVG_FILL)
    _cell(ws, row, 3, "Diff %",  bold=True, fill=AVG_FILL)
    _cell(ws, row, 4, "Result",  bold=True, fill=AVG_FILL)
    _cell(ws, row, 5, "Metric",  bold=True, fill=AVG_FILL)
    _cell(ws, row, 6, "Diff %",  bold=True, fill=AVG_FILL)
    _cell(ws, row, 7, "",        fill=AVG_FILL)
    _cell(ws, row, 8, "Result",  bold=True, fill=AVG_FILL)
    ws.row_dimensions[row].height = 16
    row += 1

    # Cold Start + LH Desktop
    _cell(ws, row, 1, "")
    _cell(ws, row, 2, "Cold Start",  bold=True, align=LEFT)
    _cell(ws, row, 3, pct(_B),                  align=CENTER)
    _cell(ws, row, 4, timing_dir(_B), bold=True, align=CENTER)
    _cell(ws, row, 5, "LH Desktop",  bold=True, align=LEFT)
    _cell(ws, row, 6, pct(_E),                  align=CENTER)
    _cell(ws, row, 7, "")
    _cell(ws, row, 8, score_dir(_E),  bold=True, align=CENTER)
    ws.row_dimensions[row].height = 16
    row += 1

    # Cached + LH Mobile
    _cell(ws, row, 1, "")
    _cell(ws, row, 2, "Cached",      bold=True, align=LEFT)
    _cell(ws, row, 3, pct(_C),                  align=CENTER)
    _cell(ws, row, 4, timing_dir(_C), bold=True, align=CENTER)
    _cell(ws, row, 5, "LH Mobile",   bold=True, align=LEFT)
    _cell(ws, row, 6, pct(_F),                  align=CENTER)
    _cell(ws, row, 7, "")
    _cell(ws, row, 8, score_dir(_F),  bold=True, align=CENTER)
    ws.row_dimensions[row].height = 16


# ── Conditional formatting ─────────────────────────────────────────────────────
def _apply_cf(ws):
    """Data bars on timing cols, colour scale on LH cols, direction-cell CF."""
    # Data bars on cold_start (B) and cached (C) for both branch data ranges
    for col_letter in (_B, _C):
        for start in (_B1_START, _B2_START):
            rng = f"{col_letter}{start}:{col_letter}{start + ITERATIONS - 1}"
            ws.conditional_formatting.add(
                rng,
                DataBarRule(start_type="min", start_value=0,
                            end_type="max",   end_value=100,
                            color="4472C4"),
            )

    # Colour scale on LH Desktop (E) and LH Mobile (F)
    for col_letter in (_E, _F):
        rng = f"{col_letter}{_B1_START}:{col_letter}{_B2_START + ITERATIONS - 1}"
        ws.conditional_formatting.add(
            rng,
            ColorScaleRule(
                start_type="num", start_value=0,   start_color="FFC7CE",
                mid_type="num",   mid_value=50,    mid_color="FFEB9C",
                end_type="num",   end_value=100,   end_color="C6EFCE",
            ),
        )

    # Findings direction cells: col D (4) and col H (8), rows _FINDINGS+2 and +3
    cold_row   = _FINDINGS + 2
    cached_row = _FINDINGS + 3

    for addr, good, bad in [
        (f"D{cold_row}",   "Faster",   "Slower"),
        (f"D{cached_row}", "Faster",   "Slower"),
        (f"H{cold_row}",   "Improved", "Dropped"),
        (f"H{cached_row}", "Improved", "Dropped"),
    ]:
        ws.conditional_formatting.add(
            addr, FormulaRule(formula=[f'{addr}="{good}"'], fill=GREEN_FILL))
        ws.conditional_formatting.add(
            addr, FormulaRule(formula=[f'{addr}="{bad}"'],  fill=RED_FILL))


# ── Charts ─────────────────────────────────────────────────────────────────────
def _write_charts(ws, b1_name, b2_name):
    """Three clustered bar charts comparing branch averages."""
    r = _CHART_HELPER_ROW

    # Helper table at row 100 (below visible data, used only as chart data source)
    for col, header in enumerate(["Branch", "Cold Start", "Cached", "LH Desktop", "LH Mobile"], 1):
        ws.cell(r, col, header)
    ws.cell(r + 1, 1, b1_name)
    ws.cell(r + 1, 2, f"={_B}{_B1_AVG}")
    ws.cell(r + 1, 3, f"={_C}{_B1_AVG}")
    ws.cell(r + 1, 4, f"={_E}{_B1_AVG}")
    ws.cell(r + 1, 5, f"={_F}{_B1_AVG}")
    ws.cell(r + 2, 1, b2_name)
    ws.cell(r + 2, 2, f"={_B}{_B2_AVG}")
    ws.cell(r + 2, 3, f"={_C}{_B2_AVG}")
    ws.cell(r + 2, 4, f"={_E}{_B2_AVG}")
    ws.cell(r + 2, 5, f"={_F}{_B2_AVG}")

    cats = Reference(ws, min_col=1, max_col=1, min_row=r + 1, max_row=r + 2)

    def _bar(title, y_label, data_col, anchor):
        chart = BarChart()
        chart.type          = "col"
        chart.grouping      = "clustered"
        chart.title         = title
        chart.y_axis.title  = y_label
        chart.style         = 10
        chart.width         = 14
        chart.height        = 12
        data = Reference(ws, min_col=data_col, max_col=data_col, min_row=r, max_row=r + 2)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, anchor)

    _bar("Cold Start — Branch Comparison", "Seconds",      2, f"A{_CHARTS}")
    _bar("Cached — Branch Comparison",     "Seconds",      3, f"E{_CHARTS}")

    # LH chart: Desktop + Mobile as two series
    lh = BarChart()
    lh.type         = "col"
    lh.grouping     = "clustered"
    lh.title        = "Lighthouse Score — Branch Comparison"
    lh.y_axis.title = "Score (0–100)"
    lh.style        = 10
    lh.width        = 14
    lh.height       = 12
    for col_idx in (4, 5):
        d = Reference(ws, min_col=col_idx, max_col=col_idx, min_row=r, max_row=r + 2)
        lh.add_data(d, titles_from_data=True)
    lh.set_categories(cats)
    ws.add_chart(lh, f"I{_CHARTS}")


# ── Sheet lifecycle ────────────────────────────────────────────────────────────
def _ensure_sheet(wb, sheet_name):
    """Return (ws, avgs_ws), creating them if absent."""
    avgs_name = _avgs_sheet_name(sheet_name)

    if sheet_name not in wb.sheetnames:
        ws = wb.create_sheet(sheet_name)
        _write_header(ws)
    else:
        ws = wb[sheet_name]
        if not ws.cell(1, 1).value:   # header not yet written (renamed default sheet)
            _write_header(ws)

    if avgs_name not in wb.sheetnames:
        avgs_ws = wb.create_sheet(avgs_name)
        avgs_ws.sheet_state = "hidden"
        avgs_ws.append(["branch"])    # header row
    else:
        avgs_ws = wb[avgs_name]

    return ws, avgs_ws


def _write_sheet(wb, sheet_name, branch, results):
    """Write one branch's results into the workbook (caller must save)."""
    ws, avgs_ws = _ensure_sheet(wb, sheet_name)

    # avgs_ws.max_row: 1 = first branch slot, 2 = second branch slot
    branch_num = avgs_ws.max_row
    _write_branch_block(ws, branch, results, branch_num)
    avgs_ws.append([branch])

    # After second branch: write findings, CF, and charts
    if avgs_ws.max_row - 1 == 2:
        b1_name = avgs_ws.cell(2, 1).value
        b2_name = avgs_ws.cell(3, 1).value
        _write_findings(ws)
        _apply_cf(ws)
        _write_charts(ws, b1_name, b2_name)


# ── Public API ─────────────────────────────────────────────────────────────────
def save_to_excel(path: Path, branch: str, results: list, sheet_name: str = "Sheet1"):
    """Save one branch's results to a single sheet (single-URL flow)."""
    if not path.exists():
        wb = Workbook()
        wb.remove(wb.active)   # drop default "Sheet"
    else:
        wb = load_workbook(path)

    try:
        _write_sheet(wb, sheet_name, branch, results)
        wb.save(path)
    finally:
        wb.close()


def save_batch_to_excel(path: Path, branch: str, results_by_sheet: dict):
    """
    Save results for multiple URL sheets in a single workbook save (multi-URL flow).
    results_by_sheet: {sheet_name: [result_dict, ...]}
    """
    if not path.exists():
        wb = Workbook()
        wb.remove(wb.active)
    else:
        wb = load_workbook(path)

    try:
        for sheet_name, results in results_by_sheet.items():
            _write_sheet(wb, sheet_name, branch, results)
        wb.save(path)
    finally:
        wb.close()
