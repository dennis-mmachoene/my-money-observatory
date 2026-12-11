-- 007_goal_confirmation.sql: a goal the analyst saves waits for the person to confirm it (audit F18),
-- so a crafted payment reference cannot quietly plant a goal. Goals saved before this stay confirmed.
-- Run with: python -m scripts.migrate

BEGIN;

ALTER TABLE goals ADD COLUMN confirmed BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE goals ALTER COLUMN confirmed DROP DEFAULT;

COMMIT;
