#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

input_dir="${1:-data/synthetic}"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

explain_missing_tools() {
  cat >&2 << 'MSG'
PostgreSQL loading is optional. The analysis reads CSV files and does not need Docker or psql.
Run the demo with: bash scripts/run_demo.sh

To load the optional database, install Docker Desktop and start it:
  https://docs.docker.com/get-started/get-docker/
Then run:
  bash scripts/setup_postgres.sh

Docker Compose downloads PostgreSQL 16. A separate psql install is not required.
MSG
}

if [[ ! -f "$input_dir/users.csv" || ! -f "$input_dir/experiment_assignments.csv" || ! -f "$input_dir/events.csv" ]]; then
  echo "Input directory $input_dir is missing users.csv, experiment_assignments.csv, or events.csv." >&2
  echo "Generate the demo tables first: bash scripts/run_demo.sh" >&2
  exit 2
fi

db_user="${POSTGRES_USER:-abtest}"
db_name="${POSTGRES_DB:-abtest}"
mode=""

if command -v psql >/dev/null 2>&1 && [[ -n "${DATABASE_URL:-}" ]]; then
  mode="host"
elif command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  mode="docker"
elif command -v psql >/dev/null 2>&1; then
  echo "Set DATABASE_URL, for example postgresql://abtest:abtest_local_only@127.0.0.1:5432/abtest" >&2
  exit 2
else
  explain_missing_tools
  exit 2
fi

run_sql_file() {
  local file="$1"
  if [[ "$mode" == "host" ]]; then
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$file"
  else
    # The container does not see the repository files, so send the SQL on stdin.
    docker compose exec -T postgres psql -U "$db_user" -d "$db_name" -v ON_ERROR_STOP=1 < "$file"
  fi
}

run_sql() {
  if [[ "$mode" == "host" ]]; then
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 "$@"
  else
    docker compose exec -T postgres psql -U "$db_user" -d "$db_name" -v ON_ERROR_STOP=1 "$@"
  fi
}

copy_table() {
  local table="$1"
  local file="$2"
  if [[ "$mode" == "host" ]]; then
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "COPY ${table} FROM STDIN WITH (FORMAT csv, HEADER true)" < "$file"
  else
    docker compose exec -T postgres psql -U "$db_user" -d "$db_name" -v ON_ERROR_STOP=1 -c "COPY ${table} FROM STDIN WITH (FORMAT csv, HEADER true)" < "$file"
  fi
}

if [[ "$mode" == "docker" ]]; then
  if ! docker info >/dev/null 2>&1; then
    echo "Docker is installed, but the Docker engine is not running. Start Docker Desktop, then retry." >&2
    echo "The analysis does not need Docker: bash scripts/run_demo.sh" >&2
    exit 2
  fi
  if ! docker compose exec -T postgres pg_isready -U "$db_user" -d "$db_name" >/dev/null 2>&1; then
    echo "The PostgreSQL container is not running. Start it with: bash scripts/setup_postgres.sh" >&2
    exit 2
  fi
fi

run_sql_file database/schema.sql
run_sql -c "TRUNCATE experiment_exposures, events, experiment_assignments, users;"
copy_table users "$input_dir/users.csv"
copy_table experiment_assignments "$input_dir/experiment_assignments.csv"
copy_table events "$input_dir/events.csv"
if [[ -f "$input_dir/experiment_exposures.csv" ]]; then
  copy_table experiment_exposures "$input_dir/experiment_exposures.csv"
else
  echo "experiment_exposures.csv is absent: group contamination cannot be checked."
fi

echo "Loaded $input_dir into PostgreSQL."
