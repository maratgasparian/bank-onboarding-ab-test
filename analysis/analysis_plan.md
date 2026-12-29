# Statistical analysis plan

This is the analysis specification. It does not contain experiment results.

## Population

- All eligible assigned users of the configured `experiment_id`.
- Analysis follows the original assignment (intention to treat).
- One row per user. Repeated events from the same user are not separate observations.
- If `is_first_registration` is present, only users marked `true`, `1`, `yes`, `t`, or `y` are eligible. The values `false`, `0`, `no`, `f`, and `n` are not treated as true. A blank value is not a first registration. Any other value is a contract error. Validation and analysis use this same rule.
- If that column is absent, each `user_id` is treated as a first registration, and the report says that repeat accounts of the same person cannot be removed without a shared identifier.
- The confirmatory effect is computed only when, by `data_as_of`, the activation window is closed for every eligible assigned user. Otherwise the status is `incomplete` and the effect is not computed. If `planned_n_control` and `planned_n_treatment` are set and either group is below its planned size, the status is also `incomplete` and the confirmatory effect is not computed. If those fields are empty, the report says that the planned sample was not registered, and the primary result is labeled `exploratory`, not `confirmatory`.
- The primary result is labeled `confirmatory` only when the activation window is closed for every eligible assigned user, `planned_n_control` and `planned_n_treatment` were fixed in the config before the analysis, and both groups reached them. The role is the same in the JSON output and the Markdown report.
- Users with an open window are not dropped. Dropping them would shift the population toward earlier cohorts.
- A mature-cohort analysis is not a substitute for the confirmatory result.

## Primary metric

Share of eligible assigned users who ordered a card or clicked to activate a card.

A user counts if at least one event from `activation_events` falls in `[assigned_at, assigned_at + activation_window_hours]`. A missing event for one user is zero, not a missing value.

If none of the configured activation events appears in the data, the run stops with an input error. That is not treated as zero activation.

## Test

The pre-chosen test is a two-sided test of the difference of two proportions, treatment minus control.

- Absolute effect: `p_T - p_C`.
- Relative effect: `(p_T - p_C) / p_C`. If `p_C = 0`, the relative effect is undefined and is left empty.
- Default method: a two-sided z-test with the pooled proportion, equivalent to the 2x2 chi-square test, gives the p-value. The confidence interval at level `1 - alpha` is a Wald interval with the unpooled standard error. Because the two use different standard errors, the interval and the test can disagree very close to the boundary; significance always follows the p-value.
- Small-count method: if any expected cell count of the 2x2 table is below `small_expected_count_threshold` (default 5, a common rule of thumb; expected counts use the pooled rate), or a standard error is zero, the p-value is the two-sided Fisher exact test and the interval is the Newcombe hybrid score interval built from Wilson intervals. Both are computed in pure Python, so 0% or 100% success does not give an interval of zero width.
- Each result records the method used in `method` (`pooled_z_wald` or `fisher_exact_newcombe`), and the Markdown report states it. When the interval excludes zero but the test is not significant, or the reverse, the report says so next to that metric.
- The same methods apply to guardrails and diagnostics. For a guardrail, the decision rule is the interval, not the p-value: deterioration is detected when the difference is in the harmful direction and the interval excludes zero, as below. This is the more cautious choice for harm. If the interval and the p-value disagree for a guardrail, the report shows both, says that they disagree, and the interval decides.
- If `alpha` is absent from the config, the registered starting value 0.05 is used.
- A p-value is the probability, if the null hypothesis is true, of a statistic at least as extreme as the observed one. It is not the probability that the null hypothesis is true.
- A non-significant result is not proof that there is no effect.

## Guardrails and diagnostics

Guardrails are the onboarding-error rate (harm is an increase) and early retention (harm is a decrease). Diagnostics are onboarding completion and successful card activation, when the corresponding event lists are set.

Early retention counts a return event in the later window that starts after the end of that user's activation window. The later window lasts `retention_window_hours`. An event exactly at the end of the activation window is not counted as a later return. If the later window is not closed for every eligible assigned user, early retention is incomplete. If `retention_events` is empty, the metric is not calculated.

If no configured onboarding-error event appears in the data, that is treated as no errors, not as a contract error.

If no configured successful-activation event appears, that diagnostic is not calculated and is not replaced by the activation click.

A guardrail has deteriorated when the treatment-minus-control difference is in the harmful direction and its confidence interval excludes zero. A non-significant guardrail result does not prove that the guardrail did not deteriorate. A practical tolerance for a guardrail is a separate decision parameter and is not part of this calculation.

Guardrails and diagnostics are not confirmatory hypotheses. Their intervals are not adjusted for multiplicity. Unplanned slices are not calculated.

## Invalid result

The SRM check compares assignment counts with the planned allocation from the config, using a chi-square test with one degree of freedom. If the p-value is below `srm_alpha`, the status is `invalid` and the effect is not interpreted. If `srm_alpha` is absent, 0.001 is used. An SRM signal does not prove a specific failure.

Duplicate assignments of one user in the experiment stop the run.

If the result is both invalid and incomplete, the status is `invalid`.

## Decision output

If `practical_significance_threshold` is set in the config before analysis, the result includes a decision label from the product decision framework. The threshold is an absolute difference in proportions. If it is not set, the effect is still reported and no rollout recommendation is made. An `exploratory` primary result never gets a rollout recommendation; its decision label is `exploratory_only` unless a guardrail deterioration or a significant decrease of the primary metric was detected.

A detected guardrail deterioration blocks rollout even if activation increased.

## Input

The analysis reads the contract tables and the experiment config. It does not use the seed, size, shares, or expected effect of a synthetic generator. Variant names, event names, and window lengths come from the config.

The command-line entry point reads a directory of contract CSV files, or the same tables as separate files. Both paths run the same contract checks.

```bash
python -m analysis.analyze --input path/to/data --config path/to/config.json --output path/to/result.json
```

`--markdown path/to/report.md` writes the same result as a short English report. The numbers in that report come from the analysis output.

Required columns:

- `users`: `user_id`, `registered_at`. `is_first_registration` is optional.
- `experiment_assignments`: `experiment_id`, `user_id`, `variant`, `assigned_at`.
- `events`: `event_id`, `user_id`, `event_name`, `event_ts`. `event_id` must be unique.
- `experiment_exposures` is not required for the primary analysis.

If the variant labels are not `control` and `treatment`, set `control_variant` and `treatment_variant` in the config.

## Method validation

The two-proportion method is checked by simulation in `analysis/simulate_methods.py`, separately from the demo. It calls the same function that computes the report and checks the false-positive rate, power at the group size from `src/sample_size.py`, interval coverage, and the switch to Fisher's exact test near the threshold. Rates, effects and group sizes there are illustrative simulation assumptions. The acceptance bounds, seed and number of replications are fixed in the script. Results and limitations are in [docs/method_validation.md](../docs/method_validation.md).
