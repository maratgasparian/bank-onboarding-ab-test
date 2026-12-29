# Experiment plan

Design of the bank-onboarding A/B test. Baseline activation, the minimum detectable effect, the sample size and the activation window are planning parameters. They are not filled in here, and they must not be taken from the synthetic demo.

## Variants

- Control: the current onboarding of a prospective bank customer.
- Treatment: a simplified onboarding with fewer steps and clearer guidance.
- There is no third variant. Adding one would be a new design and would need a multiple-testing adjustment.

## Eligibility, assignment and units

- Eligibility is decided at the user's first registration, before the first onboarding screen, and only from information known before assignment.
- A later registration of the same `user_id` is not eligible again. If `is_first_registration` is absent, the earliest registration of that `user_id` is treated as the first one. Repeat accounts of the same person that do not share an identifier cannot be removed this way. The quality report must say so.
- Assignment happens once, at eligibility, and stays with the user across sessions and devices.
- The randomization unit is the user.
- The analysis unit is the user. Repeated events from the same user are not separate observations.
- Planned allocation is 50/50 and is stored in the experiment config. A different allocation needs a reason recorded before the analysis.
- Exposure is logged separately when `experiment_exposures` is present. If that table is absent, the primary analysis by assignment is still valid, and the quality report states that contamination cannot be checked.

## Hypotheses

The primary metric is the share of eligible assigned users who clicked "activate card" or "deliver card" at least once in the window after assignment. It is a click, not proven access to the card.

The test is two-sided and is fixed before the analysis:

- \(H_0: p_T = p_C\)
- \(H_1: p_T \ne p_C\)

A one-sided test is not used. Hypotheses, alpha, the MDE, the metric and the stopping rule must not be changed after results are seen.

## Alpha, power and direction

- Alpha starts at 0.05 and is registered before the analysis.
- Power starts at 0.80 and is registered before the analysis.
- The test is two-sided.

These are starting values from the project brief, not fixed laws. A change is allowed only if it is recorded before the analysis.

## Observation window

- The activation-window length is a config parameter. No length is set in this plan.
- `data_as_of` is required in the config. A user's activation window is closed when `assigned_at` plus the window length is not later than `data_as_of`.
- The confirmatory effect is estimated only when the activation window is closed for every eligible assigned user. Otherwise the result is incomplete and is not treated as the final result.
- A user whose window is still open must not be counted as not activated.
- An analysis of only the users whose windows are closed may be specified in advance as secondary. It does not replace the confirmatory analysis.

## Sample size

The primary metric is a binary user-level outcome in two independent groups, so the sample size uses a two-proportion calculation.

For a two-sided test, the required size of the control group is

$$
n_C = \frac{\left(z_{1-\alpha/2} + z_{1-\beta}\right)^2 \left[p_C(1-p_C) + p_T(1-p_T)/k\right]}{(p_T - p_C)^2}
$$

where \(k = n_T / n_C\) is the planned treatment-to-control allocation ratio, and \(p_T = p_C + \delta\). Here \(\delta\) is the MDE as an absolute difference in proportions. The MDE is entered as a positive number: the smallest increase over the baseline the experiment is planned to detect. The test itself stays two-sided, so a decrease of the same size is also detected. A zero or negative `mde` stops the calculation with an error. The treatment size is \(n_T = k \, n_C\). For 50/50 allocation, \(k = 1\).

Inputs, all from the planning config and not from the synthetic generator:

- baseline \(p_C\);
- MDE \(\delta\);
- alpha;
- power;
- planned allocation;
- test direction;
- expected eligible registration traffic;
- activation-window length.

Until the baseline and the MDE are set, the sample size is not calculated. If they are never supplied, only clearly labelled planning assumptions may be used. `src/sample_size.py` implements this calculation and stops with a clear error when an input is missing.

Enrollment duration is the time needed to reach the planned sample, plus the activation window. Enrollment should cover whole weeks.

## Stopping rule

The horizon is fixed. The test is not stopped the first time \(p < 0.05\). If `planned_n_control` and `planned_n_treatment` are set in the config, the confirmatory effect is computed only when each group has reached its planned size. Otherwise the result is incomplete. If those fields are empty, the report says that the planned sample was not registered. The planned sizes are not taken from the synthetic demo. If interim decisions are required, a valid sequential procedure must be designed before the experiment starts. Sequential testing is an additional applied method; it is not part of the course baseline.

## Primary analysis

- Intention-to-treat: every eligible assigned user, analysed by the original assignment, including users who did not see their variant or did not finish onboarding.
- A per-protocol or as-treated analysis, if used, is secondary and labelled as potentially biased.
- The test is a two-sided two-proportion z-test with the pooled proportion, equivalent to the chi-square test; the interval uses the unpooled standard error. If any expected cell count is below `small_expected_count_threshold` (5 in the configs), the analysis uses Fisher's exact test for the p-value and the Newcombe score interval for the difference. The rule is in [analysis/analysis_plan.md](../analysis/analysis_plan.md).
- The report includes the absolute difference, the relative difference, the standard error, a confidence interval, the p-value, and the method used. The interval and the test use different standard errors, so they can disagree near the boundary or in small groups; the report then says so. For the primary metric, significance follows the p-value. For a guardrail, deterioration is decided by the interval.
- A p-value is the probability, if the null hypothesis and the test assumptions are true, of a statistic at least as extreme as the one observed. It is not the probability that the null hypothesis is true.
- A non-significant result is a failure to reject the null. It is not proof that there is no effect.

## Guardrails and other metrics

- Guardrails: the share of users with an onboarding error, where harm is an increase, and early retention, where harm is a decrease.
- A guardrail is deteriorated when the treatment-minus-control difference points toward harm and its confidence interval excludes zero. A non-significant guardrail result does not prove that the guardrail did not deteriorate.
- The practical-acceptability threshold is a separate decision parameter and is fixed before results are seen.
- Onboarding completion, and successful card activation when that event exists, are diagnostic.
- Guardrails and secondary metrics are not confirmatory hypotheses for the primary metric. They are reported with a multiple-testing caveat.
- Subgroups are specified in advance. Unplanned slices are exploratory.

## Checks before interpreting the effect

Before the effect is interpreted, check assignment counts and group shares, sample ratio mismatch, duplicate users and events, missingness by group, tracking consistency, eligibility logic, timestamps and time zones, window completeness, exposure and contamination, instrumentation changes, and exclusions with their reasons.

Sample ratio mismatch is an additional applied method. The check compares the observed allocation with the planned allocation in the config, not with a share taken from the synthetic demo. The threshold 0.001 is a labelled default stored in the config before the analysis. An SRM signal means the result is invalid until it is investigated. It does not by itself prove a specific failure.

If none of the activation events named in the config appears in the data, that is a config or data error, not zero activation.

## Risks and assumptions

- Defining activation as a click can rise without real access to the card. The metric is named as a click, and successful activation stays diagnostic.
- Baseline, MDE, sample size and window length are unset. They must not be copied from the synthetic demo.
- Without an exposure log, it cannot be checked whether the user saw the assigned variant.
- Without a shared identifier, repeat accounts of one person cannot be removed.
- Bank onboarding may include required identity checks that a simplified flow cannot remove. If treatment cannot be shown as designed, that is an exposure threat and must be checked before the effect is interpreted.
- The design is not chosen after seeing results, and it is not fitted to the synthetic dataset. Replacing the synthetic data with a bank export must leave this plan usable, as long as the input follows the data contract.
