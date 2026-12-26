#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

input_dir="${1:-data/synthetic}"
if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "Set DATABASE_URL, for example postgresql://abtest:abtest_local_only@127.0.0.1:5432/abtest" >&2
  exit 2
fi
if [[ ! -f "$input_dir/users.csv" || ! -f "$input_dir/experiment_assignments.csv" || ! -f "$input_dir/events.csv" ]]; then
  echo "Input directory $input_dir is missing users.csv, experiment_assignments.csv, or events.csv." >&2
  exit 2
fi

psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "TRUNCATE experiment_exposures, events, experiment_assignments, users;"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "\\copy users FROM '${input_dir}/users.csv' WITH (FORMAT csv, HEADER true)"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "\\copy experiment_assignments FROM '${input_dir}/experiment_assignments.csv' WITH (FORMAT csv, HEADER true)"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "\\copy events FROM '${input_dir}/events.csv' WITH (FORMAT csv, HEADER true)"
if [[ -f "$input_dir/experiment_exposures.csv" ]]; then
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "\\copy experiment_exposures FROM '${input_dir}/experiment_exposures.csv' WITH (FORMAT csv, HEADER true)"
else
  echo "experiment_exposures.csv is absent: group contamination cannot be checked."
fi
