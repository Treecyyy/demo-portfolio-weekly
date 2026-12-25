"""MCP 客户端示例：以标准输入输出方式连接演示服务并完成一次报告生成。"""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

SERVER = ROOT / "mcp_server" / "demo_portfolio_server.py"


async def run() -> None:
    transport = PythonStdioTransport(script_path=str(SERVER), cwd=str(ROOT))
    async with Client(transport) as client:
        tools = await client.list_tools()
        print("可用工具：")
        for tool in tools:
            print(f" - {tool.name}: {(tool.description or '').splitlines()[0]}")

        instruments = await client.call_tool("list_demo_instruments", {})
        data = instruments.data or {}
        print("\n模拟标的：")
        print(f" 组合：{data['portfolio']['name']} ({data['portfolio']['code']})")
        for product in data["products"]:
            print(f"  - {product['code']} {product['name']} 权重 {product['weight']:.0%}")
        print(f" 基准：{data['benchmark']['name']}")
        print(f" 数据区间：{data['data_range']['start']} ~ {data['data_range']['last_available']}")

        weekly = await client.call_tool("get_weekly_performance", {"week_ending": ""})
        performance = weekly.data or {}
        print(f"\n周度业绩（{performance['week']}）：")
        portfolio_metrics = performance["portfolio"]["metrics"]
        print(f" 组合本周收益：{portfolio_metrics['week_return'] * 100:+.2f}%")
        print(f" 组合年初至今：{portfolio_metrics['ytd_return'] * 100:+.2f}%")
        print(f" 年化波动：{portfolio_metrics['annualized_volatility'] * 100:.2f}%")
        print(f" 最大回撤：{portfolio_metrics['max_drawdown'] * 100:.2f}%")
        print(" 自动摘要：")
        for bullet in performance["auto_summary"]:
            print(f"  - {bullet}")

        quality = await client.call_tool("get_data_quality_report", {})
        summary = (quality.data or {})["summary"]
        print(f"\n数据质量：错误 {summary['error']}，警告 {summary['warning']}，提示 {summary['info']}")

        report = await client.call_tool("generate_weekly_report", {"week_ending": ""})
        print(f"\n报告已生成：{(report.data or {})['html_path']}")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
