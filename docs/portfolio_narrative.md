# Portfolio narrative

For a product recruiter. This page describes the product work. It does not report experiment results.

## The problem

A fictional bank wants more newly registered users to reach the step where they can get a card. The product question is whether a simplified onboarding, with fewer steps and clearer guidance, changes that share compared with the current onboarding.

## The product judgement

The meaningful action, as defined for this case, is a click on "activate card" or "deliver card to address". The primary metric counts users who made at least one of those clicks. It is deliberately not called access to the card, because a click can fail and a delivery request can fail to become a delivered, activated card.

Onboarding completion is only a diagnostic. A shorter flow is easier to finish even when the user never gets to the card step.

Two guardrails protect the decision: the onboarding error rate and early retention. A rise in clicks is not a win if errors increase or users do not come back.

## What the experiment is allowed to decide

Before any result is read, the decision rules say when to roll out, iterate, or keep the current onboarding. Statistical significance is not the same as practical value. A detected guardrail deterioration blocks rollout. A non-significant guardrail result is not treated as proof that the guardrail is safe.

## What this project does not claim

The demo can use synthetic data, and those findings are labelled synthetic. The project is not deployed at a bank. No revenue or business impact is claimed. The same analysis is meant to run on a bank export that follows the documented input contract, and to stop with a clear error if the input does not.
