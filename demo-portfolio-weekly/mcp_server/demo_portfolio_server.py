"""演示用 MCP 服务：只读取本地模拟数据，不连接任何真实业务系统。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastmcp import FastMCP

from core import data_quality, metrics
from core.analytics import build_report_model
from report.build_weekly_report import build_report

CONFIG_PATH = ROOT / "config" / "demo_universe.json"
RAW_PATH = ROOT / "output" / "data" / "raw_nav.csv"

mcp = FastMCP(
    name="demo-portfolio-service",
    instructions=(
        "通用资产组合周报演示服务。全部数据由程序模拟生成，产品名称与代码均为虚构，"
        "仅用于演示 MCP 工具编排与 AI 报告生成流程，不得用于任何真实投资决策。"
    ),
)


def _load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _load_cleaned():
    config = _load_config()
    if not RAW_PATH.exists():
        raise FileNotFoundError("缺少模拟数据，请先运行 python -m generator.generate_demo_data")
    rows = data_quality.read_raw_rows(RAW_PATH)
    return config, data_quality.clean_all(rows, config)


def _series_for(config: dict, cleaned: dict, code: str) -> dict:
    portfolio = config["portfolio"]
    if code.upper() == portfolio["code"].upper():
        product_series = {
            item["code"]: cleaned[item["code"]].series for item in config["products"]
        }
        return metrics.composite_nav(product_series, portfolio["weights"])
    if code not in cleaned:
        available = ", ".join(cleaned.keys())
        raise ValueError(f"未知标的 {code}，可用代码：{available}")
    return cleaned[code].series


def _slim_metrics(entry: dict) -> dict:
    keys = [
        "week_return", "ytd_return", "annualized_return", "annualized_volatility",
        "max_drawdown", "sharpe", "excess_week", "excess_ytd",
        "tracking_error", "information_ratio", "positive_week_ratio",
    ]
    return {key: entry.get(key) for key in keys}


@mcp.tool
def list_demo_instruments() -> dict:
    """列出模拟组合、虚构产品与基准，包含权重、数据区间和免责声明。"""
    config, cleaned = _load_cleaned()
    latest = max(max(item.series) for item in cleaned.values() if item.series)
    return {
        "portfolio": config["portfolio"],
        "products": [
            {"code": item["code"], "name": item["name"], "strategy": item["strategy"],
             "weight": config["portfolio"]["weights"].get(item["code"], 0.0)}
            for item in config["products"]
        ],
        "benchmark": {"code": config["benchmark"]["code"], "name": config["benchmark"]["name"]},
        "data_range": {
            "start": config["trading_calendar"]["start"],
            "last_available": latest.isoformat(),
        },
        "disclaimer": config["disclaimer"],
    }


@mcp.tool
def get_nav_series(instrument_code: str, start_date: str = "", end_date: str = "") -> dict:
    """获取指定标的的模拟净值序列；instrument_code 支持产品、基准或组合代码。"""
    config, cleaned = _load_cleaned()
    series = _series_for(config, cleaned, instrument_code)
    if not series:
        raise ValueError(f"{instrument_code} 清洗后没有有效净值")

    start = data_quality.parse_date(start_date) if start_date else None
    end = data_quality.parse_date(end_date) if end_date else None
    days = sorted(day for day in series
                  if (start is None or day >= start) and (end is None or day <= end))
    if not days:
        raise ValueError("指定区间内没有净值数据")

    code = instrument_code.upper()
    name = code
    for item in [config["benchmark"]] + config["products"]:
        if item["code"] == code:
            name = item["name"]
    if code == config["portfolio"]["code"]:
        name = config["portfolio"]["name"]

    issues = []
    if code in cleaned:
        issues = [{"severity": issue.severity, "message": issue.message} for issue in cleaned[code].issues]

    return {
        "instrument_code": code,
        "instrument_name": name,
        "currency": "CNY",
        "points": [{"date": day.isoformat(), "nav": round(series[day], 6)} for day in days],
        "latest_nav": round(series[days[-1]], 6),
        "latest_date": days[-1].isoformat(),
        "data_issues": issues,
        "disclaimer": "模拟数据，仅供技术演示",
    }


@mcp.tool
def get_weekly_performance(week_ending: str = "") -> dict:
    """获取组合、各产品与基准的周度收益、风险指标与自动摘要；默认使用数据最新交易日。"""
    config, cleaned = _load_cleaned()
    model = build_report_model(config, cleaned, week_ending or None)
    return {
        "week": model["meta"]["week_start"] + " ~ " + model["meta"]["week_end"],
        "risk_free_rate": model["meta"]["risk_free_rate"],
        "portfolio": {"code": model["portfolio"]["code"], "name": model["portfolio"]["name"],
                      "metrics": _slim_metrics(model["portfolio"]["metrics"]),
                      "contribution": model["portfolio"]["contribution"]},
        "products": [
            {"code": item["code"], "name": item["name"], "weight": item["weight"],
             "metrics": _slim_metrics(item["metrics"])}
            for item in model["products"]
        ],
        "benchmark": {"code": model["benchmark"]["code"], "name": model["benchmark"]["name"],
                      "metrics": _slim_metrics(model["benchmark"]["metrics"])},
        "weekly_returns": model["charts"]["weekly"],
        "auto_summary": model["summary_bullets"],
        "disclaimer": "模拟数据，仅供技术演示",
    }


@mcp.tool
def get_data_quality_report(week_ending: str = "") -> dict:
    """返回原始数据清洗过程中发现的异常、处理方式与各标的覆盖率。"""
    config, cleaned = _load_cleaned()
    model = build_report_model(config, cleaned, week_ending or None)
    return {
        "summary": model["quality"]["summary"],
        "issues": model["quality"]["issues"],
        "instruments": model["quality"]["instruments"],
        "handling_policy": [
            "重复日期保留最后一条记录",
            "非交易日记录剔除",
            "空值、零值与负值按无效观测剔除",
            "缺口不超过 5 个交易日时用前值填充，超过则按缺失披露",
        ],
        "disclaimer": "模拟数据，仅供技术演示",
    }


@mcp.tool
def generate_weekly_report(week_ending: str = "") -> dict:
    """按指定截止日生成自包含 HTML 周报，并返回文件路径与摘要。"""
    result = build_report(week_ending=week_ending or None)
    model = result["model"]
    return {
        "html_path": str(result["html_path"]),
        "summary_json": str(result["json_path"]),
        "week": model["meta"]["week_start"] + " ~ " + model["meta"]["week_end"],
        "auto_summary": model["summary_bullets"],
        "disclaimer": "模拟数据，仅供技术演示",
    }


if __name__ == "__main__":
    mcp.run()
