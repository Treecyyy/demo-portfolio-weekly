import unittest
from datetime import date, timedelta

from core.calendar_utils import trading_days
from core.data_quality import clean_instrument

CALENDAR = trading_days(date(2026, 1, 5), date(2026, 2, 6), [])


def row(day, nav, code="DEMO-FUND-X"):
    return {
        "instrument_code": code,
        "instrument_name": "示例基金 X",
        "instrument_type": "product",
        "trade_date": day if isinstance(day, str) else day.isoformat(),
        "nav": nav,
        "currency": "CNY",
    }


def messages(result):
    return " | ".join(issue.message for issue in result.issues)


class DataQualityTest(unittest.TestCase):
    def test_duplicate_date_keeps_last_value(self):
        rows = [row("2026-01-05", "1.000000"), row("2026-01-05", "1.020000"),
                row("2026-01-06", "1.030000")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertAlmostEqual(result.observed[date(2026, 1, 5)], 1.02, places=10)
        self.assertIn("重复日期", messages(result))

    def test_non_trading_day_is_dropped(self):
        rows = [row("2026-01-05", "1.0"), row("2026-01-10", "1.1"), row("2026-01-06", "1.02")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertNotIn(date(2026, 1, 10), result.observed)
        self.assertIn("非交易日", messages(result))

    def test_invalid_nav_values_are_dropped(self):
        rows = [row("2026-01-05", "1.0"), row("2026-01-06", ""),
                row("2026-01-07", "0"), row("2026-01-08", "-1.2"),
                row("2026-01-09", "abc"), row("2026-01-12", "1.01")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertEqual(sorted(result.observed), [date(2026, 1, 5), date(2026, 1, 12)])
        self.assertIn("净值缺失或非正数", messages(result))

    def test_out_of_order_rows_are_sorted(self):
        rows = [row("2026-01-07", "1.03"), row("2026-01-05", "1.0"), row("2026-01-06", "1.01")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertEqual(sorted(result.observed), list(result.observed))
        self.assertIn("乱序", messages(result))

    def test_short_gap_is_forward_filled(self):
        rows = [row("2026-01-05", "1.0"), row("2026-01-09", "1.02"),
                row("2026-01-12", "1.03"), row("2026-01-13", "1.04")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertEqual(result.filled_days, 3)
        self.assertAlmostEqual(result.series[date(2026, 1, 8)], 1.0, places=10)
        self.assertIn("前值填充", messages(result))

    def test_long_gap_is_left_missing_and_flagged(self):
        start = date(2026, 1, 5)
        rows = [row(day, "1.0") for day in (start, start + timedelta(days=1))]
        rows += [row(start + timedelta(days=11), "1.05")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        gap_day = start + timedelta(days=3)
        self.assertNotIn(gap_day, result.series)
        self.assertEqual(result.filled_days, 0)
        self.assertIn("超过填充上限", messages(result))

    def test_low_coverage_triggers_warning(self):
        rows = [row(date(2026, 1, 5), "1.0"), row(date(2026, 2, 5), "1.05")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertLess(result.coverage, 0.95)
        self.assertIn("覆盖率", messages(result))

    def test_stale_values_are_reported(self):
        start = date(2026, 1, 5)
        rows = [row(start + timedelta(days=offset), "1.0") for offset in range(5)]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertIn("连续 3 个交易日以上净值不变", messages(result))

    def test_empty_series_returns_error_issue(self):
        result = clean_instrument([], "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertEqual(result.series, {})
        self.assertIn("没有任何有效净值", messages(result))

    def test_bad_date_format_is_counted_and_slash_date_is_accepted(self):
        rows = [row("2026/01/05", "1.0"), row("not-a-date", "1.1")]
        result = clean_instrument(rows, "DEMO-FUND-X", "示例基金 X", "product", CALENDAR)
        self.assertIn(date(2026, 1, 5), result.observed)
        self.assertIn("日期无法解析", messages(result))


if __name__ == "__main__":
    unittest.main()
