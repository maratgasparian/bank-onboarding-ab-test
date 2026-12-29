import json
import tempfile
import unittest
from pathlib import Path

from analysis.plot_results import ChartInputError, main, render_svg


def effect(low, mid, high):
    return {"ci_low": low, "absolute_effect": mid, "ci_high": high}


class PlotResultsTest(unittest.TestCase):
    def test_draws_primary_and_guardrails_from_result(self):
        result = {
            "status": "ok",
            "alpha": 0.05,
            "data_source_label": "real",
            "primary": effect(-0.02, 0.01, 0.04),
            "guardrails": {"onboarding_error": effect(-0.01, 0.0, 0.01)},
            "decision": {"practical_significance_threshold": 0.02},
        }
        svg = render_svg(result)
        self.assertIn("<svg", svg)
        self.assertIn("Data source: real", svg)
        self.assertIn("+1.0 [-2.0; +4.0]", svg)
        self.assertIn("Onboarding error rate", svg)
        self.assertIn("practical threshold", svg)

    def test_incomplete_result_stops_with_clear_error(self):
        with self.assertRaises(ChartInputError):
            render_svg({"status": "incomplete", "primary": None, "guardrails": {}})

    def test_cli_returns_error_code_for_incomplete_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "analysis.json"
            path.write_text(json.dumps({"status": "incomplete"}), encoding="utf-8")
            code = main(["--result", str(path), "--output", str(Path(tmp) / "chart.svg")])
            self.assertEqual(code, 2)
            self.assertFalse((Path(tmp) / "chart.svg").exists())


if __name__ == "__main__":
    unittest.main()
