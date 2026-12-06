import math
from datetime import date
from typing import List, Optional, Tuple

from .model import Flow

SMALL = 1e-15


def present(returns: List[Optional[float]]) -> List[float]:
    return [x for x in returns if x is not None]


def per_period_rf(rf: float, annualization: int, mode: str) -> float:
    if mode == "annual_geometric":
        return float((1 + rf) ** (1.0 / annualization) - 1)
    if mode == "per_period":
        return rf
    return 0.0


def sharpe(returns: List[float], ddof: int, annualization: int, rf: float, mode: str) -> Optional[float]:
    p = per_period_rf(rf, annualization, mode)
    excess = [x - p for x in returns]
    n = len(excess)
    mean = sum(excess) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in excess) / (n - ddof))
    if sd < SMALL:
        return None
    return mean / sd * math.sqrt(annualization)


def sortino(returns: List[float], annualization: int, rf: float, mode: str, kind: str) -> Optional[float]:
    p = per_period_rf(rf, annualization, mode)
    excess = [x - p for x in returns]
    mean = sum(excess) / len(excess)
    if kind == "target_downside":
        down = math.sqrt(sum(min(x, 0.0) ** 2 for x in excess) / len(excess))
    else:
        neg = [x for x in excess if x < 0]
        if len(neg) < 2:
            return None
        m = sum(neg) / len(neg)
        down = math.sqrt(sum((x - m) ** 2 for x in neg) / (len(neg) - 1))
    if down < SMALL:
        return None
    return mean / down * math.sqrt(annualization)


def total_return(returns: List[float]) -> float:
    growth = 1.0
    for x in returns:
        growth *= 1 + x
    return growth - 1


def cagr(total: float, annualization: int, n: int) -> Optional[float]:
    try:
        return float((1 + total) ** (annualization / n) - 1)
    except (OverflowError, ValueError, ZeroDivisionError):
        return None


def max_drawdown(returns: List[float], peak_from_first: bool = False) -> float:
    wealth = 1.0
    peak: Optional[float] = None if peak_from_first else 1.0
    worst = 0.0
    for x in returns:
        wealth *= 1 + x
        peak = wealth if peak is None else max(peak, wealth)
        worst = min(worst, wealth / peak - 1)
    return worst


def month_days(start: date, end: date) -> int:
    return (end - start).days + 1


def modified_dietz(begin: float, end: float, flows: List[Flow], start: date, stop: date, day_weight: str) -> Optional[float]:
    days = month_days(start, stop)
    extra = 1 if day_weight == "start_of_day" else 0
    net = sum(f.amount for f in flows)
    weighted = sum(f.amount * (days - (f.day - start).days + extra) / days for f in flows)
    if begin + weighted <= 0:
        return None
    return (end - begin - net) / (begin + weighted)


def twr(begin: float, end: float, flows: List[Flow]) -> Optional[float]:
    if any(f.value_before is None for f in flows):
        return None
    growth, previous = 1.0, begin
    for f in flows:
        if previous <= 0 or f.value_before is None:
            return None
        growth *= f.value_before / previous
        previous = f.value_before + f.amount
    if previous <= 0:
        return None
    return growth * end / previous - 1


def xirr(flows: List[Tuple[date, float]], basis: int = 365) -> Optional[float]:
    if not any(a > 0 for _, a in flows) or not any(a < 0 for _, a in flows):
        return None
    first = flows[0][0]

    def npv(rate: float) -> float:
        return sum(a / (1 + rate) ** ((d - first).days / basis) for d, a in flows)

    low, high = -0.999999, 1000.0
    try:
        f_low, f_high = npv(low), npv(high)
        if f_low * f_high > 0:
            return None
        for _ in range(300):
            mid = (low + high) / 2
            f_mid = npv(mid)
            if f_low * f_mid <= 0:
                high = mid
            else:
                low, f_low = mid, f_mid
    except (OverflowError, ZeroDivisionError):
        return None
    return (low + high) / 2
