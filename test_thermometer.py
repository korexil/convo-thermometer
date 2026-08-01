import tempfile
import unittest
from pathlib import Path

from thermometer.analyze import report


class ReportContractTest(unittest.TestCase):
    def test_empty_directory_returns_a_readable_report(self):
        with tempfile.TemporaryDirectory() as directory:
            output = report(Path(directory))

        self.assertIn("未找到可分析的消息", output)

    def test_sample_logs_keep_the_public_report_contract(self):
        output = report(Path("examples/sample-logs"))

        self.assertIn("共 184 条消息", output)
        self.assertIn("2026-01-04 消息量 ↓", output)


if __name__ == "__main__":
    unittest.main()
