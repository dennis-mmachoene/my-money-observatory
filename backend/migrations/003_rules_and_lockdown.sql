-- 003_rules_and_lockdown.sql: your rules, and no browser access to any table.
-- Run with: python -m scripts.migrate

BEGIN;

-- 1. Rules you teach the app (replaces the old git-ignored local_rules.json file).
CREATE TABLE user_rules (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	action VARCHAR(20) NOT NULL,
	category VARCHAR(80),
	match_type VARCHAR(10) NOT NULL,
	pattern VARCHAR(200) NOT NULL,
	direction VARCHAR(3) NOT NULL,
	label VARCHAR(200) NOT NULL,
	source VARCHAR(10) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_user_rule UNIQUE (user_id, match_type, pattern, direction)
);
CREATE INDEX ix_user_rules_user_id ON user_rules (user_id);

-- 2. Which rule last set a transaction. Deleting a rule clears the link (the API resets those rows first).
ALTER TABLE transactions ADD COLUMN rule_id VARCHAR(36);
ALTER TABLE transactions ADD CONSTRAINT transactions_rule_id_fkey
	FOREIGN KEY (rule_id) REFERENCES user_rules (id) ON DELETE SET NULL;
CREATE INDEX ix_transactions_rule_id ON transactions (rule_id);

-- 3. Lockdown. Only the API talks to the database, as the table owner (owners bypass row level
-- security). The browser only uses Supabase for sign-in, never for data. So every table keeps row
-- level security ON with NO policies, and Supabase's public roles get no privileges at all. Even a
-- leaked browser key, or the Data API left switched on, then reads nothing.
-- On plain Postgres (CI) the anon and authenticated roles do not exist, so those steps are skipped.
DROP POLICY IF EXISTS own_rows ON accounts;
DROP POLICY IF EXISTS own_rows ON audit_log;
DROP POLICY IF EXISTS own_rows ON imports;
DROP POLICY IF EXISTS own_rows ON transactions;
DROP POLICY IF EXISTS own_rows ON possible_duplicates;
DROP POLICY IF EXISTS own_rows ON transaction_sources;
DROP POLICY IF EXISTS own_rows ON ml_model_runs;
DROP POLICY IF EXISTS own_rows ON anomaly_feedback;

DO $$
DECLARE
	t text;
	r text;
BEGIN
	FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = current_schema() LOOP
		EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
		FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
			IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
				EXECUTE format('REVOKE ALL ON TABLE %I FROM %I', t, r);
			END IF;
		END LOOP;
	END LOOP;
	FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
		IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
			EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM %I', current_schema(), r);
			EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON TABLES FROM %I', current_schema(), r);
			EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON SEQUENCES FROM %I', current_schema(), r);
		END IF;
	END LOOP;
END $$;

COMMIT;
