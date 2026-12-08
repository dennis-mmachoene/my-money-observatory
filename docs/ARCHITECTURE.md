# Architecture

```mermaid
flowchart LR
  UI[React frontend<br/>Vite, Tailwind, Recharts] -->|Supabase JWT| API[FastAPI backend]
  UI -->|sign in| AUTH[Supabase Auth]
  API --> ETL[ETL pipeline<br/>extract, validate, transform, load]
  API --> AN[Analytics engine<br/>deterministic metrics]
  API --> ML[ML service<br/>classifier, anomalies, forecasts]
  API --> AI[AI analyst<br/>Claude tool calling]
  AI -->|tools| AN
  AI -->|tools| ML
  AI --> MEM[Conversation memory]
  ETL --> DB[(Supabase Postgres)]
  AN --> DB
  ML --> DB
  MEM --> DB
```

| Module | Folder | Phase |
|---|---|---|
| ETL: extractors | `backend/app/etl/extract/` | 1 |
| ETL: cleaning, fingerprints, checks | `backend/app/etl/transform/` | 1 |
| ETL: loader and import service | `backend/app/etl/load.py`, `service.py` | 1 |
| API and auth | `backend/app/api/`, `backend/app/main.py` | 1 |
| Database models | `backend/app/models.py` | 1 |
| Analytics engine | `backend/app/analytics/` | 2 |
| ML service | `backend/app/ml/` | 3 |
| Security: headers, rate limits | `backend/app/api/security.py` | 4 |
| Your data: export and deletion | `backend/app/account.py`, `backend/app/api/routes/account.py` | 4 |
| Migration runner | `backend/app/migrate.py`, `backend/scripts/migrate.py` | 4 |
| Your rules | `backend/app/analytics/rules.py`, `backend/app/api/routes/rules.py` | 5 |
| Analyst: privacy, tools, conversation loop | `backend/app/ai/`, `backend/app/api/routes/analyst.py` | 6 |
| Frontend | `frontend/` | 5 |

## Rules that hold everywhere

- Money is integer cents. Never floats.
- Every row of user data carries `user_id`, and every query filters on it.
- Numbers shown to the user come from deterministic code. ML outputs carry a confidence and are labelled
  as estimates. LLM text only explains numbers it was given by tools.
- History is append-only: imports never delete transactions; user edits are recorded in `audit_log`.

## Tables

| Table | Purpose |
|---|---|
| `accounts` | One per bank account; masked number and hash only |
| `imports` | Every upload, its counts, warnings and status |
| `transactions` | One row per real money movement; unique per user and fingerprint |
| `transaction_sources` | Which imports contained each transaction (lineage) |
| `possible_duplicates` | Look-alike rows for the user to confirm or dismiss |
| `audit_log` | Append-only record of user edits |
| `ml_model_runs` | Each classifier training run: data size, scores, accepted or not (Phase 3) |
| `anomaly_feedback` | Unusual items the user dismissed or confirmed (Phase 3) |
| `user_rules` | Rules the user taught the app, applied to past and future transactions |
| `conversations` | Conversations with the analyst (Phase 6) |
| `conversation_messages` | Each question and answer, tools used, checked amounts, charts, saved goals, tokens (Phase 6) |
| `goals` | Goals the analyst remembers between conversations (Phase 6) |
