-- 002_ml.sql: tables for Phase 3 (machine learning). Run after 001_initial.sql.
-- Generated from backend/app/models.py (python -m scripts.dump_schema).

BEGIN;

CREATE TABLE ml_model_runs (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	kind VARCHAR(40) NOT NULL,
	status VARCHAR(20) NOT NULL,
	samples INTEGER NOT NULL,
	metrics JSON NOT NULL,
	applied INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_ml_model_runs_user_id ON ml_model_runs (user_id);

CREATE TABLE anomaly_feedback (
	id SERIAL NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	anomaly_key VARCHAR(120) NOT NULL,
	status VARCHAR(20) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_anomaly_feedback UNIQUE (user_id, anomaly_key)
);
CREATE INDEX ix_anomaly_feedback_user_id ON anomaly_feedback (user_id);

-- Row level security, as in 001: a signed-in user can read only their own rows.
-- Writes go through the API (service role), which always filters by user_id.
ALTER TABLE ml_model_runs ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON ml_model_runs FOR SELECT USING (user_id = auth.uid()::text);
ALTER TABLE anomaly_feedback ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON anomaly_feedback FOR SELECT USING (user_id = auth.uid()::text);

COMMIT;
