# Product decision framework

These rules are fixed before results are inspected. A rollout decision is not based on the p-value alone.

The experiment chooses one of three actions: roll out the simplified onboarding, iterate on it, or keep the current onboarding.

## Outcomes

- Positive and practically meaningful: the increase in "ordered or clicked to activate a card" is statistically significant, the effect is at least the practical-significance threshold, and no guardrail deterioration is detected. Recommendation: rollout can be considered, with the caveat that the metric is a click, not proven access to the card. Absence of detected guardrail deterioration is not proof that the guardrails did not deteriorate.
- Statistically significant but practically small: an effect is detected, but it is smaller than the practical-significance threshold. Recommendation: do not roll out because of significance alone.
- Inconclusive: uncertainty is too large for a confident decision. Recommendation: do not roll out on this evidence.
- No detected effect: this is not proof of no effect and not proof of equivalence. Recommendation: keep the current onboarding unless there is another reason to change it.
- Negative: a decrease in the primary metric is detected, or a guardrail deterioration is detected. Recommendation: do not roll out.
- Invalid or incomplete: a critical assignment or data-quality problem, the window has not closed for every eligible assigned user, or a registered planned sample has not been reached. Recommendation: do not interpret the effect.
- Practical threshold not set: `practical_significance_threshold` was not fixed before analysis. Recommendation: no rollout recommendation is made, even if the primary result is statistically significant. Statistical significance is not practical value.
- Guardrail incomplete: the primary increase meets the practical threshold, but a guardrail window is not closed. Recommendation: do not roll out yet.

Inconclusive is a product judgement when uncertainty is too large for a confident decision. The analysis does not assign a separate `inconclusive` label.

## What the recommendation states

- what happened;
- how large the estimated effect was;
- how uncertain it is;
- whether guardrails changed;
- which limitations remain;
- which action is recommended and why.

The practical-significance threshold and any practical tolerance for guardrails are parameters fixed before results. They are not given numeric values here.

When the data are synthetic, findings are labelled synthetic and are not presented as evidence about a real bank. When real bank data are used, the findings are not labelled synthetic. Business impact and revenue are not invented.
