-- 006_ai_usage.sql: tokens recorded after every AI call, so the daily allowance counts failed
-- and abandoned answers too (audit F6). Run with: python -m scripts.migrate

BEGIN;

CREATE TABLE ai_usage (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	model VARCHAR(60) NOT NULL,
	tokens INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_ai_usage_user_id ON ai_usage (user_id);
CREATE INDEX ix_ai_usage_created_at ON ai_usage (created_at);

-- Same lockdown as 003 to 005.
ALTER TABLE ai_usage ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
	r text;
BEGIN
	FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
		IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
			EXECUTE format('REVOKE ALL ON TABLE ai_usage FROM %I', r);
		END IF;
	END LOOP;
END $$;

COMMIT;
