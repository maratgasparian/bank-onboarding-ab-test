"""Monte Carlo validation of the two-proportion method used by the analysis.

This checks the statistical method, not an experiment result. It draws
independent binomial counts for control and treatment and passes them to
analysis.analyze._proportion_difference, the same function that produces the
primary, guardrail and diagnostic numbers in the report. It does not use the
synthetic demo generator or any number from the demo dataset.

All rates, effects and group sizes below are illustrative simulation
assumptions. They are not a bank baseline, not an expected effect, and not
planning inputs for a real experiment.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.analyze import _proportion_difference  # noqa: E402
from src.sample_size import sample_size_two_proportions  # noqa: E402

ALPHA = 0.05
POWER = 0.80
CONFIDENCE = 1 - ALPHA
TOLERANCE_SE = 3.0
DEFAULT_REPLICATIONS = 10_000
DEFAULT_SEED = 20261229

# Illustrative planning assumptions for the two "usual size" regimes.
# Group sizes come from src/sample_size.py, so the calculator is checked too.
PLANNED_REGIMES = (
    {"name": "common_event", "baseline_rate": 0.30, "mde": 0.03},
    {"name": "rare_event", "baseline_rate": 0.05, "mde": 0.01},
)

# Small-sample regimes for the Fisher exact and Newcombe branch.
SMALL_REGIMES = (
    # Expected successes per group are 2, so almost every replication uses
    # Fisher; only draws with unusually many successes use the z-test.
    {"name": "small_groups", "rate": 0.10, "n": 20},
    # Expected successes per group are 5, at the switching threshold, so some
    # replications use the pooled z-test and some use Fisher.
    {"name": "near_switch_threshold", "rate": 0.10, "n": 50},
)


def _mc_se(nominal: float, replications: int) -> float:
    return math.sqrt(nominal * (1 - nominal) / replications)


def _run(
    rate_control: float,
    rate_treatment: float,
    n_control: int,
    n_treatment: int,
    replications: int,
    seed: int,
) -> dict:
    rng = np.random.default_rng(seed)
    success_control = rng.binomial(n_control, rate_control, size=replications)
    success_treatment = rng.binomial(n_treatment, rate_treatment, size=replications)
    true_difference = rate_treatment - rate_control
    rejections = 0
    covered = 0
    methods: dict[str, int] = {}
    for s_t, s_c in zip(success_treatment.tolist(), success_control.tolist()):
        result = _proportion_difference(s_t, n_treatment, s_c, n_control, ALPHA)
        rejections += int(result["significant"])
        covered += int(result["ci_low"] <= true_difference <= result["ci_high"])
        methods[result["method"]] = methods.get(result["method"], 0) + 1
    return {
        "rate_control": rate_control,
        "rate_treatment": rate_treatment,
        "n_control": n_control,
        "n_treatment": n_treatment,
        "replications": replications,
        "seed": seed,
        "rejection_rate": rejections / replications,
        "coverage": covered / replications,
        "method_share": {key: value / replications for key, value in sorted(methods.items())},
    }


def _check(name: str, estimate: float, nominal: float, replications: int, rule: str) -> dict:
    se = _mc_se(nominal, replications)
    low = nominal - TOLERANCE_SE * se
    high = nominal + TOLERANCE_SE * se
    if rule == "within":
        passed = low <= estimate <= high
        bound = f"{low:.4f} to {high:.4f}"
    elif rule == "at_most":
        passed = estimate <= high
        bound = f"at most {high:.4f}"
    elif rule == "at_least":
        passed = estimate >= low
        bound = f"at least {low:.4f}"
    else:
        raise ValueError(rule)
    return {
        "check": name,
        "estimate": estimate,
        "nominal": nominal,
        "monte_carlo_se": se,
        "acceptance": bound,
        "passed": bool(passed),
    }


def run_validation(replications: int = DEFAULT_REPLICATIONS, seed: int = DEFAULT_SEED) -> dict:
    """Run every prespecified scenario and check. Deterministic for a given seed."""
    if replications <= 0:
        raise ValueError("replications must be positive.")
    scenarios = []
    checks = []
    offset = 0

    def next_seed() -> int:
        nonlocal offset
        offset += 1
        return seed + offset

    for regime in PLANNED_REGIMES:
        plan = sample_size_two_proportions(
            {
                "baseline_rate": regime["baseline_rate"],
                "mde": regime["mde"],
                "alpha": ALPHA,
                "power": POWER,
                "planned_allocation": {"control": 0.5, "treatment": 0.5},
            }
        )
        n_c, n_t = plan["n_control"], plan["n_treatment"]
        base = regime["baseline_rate"]
        null = _run(base, base, n_c, n_t, replications, next_seed())
        alt = _run(base, base + regime["mde"], n_c, n_t, replications, next_seed())
        for label, run in (("null", null), ("effect", alt)):
            run["scenario"] = f"{regime['name']}_{label}"
            scenarios.append(run)
        checks.append(
            _check(f"{regime['name']}: false-positive rate", null["rejection_rate"], ALPHA, replications, "within")
        )
        checks.append(
            _check(f"{regime['name']}: power at the planned size", alt["rejection_rate"], POWER, replications, "at_least")
        )
        checks.append(
            _check(f"{regime['name']}: coverage under no effect", null["coverage"], CONFIDENCE, replications, "within")
        )
        checks.append(
            _check(f"{regime['name']}: coverage under the effect", alt["coverage"], CONFIDENCE, replications, "within")
        )

    for regime in SMALL_REGIMES:
        run = _run(regime["rate"], regime["rate"], regime["n"], regime["n"], replications, next_seed())
        run["scenario"] = f"{regime['name']}_null"
        scenarios.append(run)
        checks.append(
            _check(f"{regime['name']}: false-positive rate", run["rejection_rate"], ALPHA, replications, "at_most")
        )
        checks.append(
            _check(f"{regime['name']}: coverage under no effect", run["coverage"], CONFIDENCE, replications, "at_least")
        )
        if regime["name"] == "near_switch_threshold":
            both = len(run["method_share"]) == 2
            checks.append(
                {
                    "check": f"{regime['name']}: both methods are used",
                    "estimate": None,
                    "nominal": None,
                    "monte_carlo_se": None,
                    "acceptance": "some replications use each method",
                    "passed": both,
                }
            )

    return {
        "purpose": "Validation of the statistical method by simulation. Not an experiment result.",
        "function_under_test": "analysis.analyze._proportion_difference",
        "alpha": ALPHA,
        "planned_power": POWER,
        "tolerance_monte_carlo_se": TOLERANCE_SE,
        "replications": replications,
        "seed": seed,
        "assumptions": [
            "Each user's outcome is an independent Bernoulli draw with the scenario rate.",
            "Rates, effects and group sizes are illustrative simulation assumptions, not a bank baseline or an expected effect.",
            "Usual-size group sizes come from src/sample_size.py at alpha 0.05 and power 0.80, 50/50 allocation.",
            "The synthetic demo generator and demo dataset are not used.",
        ],
        "scenarios": scenarios,
        "checks": checks,
        "all_passed": all(check["passed"] for check in checks),
    }


def _pct(value: float | None) -> str:
    return "not applicable" if value is None else f"{value:.4f}"


def render_markdown(result: dict) -> str:
    lines = [
        "# Method validation by simulation",
        "",
        "This page checks the statistical method. It is not an experiment result, and it does not use the synthetic demo data.",
        "The numbers below are produced by `analysis/simulate_methods.py`; they are not typed by hand.",
        "",
        "## What is tested",
        "",
        f"The function `{result['function_under_test']}` computes the p-value, the confidence interval and the method choice for every metric in the analysis report. "
        "The simulation draws independent binomial counts for control and treatment and passes them to that same function.",
        "",
        "- False-positive rate: share of replications with p < alpha when there is no effect.",
        "- Power: share of replications with p < alpha when the effect equals the planned MDE, at the group size from `src/sample_size.py`.",
        f"- Coverage: share of replications whose {int(round((1 - result['alpha']) * 100))}% interval contains the true difference.",
        "",
        "## Assumptions",
        "",
    ]
    lines.extend(f"- {item}" for item in result["assumptions"])
    lines.extend(
        [
            f"- alpha {result['alpha']}, planned power {result['planned_power']}, {result['replications']:,} replications per scenario, seed {result['seed']}.",
            "",
            "## Scenarios",
            "",
            "| Scenario | Control rate | Treatment rate | n per group (control / treatment) | Rejection rate | Coverage | Method share |",
            "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for run in result["scenarios"]:
        shares = ", ".join(f"`{key}` {value:.3f}" for key, value in run["method_share"].items())
        lines.append(
            f"| `{run['scenario']}` | {run['rate_control']:.2f} | {run['rate_treatment']:.2f} | "
            f"{run['n_control']:,} / {run['n_treatment']:,} | {run['rejection_rate']:.4f} | {run['coverage']:.4f} | {shares} |"
        )
    lines.extend(
        [
            "",
            "## Checks",
            "",
            f"Acceptance bounds are fixed before the run at nominal value ± {result['tolerance_monte_carlo_se']:g} Monte Carlo standard errors, "
            "where the standard error is the square root of nominal × (1 − nominal) / replications. "
            "Small-sample regimes are checked one-sided, because Fisher's exact test is conservative by design.",
            "",
            "| Check | Estimate | Nominal | Monte Carlo SE | Acceptance | Passed |",
            "| --- | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for check in result["checks"]:
        lines.append(
            f"| {check['check']} | {_pct(check['estimate'])} | {_pct(check['nominal'])} | "
            f"{_pct(check['monte_carlo_se'])} | {check['acceptance']} | {'yes' if check['passed'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            f"All checks passed: {'yes' if result['all_passed'] else 'no'}.",
            "",
            "## Limitations",
            "",
            "- Outcomes are simulated as independent per user. Real data can break this, for example through shared devices or repeat accounts, and the simulation does not test that.",
            "- Only the two-proportion method is tested. Data contract checks, assignment, exposure and the data pipeline are covered by the unit tests, not here.",
            "- A finite set of scenarios is checked. Other rates and group sizes can behave differently, especially just above the switching threshold, where the Wald interval is least accurate.",
            "",
            "## Reproduce",
            "",
            "```bash",
            f"python3 analysis/simulate_methods.py --replications {result['replications']} --seed {result['seed']} --output reports/method_validation.json --markdown docs/method_validation.md",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the two-proportion method by simulation.")
    parser.add_argument("--replications", type=int, default=DEFAULT_REPLICATIONS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, help="Write the result as JSON.")
    parser.add_argument("--markdown", type=Path, help="Write a readable Markdown summary.")
    args = parser.parse_args(argv)
    result = run_validation(args.replications, args.seed)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(render_markdown(result), encoding="utf-8")
    for check in result["checks"]:
        status = "pass" if check["passed"] else "FAIL"
        print(f"{status}  {check['check']}: {_pct(check['estimate'])} ({check['acceptance']})")
    print(f"All checks passed: {'yes' if result['all_passed'] else 'no'}")
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
