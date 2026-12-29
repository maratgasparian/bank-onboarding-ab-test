# Product decision

**The demo data are synthetic. These findings are not evidence about a real bank.**

Source: `reports/analysis.json`, `reports/analysis.md` and `reports/data_quality.json` for the synthetic demo scenario `positive`, seed `20261226`. `reports/analysis.md` is the English report written from the computed result. The chart of differences with confidence intervals is [docs/images/demo_effect_chart.svg](../docs/images/demo_effect_chart.svg); the demo regenerates it as `reports/effect_chart.svg`.

## In short

On the synthetic demo, the simplified onboarding raised the share of users who ordered or clicked to activate a card from 31.7% to 35.5%, a statistically significant +3.8 percentage points, and no guardrail deterioration was detected. No rollout is recommended, because no practical-significance threshold or planned sample size was fixed before the analysis. The result is exploratory, and the data are synthetic.

## What happened

The analysis status is `ok`, and the primary result is labeled `exploratory`, because the planned sample size was not registered before analysis. A result is confirmatory only when the planned group sizes were registered and reached and every activation window is closed. The activation window was closed for all 4,000 eligible assigned users. The sample ratio mismatch check did not flag a problem (p = 0.376, threshold 0.001).

The primary metric is the share of users who ordered or clicked to activate a card. It is a click, not proven access to the card.

| Group | Users | Activated | Rate |
| --- | ---: | ---: | ---: |
| Control | 1,972 | 626 | 31.7% |
| Treatment | 2,028 | 720 | 35.5% |

The estimated absolute difference, treatment minus control, is 3.8 percentage points. The 95% confidence interval is 0.8 to 6.7 percentage points. The two-sided p-value is 0.012. At alpha 0.05 the difference is statistically significant.

## Guardrails

- Onboarding error rate: 8.8% in treatment and 8.2% in control. The difference is 0.6 percentage points, with a 95% interval from -1.1 to 2.3 percentage points. Deterioration was not detected.
- Early retention: 22.3% in treatment and 22.7% in control. The difference is -0.4 percentage points, with a 95% interval from -3.0 to 2.2 percentage points. Deterioration was not detected.

Not detecting deterioration does not prove that either guardrail did not deteriorate. Guardrail intervals are not adjusted for multiple comparisons.

## Diagnostics

Onboarding completion was 56.2% in treatment and 55.0% in control. The difference was not statistically significant (p = 0.448).

Successful card activation was not computed, because no configured successful-activation event appears in the data. Success is not inferred from the click.

The data-quality report records 43 cases where the shown variant differed from the assigned variant. The primary analysis stays intention to treat, by assignment. This is a warning to inspect, not by itself proof of a broken experiment.

## Decision

No rollout recommendation is made.

The practical-significance threshold was not fixed in the config before analysis. The code therefore labels the outcome `threshold_not_set`. The result is statistically significant on this synthetic demo, but statistical significance is not practical value. Without a threshold fixed in advance, the case does not decide whether 3.8 percentage points is worth rolling out.

If a threshold is fixed before a later analysis, the same decision framework applies: roll out only if the increase is statistically significant, at least that threshold, and no guardrail deterioration is detected. Absence of detected guardrail deterioration is not proof that the guardrails did not deteriorate.

## Limitations

- The data are synthetic and demonstrate the process, not a bank outcome.
- The primary metric counts a click or a delivery request, not proven card access.
- Successful activation could not be checked in this demo.
- 43 exposure mismatches were recorded.
- The planned sample size was not registered in the config, so the fixed horizon cannot be checked against a planned sample and the primary result is exploratory.
- No business impact or revenue effect is estimated.

## Evidence needed next

- Fix `practical_significance_threshold`, `planned_n_control` and `planned_n_treatment` in the config before the next run. Calculate the group sizes with `src/sample_size.py` from the bank's own baseline, not from this demo.
- Run the same analysis on the bank's data in the documented input format. The result is confirmatory only if both groups reach the planned size and every activation window is closed.
- Record a successful-activation event, so the analysis can show whether more clicks lead to more cards actually activated.
- Explain the exposure mismatches before relying on the result.

This report estimates no business impact or revenue effect, and none of the items above requires one.
