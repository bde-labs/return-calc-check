from datetime import date
from typing import Dict, List, NamedTuple, Optional, Tuple

MAX_FILE_BYTES = 200000
MAX_REPORTS = 100
MAX_ROWS = 500
MAX_FLOWS = 100
TOLERANCE = 0.000001
RF_MODES = ("annual_geometric", "per_period", "ignored")
INPUT_RF_MODES = ("annual_geometric", "per_period")
MISSING_MODES = ("skip", "count")
SORTINO_KINDS = ("target_downside", "negatives_stdev")
DAY_WEIGHTS = ("end_of_day", "start_of_day")
LABELS = ("TWR", "MWR")
SERIES_STATED = ("sharpe", "sortino", "cagr", "total_return", "max_drawdown")
CASH_STATED = ("twr", "modified_dietz", "xirr")


class InputError(Exception):
    pass


class Conventions(NamedTuple):
    ddof: int
    annualization: int
    rf: float
    rf_mode: str
    missing: str
    sortino: str


class SeriesReport(NamedTuple):
    id: str
    returns: List[Optional[float]]
    periods_per_year: int
    conventions: Conventions
    stated: Dict[str, float]
    annualized_cagr: bool


class Flow(NamedTuple):
    day: date
    amount: float
    value_before: Optional[float]


class CashReport(NamedTuple):
    id: str
    start: date
    end: date
    begin_value: float
    end_value: float
    flows: List[Flow]
    large_flow_pct: float
    day_weight: str
    label: str
    stated: Dict[str, float]
    dated_flows: Optional[List[Tuple[date, float]]]


class Finding(NamedTuple):
    file: str
    report: str
    check: str
    severity: str
    message: str


class Result(NamedTuple):
    findings: List[Finding]
    summary: Dict[str, Optional[float]]
