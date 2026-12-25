"""把清洗后的净值装配成周报所需的指标、图表数据与数据质量摘要。"""

from datetime import date
from typing import Dict, List, Optional

from core import metrics
from core.calendar_utils import parse_date, trading_days, week_bounds
from core.data_quality import CleanSeries


def _series_window(series: Dict[date, float], end: date, length: Optional[int] = None) -> List[date]:
    days = sorted(day for day in series if day <= end)
    if length:
        days = days[-length:]
    return days


def _ytd_return(series: Dict[date, float], end: date) -> Optional[float]:
    start = date(end.year, 1, 1)
    days = sorted(day for day in series if start <= day <= end)
    if len(days) < 2:
        return None
    return series[days[-1]] / series[days[0]] - 1.0


def _aligned_returns(series_a: Dict[date, float], series_b: Dict[date, float],
                     end: date, length: int = 252):
    common = sorted(day for day in set(series_a) & set(series_b) if day <= end)[-(length + 1):]
    if len(common) < 2:
        return None, None
    a = [series_a[day] for day in common]
    b = [series_b[day] for day in common]
    return metrics.returns_from_navs(a), metrics.returns_from_navs(b)


def _describe(series: Dict[date, float], series_dates: List[date], benchmark: Dict[date, float],
              week_end: date, risk_free_rate: float) -> dict:
    numbers = [series[day] for day in series_dates]
    returns = metrics.returns_from_navs(numbers)
    drawdown = metrics.max_drawdown(numbers)
    peak_index = drawdown["peak_index"]
    trough_index = drawdown["trough_index"]

    weekly = metrics.weekly_returns(sorted(series), [series[day] for day in sorted(series)])
    weekly = [item for item in weekly if item["week_end"] <= week_end]
    week_return = weekly[-1]["return"] if weekly else None
    weekly = weekly[-8:]
    positive_weeks = metrics.positive_period_ratio([item["return"] for item in weekly])

    ytd = _ytd_return(series, week_end)
    annualized = metrics.annualized_return(numbers)
    recent_returns = returns[-252:]
    volatility = metrics.annualized_volatility(recent_returns)
    sharpe = metrics.sharpe_ratio(recent_returns, risk_free_rate)

    bench_weekly = metrics.weekly_returns(sorted(benchmark), [benchmark[day] for day in sorted(benchmark)])
    bench_current = [item for item in bench_weekly if item["week_end"] <= week_end]
    bench_week = bench_current[-1]["return"] if bench_current else None
    bench_ytd = _ytd_return(benchmark, week_end)
    product_returns, bench_returns = _aligned_returns(series, benchmark, week_end)
    te = metrics.tracking_error(product_returns, bench_returns) if product_returns else None
    ir = metrics.information_ratio(product_returns, bench_returns) if product_returns else None

    return {
        "week_return": week_return,
        "ytd_return": ytd,
        "annualized_return": annualized,
        "annualized_volatility": volatility,
        "max_drawdown": drawdown["max_drawdown"],
        "drawdown_peak": series_dates[peak_index].isoformat(),
        "drawdown_trough": series_dates[trough_index].isoformat(),
        "sharpe": sharpe,
        "excess_week": (week_return - bench_week) if week_return is not None and bench_week is not None else None,
        "excess_ytd": (ytd - bench_ytd) if ytd is not None and bench_ytd is not None else None,
        "tracking_error": te,
        "information_ratio": ir,
        "positive_week_ratio": positive_weeks,
        "weekly": [
            {
                "week_start": item["week_start"].isoformat(),
                "week_end": item["week_end"].isoformat(),
                "return": item["return"],
            }
            for item in weekly
        ],
    }


def _normalized_nav(series_map: Dict[str, Dict[date, float]], end: date, length: int = 130):
    windowed = {
        code: {day: value for day, value in series.items() if day <= end}
        for code, series in series_map.items()
    }
    all_days = sorted(set.intersection(*[set(series) for series in windowed.values()]))
    days = all_days[-length:]
    normalized = {}
    for code, series in windowed.items():
        base = series[days[0]]
        normalized[code] = [series[day] / base * 100.0 for day in days]
    return days, normalized


def _drawdown_window(series: Dict[date, float], end: date, length: Optional[int] = None):
    days = _series_window(series, end, (length + 1) if length else None)
    if len(days) < 2:
        return [], []
    values = metrics.drawdown_series([series[day] for day in days])
    return days[1:], values[1:]


def build_report_model(config: dict, cleaned: Dict[str, CleanSeries],
                       week_ending: Optional[str] = None,
                       risk_free_rate: Optional[float] = None) -> dict:
    holidays = [parse_date(item) for item in config["trading_calendar"]["holidays"]]
    rf = config.get("risk_free_rate", 0.015) if risk_free_rate is None else risk_free_rate

    products = config["products"]
    benchmark_meta = config["benchmark"]
    benchmark_series = cleaned[benchmark_meta["code"]].series
    if not benchmark_series:
        raise ValueError("基准净值清洗后为空，无法生成报告")

    latest_days = [max(item.series) for item in cleaned.values() if item.series]
    if week_ending:
        end = parse_date(week_ending)
    else:
        end = max(latest_days)

    monday, friday = week_bounds(end)
    limit = min(friday, end)
    candidates = [day for day in latest_days if day <= limit]
    if not candidates:
        raise ValueError(f"截至 {limit.isoformat()} 没有可用的模拟净值，无法生成报告")
    week_end = max(candidates)
    if week_end < monday:
        week_end = monday
    calendar_days = trading_days(parse_date(config["trading_calendar"]["start"]), end, holidays)
    week_start = next((day for day in calendar_days if day >= monday), monday)

    product_series = {item["code"]: cleaned[item["code"]].series for item in products}
    portfolio_meta = config["portfolio"]
    portfolio_series = metrics.composite_nav(product_series, portfolio_meta["weights"])

    series_bundle = dict(product_series)
    series_bundle[portfolio_meta["code"]] = portfolio_series
    series_bundle[benchmark_meta["code"]] = benchmark_series

    described = {}
    for code, series in series_bundle.items():
        days = _series_window(series, week_end)
        described[code] = _describe(series, days, benchmark_series, week_end, rf)

    weights = portfolio_meta["weights"]
    total_weight = sum(weights.values())
    contributions = []
    for item in products:
        code = item["code"]
        weight = weights.get(code, 0.0)
        week_return = described[code]["week_return"]
        contributions.append({
            "code": code,
            "name": item["name"],
            "weight": weight / total_weight if total_weight else 0.0,
            "week_return": week_return,
            "contribution": weight / total_weight * week_return if total_weight and week_return is not None else None,
        })

    nav_days, nav_values = _normalized_nav(series_bundle, week_end)
    drawdown_days, drawdown_values = _drawdown_window(portfolio_series, week_end)

    portfolio_weekly = described[portfolio_meta["code"]]["weekly"]
    bench_by_week = {item["week_end"]: item["return"] for item in described[benchmark_meta["code"]]["weekly"]}
    weekly_chart = [
        {**item, "benchmark_return": bench_by_week.get(item["week_end"])}
        for item in portfolio_weekly
    ]

    issues = []
    instrument_quality = []
    for item in [benchmark_meta] + products:
        clean = cleaned[item["code"]]
        instrument_quality.append({
            "code": clean.code,
            "name": clean.name,
            "kind": clean.kind,
            "coverage": clean.coverage,
            "observed_days": len(clean.observed),
            "filled_days": clean.filled_days,
            "first_date": clean.first_date.isoformat() if clean.first_date else None,
            "last_date": clean.last_date.isoformat() if clean.last_date else None,
        })
        for issue in clean.issues:
            issues.append({
                "severity": issue.severity,
                "code": issue.code,
                "message": issue.message,
                "rows": issue.rows,
            })

    model = {
        "meta": {
            "project": config.get("project"),
            "title": config.get("title"),
            "disclaimer": config["disclaimer"],
            "portfolio_code": portfolio_meta["code"],
            "portfolio_name": portfolio_meta["name"],
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
            "generated_at": date.today().isoformat(),
            "risk_free_rate": rf,
        },
        "portfolio": {
            **portfolio_meta,
            "metrics": described[portfolio_meta["code"]],
            "contribution": contributions,
        },
        "products": [
            {
                **item,
                "weight": weights.get(item["code"], 0.0) / total_weight if total_weight else 0.0,
                "metrics": described[item["code"]],
            }
            for item in products
        ],
        "benchmark": {
            **benchmark_meta,
            "metrics": described[benchmark_meta["code"]],
        },
        "charts": {
            "nav": {
                "dates": [day.isoformat() for day in nav_days],
                "series": {code: [round(value, 3) for value in values]
                           for code, values in nav_values.items()},
            },
            "drawdown": {
                "dates": [day.isoformat() for day in drawdown_days],
                "values": [round(value, 5) for value in drawdown_values],
            },
            "weekly": weekly_chart,
        },
        "quality": {
            "issues": issues,
            "instruments": instrument_quality,
            "summary": {
                "error": sum(1 for item in issues if item["severity"] == "error"),
                "warning": sum(1 for item in issues if item["severity"] == "warning"),
                "info": sum(1 for item in issues if item["severity"] == "info"),
                "min_coverage": min(item["coverage"] for item in instrument_quality),
            },
        },
        "series": series_bundle,
    }
    model["summary_bullets"] = _summary_bullets(model)
    return model


def _summary_bullets(model: dict) -> List[str]:
    meta = model["meta"]
    portfolio = model["portfolio"]["metrics"]
    benchmark = model["benchmark"]["metrics"]
    quality = model["quality"]["summary"]

    bullets = []
    if portfolio["week_return"] is not None and benchmark["week_return"] is not None:
        bullets.append(
            f"报告周内组合收益 {_pct(portfolio['week_return'])}，基准 {_pct(benchmark['week_return'])}，"
            f"超额 {_pp(portfolio['excess_week'])}。"
        )
    contributions = [item for item in model["portfolio"]["contribution"] if item["contribution"] is not None]
    if contributions:
        best = max(contributions, key=lambda item: item["contribution"])
        worst = min(contributions, key=lambda item: item["contribution"])
        bullets.append(
            f"贡献最大的是 {best['name']}（{_pp(best['contribution'])}），"
            f"贡献最小的是 {worst['name']}（{_pp(worst['contribution'])}）。"
        )
    bullets.append(
        f"近一年年化波动 {_pct(portfolio['annualized_volatility'], signed=False)}，"
        f"全历史最大回撤 {_pct(portfolio['max_drawdown'])}（{portfolio['drawdown_peak']} 至 {portfolio['drawdown_trough']}），"
        f"近一年夏普比率 {_ratio(portfolio['sharpe'])}。"
    )
    bullets.append(
        f"数据质量共记录 {len(model['quality']['issues'])} 项处理事项，其中错误 {quality['error']} 项、"
        f"警告 {quality['warning']} 项；最低有效覆盖率 {quality['min_coverage']:.1%}，"
        f"报告期 {meta['week_start']} 至 {meta['week_end']}。"
    )
    return bullets


def _pct(value: Optional[float], signed: bool = True) -> str:
    if value is None:
        return "—"
    return f"{value * 100:+.2f}%" if signed else f"{value * 100:.2f}%"


def _pp(value: Optional[float]) -> str:
    return "—" if value is None else f"{value * 100:+.2f} 个百分点"


def _ratio(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.2f}"
