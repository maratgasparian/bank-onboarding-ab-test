# Metric specification

Product specification for the bank onboarding experiment. Window lengths and thresholds are config parameters and are fixed before analysis. Event names are also set in the config, so a bank export can use its own names without code changes.

## Common rules

- The unit of analysis is the user.
- Users are analysed by original assignment (intention to treat).
- Repeated events from the same user do not increase the numerator.
- The confirmatory calculation runs only when the activation window has closed for every eligible assigned user. Otherwise the result is incomplete.
- If none of the activation events listed in the config appear in the data, that is a validation error, not zero activation.
- If onboarding error events do not appear in the data, the run does not stop. For the error guardrail this means that no errors were recorded, and the data-quality report notes it.
- If an event exists in the data but a given user does not have it, that user's outcome is zero.

## Primary metric

- Name: share of users who ordered or clicked to activate a card.
- Role: the only primary metric of the confirmatory test.
- Meaning: the new user clicked "activate card" or "deliver card to address". This is a click, not proven access to the card.
- Numerator: eligible assigned users with at least one event from the config list `activation_events` inside the activation window after assignment.
- Denominator: all eligible assigned users.
- Population: first registration.
- Window: from `assigned_at` to `assigned_at` plus `activation_window_hours`.
- Fields: `user_id`, `variant`, `assigned_at`, `event_name`, `event_ts`.
- Direction of improvement: increase.
- Risks: a click can end in an error, and a delivery request does not mean the card was received. The metric must not be called access to the bank's product.

## Diagnostics

### Successful card activation

- Numerator: eligible assigned users with a successful card activation in the activation window, using `successful_activation_events`.
- Denominator: all eligible assigned users.
- If the data do not distinguish success from a click, this diagnostic is not calculated and is not replaced by the click.
- Role: check whether clicks and actual activation diverge.

### Onboarding completion

- Numerator: eligible assigned users who completed onboarding in the activation window, using `onboarding_complete_events`.
- Denominator: all eligible assigned users.
- Role: diagnostic. A higher completion rate is not itself activation.

## Guardrails

### Onboarding error rate

- Numerator: eligible assigned users with at least one onboarding error, using `onboarding_error_events`.
- Denominator: all eligible assigned users.
- Harmful direction: increase.
- Deterioration: the treatment-minus-control difference is positive and its confidence interval excludes zero.

### Early retention

- Numerator: eligible assigned users with at least one return event from `retention_events` in the later window.
- Denominator: all eligible assigned users.
- Return event: the list is set in the config before analysis. It is a later user action, not the activation click and not onboarding completion. If the list is empty, the metric is not calculated and is not replaced by another event.
- Start of the later window: the end of that user's activation window, `assigned_at` plus `activation_window_hours`.
- Length of the later window: `retention_window_hours`.
- The later window must be closed for every eligible assigned user, otherwise this metric is incomplete.
- Harmful direction: decrease.
- Deterioration: the treatment-minus-control difference is negative and its confidence interval excludes zero.

A non-significant guardrail result does not prove that the guardrail did not deteriorate.
