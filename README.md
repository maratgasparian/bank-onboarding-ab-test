# Bank onboarding A/B test

A portfolio case study of a product experiment. A fictional bank tests whether a simplified onboarding changes the share of newly registered users who order a card or click to activate a card.

**The included demo data are synthetic. Demo findings are not evidence about a real bank.**

This repository is not a production deployment and does not claim a business impact.

## Product question

Some new users do not reach the step that lets them get a debit or credit card. The experiment compares the current onboarding (control) with a simplified onboarding (treatment).

The primary metric is the share of eligible assigned users who, at least once in the activation window, clicked "activate card" or "deliver card to address". That is a click, not proven access to the card.

Guardrails are the onboarding error rate and early retention. Onboarding completion and successful card activation, when the data contain it, are diagnostics.

The decision rules are fixed before results are read. See [docs/decision_framework.md](docs/decision_framework.md).

## What you need

- Git
- Python 3, with `venv`. The project was tested on Python 3.13.
- Docker with Docker Compose, only if you want the optional PostgreSQL database

The analysis itself reads CSV files and does not require PostgreSQL.

## Run the demo

```bash
git clone <repository-url>
cd <repository-directory>
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash scripts/run_demo.sh
```

`scripts/run_demo.sh` generates the synthetic demo tables, validates them, and writes `reports/data_quality.json` and `reports/analysis.json`.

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

Copy `config/experiment.example.json`, then set the event names, windows, planned allocation, `data_as_of` and `data_source_label` for that extract. Do not change the analysis code to fit one file.

```bash
python3 -m src.validation --input path/to/extract --config path/to/config.json --report reports/data_quality.json
python3 analysis/analyze.py --input path/to/extract --config path/to/config.json --output reports/analysis.json
```

If the input does not match the contract, or none of the configured activation events appear in the data, the run stops with an error that says what is missing. The contract is described in [docs/data_contract.md](docs/data_contract.md).

## Optional PostgreSQL

```bash
cp .env.example .env
docker compose up -d
export DATABASE_URL=postgresql://abtest:abtest_local_only@127.0.0.1:5432/abtest
bash scripts/load_postgres.sh data/synthetic
```

Stop the database with `docker compose down`. To delete the local database volume as well, use `docker compose down -v`.


## Sample size

The planned sample size is calculated only from planning inputs in the config: `baseline_rate`, `mde`, `alpha`, and `power`. These are not taken from the synthetic demo. If `baseline_rate` or `mde` is missing, the command stops with an error.

```bash
python3 src/sample_size.py path/to/planning-config.json
```

`planned_allocation` uses the variant names from `variants`. If those names are not `control` and `treatment`, set `control_variant` and `treatment_variant`. The design is in [docs/experiment_plan.md](docs/experiment_plan.md).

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
