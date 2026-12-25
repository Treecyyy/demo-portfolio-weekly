"""模拟净值生成器：虚构产品与基准，并主动注入若干数据异常用于演示清洗流程。"""

import argparse
import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

from core.calendar_utils import parse_date, trading_days

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "demo_universe.json"
DEFAULT_OUTPUT = ROOT / "output" / "data"

FIELDS = ["instrument_code", "instrument_name", "instrument_type", "trade_date", "nav", "currency"]


def _walk(seed: int, days: List[date], annual_drift: float, annual_vol: float) -> Dict[date, float]:
    rng = random.Random(seed)
    daily_mu = annual_drift / 252.0
    daily_sigma = annual_vol / math.sqrt(252.0)
    nav = 1.0
    path = {}
    for day in days:
        nav *= math.exp(rng.gauss(daily_mu, daily_sigma))
        path[day] = round(nav, 6)
    return path


def simulate(config: dict, seed: int) -> Tuple[Dict[str, Dict[date, float]], List[dict]]:
    calendar = config["trading_calendar"]
    days = trading_days(parse_date(calendar["start"]), parse_date(calendar["end"]),
                        [parse_date(item) for item in calendar["holidays"]])

    benchmark = config["benchmark"]
    bench_path = _walk(seed, days, benchmark["annual_drift"], benchmark["annual_volatility"])

    paths = {benchmark["code"]: bench_path}
    rng = random.Random(seed + 1)
    bench_returns = {day: bench_path[day] / bench_path[prev] - 1.0
                     for prev, day in zip(days, days[1:])}
    for offset, product in enumerate(config["products"], start=1):
        daily_mu = product["annual_drift"] / 252.0
        residual_sigma = product["residual_volatility"] / math.sqrt(252.0)
        nav = 1.0
        path = {days[0]: nav}
        for day in days[1:]:
            r = daily_mu + product["beta"] * bench_returns[day] + rng.gauss(0.0, residual_sigma)
            nav *= math.exp(r)
            path[day] = round(nav, 6)
        paths[product["code"]] = path
    return paths, days


def _rows_for(code: str, name: str, kind: str, path: Dict[date, float]) -> List[dict]:
    return [
        {
            "instrument_code": code,
            "instrument_name": name,
            "instrument_type": kind,
            "trade_date": day.isoformat(),
            "nav": f"{nav:.6f}",
            "currency": "CNY",
        }
        for day, nav in sorted(path.items())
    ]


def _inject(rows: Dict[str, List[dict]], paths: Dict[str, Dict[date, float]], days: List[date]) -> List[dict]:
    log = []

    def find(target: str) -> date:
        return next(day for day in days if day.isoformat() == target)

    fund_a = rows["DEMO-FUND-A"]
    day = find("2026-11-12")
    fund_a.append({
        "instrument_code": "DEMO-FUND-A",
        "instrument_name": "示例基金 A（Demo Fund A）",
        "instrument_type": "product",
        "trade_date": "2026/11/12",
        "nav": f"{paths['DEMO-FUND-A'][day] * 1.0001:.6f}",
        "currency": "CNY",
    })
    log.append({"instrument": "DEMO-FUND-A", "type": "重复日期 + 斜杠日期格式",
                "detail": "同一交易日出现两条记录，日期使用 2026/11/12 格式"})

    zero_day = find("2025-08-15")
    fund_a.append({
        "instrument_code": "DEMO-FUND-A",
        "instrument_name": "示例基金 A（Demo Fund A）",
        "instrument_type": "product",
        "trade_date": zero_day.isoformat(),
        "nav": "0",
        "currency": "CNY",
    })
    log.append({"instrument": "DEMO-FUND-A", "type": "非正净值", "detail": f"{zero_day} 净值为 0"})

    fund_b = rows["DEMO-FUND-B"]
    missing = find("2026-12-08")
    fund_b[:] = [row for row in fund_b if row["trade_date"] != missing.isoformat()]
    log.append({"instrument": "DEMO-FUND-B", "type": "缺失交易日", "detail": f"删除 {missing} 的净值记录"})

    null_day = find("2025-06-17")
    fund_b.append({
        "instrument_code": "DEMO-FUND-B",
        "instrument_name": "示例基金 B（Demo Fund B）",
        "instrument_type": "product",
        "trade_date": null_day.isoformat(),
        "nav": "",
        "currency": "CNY",
    })
    log.append({"instrument": "DEMO-FUND-B", "type": "空净值", "detail": f"{null_day} 净值为空"})

    fund_c = rows["DEMO-FUND-C"]
    saturday = find("2026-12-21") - timedelta(days=2)
    fund_c.append({
        "instrument_code": "DEMO-FUND-C",
        "instrument_name": "示例基金 C（Demo Fund C）",
        "instrument_type": "product",
        "trade_date": saturday.isoformat(),
        "nav": "1.245000",
        "currency": "CNY",
    })
    log.append({"instrument": "DEMO-FUND-C", "type": "非交易日记录", "detail": f"{saturday} 为周六"})

    stale_start = find("2026-03-09")
    stale_value = paths["DEMO-FUND-C"][stale_start]
    for offset in range(1, 4):
        target = next(row for row in fund_c
                      if row["trade_date"] == (stale_start + timedelta(days=offset)).isoformat())
        target["nav"] = f"{stale_value:.6f}"
    log.append({"instrument": "DEMO-FUND-C", "type": "净值停更", "detail": "2026-03-09 起连续 4 个交易日净值不变"})

    old_day = find("2026-11-20")
    fund_c[:] = [row for row in fund_c if row["trade_date"] != old_day.isoformat()]
    fund_c.append({
        "instrument_code": "DEMO-FUND-C",
        "instrument_name": "示例基金 C（Demo Fund C）",
        "instrument_type": "product",
        "trade_date": old_day.isoformat(),
        "nav": f" {paths['DEMO-FUND-C'][old_day]:.6f} ",
        "currency": "CNY",
    })
    log.append({"instrument": "DEMO-FUND-C", "type": "乱序 + 空白字符",
                "detail": f"{old_day} 的记录被追加到文件末尾，净值含首尾空格"})
    return log


def write_dataset(config: dict, output_dir: Path = DEFAULT_OUTPUT, seed: int = None) -> dict:
    seed = config.get("generator", {}).get("seed", 20261225) if seed is None else seed
    paths, days = simulate(config, seed)

    names = {config["benchmark"]["code"]: (config["benchmark"]["name"], "benchmark")}
    names.update({item["code"]: (item["name"], "product") for item in config["products"]})

    rows: Dict[str, List[dict]] = {}
    for code, (name, kind) in names.items():
        rows[code] = _rows_for(code, name, kind, paths[code])

    anomalies = _inject(rows, paths, days)

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = output_dir / "raw_nav.csv"
    ordered: List[dict] = []
    for code in names:
        ordered.extend(rows[code])
    with open(raw_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(ordered)

    manifest = {
        "seed": seed,
        "start": days[0].isoformat(),
        "end": days[-1].isoformat(),
        "trading_days": len(days),
        "instruments": [{"code": code, "name": name, "type": kind} for code, (name, kind) in names.items()],
        "injected_anomalies": anomalies,
        "disclaimer": config["disclaimer"],
    }
    with open(output_dir / "dataset_manifest.json", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    return {"raw_path": raw_path, "manifest": manifest}


def main():
    parser = argparse.ArgumentParser(description="生成虚构产品与基准的模拟净值数据")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    result = write_dataset(config, args.output, args.seed)
    manifest = result["manifest"]
    print(f"已生成模拟数据：{result['raw_path']}")
    print(f"区间 {manifest['start']} ~ {manifest['end']}，交易日 {manifest['trading_days']} 个")
    print(f"注入异常 {len(manifest['injected_anomalies'])} 处（明细见 dataset_manifest.json）")


if __name__ == "__main__":
    main()
