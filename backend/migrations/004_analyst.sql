-- 004_analyst.sql: conversations with the analyst (Phase 6).
-- Run with: python -m scripts.migrate

BEGIN;

CREATE TABLE conversations (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	title VARCHAR(80) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_conversations_user_id ON conversations (user_id);

CREATE TABLE conversation_messages (
	id SERIAL NOT NULL,
	conversation_id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	role VARCHAR(10) NOT NULL,
	text TEXT NOT NULL,
	figures JSON NOT NULL,
	unchecked JSON NOT NULL,
	tools_used JSON NOT NULL,
	model VARCHAR(60),
	tokens INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
);
CREATE INDEX ix_conversation_messages_user_created ON conversation_messages (user_id, created_at);
CREATE INDEX ix_conversation_messages_conversation_id ON conversation_messages (conversation_id);

-- Same lockdown as 003: row level security on with no policies, and no access for Supabase's
-- public roles. Only the API, as the table owner, reads and writes these tables.
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_messages ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
	r text;
BEGIN
	FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
		IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
			EXECUTE format('REVOKE ALL ON TABLE conversations, conversation_messages FROM %I', r);
			EXECUTE format('REVOKE ALL ON SEQUENCE conversation_messages_id_seq FROM %I', r);
		END IF;
	END LOOP;
END $$;

COMMIT;
