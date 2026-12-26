-- Quality checks over the contract tables in PostgreSQL.
-- Event names and the activation window come from the experiment config.
-- Replace the literals below with the values from that config before running.
-- These queries report findings. They do not rewrite the input.

-- Duplicate assignments within one experiment.
SELECT experiment_id, user_id, COUNT(*) AS n
FROM experiment_assignments
GROUP BY experiment_id, user_id
HAVING COUNT(*) > 1;

-- Assignments whose user is missing from users.
SELECT a.experiment_id, a.user_id
FROM experiment_assignments a
LEFT JOIN users u ON u.user_id = a.user_id
WHERE u.user_id IS NULL;

-- Assignment counts by variant. Compare these counts with planned_allocation.
SELECT experiment_id, variant, COUNT(*) AS n_users
FROM experiment_assignments
GROUP BY experiment_id, variant
ORDER BY experiment_id, variant;

-- Events recorded before the user's assignment.
SELECT e.event_id, e.user_id, e.event_name, e.event_ts, a.assigned_at
FROM events e
JOIN experiment_assignments a ON a.user_id = e.user_id
WHERE e.event_ts < a.assigned_at;

-- Users shown a variant that differs from their assignment.
-- If experiment_exposures was not loaded, this check cannot be run.
SELECT x.experiment_id, x.user_id, a.variant, x.variant_shown
FROM experiment_exposures x
JOIN experiment_assignments a
  ON a.experiment_id = x.experiment_id
 AND a.user_id = x.user_id
WHERE x.variant_shown <> a.variant;

-- Events whose user is missing from users.
SELECT e.event_id, e.user_id, e.event_name, e.event_ts
FROM events e
LEFT JOIN users u ON u.user_id = e.user_id
WHERE u.user_id IS NULL;

-- Events later than the extract time.
-- Pass data_as_of from the experiment config. Do not use the demo date.
-- psql -v data_as_of='<data_as_of from the config>' -f sql/data_quality_checks.sql
SELECT event_id, user_id, event_name, event_ts
FROM events
WHERE event_ts > TIMESTAMPTZ :'data_as_of';

