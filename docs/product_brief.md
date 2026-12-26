# Product brief: bank onboarding experiment

This is a portfolio case study. The bank, the users and the demo data are fictional. Nothing here is a measurement from a real bank.

## Product problem

A prospective customer registers as a user of the bank's digital services and goes through onboarding. Some newly registered users do not reach the step that lets them get a card. The case treats this as an activation problem. The link from activation to later use of a debit or credit card is a hypothesis of the case, not a measured effect.

User path: registration, onboarding, a click on "activate card" or "deliver card to address", then actual access to a debit or credit card.

## Experiment

- Control: the current onboarding.
- Treatment: a simplified onboarding with fewer steps and clearer guidance.
- Hypothesis, two-sided: the simplified onboarding changes the share of new users who order a card or click to activate a card within the window after assignment. Simplification can help or hurt.

## Primary metric

The primary metric is the share of eligible assigned users who, at least once within the activation window after assignment, clicked "activate card" or "deliver card to address".

This is a click, not proven access to the card. The metric is named "ordered or clicked to activate a card" and must not be described as access to the bank's product. Successful card activation, when the data distinguish it from a click, is a diagnostic and does not replace the primary metric.

Onboarding completion is a diagnostic, not the primary metric.

## Guardrails

- Onboarding error rate. Harm is an increase.
- Early retention. Harm is a decrease.

A guardrail is deteriorated when the treatment-minus-control difference points toward harm and its confidence interval excludes zero. A non-significant guardrail result does not prove that the guardrail did not deteriorate.

## Decision

The experiment supports one decision: roll out the simplified onboarding, iterate on it, or keep the current onboarding.

Roll out only if the increase in the primary metric is statistically significant, practically meaningful, and no guardrail deterioration is detected. Absence of detected guardrail deterioration is not proof that the guardrail is safe. If a guardrail deterioration is detected, do not roll out, even if activation increased.

Window lengths, baseline, minimum detectable effect, sample size and practical thresholds are plan parameters. They are fixed before analysis and are not taken from the synthetic demo.
