import json
import tempfile
import unittest
from pathlib import Path

from core import data_quality
from core.analytics import build_report_model
from generator.generate_demo_data import write_dataset
from report.build_weekly_report import build_report

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "demo_universe.json"


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.temp.name)
        with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
            self.config = json.load(handle)
        dataset = write_dataset(self.config, self.tmp_path / "data")
        self.raw_path = dataset["raw_path"]
        self.manifest = dataset["manifest"]

    def tearDown(self):
        self.temp.cleanup()

    def test_generated_manifest_records_injected_anomalies(self):
        kinds = {item["type"] for item in self.manifest["injected_anomalies"]}
        self.assertIn("重复日期 + 斜杠日期格式", kinds)
        self.assertIn("缺失交易日", kinds)
        self.assertIn("非交易日记录", kinds)
        self.assertTrue(self.raw_path.exists())

    def test_quality_pipeline_detects_each_injected_anomaly(self):
        rows = data_quality.read_raw_rows(self.raw_path)
        cleaned = data_quality.clean_all(rows, self.config)
        messages = " | ".join(
            f"{issue.code}:{issue.message}"
            for item in cleaned.values() for issue in item.issues
        )
        self.assertIn("重复日期", messages)
        self.assertIn("非交易日", messages)
        self.assertIn("前值填充", messages)
        self.assertIn("连续 3 个交易日以上净值不变", messages)
        self.assertIn("净值缺失或非正数", messages)
        self.assertIn("乱序", messages)
        self.assertGreater(cleaned["DEMO-FUND-B"].coverage, 0.99)

    def test_report_model_uses_requested_week(self):
        rows = data_quality.read_raw_rows(self.raw_path)
        cleaned = data_quality.clean_all(rows, self.config)
        model = build_report_model(self.config, cleaned, "2026-12-25")
        self.assertEqual(model["meta"]["week_start"], "2026-12-21")
        self.assertEqual(model["meta"]["week_end"], "2026-12-25")
        self.assertIsNotNone(model["portfolio"]["metrics"]["week_return"])
        self.assertEqual(len(model["charts"]["weekly"]), 8)
        self.assertGreater(len(model["charts"]["nav"]["dates"]), 100)
        self.assertGreaterEqual(model["quality"]["summary"]["error"], 1)

    def test_html_report_is_self_contained_and_labeled(self):
        result = build_report(CONFIG_PATH, self.raw_path, self.tmp_path / "reports", "2026-12-25")
        html = result["html_path"].read_text(encoding="utf-8")
        self.assertIn("模拟数据，仅供技术演示", html)
        self.assertIn("[模拟数据]", html)
        self.assertIn("示例组合一号", html)
        self.assertIn("DEMO-FUND-A", html)
        self.assertIn("2026-12-25", html)
        self.assertNotIn("NaN", html)
        self.assertNotIn(str(self.tmp_path), html)
        self.assertNotIn(str(ROOT), html)
        self.assertIn("<svg", html)
        self.assertNotRegex(html, r"<script[^>]+src=")
        self.assertNotRegex(html, r"<link[^>]+href=")

        summary_path = result["json_path"]
        self.assertTrue(summary_path.exists())
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(summary["meta"]["week_end"], "2026-12-25")
        self.assertNotIn("series", summary)

    def test_report_week_without_data_raises(self):
        with self.assertRaises(ValueError):
            build_report(CONFIG_PATH, self.raw_path, self.tmp_path / "reports", "2024-01-05")


if __name__ == "__main__":
    unittest.main()
