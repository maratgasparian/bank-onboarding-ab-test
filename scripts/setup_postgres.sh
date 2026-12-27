#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

input_dir="${1:-data/synthetic}"

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  cat >&2 << 'MSG'
PostgreSQL loading is optional. The analysis reads CSV files and does not need Docker or psql.
Run the demo with: bash scripts/run_demo.sh

To load the optional database, install Docker Desktop and start it:
  https://docs.docker.com/get-started/get-docker/
Then run this script again:
  bash scripts/setup_postgres.sh

Docker Compose downloads PostgreSQL 16. A separate psql install is not required.
MSG
  exit 2
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker is installed, but the Docker engine is not running. Start Docker Desktop, then run: bash scripts/setup_postgres.sh" >&2
  echo "The analysis does not need Docker: bash scripts/run_demo.sh" >&2
  exit 2
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
fi

if [[ "$input_dir" == "data/synthetic" && ! -f data/synthetic/users.csv ]]; then
  python3 database/seed_data.py --output data/synthetic --scenario positive --seed 20261226
fi

echo "Starting PostgreSQL 16 with Docker Compose. The image is downloaded if it is not already present."
docker compose up -d

db_user="abtest"
db_name="abtest"
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
  db_user="${POSTGRES_USER:-abtest}"
  db_name="${POSTGRES_DB:-abtest}"
fi

ready=0
for _ in $(seq 1 40); do
  if docker compose exec -T postgres pg_isready -U "$db_user" -d "$db_name" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
if [[ "$ready" -ne 1 ]]; then
  echo "PostgreSQL did not become ready. Check: docker compose logs postgres" >&2
  exit 1
fi

bash scripts/load_postgres.sh "$input_dir"
echo "Optional PostgreSQL is ready. Stop it with: docker compose down"
