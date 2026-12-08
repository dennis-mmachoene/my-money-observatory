-- 005_goals_and_charts.sql: goals the analyst remembers, and charts in answers.
-- Run with: python -m scripts.migrate

BEGIN;

CREATE TABLE goals (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	text VARCHAR(200) NOT NULL,
	conversation_id VARCHAR(36),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE SET NULL
);
CREATE INDEX ix_goals_user_id ON goals (user_id);

ALTER TABLE conversation_messages ADD COLUMN charts JSON NOT NULL DEFAULT '[]';
ALTER TABLE conversation_messages ADD COLUMN goals_saved JSON NOT NULL DEFAULT '[]';

-- Same lockdown as 003 and 004.
ALTER TABLE goals ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
	r text;
BEGIN
	FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
		IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
			EXECUTE format('REVOKE ALL ON TABLE goals FROM %I', r);
		END IF;
	END LOOP;
END $$;

COMMIT;
