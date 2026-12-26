-- Load contract CSV files into PostgreSQL.
--
-- psql does not expand a variable inside a \copy file name, so this file
-- loads the demo directory data/synthetic.
-- For another directory, use:
--   bash scripts/load_postgres.sh path/to/extract
--
-- experiment_exposures is optional. If data/synthetic/experiment_exposures.csv
-- is absent, skip the last command.
-- The analysis can also read the CSV files directly. Loading them into PostgreSQL is optional.

\set ON_ERROR_STOP on

TRUNCATE experiment_exposures, events, experiment_assignments, users;

\copy users FROM 'data/synthetic/users.csv' WITH (FORMAT csv, HEADER true)
\copy experiment_assignments FROM 'data/synthetic/experiment_assignments.csv' WITH (FORMAT csv, HEADER true)
\copy events FROM 'data/synthetic/events.csv' WITH (FORMAT csv, HEADER true)
\copy experiment_exposures FROM 'data/synthetic/experiment_exposures.csv' WITH (FORMAT csv, HEADER true)
