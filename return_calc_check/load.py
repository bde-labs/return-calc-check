import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple, Union

from .model import (
    CASH_STATED, DAY_WEIGHTS, INPUT_RF_MODES, LABELS, MAX_FILE_BYTES, MAX_FLOWS, MAX_REPORTS, MAX_ROWS,
    MISSING_MODES, SERIES_STATED, SORTINO_KINDS, CashReport, Conventions, Flow, InputError, SeriesReport,
)

NUMBER_CHARS = "+-.0123456789"
SERIES_KEYS = ("id", "kind", "returns", "periods_per_year", "conventions", "stated", "annualized_cagr")
CASH_KEYS = (
    "id", "kind", "period_start", "period_end", "begin_value", "end_value", "flows", "large_flow_pct",
    "day_weight", "label", "stated", "dated_flows",
)
CONVENTION_KEYS = ("ddof", "annualization", "rf", "rf_mode", "missing", "sortino")


def number(value: Any, label: str) -> float:
    if not isinstance(value, str) or not value or any(c not in NUMBER_CHARS for c in value):
        raise InputError("%s must be a decimal string such as 0.0125" % label)
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise InputError("%s is not a number" % label)
    if not parsed.is_finite() or abs(parsed) > Decimal(10) ** 12:
        raise InputError("%s is out of range" % label)
    return float(parsed)


def whole(value: Any, label: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InputError("%s must be a whole number from %d to %d" % (label, low, high))
    return int(value)


def need(raw: Dict[str, Any], key: str) -> Any:
    if key not in raw:
        raise InputError("missing required key %s" % key)
    return raw[key]


def choice(raw: Dict[str, Any], key: str, allowed: Tuple[str, ...]) -> str:
    value = need(raw, key)
    if value not in allowed:
        raise InputError("unknown %s %s (use %s)" % (key, value, ", ".join(allowed)))
    return str(value)


def day_of(value: Any, label: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise InputError("%s must be an ISO date such as 2025-11-30" % label)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError("%s is not a valid date" % label)


def read_stated(raw: Dict[str, Any], names: Tuple[str, ...]) -> Dict[str, float]:
    stated = raw.get("stated", {})
    if not isinstance(stated, dict):
        raise InputError("stated must be an object")
    found: Dict[str, float] = {}
    for key, value in stated.items():
        if key not in names:
            raise InputError("unknown key stated.%s" % key)
        found[key] = number(value, "stated." + key)
    return found


def check_keys(raw: Dict[str, Any], allowed: Tuple[str, ...]) -> None:
    for key in raw:
        if key not in allowed:
            raise InputError("unknown key %s" % key)


def read_series(raw: Dict[str, Any], rid: str) -> SeriesReport:
    check_keys(raw, SERIES_KEYS)
    rows = need(raw, "returns")
    if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_ROWS:
        raise InputError("returns must be a list of 2 to %d items" % MAX_ROWS)
    returns: List[Optional[float]] = []
    for item in rows:
        if item is None:
            returns.append(None)
            continue
        value = number(item, "a return")
        if not -1 < value <= 1:
            raise InputError("a return must be above -1 and at most 1")
        returns.append(value)
    if sum(1 for x in returns if x is not None) < 2:
        raise InputError("a series needs at least 2 non-missing returns")
    conv = need(raw, "conventions")
    if not isinstance(conv, dict):
        raise InputError("conventions must be an object")
    check_keys(conv, CONVENTION_KEYS)
    rf = number(need(conv, "rf"), "rf")
    if rf <= -1:
        raise InputError("rf must be above -1")
    conventions = Conventions(
        whole(need(conv, "ddof"), "ddof", 0, 1), whole(need(conv, "annualization"), "annualization", 1, 10000), rf,
        choice(conv, "rf_mode", INPUT_RF_MODES), choice(conv, "missing", MISSING_MODES), choice(conv, "sortino", SORTINO_KINDS),
    )
    flag = raw.get("annualized_cagr", False)
    if not isinstance(flag, bool):
        raise InputError("annualized_cagr must be true or false")
    return SeriesReport(rid, returns, whole(need(raw, "periods_per_year"), "periods_per_year", 1, 10000), conventions, read_stated(raw, SERIES_STATED), flag)


def read_flow(raw: Any, start: date, end: date) -> Flow:
    if not isinstance(raw, dict):
        raise InputError("each flow must be an object")
    check_keys(raw, ("date", "amount", "value_before"))
    day = day_of(need(raw, "date"), "flow date")
    if not start <= day <= end:
        raise InputError("flow date %s is outside the period" % day.isoformat())
    before: Optional[float] = None
    if "value_before" in raw:
        before = number(raw["value_before"], "value_before")
        if before < 0:
            raise InputError("value_before must not be negative")
    return Flow(day, number(need(raw, "amount"), "flow amount"), before)


def read_dated(raw: Any) -> List[Tuple[date, float]]:
    if not isinstance(raw, list) or not 2 <= len(raw) <= MAX_FLOWS:
        raise InputError("dated_flows must be a list of 2 to %d items" % MAX_FLOWS)
    out: List[Tuple[date, float]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise InputError("each dated flow must be an object")
        check_keys(item, ("date", "amount"))
        day = day_of(need(item, "date"), "dated flow date")
        if out and day < out[0][0]:
            raise InputError("dated flows must not start before the first one")
        out.append((day, number(need(item, "amount"), "dated flow amount")))
    return out


def read_cash(raw: Dict[str, Any], rid: str) -> CashReport:
    check_keys(raw, CASH_KEYS)
    start, end = day_of(need(raw, "period_start"), "period_start"), day_of(need(raw, "period_end"), "period_end")
    if end < start:
        raise InputError("period_end is before period_start")
    begin = number(need(raw, "begin_value"), "begin_value")
    final = number(need(raw, "end_value"), "end_value")
    if begin <= 0 or final < 0:
        raise InputError("begin_value must be above zero and end_value must not be negative")
    items = need(raw, "flows")
    if not isinstance(items, list) or len(items) > MAX_FLOWS:
        raise InputError("flows must be a list of at most %d items" % MAX_FLOWS)
    flows = [read_flow(item, start, end) for item in items]
    if any(flows[i].day > flows[i + 1].day for i in range(len(flows) - 1)):
        raise InputError("flows must be listed in date order")
    pct = number(need(raw, "large_flow_pct"), "large_flow_pct")
    if pct <= 0:
        raise InputError("large_flow_pct must be above zero")
    stated = read_stated(raw, CASH_STATED)
    dated = read_dated(raw["dated_flows"]) if "dated_flows" in raw else None
    if "xirr" in stated and dated is None:
        raise InputError("missing required key dated_flows (stated.xirr is given)")
    return CashReport(rid, start, end, begin, final, flows, pct, choice(raw, "day_weight", DAY_WEIGHTS), choice(raw, "label", LABELS), stated, dated)


def read_report(raw: Any) -> Union[SeriesReport, CashReport]:
    if not isinstance(raw, dict):
        raise InputError("each report must be an object")
    rid = need(raw, "id")
    if not isinstance(rid, str) or not rid or " " in rid:
        raise InputError("id must be a non-empty string without spaces")
    try:
        kind = need(raw, "kind")
        if kind == "series":
            return read_series(raw, rid)
        if kind == "cashflow":
            return read_cash(raw, rid)
        raise InputError("unknown kind %s (use series, cashflow)" % kind)
    except InputError as problem:
        raise InputError("report %s: %s" % (rid, problem))


def parse_reports(data: bytes) -> List[Union[SeriesReport, CashReport]]:
    if len(data) > MAX_FILE_BYTES:
        raise InputError("the file is over %d bytes" % MAX_FILE_BYTES)
    try:
        doc = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InputError("the file is not valid UTF-8 JSON")
    if not isinstance(doc, dict) or not isinstance(doc.get("reports"), list):
        raise InputError("expected a JSON object with a reports list")
    if not 1 <= len(doc["reports"]) <= MAX_REPORTS:
        raise InputError("reports must hold 1 to %d reports" % MAX_REPORTS)
    reports = [read_report(item) for item in doc["reports"]]
    seen: Dict[str, bool] = {}
    for report in reports:
        if report.id in seen:
            raise InputError("duplicate report id %s" % report.id)
        seen[report.id] = True
    return reports
