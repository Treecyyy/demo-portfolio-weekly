"""简化交易日历。仅跳过周末与配置中的示例休市日，不代表任何真实交易所日历。"""

from datetime import date, timedelta
from typing import Iterable, List, Set


def parse_date(value) -> date:
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("/", "-").replace(".", "-")
    return date.fromisoformat(text)


def is_trading_day(day: date, holidays: Set[date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def trading_days(start: date, end: date, holidays: Iterable[date]) -> List[date]:
    holiday_set = set(holidays)
    cursor = start
    days: List[date] = []
    while cursor <= end:
        if is_trading_day(cursor, holiday_set):
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


def week_bounds(day: date):
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=4)
