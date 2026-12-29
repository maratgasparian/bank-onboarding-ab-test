# Bank onboarding A/B test

A portfolio case study of a product experiment. A fictional bank tests whether a simplified onboarding changes the share of newly registered users who order a card or click to activate a card.

**The included demo data are synthetic. Demo findings are not evidence about a real bank.**

This repository is not a production deployment and does not claim a business impact.

## The case in one read

1. **Problem.** Some newly registered users never reach the step that gets them a debit or credit card.
2. **Hypothesis.** A simplified onboarding (treatment) changes the share of new users who order a card or click to activate it, compared with the current onboarding (control). The test is two-sided, because simplification can help or hurt.
3. **Metric.** Primary: the share of eligible assigned users who clicked "activate card" or "deliver card to address" within the activation window. That is a click, not proven access to the card. Guardrails: onboarding error rate and early retention.
4. **Decision rules, fixed before results.** Roll out only if the primary increase is statistically significant, at least the practical-significance threshold, and no guardrail deterioration is detected. A significant result without a threshold set in advance gives no rollout recommendation. All outcomes are in [docs/decision_framework.md](docs/decision_framework.md).
5. **Result and decision.** Below: a significant +3.8 pp on synthetic data, and still no rollout.
6. **Next evidence.** What a real run would need is at the end of the next section.

## Demo result at a glance

Synthetic demo, scenario `positive`, seed `20261226`, 4,000 eligible users. All numbers below are written by the code to `reports/analysis.md`.

| Metric | Control | Treatment | Difference, treatment minus control | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordered or clicked to activate a card (primary) | 31.7% (626 / 1,972) | 35.5% (720 / 2,028) | +3.8 pp | +0.8 to +6.7 pp | 0.012 |
| Onboarding error rate (guardrail, harm = increase) | 8.2% | 8.8% | +0.6 pp | -1.1 to +2.3 pp | 0.49 |
| Early retention (guardrail, harm = decrease) | 22.7% | 22.3% | -0.4 pp | -3.0 to +2.2 pp | 0.77 |

![Treatment minus control with 95% confidence intervals for the primary metric and guardrails on the synthetic demo](docs/images/demo_effect_chart.svg)

**Decision: no rollout recommendation.** The primary difference is statistically significant at alpha 0.05, and no guardrail deterioration was detected. That is still not enough:

- No practical-significance threshold was fixed before analysis, so the outcome is `threshold_not_set`. Statistical significance is not practical value, and the threshold must not be chosen after seeing +3.8 pp.
- No planned sample size was registered, so the result is exploratory, not confirmatory.
- Not detecting guardrail deterioration does not prove the guardrails are safe.
- The data are synthetic. This shows the process, not a bank outcome.

**Evidence needed before a real rollout decision:**

- a practical-significance threshold and planned group sizes fixed in the config before the run, with the sample size calculated from the bank's own baseline;
- a run on the bank's data in the same input format, which is confirmatory only if both groups reach the planned size and every activation window is closed;
- a successful-activation event in the data, to see whether more clicks lead to more cards actually activated;
- an explanation of the exposure mismatches, where the shown variant differed from the assigned one (43 in the demo).

The full product reading is in [reports/product_decision.md](reports/product_decision.md).

## What you need

- Git
- Python 3.12, 3.13 or 3.14, with `venv`. CI runs the tests and the demo on all three. Python 3.11 and older are not supported, because the pinned numpy 2.5.5 needs Python 3.12 or newer.
- Docker with Docker Compose, only if you want the optional PostgreSQL database

The analysis itself reads CSV files and does not require PostgreSQL.

## Run the demo

```bash
git clone https://github.com/maratgasparian/bank-onboarding-ab-test.git
cd bank-onboarding-ab-test
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash scripts/run_demo.sh
```

`scripts/run_demo.sh` generates the synthetic demo tables, validates them, and writes `reports/data_quality.json`, `reports/analysis.json`, the readable report `reports/analysis.md`, and the chart `reports/effect_chart.svg`. The JSON printed in the terminal is the data-quality check. At the end the script prints where the readable report is.

The generator scenarios are `null`, `positive` and `negative`:

```bash
python3 database/seed_data.py --output data/synthetic --scenario null --seed 20261226
```

A scenario does not guarantee a statistically significant result.

## Use your own data

Put contract tables in one directory:

- `users.csv`
- `experiment_assignments.csv`
- `events.csv`
- `experiment_exposures.csv` (optional)

Copy `config/experiment.example.json`, then set the event names, windows, planned allocation, `data_as_of` and `data_source_label` for that extract. Set `data_source_label` to `real` for a company extract. If a rollout decision is needed, set `practical_significance_threshold` before the analysis. Do not choose that threshold after seeing the result, and do not change the analysis code to fit one file.

```bash
python3 -m src.validation --input path/to/extract --config path/to/config.json --report reports/data_quality.json
python3 analysis/analyze.py --input path/to/extract --config path/to/config.json --output reports/analysis.json --markdown reports/analysis.md
python3 analysis/plot_results.py --result reports/analysis.json --output reports/effect_chart.svg
```

If the input does not match the contract, or none of the configured activation events appear in the data, the run stops with an error that says what is missing. The contract is described in [docs/data_contract.md](docs/data_contract.md).

## Optional PostgreSQL

The demo and the analysis do not need PostgreSQL, Docker, or `psql`. They read CSV files.

A repository cannot install Docker on your computer. If you want the optional database, install [Docker Desktop](https://docs.docker.com/get-started/get-docker/) and start it. Then run:

```bash
bash scripts/setup_postgres.sh
```

That command starts PostgreSQL 16 in Docker Compose and downloads the PostgreSQL image if needed. It loads `data/synthetic`, and generates those demo tables first if they are missing. It uses `psql` inside the container, so you do not install `psql` separately.

If Docker is missing, the script says that PostgreSQL is optional and that the CSV demo still works. It does not stop with `command not found`.

Stop the database with `docker compose down`. To delete the local database volume as well, use `docker compose down -v`.


## Sample size

The planned sample size is calculated only from planning inputs in the config: `baseline_rate`, `mde`, `alpha`, and `power`. These are not taken from the synthetic demo. In `config/experiment.example.json`, `baseline_rate` and `mde` are empty, and `alpha` and `power` start at 0.05 and 0.80. If `baseline_rate` or `mde` is missing, the command stops with an error. The design is two-sided.

```bash
python3 src/sample_size.py path/to/planning-config.json
```

Running this on `config/experiment.example.json` stops on purpose, because `baseline_rate` and `mde` are still empty there. Fill those two fields in a copy of the config before calculating the sample size.

The calculated group sizes can be copied into `planned_n_control` and `planned_n_treatment`. If those fields are set and a group is still short, the confirmatory effect is not computed. If they are empty, the effect is computed but labeled exploratory, and the report says that the planned sample was not registered.

`planned_allocation` uses the variant names from `variants`. If those names are not `control` and `treatment`, set `control_variant` and `treatment_variant`. The design is in [docs/experiment_plan.md](docs/experiment_plan.md).

## Method validation

`python3 analysis/simulate_methods.py` checks the false-positive rate, power and interval coverage of the analysis method by simulation, with illustrative rates rather than a bank baseline. This is a check of the method, not an experiment result. Results: [docs/method_validation.md](docs/method_validation.md).

## Tests

```bash
python3 -m unittest discover -s tests
```

## Documents

- [docs/product_brief.md](docs/product_brief.md): product problem, hypothesis, metric and decision
- [docs/metric_specification.md](docs/metric_specification.md): metric definitions
- [docs/experiment_plan.md](docs/experiment_plan.md): experiment design
- [docs/data_contract.md](docs/data_contract.md): input contract
- [docs/synthetic_data.md](docs/synthetic_data.md): demo generator
- [analysis/analysis_plan.md](analysis/analysis_plan.md): analysis plan
- [docs/decision_framework.md](docs/decision_framework.md): decision rules
- [docs/portfolio_narrative.md](docs/portfolio_narrative.md): short product narrative
- [reports/product_decision.md](reports/product_decision.md): product reading of the synthetic demo result
