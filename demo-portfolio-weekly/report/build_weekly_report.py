"""把报告模型渲染为自包含 HTML 周报（无外部脚本、字体或图片依赖）。"""

import argparse
import html
import json
from pathlib import Path
from typing import Dict, List, Optional

from core import data_quality
from core.analytics import build_report_model

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "demo_universe.json"
DEFAULT_RAW = ROOT / "output" / "data" / "raw_nav.csv"
DEFAULT_OUTPUT = ROOT / "output" / "reports"

PALETTE = {
    "portfolio": "#0f6b63",
    "DEMO-FUND-A": "#c98a3c",
    "DEMO-FUND-B": "#7a6fae",
    "DEMO-FUND-C": "#b23a30",
    "DEMO-BENCH-1": "#8a8578",
}

CSS = """
:root{
  --paper:#f4f0e6; --card:#fffdf8; --ink:#23262a; --muted:#726c60;
  --line:#e3dccd; --teal:#0f6b63; --amber:#b06a2c; --up:#b23a30; --down:#22705a;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
  font-family:-apple-system,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;
  font-size:15px;line-height:1.62;
  background-image:radial-gradient(circle at 12% 0%,rgba(15,107,99,.06),transparent 42%),
                   radial-gradient(circle at 88% 8%,rgba(176,106,44,.07),transparent 38%);}
.wrap{max-width:1120px;margin:0 auto;padding:32px 22px 56px}
.eyebrow{letter-spacing:.22em;font-size:11px;text-transform:uppercase;color:var(--teal);font-weight:600}
h1,h2,h3{font-family:Georgia,"Songti SC","SimSun",serif;font-weight:600;margin:0}
h1{font-size:34px;line-height:1.2;margin:10px 0 6px}
h2{font-size:21px;margin:0 0 14px}
h3{font-size:16px;margin:0 0 8px}
a{color:var(--teal)}
.hero{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:30px 32px;
  box-shadow:0 18px 40px -32px rgba(35,38,42,.55);position:relative;overflow:hidden}
.hero::after{content:"";position:absolute;right:-60px;top:-60px;width:220px;height:220px;
  border-radius:50%;border:26px solid rgba(15,107,99,.07)}
.hero-grid{display:flex;gap:26px;justify-content:space-between;flex-wrap:wrap;align-items:flex-end}
.hero-meta{display:grid;grid-template-columns:repeat(2,minmax(140px,auto));gap:6px 26px;font-size:13px;color:var(--muted)}
.hero-meta b{display:block;color:var(--ink);font-weight:600;font-size:13px;letter-spacing:.01em}
.demo-note{margin-top:20px;display:flex;gap:10px;align-items:flex-start;background:#fbf3e6;
  border:1px dashed #d8a465;border-radius:10px;padding:11px 14px;font-size:13px;color:#7a4d19}
.demo-note strong{color:#8a4c10}
.badge{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);
  border-radius:999px;padding:3px 10px;font-size:12px;color:var(--muted);background:#fff}
.tag-sim{background:#8a4c10;color:#fff8ec;border-color:#8a4c10;letter-spacing:.12em;font-size:10px}
section{margin-top:34px}
.sec-head{display:flex;align-items:baseline;gap:12px;border-bottom:1px solid var(--line);padding-bottom:8px;margin-bottom:18px}
.sec-no{font-family:Georgia,serif;font-size:13px;color:var(--amber);letter-spacing:.1em}
.sec-head small{margin-left:auto;color:var(--muted);font-size:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:15px 16px}
.kpi .label{font-size:12px;color:var(--muted);letter-spacing:.04em}
.kpi .value{font-family:Georgia,"Songti SC",serif;font-size:27px;margin:6px 0 2px;font-variant-numeric:tabular-nums}
.kpi .sub{font-size:11px;color:var(--muted)}
.up{color:var(--up)} .down{color:var(--down)} .flat{color:var(--muted)}
.bullets{margin:16px 0 0;padding-left:20px}
.bullets li{margin:6px 0}
.chart-card{margin-top:4px}
.legend{display:flex;flex-wrap:wrap;gap:8px 18px;margin:12px 0 2px;font-size:12px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:7px}
.swatch{width:14px;height:3px;border-radius:2px;display:inline-block}
svg{display:block;width:100%;height:auto}
svg text{fill:#8b8578;font-size:11px;font-family:-apple-system,"Segoe UI",sans-serif}
.gridline{stroke:#eae3d4;stroke-width:1}
.baseline{stroke:#c9c1af;stroke-width:1;stroke-dasharray:3 4}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{padding:9px 10px;border-bottom:1px solid #eee7d8;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
thead th{font-weight:600;color:var(--muted);font-size:12px;letter-spacing:.04em;background:#faf6ec}
tbody tr:hover{background:#faf6ec}
.num{font-variant-numeric:tabular-nums}
tr.total td{font-weight:600;background:#f7f2e6}
.two-col{display:grid;grid-template-columns:1.25fr .95fr;gap:18px;align-items:start}
.stack{display:grid;gap:18px}
.mini{font-size:12px;color:var(--muted)}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;border:1px solid transparent}
.pill.error{background:#f7e3e0;color:#8f2c22;border-color:#e7c3bd}
.pill.warning{background:#fbf0dd;color:#8a5a15;border-color:#ecd6ac}
.pill.info{background:#e8f1ee;color:#1d5f51;border-color:#cbe0d8}
.policy{margin:14px 0 0;padding-left:18px;color:var(--muted);font-size:12.5px}
.policy li{margin:4px 0}
.flow{display:grid;gap:10px;counter-reset:step;margin-top:6px}
.flow-item{display:grid;grid-template-columns:30px 1fr;gap:12px;align-items:start}
.flow-item .idx{counter-increment:step;width:26px;height:26px;border-radius:50%;border:1px solid var(--teal);
  color:var(--teal);display:grid;place-items:center;font-size:12px;font-family:Georgia,serif}
.flow-item .idx::before{content:counter(step)}
.flow-item p{margin:0;font-size:13px;color:#4b4a44}
.flow-item code,pre code{font-family:"Cascadia Mono","Consolas",monospace;font-size:12px}
pre{background:#262b2c;color:#eae5d8;border-radius:10px;padding:14px 16px;overflow:auto;font-size:12.5px;line-height:1.55}
.note{font-size:12.5px;color:var(--muted);margin-top:10px}
footer{margin-top:40px;border-top:1px solid var(--line);padding-top:16px;font-size:12px;color:var(--muted);
  display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}
.stamp{border:2px solid rgba(138,76,16,.45);color:rgba(138,76,16,.75);border-radius:8px;padding:5px 10px;
  font-size:10px;letter-spacing:.18em;transform:rotate(-3deg);font-weight:600}
.table-scroll{overflow-x:auto}
@media (max-width:820px){.two-col{grid-template-columns:1fr}h1{font-size:27px}.wrap{padding:20px 14px 40px}}
@media print{
  body{background:#fff;font-size:11.5px}
  .wrap{max-width:none;padding:0}
  section{break-inside:avoid}
  .hero{box-shadow:none}
  pre{background:#f4f0e6;color:#23262a}
}
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def fmt_pct(value: Optional[float], digits: int = 2, signed: bool = True) -> str:
    if value is None:
        return "—"
    scaled = value * 100
    if abs(scaled) < 0.5 * 10 ** (-digits):
        return f"{0:.{digits}f}%"
    pattern = f"{{:+.{digits}f}}%" if signed else f"{{:.{digits}f}}%"
    return pattern.format(scaled)


def fmt_ratio(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.2f}"


def fmt_pp(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "—"
    scaled = value * 100
    if abs(scaled) < 0.5 * 10 ** (-digits):
        return f"{0:.{digits}f} pp"
    return f"{scaled:+.{digits}f} pp"


def tone(value: Optional[float]) -> str:
    if value is None or abs(value) * 100 < 0.005:
        return "flat"
    if value > 0:
        return "up"
    return "down"


def pct_span(value: Optional[float], digits: int = 2, signed: bool = True) -> str:
    return f'<span class="num {tone(value)}">{fmt_pct(value, digits, signed)}</span>'


def pp_span(value: Optional[float], digits: int = 2) -> str:
    return f'<span class="num {tone(value)}">{fmt_pp(value, digits)}</span>'


def _path(points: List[tuple]) -> str:
    if not points:
        return ""
    head = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    tail = "".join(f" L{x:.1f},{y:.1f}" for x, y in points[1:])
    return head + tail


def _chart_frame(width: int, height: int) -> tuple:
    return 58, 18, 18, 30


def _scale(value: float, lo: float, hi: float, out_lo: float, out_hi: float) -> float:
    if hi == lo:
        return (out_lo + out_hi) / 2
    return out_lo + (value - lo) / (hi - lo) * (out_hi - out_lo)


def svg_line_chart(dates: List[str], series_map: Dict[str, List[float]],
                   width: int = 920, height: int = 330) -> str:
    left, right, top, bottom = _chart_frame(width, height)
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [value for series in series_map.values() for value in series]
    if not dates or not values:
        return '<p class="mini">暂无可绘制的净值数据。</p>'
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.08 or 1.0
    lo, hi = lo - pad, hi + pad

    def x_at(index: int) -> float:
        if len(dates) == 1:
            return left + plot_w / 2
        return left + index / (len(dates) - 1) * plot_w

    def y_at(value: float) -> float:
        return _scale(value, lo, hi, top + plot_h, top)

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="组合与基准净值走势">']
    for step in range(5):
        frac = step / 4
        y = top + frac * plot_h
        value = hi - frac * (hi - lo)
        parts.append(f'<line class="gridline" x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end">{value:.1f}</text>')
    label_count = min(6, len(dates))
    for step in range(label_count):
        index = round(step * (len(dates) - 1) / max(label_count - 1, 1))
        parts.append(
            f'<text x="{x_at(index):.1f}" y="{height - 8}" text-anchor="middle">{esc(dates[index][5:])}</text>'
        )
    for code, series in series_map.items():
        points = [(x_at(index), y_at(value)) for index, value in enumerate(series)]
        color = PALETTE.get(code, "#5c5a52")
        dash = ' stroke-dasharray="6 5"' if code.startswith("DEMO-BENCH") else ""
        width_attr = 2.6 if code in ("portfolio", "DEMO-PORT-1") else 1.7
        parts.append(
            f'<path d="{_path(points)}" fill="none" stroke="{color}" stroke-width="{width_attr}"'
            f' stroke-linejoin="round" stroke-linecap="round"{dash}/>'
        )
        parts.append(f'<circle cx="{points[-1][0]:.1f}" cy="{points[-1][1]:.1f}" r="3.2" fill="{color}"/>')
    parts.append("</svg>")
    return "".join(parts)


def svg_drawdown_chart(dates: List[str], values: List[float],
                       width: int = 920, height: int = 260) -> str:
    left, right, top, bottom = _chart_frame(width, height)
    plot_w, plot_h = width - left - right, height - top - bottom
    if not dates or not values:
        return '<p class="mini">暂无回撤数据。</p>'
    lo = min(min(values), 0.0)
    lo = lo * 1.12 if lo < 0 else -0.01
    hi = 0.0

    def x_at(index: int) -> float:
        if len(dates) == 1:
            return left + plot_w / 2
        return left + index / (len(dates) - 1) * plot_w

    def y_at(value: float) -> float:
        return _scale(value, lo, hi, top + plot_h, top)

    zero_y = y_at(0.0)
    points = [(x_at(index), y_at(value)) for index, value in enumerate(values)]
    area = _path(points) + f" L{points[-1][0]:.1f},{zero_y:.1f} L{points[0][0]:.1f},{zero_y:.1f} Z"
    worst_index = values.index(min(values))

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="组合回撤区间">']
    parts.append("<defs><linearGradient id=\"dd\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\">"
                 "<stop offset=\"0%\" stop-color=\"#b23a30\" stop-opacity=\".30\"/>"
                 "<stop offset=\"100%\" stop-color=\"#b23a30\" stop-opacity=\".04\"/>"
                 "</linearGradient></defs>")
    for step in range(5):
        frac = step / 4
        y = top + frac * plot_h
        value = hi - frac * (hi - lo)
        parts.append(f'<line class="gridline" x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end">{value * 100:.0f}%</text>')
    parts.append(f'<line class="baseline" x1="{left}" y1="{zero_y:.1f}" x2="{width - right}" y2="{zero_y:.1f}"/>')
    parts.append(f'<path d="{area}" fill="url(#dd)" stroke="none"/>')
    parts.append(f'<path d="{_path(points)}" fill="none" stroke="#b23a30" stroke-width="1.8" stroke-linejoin="round"/>')
    wx, wy = points[worst_index]
    parts.append(f'<circle cx="{wx:.1f}" cy="{wy:.1f}" r="3.6" fill="#8f2c22"/>')
    parts.append(f'<text x="{min(wx + 8, width - right - 90):.1f}" y="{max(wy - 8, top + 10):.1f}">'
                 f'最深 {values[worst_index] * 100:.1f}%</text>')
    for step in range(5):
        index = round(step * (len(dates) - 1) / 4)
        parts.append(f'<text x="{x_at(index):.1f}" y="{height - 8}" text-anchor="middle">{esc(dates[index][5:])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_weekly_bars(weeks: List[dict], width: int = 920, height: int = 280) -> str:
    left, right, top, bottom = _chart_frame(width, height)
    plot_w, plot_h = width - left - right, height - top - bottom
    if not weeks:
        return '<p class="mini">暂无周度收益数据。</p>'
    values = [item["return"] for item in weeks if item.get("return") is not None]
    values += [item["benchmark_return"] for item in weeks if item.get("benchmark_return") is not None]
    lo, hi = min(min(values), 0.0), max(max(values), 0.0)
    span = (hi - lo) or 0.01
    lo, hi = lo - span * 0.12, hi + span * 0.12

    def y_at(value: float) -> float:
        return _scale(value, lo, hi, top + plot_h, top)

    zero_y = y_at(0.0)
    group = plot_w / len(weeks)
    bar_w = max(min(group * 0.32, 26), 4)

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="近八周组合与基准收益">']
    for step in range(5):
        frac = step / 4
        y = top + frac * plot_h
        value = hi - frac * (hi - lo)
        parts.append(f'<line class="gridline" x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end">{value * 100:.1f}%</text>')
    parts.append(f'<line class="baseline" x1="{left}" y1="{zero_y:.1f}" x2="{width - right}" y2="{zero_y:.1f}"/>')
    for index, item in enumerate(weeks):
        center = left + group * (index + 0.5)
        for offset, key, color in ((-0.52, "return", "#0f6b63"), (0.52, "benchmark_return", "#b9b2a2")):
            value = item.get(key)
            if value is None:
                continue
            x = center + offset * bar_w - bar_w / 2
            y = y_at(value)
            height_bar = abs(zero_y - y)
            parts.append(
                f'<rect x="{x:.1f}" y="{min(y, zero_y):.1f}" width="{bar_w:.1f}" height="{max(height_bar, 0.8):.1f}"'
                f' rx="1.6" fill="{color}" opacity="{0.95 if key == "return" else 0.8}"/>'
            )
        parts.append(f'<text x="{center:.1f}" y="{height - 8}" text-anchor="middle">{esc(item["week_end"][5:])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def legend(items: List[tuple]) -> str:
    chips = "".join(
        f'<span><i class="swatch" style="background:{color}"></i>{esc(label)}</span>'
        for label, color in items
    )
    return f'<div class="legend">{chips}</div>'


def _kpi(label: str, value: str, sub: str, value_class: str = "") -> str:
    return (f'<div class="kpi"><div class="label">{esc(label)}</div>'
            f'<div class="value {value_class}">{value}</div><div class="sub">{esc(sub)}</div></div>')


def render_html(model: dict) -> str:
    meta = model["meta"]
    portfolio = model["portfolio"]
    pm = portfolio["metrics"]
    bench = model["benchmark"]["metrics"]
    products = model["products"]
    quality = model["quality"]

    kpis = "".join([
        _kpi("组合本周收益", fmt_pct(pm["week_return"]), f"{meta['week_start']} 起", tone(pm["week_return"])),
        _kpi("年初至今", fmt_pct(pm["ytd_return"]), "组合净值口径", tone(pm["ytd_return"])),
        _kpi("年化收益", fmt_pct(pm["annualized_return"]), "成立以来年化", tone(pm["annualized_return"])),
        _kpi("年化波动", fmt_pct(pm["annualized_volatility"], signed=False), "近一年日频年化", ""),
        _kpi("最大回撤", fmt_pct(pm["max_drawdown"]), f"{pm['drawdown_trough']} 见底", "down"),
        _kpi("夏普比率", fmt_ratio(pm["sharpe"]), f"近一年 · 无风险 {meta['risk_free_rate'] * 100:.2f}%", ""),
        _kpi("本周超额", fmt_pp(pm["excess_week"]), "组合减基准", tone(pm["excess_week"])),
        _kpi("跟踪误差", fmt_pct(pm["tracking_error"], signed=False), "近一年年化", ""),
        _kpi("信息比率", fmt_ratio(pm["information_ratio"]), "近一年超额/跟踪误差", ""),
        _kpi("正收益周占比", fmt_pct(pm["positive_week_ratio"], digits=1, signed=False), "近 8 周统计", ""),
    ])

    nav_series = dict(model["charts"]["nav"]["series"])
    nav_series["portfolio"] = nav_series.pop(portfolio["code"])
    nav_labels = [("组合", PALETTE["portfolio"])]
    nav_labels += [(item["code"], PALETTE.get(item["code"], "#7a6fae")) for item in products]
    nav_labels += [("基准", PALETTE["DEMO-BENCH-1"])]
    nav_chart = svg_line_chart(model["charts"]["nav"]["dates"], nav_series)

    weekly_rows = []
    for item in reversed(model["charts"]["weekly"]):
        benchmark_return = item.get("benchmark_return")
        relative = (item["return"] - benchmark_return
                    if item.get("return") is not None and benchmark_return is not None else None)
        weekly_rows.append(
            "<tr>"
            f"<td>{esc(item['week_start'])} ~ {esc(item['week_end'])}</td>"
            f"<td>{pct_span(item['return'])}</td>"
            f"<td>{pct_span(benchmark_return)}</td>"
            f"<td>{pp_span(relative)}</td>"
            "</tr>"
        )
    weekly_table = (
        '<div class="table-scroll"><table><thead><tr>'
        "<th>周区间</th><th>组合收益</th><th>基准收益</th><th>相对基准</th>"
        "</tr></thead><tbody>" + "".join(weekly_rows) + "</tbody></table></div>"
    )

    product_rows = []
    for item in products:
        metrics = item["metrics"]
        product_rows.append(
            "<tr>"
            f"<td><strong>{esc(item['name'])}</strong><div class=\"mini\">{esc(item['code'])} · {esc(item.get('strategy', ''))}</div></td>"
            f"<td>{fmt_pct(item['weight'], digits=2, signed=False)}</td>"
            f"<td>{pct_span(metrics['week_return'])}</td>"
            f"<td>{pct_span(metrics['ytd_return'])}</td>"
            f"<td>{fmt_pct(metrics['annualized_volatility'], signed=False)}</td>"
            f"<td>{pct_span(metrics['max_drawdown'])}</td>"
            f"<td>{pp_span(metrics['excess_week'])}</td>"
            "</tr>"
        )
    portfolio_row = (
        '<tr class="total">'
        f"<td><strong>{esc(portfolio['name'])}</strong><div class=\"mini\">{esc(portfolio['code'])} · 权重合成</div></td>"
        "<td>100.00%</td>"
        f"<td>{pct_span(pm['week_return'])}</td>"
        f"<td>{pct_span(pm['ytd_return'])}</td>"
        f"<td>{fmt_pct(pm['annualized_volatility'], signed=False)}</td>"
        f"<td>{pct_span(pm['max_drawdown'])}</td>"
        f"<td>{pp_span(pm['excess_week'])}</td>"
        "</tr>"
    )
    benchmark_row = (
        "<tr>"
        f"<td><strong>{esc(model['benchmark']['name'])}</strong><div class=\"mini\">{esc(model['benchmark']['code'])} · 对照基准</div></td>"
        "<td>—</td>"
        f"<td>{pct_span(bench['week_return'])}</td>"
        f"<td>{pct_span(bench['ytd_return'])}</td>"
        f"<td>{fmt_pct(bench['annualized_volatility'], signed=False)}</td>"
        f"<td>{pct_span(bench['max_drawdown'])}</td>"
        "<td>—</td>"
        "</tr>"
    )
    product_table = (
        '<div class="table-scroll"><table><thead><tr>'
        "<th>组合与产品</th><th>权重</th><th>本周收益</th><th>年初至今</th>"
        "<th>近一年波动</th><th>最大回撤</th><th>本周超额</th>"
        "</tr></thead><tbody>" + portfolio_row + "".join(product_rows) + benchmark_row + "</tbody></table></div>"
    )

    contribution_rows = []
    for item in portfolio["contribution"]:
        contribution_rows.append(
            "<tr>"
            f"<td>{esc(item['name'])}<div class=\"mini\">{esc(item['code'])}</div></td>"
            f"<td>{fmt_pct(item['weight'], signed=False)}</td>"
            f"<td>{pct_span(item['week_return'])}</td>"
            f"<td>{pp_span(item['contribution'])}</td>"
            "</tr>"
        )
    contribution_table = (
        '<div class="table-scroll"><table><thead><tr>'
        "<th>产品</th><th>组合权重</th><th>本周收益</th><th>收益贡献</th>"
        "</tr></thead><tbody>" + "".join(contribution_rows) + "</tbody></table></div>"
    )

    quality_rows = []
    for issue in quality["issues"]:
        quality_rows.append(
            "<tr>"
            f"<td><span class=\"pill {esc(issue['severity'])}\">{esc(issue['severity'])}</span></td>"
            f"<td>{esc(issue['code'])}</td>"
            f"<td>{esc(issue['message'])}</td>"
            "</tr>"
        )
    if not quality_rows:
        quality_rows.append('<tr><td colspan="3" class="mini">本期未发现需要处理的数据问题。</td></tr>')

    coverage_rows = []
    for item in quality["instruments"]:
        coverage_rows.append(
            "<tr>"
            f"<td>{esc(item['code'])}<div class=\"mini\">{esc(item['name'])}</div></td>"
            f"<td>{'基准' if item['kind'] == 'benchmark' else '产品'}</td>"
            f"<td>{item['observed_days']}</td>"
            f"<td>{item['filled_days']}</td>"
            f"<td>{item['coverage'] * 100:.1f}%</td>"
            f"<td>{esc(item['last_date'] or '—')}</td>"
            "</tr>"
        )

    bullets = "".join(f"<li>{esc(text)}</li>" for text in model["summary_bullets"])
    data_quality_summary = quality["summary"]

    summary_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">01</span><h2>本期概览</h2>
        <small>规则模板生成，仅描述数据</small></div>
      <div class="kpis">{kpis}</div>
      <div class="card" style="margin-top:16px">
        <h3>自动摘要</h3>
        <ul class="bullets">{bullets}</ul>
        <p class="note">以上文字由确定性的规则模板根据指标生成，作用是给 AI 摘要提供事实起点，不包含任何市场判断或收益预测。</p>
      </div>
    </section>"""

    nav_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">02</span><h2>净值走势</h2>
        <small>近 130 个交易日 · 起点归一为 100</small></div>
      <div class="card chart-card">
        {legend(nav_labels)}
        {nav_chart}
        <p class="note">对比维度为模拟净值归一化后的相对走势，不代表真实产品业绩。</p>
      </div>
    </section>"""

    drawdown_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">03</span><h2>回撤观察</h2>
        <small>组合 · 全部可用历史</small></div>
      <div class="card chart-card">
        {legend([("组合回撤", "#b23a30")])}
        {svg_drawdown_chart(model["charts"]["drawdown"]["dates"], model["charts"]["drawdown"]["values"])}
        <p class="note">回撤 = 当前净值 / 历史最高净值 − 1；图中标注的是全部可用历史内最深回撤。</p>
      </div>
    </section>"""

    weekly_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">04</span><h2>周度收益</h2>
        <small>近 8 周 · 组合与基准</small></div>
      <div class="card chart-card">
        {legend([("组合", "#0f6b63"), ("基准", "#b9b2a2")])}
        {svg_weekly_bars(model["charts"]["weekly"])}
      </div>
      <div class="card" style="margin-top:16px">{weekly_table}</div>
    </section>"""

    composition_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">05</span><h2>组合构成与表现</h2>
        <small>权重为示例配置，不做再平衡</small></div>
      <div class="two-col">
        <div class="card">{product_table}</div>
        <div class="stack">
          <div class="card">
            <h3>本周收益贡献</h3>
            {contribution_table}
            <p class="note">贡献 = 组合权重 × 产品本周收益，未考虑交易成本与现金拖累。</p>
          </div>
          <div class="card">
            <h3>指标口径</h3>
            <ul class="policy">
              <li>组合曲线按固定权重合成，基期归一，不做再平衡。</li>
              <li>年化收益按 252 个交易日折算；近一年波动为日收益样本标准差年化。</li>
              <li>周度收益以上一周最后一个有效交易日净值为基期。</li>
              <li>表中 pp 表示百分点（percentage points），而非相对变化百分比。</li>
              <li>夏普比率使用年化无风险利率 {meta['risk_free_rate'] * 100:.2f}%。</li>
              <li>最大回撤取报告截止日前全部可用历史。</li>
            </ul>
          </div>
        </div>
      </div>
    </section>"""

    quality_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">06</span><h2>数据质量与处理</h2>
        <small>错误 {data_quality_summary['error']} · 警告 {data_quality_summary['warning']} · 提示 {data_quality_summary['info']}</small></div>
      <div class="card">
        <div class="table-scroll">
          <table><thead><tr><th>级别</th><th>对象</th><th>处理说明</th></tr></thead>
          <tbody>{''.join(quality_rows)}</tbody></table>
        </div>
        <h3 style="margin-top:22px">清洗后覆盖率</h3>
        <div class="table-scroll">
          <table><thead><tr><th>对象</th><th>类型</th><th>有效观测</th><th>填充点数</th><th>覆盖率</th><th>最新日期</th></tr></thead>
          <tbody>{''.join(coverage_rows)}</tbody></table>
        </div>
        <ul class="policy">
          <li>重复日期保留最后一条记录，视为数据源修订。</li>
          <li>周末与配置中的示例休市日记录直接剔除，并计入质量事项。</li>
          <li>空值、零值与负值按无效观测剔除；缺口不超过 5 个交易日时用前值填充。</li>
          <li>超过 5 个交易日的连续缺口不做填充，相关区间按缺失处理并在报告中披露。</li>
          <li>原始文件由生成器主动注入异常，用于验证上述规则真实生效。</li>
        </ul>
      </div>
    </section>"""

    workflow_section = f"""
    <section>
      <div class="sec-head"><span class="sec-no">07</span><h2>MCP 与 AI 工作流</h2>
        <small>数据 → 服务 → 报告 → 解读</small></div>
      <div class="two-col">
        <div class="card">
          <div class="flow">
            <div class="flow-item"><span class="idx"></span><p><strong>生成模拟数据</strong><br/>
              <code>python -m generator.generate_demo_data</code> 输出 <code>output/data/raw_nav.csv</code>，并记录注入的异常清单。</p></div>
            <div class="flow-item"><span class="idx"></span><p><strong>清洗与校验</strong><br/>
              <code>core.data_quality.clean_all</code> 统一字段、排序、去重、填充缺口，产出结构化质量事项。</p></div>
            <div class="flow-item"><span class="idx"></span><p><strong>MCP 服务封装</strong><br/>
              <code>mcp_server/demo_portfolio_server.py</code> 暴露产品清单、净值序列、周度业绩、质量报告与报告生成五个工具。</p></div>
            <div class="flow-item"><span class="idx"></span><p><strong>AI 解读</strong><br/>
              模型按 <code>prompts/weekly_review_prompt.md</code> 读取工具结果，只允许基于返回数据撰写摘要，并标注模拟数据。</p></div>
            <div class="flow-item"><span class="idx"></span><p><strong>HTML 渲染</strong><br/>
              <code>report.build_weekly_report</code> 生成自包含报告，本页即该流程的输出。</p></div>
          </div>
        </div>
        <div class="card">
          <h3>提示词片段</h3>
          <pre><code>你是资产研究助手。请仅使用 MCP 工具返回的
模拟数据撰写周报摘要：
1. 先调用 get_weekly_performance 获取指标；
2. 再调用 get_data_quality_report 说明数据问题；
3. 不补充任何外部行情，不预测收益；
4. 每个结论后标注数据来源字段名；
5. 摘要开头注明“模拟数据，仅供技术演示”。</code></pre>
          <p class="note">完整的提示词、工具签名与复现命令见项目 README 与 prompts 目录。</p>
        </div>
      </div>
    </section>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<meta name="robots" content="noindex"/>
<meta name="description" content="模拟数据，仅供技术演示：通用资产组合周报生成器示例输出"/>
<title>[模拟数据] {esc(meta['portfolio_name'])} · 资产组合周报 {esc(meta['week_end'])}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div class="hero-grid">
      <div>
        <div class="eyebrow">Demo Asset Lab · 模拟数据演示项目</div>
        <h1>{esc(meta['portfolio_name'])}<br/>资产组合周报</h1>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
          <span class="badge tag-sim">SIMULATED DATA</span>
          <span class="badge">MCP + AI 工作流</span>
          <span class="badge">{esc(meta['portfolio_code'])}</span>
        </div>
      </div>
      <div class="hero-meta">
        <div><span>报告期</span><b>{esc(meta['week_start'])} ~ {esc(meta['week_end'])}</b></div>
        <div><span>数据截止</span><b>{esc(meta['week_end'])}</b></div>
        <div><span>生成日期</span><b>{esc(meta['generated_at'])}</b></div>
        <div><span>数据版本</span><b>seed {esc(meta.get('seed', '—'))}</b></div>
      </div>
    </div>
    <div class="demo-note">
      <span aria-hidden="true">◆</span>
      <div><strong>模拟数据，仅供技术演示。</strong>本报告中的产品名称、净值、基准与组合权重均由程序生成，
      与任何真实机构、产品或市场数据无关，不构成投资建议或收益承诺。</div>
    </div>
  </header>

  {summary_section}
  {nav_section}
  {drawdown_section}
  {weekly_section}
  {composition_section}
  {quality_section}
  {workflow_section}

  <footer>
    <div>由 demo-portfolio-weekly 生成 · 数据文件 output/data/raw_nav.csv · 报告模型 core/analytics.py</div>
    <div class="stamp">模拟数据 · 仅供技术演示</div>
  </footer>
</div>
</body>
</html>
"""


def build_report(config_path: Path = DEFAULT_CONFIG, raw_path: Path = DEFAULT_RAW,
                 output_dir: Path = DEFAULT_OUTPUT, week_ending: Optional[str] = None) -> dict:
    with open(config_path, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    if not raw_path.exists():
        raise FileNotFoundError(f"未找到模拟数据文件 {raw_path}，请先运行 generator.generate_demo_data")

    raw_rows = data_quality.read_raw_rows(raw_path)
    cleaned = data_quality.clean_all(raw_rows, config)
    model = build_report_model(config, cleaned, week_ending)
    model["meta"]["seed"] = config.get("generator", {}).get("seed", "—")

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"portfolio_weekly_{model['meta']['week_end']}"
    html_path = output_dir / f"{stem}.html"
    html_path.write_text(render_html(model), encoding="utf-8")

    serializable = {key: value for key, value in model.items() if key != "series"}
    json_path = output_dir.parent / "data" / f"{stem}_summary.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(serializable, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    return {"html_path": html_path, "json_path": json_path, "model": model}


def main():
    parser = argparse.ArgumentParser(description="生成模拟资产组合周报")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--week-ending", default=None, help="报告截止日，默认使用数据最新交易日")
    args = parser.parse_args()

    result = build_report(args.config, args.raw, args.output, args.week_ending)
    model = result["model"]
    print(f"报告已生成：{result['html_path']}")
    print(f"摘要数据：{result['json_path']}")
    print(f"报告期：{model['meta']['week_start']} ~ {model['meta']['week_end']}")
    for bullet in model["summary_bullets"]:
        print(f" - {bullet}")


if __name__ == "__main__":
    main()
