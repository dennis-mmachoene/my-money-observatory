-- 001_initial.sql: My Money Observatory schema for Supabase Postgres.
-- Generated from backend/app/models.py (python -m scripts.dump_schema). Run once in the Supabase SQL editor.
-- Money columns are BIGINT cents.

BEGIN;

CREATE TABLE accounts (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	bank VARCHAR(40) NOT NULL, 
	account_key VARCHAR(64) NOT NULL, 
	account_mask VARCHAR(20) NOT NULL, 
	account_holder VARCHAR(120), 
	currency VARCHAR(3) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_account_user_key UNIQUE (user_id, account_key)
);
CREATE INDEX ix_accounts_user_id ON accounts (user_id);

CREATE TABLE audit_log (
	id SERIAL NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	entity VARCHAR(40) NOT NULL, 
	entity_id VARCHAR(64) NOT NULL, 
	action VARCHAR(40) NOT NULL, 
	before JSON, 
	after JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_audit_log_user_id ON audit_log (user_id);

CREATE TABLE imports (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	account_id VARCHAR(36), 
	filename VARCHAR(255) NOT NULL, 
	file_sha256 VARCHAR(64) NOT NULL, 
	source_type VARCHAR(10) NOT NULL, 
	bank VARCHAR(40) NOT NULL, 
	period_start DATE, 
	period_end DATE, 
	status VARCHAR(20) NOT NULL, 
	rows_extracted INTEGER NOT NULL, 
	rows_inserted INTEGER NOT NULL, 
	rows_duplicate INTEGER NOT NULL, 
	rows_enriched INTEGER NOT NULL, 
	rows_skipped INTEGER NOT NULL, 
	rows_possible_duplicate INTEGER NOT NULL, 
	rows_needing_review INTEGER NOT NULL, 
	warnings JSON NOT NULL, 
	error TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(account_id) REFERENCES accounts (id)
);
CREATE INDEX ix_imports_user_id ON imports (user_id);
CREATE INDEX ix_imports_file_sha256 ON imports (file_sha256);

CREATE TABLE transactions (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	account_id VARCHAR(36) NOT NULL, 
	fingerprint VARCHAR(64) NOT NULL, 
	posting_date DATE NOT NULL, 
	transaction_at TIMESTAMP WITHOUT TIME ZONE, 
	description VARCHAR(500) NOT NULL, 
	original_description VARCHAR(500), 
	normalized_description VARCHAR(500) NOT NULL, 
	merchant VARCHAR(200), 
	amount_cents BIGINT NOT NULL, 
	balance_cents BIGINT, 
	currency VARCHAR(3) NOT NULL, 
	direction VARCHAR(3) NOT NULL, 
	is_fee BOOLEAN NOT NULL, 
	tx_type VARCHAR(40) NOT NULL, 
	bank_parent_category VARCHAR(80), 
	bank_category VARCHAR(80), 
	category VARCHAR(80), 
	category_source VARCHAR(20), 
	category_confidence DOUBLE PRECISION, 
	is_internal_transfer BOOLEAN NOT NULL, 
	needs_review BOOLEAN NOT NULL, 
	review_reasons JSON NOT NULL, 
	user_note TEXT, 
	user_flag VARCHAR(20), 
	best_source VARCHAR(10) NOT NULL, 
	first_import_id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tx_user_fingerprint UNIQUE (user_id, fingerprint), 
	FOREIGN KEY(account_id) REFERENCES accounts (id), 
	FOREIGN KEY(first_import_id) REFERENCES imports (id)
);
CREATE INDEX ix_tx_user_date ON transactions (user_id, posting_date);
CREATE INDEX ix_transactions_user_id ON transactions (user_id);
CREATE INDEX ix_transactions_tx_type ON transactions (tx_type);
CREATE INDEX ix_transactions_category ON transactions (category);
CREATE INDEX ix_transactions_merchant ON transactions (merchant);
CREATE INDEX ix_tx_user_dup ON transactions (user_id, account_id, posting_date, amount_cents);
CREATE INDEX ix_transactions_account_id ON transactions (account_id);

CREATE TABLE possible_duplicates (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	import_id VARCHAR(36) NOT NULL, 
	transaction_id VARCHAR(36) NOT NULL, 
	existing_transaction_id VARCHAR(36) NOT NULL, 
	reason VARCHAR(200) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES imports (id) ON DELETE CASCADE, 
	FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE CASCADE, 
	FOREIGN KEY(existing_transaction_id) REFERENCES transactions (id) ON DELETE CASCADE
);
CREATE INDEX ix_possible_duplicates_user_id ON possible_duplicates (user_id);

CREATE TABLE transaction_sources (
	id SERIAL NOT NULL, 
	transaction_id VARCHAR(36) NOT NULL, 
	import_id VARCHAR(36) NOT NULL, 
	source_row INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_txsrc UNIQUE (transaction_id, import_id), 
	FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE CASCADE, 
	FOREIGN KEY(import_id) REFERENCES imports (id) ON DELETE CASCADE
);
CREATE INDEX ix_transaction_sources_import_id ON transaction_sources (import_id);

-- Row level security: the API connects with a privileged role and filters by user_id itself;
-- RLS is a second wall so a leaked anon/authenticated key can never read another person's data.
ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON accounts FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON audit_log FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE imports ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON imports FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON transactions FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE possible_duplicates ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON possible_duplicates FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE transaction_sources ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON transaction_sources FOR SELECT USING (EXISTS (SELECT 1 FROM transactions t WHERE t.id = transaction_id AND t.user_id = auth.uid()::text));
-- audit_log is append-only: no UPDATE or DELETE policy exists, and the API never issues them.

COMMIT;
