"""Regression tests for the documented financial ratios CLI."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[7]
    / "skills"
    / "financial-report-analyzer"
    / "scripts"
    / "calculate_ratios.py"
)


def reject_non_json_constant(value):
    raise ValueError(f"Unexpected JSON number: {value}")


def run_ratios(report):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), json.dumps(report)],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return json.loads(result.stdout, parse_constant=reject_non_json_constant)


class TestFinancialRatioCli(unittest.TestCase):
    def test_non_finite_input_is_not_a_reported_number(self):
        for value in ("NaN", "Infinity", "-inf"):
            with self.subTest(value=value):
                result = run_ratios(
                    {
                        "revenue": value,
                        "prev_revenue": 50,
                        "total_assets": 100,
                        "total_liabilities": value,
                    }
                )
                self.assertEqual(result["REVENUE"], "N/A")
                self.assertEqual(result["REVENUE_GROWTH"], "N/A")
                self.assertEqual(result["REVENUE_GROWTH_CLASS"], "")
                self.assertIsNone(result["FINANCIAL_METRICS"]["debt_ratio"]["value"])

    def test_real_zero_and_finite_ratios_are_preserved(self):
        result = run_ratios(
            {
                "revenue": 100,
                "prev_revenue": 50,
                "net_profit": 0,
                "prev_net_profit": 20,
                "total_assets": 100,
                "total_liabilities": 25,
            }
        )
        self.assertEqual(result["REVENUE_GROWTH"], "+100.0%")
        self.assertEqual(result["NET_PROFIT"], "0.00元")
        self.assertEqual(result["NET_PROFIT_GROWTH"], "-100.0%")
        self.assertEqual(result["FINANCIAL_METRICS"]["debt_ratio"]["value"], 0.25)


if __name__ == "__main__":
    unittest.main()
