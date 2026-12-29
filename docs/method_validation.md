# Method validation by simulation

This page checks the statistical method. It is not an experiment result, and it does not use the synthetic demo data.
The numbers below are produced by `analysis/simulate_methods.py`; they are not typed by hand.

## What is tested

The function `analysis.analyze._proportion_difference` computes the p-value, the confidence interval and the method choice for every metric in the analysis report. The simulation draws independent binomial counts for control and treatment and passes them to that same function.

- False-positive rate: share of replications with p < alpha when there is no effect.
- Power: share of replications with p < alpha when the effect equals the planned MDE, at the group size from `src/sample_size.py`.
- Coverage: share of replications whose 95% interval contains the true difference.

## Assumptions

- Each user's outcome is an independent Bernoulli draw with the scenario rate.
- Rates, effects and group sizes are illustrative simulation assumptions, not a bank baseline or an expected effect.
- Usual-size group sizes come from src/sample_size.py at alpha 0.05 and power 0.80, 50/50 allocation.
- The synthetic demo generator and demo dataset are not used.
- alpha 0.05, planned power 0.8, 10,000 replications per scenario, seed 20261229.

## Scenarios

| Scenario | Control rate | Treatment rate | n per group (control / treatment) | Rejection rate | Coverage | Method share |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `common_event_null` | 0.30 | 0.30 | 3,760 / 3,760 | 0.0479 | 0.9521 | `pooled_z_wald` 1.000 |
| `common_event_effect` | 0.30 | 0.33 | 3,760 / 3,760 | 0.7948 | 0.9489 | `pooled_z_wald` 1.000 |
| `rare_event_null` | 0.05 | 0.05 | 8,155 / 8,155 | 0.0501 | 0.9499 | `pooled_z_wald` 1.000 |
| `rare_event_effect` | 0.05 | 0.06 | 8,155 / 8,155 | 0.8030 | 0.9498 | `pooled_z_wald` 1.000 |
| `small_groups_null` | 0.10 | 0.10 | 20 / 20 | 0.0092 | 0.9854 | `fisher_exact_newcombe` 0.995, `pooled_z_wald` 0.005 |
| `near_switch_threshold_null` | 0.10 | 0.10 | 50 / 50 | 0.0404 | 0.9499 | `fisher_exact_newcombe` 0.456, `pooled_z_wald` 0.544 |

## Checks

Acceptance bounds are fixed before the run at nominal value ± 3 Monte Carlo standard errors, where the standard error is the square root of nominal × (1 − nominal) / replications. Small-sample regimes are checked one-sided, because Fisher's exact test is conservative by design.

| Check | Estimate | Nominal | Monte Carlo SE | Acceptance | Passed |
| --- | ---: | ---: | ---: | --- | --- |
| common_event: false-positive rate | 0.0479 | 0.0500 | 0.0022 | 0.0435 to 0.0565 | yes |
| common_event: power at the planned size | 0.7948 | 0.8000 | 0.0040 | at least 0.7880 | yes |
| common_event: coverage under no effect | 0.9521 | 0.9500 | 0.0022 | 0.9435 to 0.9565 | yes |
| common_event: coverage under the effect | 0.9489 | 0.9500 | 0.0022 | 0.9435 to 0.9565 | yes |
| rare_event: false-positive rate | 0.0501 | 0.0500 | 0.0022 | 0.0435 to 0.0565 | yes |
| rare_event: power at the planned size | 0.8030 | 0.8000 | 0.0040 | at least 0.7880 | yes |
| rare_event: coverage under no effect | 0.9499 | 0.9500 | 0.0022 | 0.9435 to 0.9565 | yes |
| rare_event: coverage under the effect | 0.9498 | 0.9500 | 0.0022 | 0.9435 to 0.9565 | yes |
| small_groups: false-positive rate | 0.0092 | 0.0500 | 0.0022 | at most 0.0565 | yes |
| small_groups: coverage under no effect | 0.9854 | 0.9500 | 0.0022 | at least 0.9435 | yes |
| near_switch_threshold: false-positive rate | 0.0404 | 0.0500 | 0.0022 | at most 0.0565 | yes |
| near_switch_threshold: coverage under no effect | 0.9499 | 0.9500 | 0.0022 | at least 0.9435 | yes |
| near_switch_threshold: both methods are used | not applicable | not applicable | not applicable | some replications use each method | yes |

All checks passed: yes.

## Limitations

- Outcomes are simulated as independent per user. Real data can break this, for example through shared devices or repeat accounts, and the simulation does not test that.
- Only the two-proportion method is tested. Data contract checks, assignment, exposure and the data pipeline are covered by the unit tests, not here.
- A finite set of scenarios is checked. Other rates and group sizes can behave differently, especially just above the switching threshold, where the Wald interval is least accurate.

## Reproduce

```bash
python3 analysis/simulate_methods.py --replications 10000 --seed 20261229 --output reports/method_validation.json --markdown docs/method_validation.md
```
