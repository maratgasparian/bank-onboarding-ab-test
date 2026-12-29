import json
import math
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sample_size import SampleSizeError, sample_size_two_proportions


def base_config(**overrides):
    config = {
        "baseline_rate": 0.20,
        "mde": 0.05,
        "alpha": 0.05,
        "power": 0.80,
        "test_direction": "two-sided",
        "planned_allocation": {"control": 0.5, "treatment": 0.5},
    }
    config.update(overrides)
    return config


class SampleSizeTests(unittest.TestCase):
    def test_missing_baseline_stops(self):
        config = base_config()
        config["baseline_rate"] = None
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(config)

    def test_missing_mde_stops(self):
        config = base_config()
        del config["mde"]
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(config)

    def test_equal_allocation_is_symmetric(self):
        result = sample_size_two_proportions(base_config())
        self.assertEqual(result["n_control"], result["n_treatment"])
        self.assertEqual(result["n_total"], result["n_control"] + result["n_treatment"])
        self.assertGreater(result["n_control"], 0)

    def test_negative_mde_is_rejected(self):
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(base_config(mde=-0.05))

    def test_zero_mde_is_rejected(self):
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(base_config(mde=0))

    def test_treatment_rate_at_boundary_is_rejected(self):
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(base_config(baseline_rate=0.95, mde=0.05))

    def test_smaller_mde_needs_more_users(self):
        large = sample_size_two_proportions(base_config(mde=0.05))
        small = sample_size_two_proportions(base_config(mde=0.02))
        self.assertGreater(small["n_total"], large["n_total"])

    def test_unequal_allocation_changes_group_sizes(self):
        result = sample_size_two_proportions(
            base_config(planned_allocation={"control": 0.7, "treatment": 0.3})
        )
        self.assertNotEqual(result["n_control"], result["n_treatment"])
        self.assertTrue(math.isclose(result["allocation_ratio_treatment_to_control"], 0.3 / 0.7))

    def test_renamed_variants_use_allocation_by_variant_name(self):
        result = sample_size_two_proportions(
            base_config(
                variants=["current_flow", "simple_flow"],
                control_variant="current_flow",
                treatment_variant="simple_flow",
                planned_allocation={"current_flow": 0.7, "simple_flow": 0.3},
            )
        )
        self.assertTrue(math.isclose(result["allocation_ratio_treatment_to_control"], 0.3 / 0.7))


    def test_one_sided_direction_is_rejected(self):
        with self.assertRaises(SampleSizeError):
            sample_size_two_proportions(base_config(test_direction="one-sided"))


if __name__ == "__main__":
    unittest.main()
