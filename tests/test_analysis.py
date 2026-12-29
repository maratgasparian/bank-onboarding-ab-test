import json
import tempfile
import unittest
from pathlib import Path

from analysis.analyze import (
    AnalysisInputError,
    _fisher_exact_two_sided,
    _newcombe_interval,
    _normal_ppf,
    _proportion_difference,
    analyze,
    analyze_directory,
    main,
    render_markdown,
)


def config(**overrides):
    base = {
        "experiment_id": "bank_onboarding_v1",
        "variants": ["control", "treatment"],
        "planned_allocation": {"control": 0.5, "treatment": 0.5},
        "activation_window_hours": 24,
        "retention_window_hours": 24,
        "data_as_of": "2026-01-05T00:00:00Z",
        "activation_events": ["card_activation_click", "card_delivery_click"],
        "onboarding_error_events": ["onboarding_error"],
        "retention_events": ["return_meaningful_action"],
        "onboarding_complete_events": ["onboarding_complete"],
        "successful_activation_events": ["card_activation_success"],
        "srm_alpha": 0.001,
        "data_source_label": "synthetic",
    }
    base.update(overrides)
    return base


def frames():
    import pandas as pd

    users = pd.DataFrame(
        {
            "user_id": ["u1", "u2", "u3", "u4", "u5", "u6"],
            "registered_at": ["2026-01-01T00:00:00Z"] * 6,
            "is_first_registration": ["true", "true", "false", "true", "true", "true"],
        }
    )
    assignments = pd.DataFrame(
        {
            "experiment_id": ["bank_onboarding_v1"] * 6,
            "user_id": ["u1", "u2", "u3", "u4", "u5", "u6"],
            "variant": ["control", "control", "control", "treatment", "treatment", "treatment"],
            "assigned_at": ["2026-01-01T00:00:00Z"] * 6,
        }
    )
    events = pd.DataFrame(
        {
            "event_id": ["e1", "e2", "e3", "e4", "e5"],
            "user_id": ["u1", "u4", "u4", "u5", "u6"],
            "event_name": [
                "card_activation_click",
                "card_delivery_click",
                "card_activation_click",
                "card_activation_click",
                "return_meaningful_action",
            ],
            "event_ts": [
                "2026-01-01T02:00:00Z",
                "2026-01-01T03:00:00Z",
                "2026-01-01T04:00:00Z",
                "2026-01-01T05:00:00Z",
                "2026-01-02T02:00:00Z",
            ],
        }
    )
    return users, assignments, events


class AnalysisTests(unittest.TestCase):
    def test_user_level_itt_and_repeated_events(self):
        users, assignments, events = frames()
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["n_control"], 2)
        self.assertEqual(result["n_treatment"], 3)
        self.assertEqual(result["primary"]["success_control"], 1)
        self.assertEqual(result["primary"]["success_treatment"], 2)
        self.assertAlmostEqual(result["primary"]["absolute_effect"], 2 / 3 - 1 / 2)
        self.assertEqual(result["guardrails"]["early_retention"]["success_treatment"], 1)
        self.assertEqual(result["decision"]["outcome"], "threshold_not_set")

    def test_false_first_registration_is_excluded(self):
        users, assignments, events = frames()
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["n_control"] + result["n_treatment"], 5)

    def test_incomplete_window_does_not_compute_effect(self):
        users, assignments, events = frames()
        result = analyze(users, assignments, events, config(data_as_of="2026-01-01T12:00:00Z"))
        self.assertEqual(result["status"], "incomplete")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["open_windows"], 5)

    def test_missing_activation_events_stop_the_run(self):
        users, assignments, events = frames()
        events = events.copy()
        events["event_name"] = "unrelated_event"
        with self.assertRaises(AnalysisInputError):
            analyze(users, assignments, events, config())

    def test_missing_error_events_are_zero_not_an_error(self):
        users, assignments, events = frames()
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["guardrails"]["onboarding_error"]["success_control"], 0)
        self.assertEqual(result["guardrails"]["onboarding_error"]["success_treatment"], 0)

    def test_retention_starts_after_activation_window(self):
        users, assignments, events = frames()
        events = events.copy()
        events.loc[events["event_id"] == "e5", "event_ts"] = "2026-01-02T00:00:00Z"
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["guardrails"]["early_retention"]["success_treatment"], 0)

    def test_other_variant_and_event_names_come_from_config(self):
        import pandas as pd

        users = pd.DataFrame(
            {
                "user_id": ["a", "b", "c", "d", "e"],
                "registered_at": ["2026-03-01T00:00:00+01:00"] * 5,
            }
        )
        assignments = pd.DataFrame(
            {
                "experiment_id": ["other_exp"] * 5,
                "user_id": ["a", "b", "c", "d", "e"],
                "variant": ["A", "A", "B", "B", "B"],
                "assigned_at": ["2026-03-01T00:00:00+01:00"] * 5,
            }
        )
        events = pd.DataFrame(
            {
                "event_id": ["1", "2"],
                "user_id": ["a", "c"],
                "event_name": ["bank_click", "bank_click"],
                "event_ts": ["2026-03-01T01:00:00+01:00", "2026-03-01T02:00:00+01:00"],
            }
        )
        cfg = config(
            experiment_id="other_exp",
            variants=["A", "B"],
            control_variant="A",
            treatment_variant="B",
            planned_allocation={"A": 0.4, "B": 0.6},
            activation_events=["bank_click"],
            retention_events=[],
            onboarding_error_events=[],
            successful_activation_events=[],
            data_as_of="2026-03-04T00:00:00+01:00",
        )
        result = analyze(users, assignments, events, cfg)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["n_control"], 2)
        self.assertEqual(result["n_treatment"], 3)
        self.assertEqual(result["guardrails"]["early_retention"]["status"], "not_computed")

    def test_empty_windows_in_example_config_are_rejected(self):
        users, assignments, events = frames()
        example = json.loads(Path("config/experiment.example.json").read_text(encoding="utf-8"))
        with self.assertRaises(AnalysisInputError):
            analyze(users, assignments, events, example)

    def test_directory_input_uses_the_contract(self):
        users, assignments, events = frames()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            users.to_csv(root / "users.csv", index=False)
            assignments.to_csv(root / "experiment_assignments.csv", index=False)
            events.to_csv(root / "events.csv", index=False)
            result = analyze_directory(root, config())
            self.assertEqual(result["status"], "ok")
            output = root / "result.json"
            config_path = root / "config.json"
            config_path.write_text(json.dumps(config()), encoding="utf-8")
            code = main(
                [
                    "--input",
                    str(root),
                    "--config",
                    str(config_path),
                    "--output",
                    str(output),
                ]
            )
            self.assertEqual(code, 0)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["primary"]["success_treatment"], 2)

    def test_srm_marks_result_invalid(self):
        import pandas as pd

        users = pd.DataFrame(
            {
                "user_id": [f"u{i}" for i in range(40)],
                "registered_at": ["2026-01-01T00:00:00Z"] * 40,
            }
        )
        assignments = pd.DataFrame(
            {
                "experiment_id": ["bank_onboarding_v1"] * 40,
                "user_id": [f"u{i}" for i in range(40)],
                "variant": ["control"] * 36 + ["treatment"] * 4,
                "assigned_at": ["2026-01-01T00:00:00Z"] * 40,
            }
        )
        events = pd.DataFrame(
            {
                "event_id": ["e1"],
                "user_id": ["u0"],
                "event_name": ["card_activation_click"],
                "event_ts": ["2026-01-01T01:00:00Z"],
            }
        )
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["status"], "invalid")
        self.assertIsNone(result["primary"])

    def test_short_true_flags_match_validation(self):
        users, assignments, events = frames()
        users = users.copy()
        users["is_first_registration"] = ["t", "y", "f", "true", "yes", "1"]
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["n_control"] + result["n_treatment"], 5)

    def test_unknown_first_registration_is_an_input_error(self):
        users, assignments, events = frames()
        users = users.copy()
        users.loc[0, "is_first_registration"] = "maybe"
        with self.assertRaises(AnalysisInputError) as ctx:
            analyze(users, assignments, events, config())
        self.assertIn("not boolean", str(ctx.exception))

    def test_separate_files_use_the_same_contract_checks(self):
        users, assignments, events = frames()
        events = events.copy()
        events.loc[1, "event_id"] = events.loc[0, "event_id"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            users_path = root / "users.csv"
            assignments_path = root / "experiment_assignments.csv"
            events_path = root / "events.csv"
            users.to_csv(users_path, index=False)
            assignments.to_csv(assignments_path, index=False)
            events.to_csv(events_path, index=False)
            config_path = root / "config.json"
            config_path.write_text(json.dumps(config()), encoding="utf-8")
            output = root / "result.json"
            code = main(
                [
                    "--users",
                    str(users_path),
                    "--assignments",
                    str(assignments_path),
                    "--events",
                    str(events_path),
                    "--config",
                    str(config_path),
                    "--output",
                    str(output),
                ]
            )
            self.assertEqual(code, 2)
            self.assertFalse(output.exists())


    def test_unregistered_planned_sample_does_not_block_demo(self):
        users, assignments, events = frames()
        result = analyze(users, assignments, events, config())
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["planned_sample_registered"])
        self.assertIsNotNone(result["primary"])
        self.assertEqual(result["primary"]["role"], "exploratory")
        self.assertIn("Role: `exploratory`", render_markdown(result))

    def test_exploratory_result_never_gets_rollout_recommendation(self):
        users, assignments, events = frames()
        result = analyze(
            users, assignments, events, config(practical_significance_threshold=0.0)
        )
        self.assertEqual(result["primary"]["role"], "exploratory")
        self.assertIn(
            result["decision"]["outcome"], {"exploratory_only", "negative"}
        )

    def test_planned_sample_not_reached_is_incomplete(self):
        users, assignments, events = frames()
        result = analyze(
            users,
            assignments,
            events,
            config(planned_n_control=10, planned_n_treatment=10),
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["planned_sample_reached"])
        self.assertIsNone(result["primary"])
        self.assertEqual(result["decision"]["outcome"], "incomplete")

    def test_planned_sample_reached_keeps_confirmatory_result(self):
        users, assignments, events = frames()
        result = analyze(
            users,
            assignments,
            events,
            config(planned_n_control=2, planned_n_treatment=3),
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["planned_sample_reached"])
        self.assertIsNotNone(result["primary"])
        self.assertEqual(result["primary"]["role"], "confirmatory")
        self.assertIn("Role: `confirmatory`", render_markdown(result))

    def test_one_planned_group_size_is_an_error(self):
        users, assignments, events = frames()
        with self.assertRaises(AnalysisInputError):
            analyze(users, assignments, events, config(planned_n_control=2))


class ProportionMethodTests(unittest.TestCase):
    """Reference values come from published examples, not from this code."""

    def test_fisher_matches_tea_tasting_example(self):
        # Fisher's lady tasting tea, 3 of 4 vs 1 of 4: two-sided p = 34/70.
        self.assertAlmostEqual(_fisher_exact_two_sided(3, 4, 1, 4), 34 / 70, places=10)

    def test_newcombe_matches_published_example(self):
        # Newcombe (1998), Statistics in Medicine 17:873-890, 56/70 vs 48/80,
        # hybrid score interval 0.0524 to 0.3339.
        low, high = _newcombe_interval(56, 70, 48, 80, _normal_ppf(0.975))
        self.assertAlmostEqual(low, 0.0524, places=4)
        self.assertAlmostEqual(high, 0.3339, places=4)

    def test_all_vs_none_in_small_groups_is_not_significant(self):
        result = _proportion_difference(3, 3, 0, 3, 0.05)
        self.assertEqual(result["method"], "fisher_exact_newcombe")
        self.assertAlmostEqual(result["p_value"], 0.1, places=10)
        self.assertFalse(result["significant"])
        self.assertLess(result["ci_low"], result["ci_high"])

    def test_report_flags_interval_and_test_disagreement(self):
        from analysis.analyze import _metric_lines

        text = "\n".join(_metric_lines("Primary", _proportion_difference(3, 3, 0, 3, 0.05)))
        self.assertIn("The interval and the test disagree here", text)
        usual = "\n".join(_metric_lines("Primary", _proportion_difference(720, 2028, 626, 1972, 0.05)))
        self.assertNotIn("disagree", usual)

    def test_zero_successes_in_both_groups(self):
        result = _proportion_difference(0, 100, 0, 100, 0.05)
        self.assertEqual(result["method"], "fisher_exact_newcombe")
        self.assertEqual(result["p_value"], 1.0)
        self.assertLess(result["ci_low"], 0.0)
        self.assertGreater(result["ci_high"], 0.0)

    def test_all_successes_in_both_groups(self):
        result = _proportion_difference(100, 100, 100, 100, 0.05)
        self.assertEqual(result["method"], "fisher_exact_newcombe")
        self.assertEqual(result["p_value"], 1.0)
        self.assertLess(result["ci_low"], 0.0)
        self.assertGreater(result["ci_high"], 0.0)

    def test_zero_standard_error_with_large_groups_uses_exact_method(self):
        result = _proportion_difference(50, 50, 0, 50, 0.05)
        self.assertEqual(result["method"], "fisher_exact_newcombe")
        self.assertTrue(result["significant"])
        self.assertLess(result["ci_low"], 1.0)

    def test_usual_group_sizes_use_pooled_z_equal_to_chi_square(self):
        import math

        result = _proportion_difference(56, 70, 48, 80, 0.05)
        self.assertEqual(result["method"], "pooled_z_wald")
        # Independent Pearson chi-square on the same 2x2 table.
        observed = [[56, 14], [48, 32]]
        rows = [70, 80]
        cols = [104, 46]
        total = 150
        chi_square = sum(
            (observed[i][j] - rows[i] * cols[j] / total) ** 2 / (rows[i] * cols[j] / total)
            for i in range(2)
            for j in range(2)
        )
        self.assertAlmostEqual(result["z"] ** 2, chi_square, places=10)
        self.assertAlmostEqual(
            result["p_value"], math.erfc(math.sqrt(chi_square / 2)), places=12
        )
        diff = 56 / 70 - 48 / 80
        se = math.sqrt(0.8 * 0.2 / 70 + 0.6 * 0.4 / 80)
        self.assertAlmostEqual(result["ci_low"], diff - _normal_ppf(0.975) * se, places=12)

    def test_small_count_threshold_comes_from_config(self):
        self.assertEqual(
            _proportion_difference(56, 70, 48, 80, 0.05, 25.0)["method"],
            "fisher_exact_newcombe",
        )


if __name__ == "__main__":
    unittest.main()
