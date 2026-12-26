-- Minimal PostgreSQL schema for the bank onboarding A/B test.
-- The analysis reads these tables through the input contract in docs/data_contract.md.
-- No personal data: user_id is a pseudonymous key.

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    registered_at TIMESTAMPTZ NOT NULL,
    is_first_registration BOOLEAN
);

CREATE TABLE IF NOT EXISTS experiment_assignments (
    experiment_id TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES users (user_id),
    variant TEXT NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (experiment_id, user_id)
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users (user_id),
    event_name TEXT NOT NULL,
    event_ts TIMESTAMPTZ NOT NULL,
    event_status TEXT
);

-- Optional. If absent, group contamination cannot be checked.
CREATE TABLE IF NOT EXISTS experiment_exposures (
    experiment_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    variant_shown TEXT NOT NULL,
    exposed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (experiment_id, user_id, exposed_at),
    FOREIGN KEY (experiment_id, user_id)
        REFERENCES experiment_assignments (experiment_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_events_user_ts ON events (user_id, event_ts);
CREATE INDEX IF NOT EXISTS idx_assignments_experiment ON experiment_assignments (experiment_id);
