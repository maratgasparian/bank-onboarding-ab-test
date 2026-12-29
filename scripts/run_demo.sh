#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 database/seed_data.py --output data/synthetic --scenario positive --seed 20261226
python3 -m src.validation \
  --input data/synthetic \
  --config config/experiment.demo.json \
  --report reports/data_quality.json
python3 analysis/analyze.py \
  --users data/synthetic/users.csv \
  --assignments data/synthetic/experiment_assignments.csv \
  --events data/synthetic/events.csv \
  --config config/experiment.demo.json \
  --output reports/analysis.json \
  --markdown reports/analysis.md
python3 analysis/plot_results.py \
  --result reports/analysis.json \
  --output reports/effect_chart.svg

echo
echo "Demo finished. The analysis does not need PostgreSQL."
echo "Readable report: reports/analysis.md"
echo "Effect chart:    reports/effect_chart.svg"
echo "Product reading: reports/product_decision.md"
