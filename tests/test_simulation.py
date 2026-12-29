import unittest

from analysis.simulate_methods import render_markdown, run_validation


class SimulationSmokeTests(unittest.TestCase):
    """Fast checks that the method validation runs and is reproducible.

    The full run with 10,000 replications is a separate command; see
    docs/method_validation.md. These tests do not assert the statistical
    acceptance bounds, which need the full number of replications.
    """

    @classmethod
    def setUpClass(cls):
        cls.result = run_validation(replications=200, seed=7)

    def test_same_seed_gives_same_numbers(self):
        again = run_validation(replications=200, seed=7)
        self.assertEqual(self.result["scenarios"], again["scenarios"])

    def test_different_seed_gives_different_draws(self):
        other = run_validation(replications=200, seed=8)
        self.assertNotEqual(self.result["scenarios"], other["scenarios"])

    def test_every_prespecified_check_is_reported(self):
        names = [check["check"] for check in self.result["checks"]]
        self.assertEqual(len(names), 13)
        self.assertIn("near_switch_threshold: both methods are used", names)

    def test_small_groups_mostly_use_the_exact_method(self):
        run = next(r for r in self.result["scenarios"] if r["scenario"] == "small_groups_null")
        self.assertGreater(run["method_share"].get("fisher_exact_newcombe", 0.0), 0.9)

    def test_usual_groups_use_the_pooled_z_test(self):
        run = next(r for r in self.result["scenarios"] if r["scenario"] == "common_event_null")
        self.assertEqual(run["method_share"], {"pooled_z_wald": 1.0})

    def test_report_says_it_is_not_an_experiment_result(self):
        text = render_markdown(self.result)
        self.assertIn("It is not an experiment result", text)
        self.assertIn("Monte Carlo", text)


if __name__ == "__main__":
    unittest.main()
