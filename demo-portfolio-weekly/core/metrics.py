"""组合业绩与风险指标，全部使用 Python 标准库实现，便于独立测试与移植。"""

import math
from statistics import mean, stdev
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

TRADING_DAYS = 252


class InsufficientDataError(ValueError):
    """有效样本不足，无法计算指标。"""


def _valid(values: Optional[Iterable[Optional[float]]], minimum: int = 2, label: str = "序列") -> List[float]:
    if values is None:
        raise InsufficientDataError(f"{label}为空")
    cleaned = [float(v) for v in values if v is not None and float(v) > 0]
    if len(cleaned) < minimum:
        raise InsufficientDataError(f"{label}有效数据不足：{len(cleaned)} < {minimum}")
    return cleaned


def returns_from_navs(navs: Sequence[Optional[float]]) -> List[float]:
    valid = _valid(navs, 2, "净值序列")
    return [cur / prev - 1.0 for prev, cur in zip(valid, valid[1:])]


def total_return(navs: Sequence[Optional[float]]) -> float:
    valid = _valid(navs, 2, "净值序列")
    return valid[-1] / valid[0] - 1.0


def annualized_return(navs: Sequence[Optional[float]], periods_per_year: int = TRADING_DAYS) -> float:
    valid = _valid(navs, 2, "净值序列")
    periods = len(valid) - 1
    growth = valid[-1] / valid[0]
    return growth ** (periods_per_year / periods) - 1.0


def annualized_volatility(returns: Sequence[float], periods_per_year: int = TRADING_DAYS) -> float:
    if len(returns) < 2:
        raise InsufficientDataError("收益率样本不足：至少需要 2 个")
    return stdev(returns) * math.sqrt(periods_per_year)


def sharpe_ratio(returns: Sequence[float], risk_free_rate: float = 0.0,
                 periods_per_year: int = TRADING_DAYS) -> Optional[float]:
    if len(returns) < 2:
        raise InsufficientDataError("收益率样本不足：至少需要 2 个")
    rf_daily = (1.0 + risk_free_rate) ** (1.0 / periods_per_year) - 1.0
    excess = [r - rf_daily for r in returns]
    spread = stdev(excess)
    if spread == 0:
        return None
    return mean(excess) / spread * math.sqrt(periods_per_year)


def max_drawdown(navs: Sequence[Optional[float]]) -> dict:
    valid = _valid(navs, 2, "净值序列")
    peak = valid[0]
    peak_index = 0
    worst = 0.0
    worst_peak_index = 0
    worst_trough_index = 0
    for index, value in enumerate(valid):
        if value > peak:
            peak = value
            peak_index = index
        drawdown = value / peak - 1.0
        if drawdown < worst:
            worst = drawdown
            worst_peak_index = peak_index
            worst_trough_index = index
    return {
        "max_drawdown": worst,
        "peak_index": worst_peak_index,
        "trough_index": worst_trough_index,
        "recovery_index": _find_recovery(valid, worst_trough_index, valid[worst_peak_index]),
    }


def _find_recovery(navs: Sequence[float], trough_index: int, peak_value: float) -> Optional[int]:
    for index in range(trough_index + 1, len(navs)):
        if navs[index] >= peak_value:
            return index
    return None


def drawdown_series(navs: Sequence[Optional[float]]) -> List[float]:
    valid = _valid(navs, 1, "净值序列")
    peak = valid[0]
    series = []
    for value in valid:
        peak = max(peak, value)
        series.append(value / peak - 1.0)
    return series


def weekly_returns(dates: Sequence, navs: Sequence[Optional[float]]) -> List[dict]:
    """按 ISO 周聚合，返回每周收益与期初期末净值。"""
    if len(dates) != len(navs):
        raise ValueError("日期与净值长度不一致")
    points = sorted(
        [(d, float(v)) for d, v in zip(dates, navs) if v is not None and float(v) > 0],
        key=lambda item: item[0],
    )
    if len(points) < 2:
        raise InsufficientDataError("周度收益至少需要 2 个有效净值点")

    groups: List[List[Tuple]] = []
    keys: List[Tuple[int, int]] = []
    for day, nav in points:
        iso = day.isocalendar()
        key = (iso[0], iso[1])
        if not keys or keys[-1] != key:
            keys.append(key)
            groups.append([])
        groups[-1].append((day, nav))

    results = []
    previous_end: Optional[Tuple] = None
    for key, group in zip(keys, groups):
        week_start, week_end = group[0], group[-1]
        base_day, base_nav = previous_end if previous_end else group[0]
        results.append({
            "iso_year": key[0],
            "iso_week": key[1],
            "week_start": week_start[0],
            "week_end": week_end[0],
            "base_date": base_day,
            "base_nav": base_nav,
            "end_nav": week_end[1],
            "return": week_end[1] / base_nav - 1.0,
        })
        previous_end = week_end
    return results


def align_series(series_map: Dict[str, Dict]) -> Tuple[List, Dict[str, List[float]]]:
    """按共同日期对齐多条净值曲线，返回排序后的日期与各序列净值。"""
    if not series_map:
        raise InsufficientDataError("没有可对齐的净值序列")
    date_sets = [set(series.keys()) for series in series_map.values()]
    common = sorted(set.intersection(*date_sets))
    if len(common) < 2:
        raise InsufficientDataError("共同交易日不足：至少需要 2 个")
    aligned = {code: [series[d] for d in common] for code, series in series_map.items()}
    return common, aligned


def composite_nav(series_map: Dict[str, Dict], weights: Dict[str, float]) -> Dict:
    """按固定权重合成组合净值，基期归一为 1.0。"""
    active = {code: w for code, w in weights.items() if code in series_map and w}
    if not active:
        raise InsufficientDataError("组合权重与可用净值序列没有交集")
    total_weight = sum(active.values())
    if total_weight <= 0:
        raise InsufficientDataError("组合权重之和必须大于 0")
    dates, aligned = align_series({code: series_map[code] for code in active})
    result = {}
    for index, day in enumerate(dates):
        value = 0.0
        for code, weight in active.items():
            base = aligned[code][0]
            value += (weight / total_weight) * (aligned[code][index] / base)
        result[day] = value
    return result


def value_on_or_before(series: Dict, day) -> Optional[float]:
    eligible = [d for d in series if d <= day]
    if not eligible:
        return None
    return series[max(eligible)]


def period_return(series: Dict, start, end) -> Optional[float]:
    start_value = value_on_or_before(series, start)
    end_value = value_on_or_before(series, end)
    if not start_value or not end_value or start_value <= 0:
        return None
    return end_value / start_value - 1.0


def excess_returns(returns_a: Sequence[float], returns_b: Sequence[float]) -> List[float]:
    size = min(len(returns_a), len(returns_b))
    if size < 2:
        raise InsufficientDataError("对齐后的收益率样本不足：至少需要 2 个")
    return [a - b for a, b in zip(returns_a[-size:], returns_b[-size:])]


def tracking_error(returns_a: Sequence[float], returns_b: Sequence[float],
                   periods_per_year: int = TRADING_DAYS) -> float:
    excess = excess_returns(returns_a, returns_b)
    return stdev(excess) * math.sqrt(periods_per_year)


def information_ratio(returns_a: Sequence[float], returns_b: Sequence[float],
                      periods_per_year: int = TRADING_DAYS) -> Optional[float]:
    excess = excess_returns(returns_a, returns_b)
    spread = stdev(excess)
    if spread == 0:
        return None
    return mean(excess) / spread * math.sqrt(periods_per_year)


def positive_period_ratio(returns: Sequence[float]) -> Optional[float]:
    if not returns:
        return None
    return sum(1 for r in returns if r > 0) / len(returns)
