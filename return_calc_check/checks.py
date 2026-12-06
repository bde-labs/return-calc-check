from typing import Dict, List, Optional, Union

from .calc import cagr, max_drawdown, modified_dietz, present, sharpe, sortino, total_return, twr, xirr
from .model import RF_MODES, SORTINO_KINDS, TOLERANCE, CashReport, Finding, Result, SeriesReport

DDOFS = (0, 1)
ANNUALIZATIONS = (252, 365, 12, 52)
NONE_FOUND = "no listed convention matches"
GIPS = "annualized a sub-year series (GIPS 2020 2.A.12)"
PEAK_NOTE = "peak taken from the first return, not the starting 1.0"
LARGE_NOTE = "approximation across a large cash flow"


def f6(value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    return "0.000000" if abs(value) < 5e-7 else "%.6f" % value


def near(a: Optional[float], b: Optional[float]) -> bool:
    return a is not None and b is not None and abs(a - b) <= TOLERANCE


def add(found: List[Finding], file: str, rid: str, check: str, severity: str, text: str) -> None:
    found.append(Finding(file, rid, check, severity, text))


def compare(found: List[Finding], file: str, rid: str, check: str, name: str, stated: Optional[float], value: Optional[float], extra: str = "") -> bool:
    if stated is None or near(stated, value):
        return False
    add(found, file, rid, check, "error", "stated %s %s differs from recomputed %s%s" % (name, f6(stated), f6(value), extra))
    return True


def sharpe_candidates(r: SeriesReport, rows: List[float], stated: float) -> str:
    c = r.conventions
    hits = [
        "ddof %d, annualization %d, rf_mode %s" % (d, a, m)
        for d in DDOFS for a in ANNUALIZATIONS for m in RF_MODES
        if near(sharpe(rows, d, a, c.rf, m), stated)
    ]
    return "; matches: " + "; ".join(hits) if hits else "; " + NONE_FOUND


def sortino_candidates(r: SeriesReport, rows: List[float], stated: float) -> str:
    c = r.conventions
    hits = [
        "annualization %d, rf_mode %s, sortino %s" % (a, m, k)
        for a in ANNUALIZATIONS for m in RF_MODES for k in SORTINO_KINDS
        if near(sortino(rows, a, c.rf, m, k), stated)
    ]
    return "; matches: " + "; ".join(hits) if hits else "; " + NONE_FOUND


def check_series(file: str, r: SeriesReport) -> Result:
    found: List[Finding] = []
    c, st = r.conventions, r.stated
    rows = present(r.returns)
    n = len(rows) if c.missing == "skip" else len(r.returns)
    sh = sharpe(rows, c.ddof, c.annualization, c.rf, c.rf_mode)
    so = sortino(rows, c.annualization, c.rf, c.rf_mode, c.sortino)
    total = total_return(rows)
    growth = cagr(total, c.annualization, n)
    other = cagr(total, c.annualization, len(r.returns) if c.missing == "skip" else len(rows))
    dd = max_drawdown(rows)
    compare(found, file, r.id, "ratio", "sharpe", st.get("sharpe"), sh, sharpe_candidates(r, rows, st["sharpe"]) if "sharpe" in st else "")
    compare(found, file, r.id, "ratio", "sortino", st.get("sortino"), so, sortino_candidates(r, rows, st["sortino"]) if "sortino" in st else "")
    compare(found, file, r.id, "growth", "total_return", st.get("total_return"), total)
    named = ""
    if "cagr" in st and near(st["cagr"], other):
        named = "; matches missing=%s" % ("count" if c.missing == "skip" else "skip")
    compare(found, file, r.id, "growth", "cagr", st.get("cagr"), growth, named)
    if r.annualized_cagr and n / r.periods_per_year < 1:
        add(found, file, r.id, "growth", "error", "%s: %d periods of %d per year" % (GIPS, n, r.periods_per_year))
    if sh is not None and growth is not None and sh * growth < 0:
        add(found, file, r.id, "growth", "warning", "Sharpe %s and CAGR %s have opposite signs (arithmetic mean against compounded growth)" % (f6(sh), f6(growth)))
    if compare(found, file, r.id, "drawdown", "max_drawdown", st.get("max_drawdown"), dd):
        if near(st["max_drawdown"], max_drawdown(rows, True)):
            add(found, file, r.id, "drawdown", "info", "stated max_drawdown matches the variant: %s" % PEAK_NOTE)
    summary: Dict[str, Optional[float]] = {"sharpe": sh, "sortino": so, "total_return": total, "cagr": growth, "max_drawdown": dd}
    return Result(found, summary)


def check_cash(file: str, r: CashReport) -> Result:
    found: List[Finding] = []
    st = r.stated
    md = modified_dietz(r.begin_value, r.end_value, r.flows, r.start, r.end, r.day_weight)
    tw = twr(r.begin_value, r.end_value, r.flows)
    xi = xirr(r.dated_flows) if r.dated_flows is not None else None
    if tw is not None:
        compare(found, file, r.id, "cashflow", "twr", st.get("twr"), tw)
    compare(found, file, r.id, "cashflow", "modified_dietz", st.get("modified_dietz"), md)
    extra = ""
    if "xirr" in st and r.dated_flows is not None and near(st["xirr"], xirr(r.dated_flows, 360)):
        extra = "; matches a 360-day exponent"
    compare(found, file, r.id, "cashflow", "xirr", st.get("xirr"), xi, extra)
    if tw is None and r.flows and any(f.value_before is None for f in r.flows):
        add(found, file, r.id, "cashflow", "info", "twr not recomputed: a flow has no value_before")
    limit = r.begin_value * r.large_flow_pct / 100
    for f in r.flows:
        if abs(f.amount) >= limit and f.value_before is None:
            share = abs(f.amount) / r.begin_value * 100
            add(found, file, r.id, "cashflow", "warning", "flow of %s on %s is %.2f%% of begin_value and has no value_before" % (f6(f.amount), f.day.isoformat(), share))
            if r.label == "TWR" and near(st.get("twr"), md):
                add(found, file, r.id, "cashflow", "error", "%s: stated TWR %s equals the Modified Dietz figure" % (LARGE_NOTE, f6(st["twr"])))
            break
    summary: Dict[str, Optional[float]] = {"twr": tw, "modified_dietz": md, "xirr": xi}
    return Result(found, summary)


def check_report(file: str, report: Union[SeriesReport, CashReport]) -> Result:
    if isinstance(report, SeriesReport):
        return check_series(file, report)
    return check_cash(file, report)
