"""原始净值清洗：识别重复日期、非交易日、缺失值、乱序与长时间停更。"""

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from .calendar_utils import parse_date, trading_days


@dataclass
class DataIssue:
    severity: str
    code: str
    message: str
    rows: int = 1


@dataclass
class CleanSeries:
    code: str
    name: str
    kind: str
    series: Dict[date, float] = field(default_factory=dict)
    observed: Dict[date, float] = field(default_factory=dict)
    issues: List[DataIssue] = field(default_factory=list)
    coverage: float = 0.0
    first_date: Optional[date] = None
    last_date: Optional[date] = None
    filled_days: int = 0

    @property
    def latest_nav(self) -> Optional[float]:
        if not self.series:
            return None
        return self.series[max(self.series)]


def load_universe(config_path: Path) -> dict:
    with open(config_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def holiday_set(config: dict) -> Set[date]:
    return {parse_date(item) for item in config["trading_calendar"]["holidays"]}


def read_raw_rows(data_path: Path) -> List[dict]:
    with open(data_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{key.strip(): (value or "").strip() for key, value in row.items() if key}
                for row in reader]


def _to_float(raw: str) -> Optional[float]:
    text = (raw or "").replace(",", "").replace("%", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def clean_instrument(rows: Iterable[dict], code: str, name: str, kind: str,
                     calendar_days: List[date], max_fill: int = 5) -> CleanSeries:
    result = CleanSeries(code=code, name=name, kind=kind)
    trading_set = set(calendar_days)
    observed: Dict[date, float] = {}

    bad_dates = 0
    off_calendar = 0
    invalid_nav = 0
    duplicates = 0
    out_of_order = 0

    parsed: List[tuple] = []
    seen = set()
    previous = None
    for row in rows:
        raw_date = row.get("trade_date", "")
        try:
            day = parse_date(raw_date)
        except (ValueError, TypeError):
            bad_dates += 1
            continue
        if previous is not None and day < previous:
            out_of_order += 1
        previous = day

        if day not in trading_set:
            off_calendar += 1
            continue

        value = _to_float(row.get("nav", ""))
        if value is None or value <= 0:
            invalid_nav += 1
            continue

        if day in seen:
            duplicates += 1
        seen.add(day)
        parsed.append((day, value))

    # 后出现的记录覆盖先出现的记录，代表数据源修订
    for day, value in parsed:
        observed[day] = value

    if bad_dates:
        result.issues.append(DataIssue("error", code, f"日期无法解析，已跳过 {bad_dates} 行", bad_dates))
    if off_calendar:
        result.issues.append(DataIssue("warning", code, f"非交易日记录，已剔除 {off_calendar} 行", off_calendar))
    if invalid_nav:
        result.issues.append(DataIssue("error", code, f"净值缺失或非正数，已剔除 {invalid_nav} 行", invalid_nav))
    if duplicates:
        result.issues.append(DataIssue("warning", code, f"重复日期记录，保留最后一次取值 {duplicates} 行", duplicates))
    if out_of_order:
        result.issues.append(DataIssue("info", code, "原始记录存在乱序，已按日期重新排序", out_of_order))

    if not observed:
        result.issues.append(DataIssue("error", code, "清洗后没有任何有效净值，无法生成指标"))
        return result

    sorted_days = sorted(observed)
    result.observed = {day: observed[day] for day in sorted_days}
    result.first_date, result.last_date = sorted_days[0], sorted_days[-1]

    stale_runs = _stale_runs(sorted_days, observed)
    if stale_runs:
        result.issues.append(DataIssue(
            "info", code,
            f"连续 3 个交易日以上净值不变，共 {len(stale_runs)} 段，最长 {max(stale_runs)} 天",
            sum(stale_runs),
        ))

    expected = [day for day in calendar_days if result.first_date <= day <= result.last_date]
    if expected:
        result.coverage = len(observed) / len(expected)

    missing_runs: List[List[date]] = []
    run: List[date] = []
    for day in expected:
        if day in observed:
            if run:
                missing_runs.append(run)
                run = []
        else:
            run.append(day)
    if run:
        missing_runs.append(run)

    result.series.update(observed)
    sorted_observed = sorted(observed)
    long_gaps = []
    for gap in missing_runs:
        if len(gap) <= max_fill:
            previous = max(day for day in sorted_observed if day < gap[0])
            for day in gap:
                result.series[day] = observed[previous]
            result.filled_days += len(gap)
        else:
            long_gaps.append(gap)

    if result.filled_days:
        result.issues.append(DataIssue(
            "warning", code,
            f"交易日缺口在 {max_fill} 天内，已用前值填充 {result.filled_days} 个点",
            result.filled_days,
        ))
    for gap in long_gaps:
        result.issues.append(DataIssue(
            "error", code,
            f"{gap[0].isoformat()} 起存在 {len(gap)} 个连续交易日缺口，超过填充上限，整段按缺失处理",
            len(gap),
        ))
    if result.coverage < 0.95:
        result.issues.append(DataIssue(
            "warning", code,
            f"有效观测覆盖率 {result.coverage:.1%}，低于 95% 阈值",
            0,
        ))

    return result


def _stale_runs(days: List[date], observed: Dict[date, float], minimum: int = 3) -> List[int]:
    runs: List[int] = []
    streak = 1
    for previous_day, current_day in zip(days, days[1:]):
        if observed[current_day] == observed[previous_day]:
            streak += 1
        else:
            if streak >= minimum:
                runs.append(streak)
            streak = 1
    if streak >= minimum:
        runs.append(streak)
    return runs


def clean_all(raw_rows: List[dict], config: dict, max_fill: int = 5) -> Dict[str, CleanSeries]:
    holidays = holiday_set(config)
    start = parse_date(config["trading_calendar"]["start"])
    end = parse_date(config["trading_calendar"]["end"])
    calendar_days = trading_days(start, end, holidays)

    instruments = [(config["benchmark"]["code"], config["benchmark"]["name"], "benchmark")]
    instruments += [(item["code"], item["name"], "product") for item in config["products"]]

    cleaned = {}
    for code, name, kind in instruments:
        subset = [row for row in raw_rows if row.get("instrument_code", "").upper() == code]
        cleaned[code] = clean_instrument(subset, code, name, kind, calendar_days, max_fill)
    return cleaned
