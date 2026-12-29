"""Sample-size calculation for the two-proportion primary metric.

Inputs come from the planning config. Missing baseline or MDE is an error,
not a value inferred from the dataset.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist


class SampleSizeError(ValueError):
    """Raised when planning inputs are missing or invalid."""


def _require_number(config: dict, key: str) -> float:
    if key not in config or config[key] is None:
        raise SampleSizeError(
            f"Planning input '{key}' is missing. "
            "Set it in the config before calculating the sample size. "
            "Do not take it from the synthetic dataset."
        )
    value = config[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SampleSizeError(f"Planning input '{key}' must be a number.")
    return float(value)



def _variant_roles(config: dict, allocation: dict) -> tuple[str, str]:
    """Map allocation keys to control and treatment.

    Allocation keys are the variant names from the config, as in the data contract.
    """
    variants = config.get("variants")
    if variants is None:
        if set(allocation) == {"control", "treatment"}:
            return "control", "treatment"
        raise SampleSizeError(
            "Set variants, and set control_variant and treatment_variant when the labels are not control and treatment."
        )
    if not isinstance(variants, list) or len(variants) != 2 or len(set(variants)) != 2:
        raise SampleSizeError("variants must list exactly two distinct variant names.")
    if set(allocation) != set(variants):
        raise SampleSizeError("planned_allocation must contain exactly the variants listed in variants.")
    control = config.get("control_variant")
    treatment = config.get("treatment_variant")
    if control is None and treatment is None:
        if "control" in variants and "treatment" in variants:
            return "control", "treatment"
        raise SampleSizeError(
            "Could not tell which variant is control. "
            "Set control_variant and treatment_variant when the labels are not control and treatment."
        )
    if control is None or treatment is None:
        raise SampleSizeError("Set both control_variant and treatment_variant, or neither.")
    if control not in variants or treatment not in variants or control == treatment:
        raise SampleSizeError("control_variant and treatment_variant must be the two configured variants.")
    return str(control), str(treatment)


def sample_size_two_proportions(config: dict) -> dict:
    """Return planned group sizes for the two-sided two-proportion test."""
    baseline = _require_number(config, "baseline_rate")
    mde = _require_number(config, "mde")
    alpha = _require_number(config, "alpha")
    power = _require_number(config, "power")

    if not 0 < baseline < 1:
        raise SampleSizeError("baseline_rate must be between 0 and 1, exclusive.")
    if mde <= 0:
        raise SampleSizeError(
            "mde must be a positive absolute difference in proportions. "
            "It is the smallest increase over baseline_rate the experiment is planned to detect; "
            "the test itself stays two-sided."
        )
    treatment_rate = baseline + mde
    if not 0 < treatment_rate < 1:
        raise SampleSizeError("baseline_rate + mde must stay between 0 and 1, exclusive.")
    if not 0 < alpha < 1:
        raise SampleSizeError("alpha must be between 0 and 1, exclusive.")
    if not 0 < power < 1:
        raise SampleSizeError("power must be between 0 and 1, exclusive.")

    direction = config.get("test_direction", "two-sided")
    if direction != "two-sided":
        raise SampleSizeError(
            "The experiment design is two-sided. test_direction must be 'two-sided' or omitted."
        )

    allocation = config.get("planned_allocation")
    if not isinstance(allocation, dict):
        raise SampleSizeError("planned_allocation must be an object with one share per variant.")
    control_name, treatment_name = _variant_roles(config, allocation)
    try:
        control_share = float(allocation[control_name])
        treatment_share = float(allocation[treatment_name])
    except (KeyError, TypeError, ValueError) as exc:
        raise SampleSizeError(
            "planned_allocation must contain a numeric share for each configured variant."
        ) from exc
    if control_share <= 0 or treatment_share <= 0:
        raise SampleSizeError("planned_allocation shares must be positive.")
    if not math.isclose(control_share + treatment_share, 1.0, rel_tol=0, abs_tol=1e-9):
        raise SampleSizeError("planned_allocation shares must sum to 1.")

    k = treatment_share / control_share
    z_alpha = NormalDist().inv_cdf(1 - alpha / 2) if direction == "two-sided" else NormalDist().inv_cdf(1 - alpha)
    z_power = NormalDist().inv_cdf(power)
    variance = baseline * (1 - baseline) + treatment_rate * (1 - treatment_rate) / k
    n_control = ((z_alpha + z_power) ** 2) * variance / (mde ** 2)
    n_control_ceil = math.ceil(n_control)
    n_treatment_ceil = math.ceil(k * n_control_ceil)

    return {
        "method": "two-independent-proportions",
        "test_direction": direction,
        "baseline_rate": baseline,
        "mde": mde,
        "treatment_rate": treatment_rate,
        "alpha": alpha,
        "power": power,
        "allocation_ratio_treatment_to_control": k,
        "n_control": n_control_ceil,
        "n_treatment": n_treatment_ceil,
        "n_total": n_control_ceil + n_treatment_ceil,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calculate the planned sample size from a planning config.")
    parser.add_argument("config", type=Path, help="Path to the experiment planning config.")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        result = sample_size_two_proportions(config)
    except (OSError, json.JSONDecodeError, SampleSizeError) as exc:
        print(f"Sample size was not calculated: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
