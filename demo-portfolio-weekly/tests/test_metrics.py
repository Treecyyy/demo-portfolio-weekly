import math
import unittest
from datetime import date, timedelta
from statistics import mean, stdev

from core import metrics


class ReturnMetricsTest(unittest.TestCase):
    def test_total_return_uses_first_and_last_valid_value(self):
        self.assertAlmostEqual(metrics.total_return([1.0, 1.1]), 0.10, places=10)
        self.assertAlmostEqual(metrics.total_return([2.0, 1.5]), -0.25, places=10)

    def test_annualized_return_equals_total_return_for_one_year(self):
        navs = [1.0 * (1.1 ** (i / 252)) for i in range(253)]
        self.assertAlmostEqual(metrics.annualized_return(navs), 0.10, places=6)

    def test_annualized_volatility_zero_when_returns_are_constant(self):
        returns = [0.001] * 30
        self.assertAlmostEqual(metrics.annualized_volatility(returns), 0.0, places=12)

    def test_annualized_volatility_matches_manual_formula(self):
        returns = [0.01, -0.02, 0.015, 0.0]
        expected = stdev(returns) * math.sqrt(252)
        self.assertAlmostEqual(metrics.annualized_volatility(returns), expected, places=12)

    def test_max_drawdown_known_case(self):
        result = metrics.max_drawdown([1.0, 1.2, 0.9, 1.5])
        self.assertAlmostEqual(result["max_drawdown"], -0.25, places=10)
        self.assertEqual(result["peak_index"], 1)
        self.assertEqual(result["trough_index"], 2)
        self.assertEqual(result["recovery_index"], 3)

    def test_max_drawdown_is_zero_for_monotonic_series(self):
        self.assertAlmostEqual(metrics.max_drawdown([1.0, 1.1, 1.2])["max_drawdown"], 0.0)

    def test_sharpe_ratio_matches_manual_formula(self):
        returns = [0.01, -0.005, 0.008, 0.002]
        expected = mean(returns) / stdev(returns) * math.sqrt(252)
        self.assertAlmostEqual(metrics.sharpe_ratio(returns), expected, places=10)

    def test_sharpe_ratio_returns_none_when_volatility_is_zero(self):
        self.assertIsNone(metrics.sharpe_ratio([0.002, 0.002, 0.002]))

    def test_drawdown_series_is_never_positive(self):
        values = metrics.drawdown_series([1.0, 1.2, 0.9, 1.1, 1.3])
        self.assertTrue(all(value <= 0 for value in values))
        self.assertAlmostEqual(min(values), -0.25, places=10)

    def test_returns_from_navs_skips_missing_and_non_positive_values(self):
        returns = metrics.returns_from_navs([1.0, None, 0.0, 1.1])
        self.assertEqual(len(returns), 1)
        self.assertAlmostEqual(returns[0], 0.10, places=10)

    def test_insufficient_data_raises(self):
        with self.assertRaises(metrics.InsufficientDataError):
            metrics.total_return([1.0])
        with self.assertRaises(metrics.InsufficientDataError):
            metrics.returns_from_navs([])
        with self.assertRaises(metrics.InsufficientDataError):
            metrics.annualized_volatility([0.01])


class WeeklyAndPortfolioTest(unittest.TestCase):
    def test_weekly_returns_use_previous_week_close_as_base(self):
        dates = [date(2026, 1, 5) + timedelta(days=offset) for offset in (0, 4, 7, 11)]
        navs = [1.0, 1.05, 1.02, 1.0815]
        weekly = metrics.weekly_returns(dates, navs)
        self.assertEqual(len(weekly), 2)
        self.assertAlmostEqual(weekly[0]["return"], 0.05, places=10)
        self.assertAlmostEqual(weekly[1]["return"], 1.0815 / 1.05 - 1, places=10)
        self.assertEqual(weekly[1]["week_end"], date(2026, 1, 16))

    def test_weekly_returns_require_two_points(self):
        with self.assertRaises(metrics.InsufficientDataError):
            metrics.weekly_returns([date(2026, 1, 5)], [1.0])

    def test_composite_nav_weights_are_normalized(self):
        d1, d2, d3 = date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)
        series = {
            "A": {d1: 1.0, d2: 1.1, d3: 1.21},
            "B": {d1: 2.0, d2: 2.0, d3: 2.2},
        }
        composite = metrics.composite_nav(series, {"A": 0.5, "B": 0.5})
        self.assertAlmostEqual(composite[d1], 1.0, places=10)
        self.assertAlmostEqual(composite[d2], 1.05, places=10)
        self.assertAlmostEqual(composite[d3], 1.155, places=10)

    def test_composite_nav_normalizes_uneven_weights(self):
        d1, d2 = date(2026, 1, 5), date(2026, 1, 6)
        series = {"A": {d1: 1.0, d2: 1.1}}
        composite = metrics.composite_nav(series, {"A": 3.0})
        self.assertAlmostEqual(composite[d2], 1.1, places=10)

    def test_period_return_uses_last_value_on_or_before(self):
        series = {date(2026, 1, 5): 1.0, date(2026, 1, 9): 1.1}
        self.assertAlmostEqual(metrics.period_return(series, date(2026, 1, 5), date(2026, 1, 9)),
                               0.1, places=10)
        self.assertAlmostEqual(metrics.period_return(series, date(2026, 1, 6), date(2026, 1, 9)),
                               0.1, places=10)
        self.assertIsNone(metrics.period_return(series, date(2025, 12, 1), date(2026, 1, 9)))

    def test_tracking_error_is_zero_for_identical_series(self):
        returns = [0.01, -0.004, 0.006]
        self.assertAlmostEqual(metrics.tracking_error(returns, returns), 0.0, places=12)


if __name__ == "__main__":
    unittest.main()
