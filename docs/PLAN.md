# My Money Observatory: build plan

Each phase ends with working code, tests, docs and green CI. Each phase is built
on its own branch, opened as a pull request with `gh pr create`, and merged with
`gh pr merge` once CI passes.

| Phase | Branch | What it delivers | Status |
|---|---|---|---|
| 0 | `main` | Repo layout, plan, CI workflows, security rules | Done |
| 1 | `phase-1-etl` | Statement import pipeline (Capitec CSV + PDF), dedup, import history, upload API | Done |
| 2 | `phase-2-analytics` | Financial intelligence engine (deterministic numbers) and rule-based categories | Done |
| 3 | `phase-3-ml` | Machine learning service: classifier, anomalies, clusters, recurring, forecasts | Done |
| 4 | `phase-4-security` | Supabase sign-in checks, migration runner, rate limits, audit trail, export and account deletion | Done |
| 5 | `phase-5-frontend` | React observatory: dashboard, six observatories, transaction explorer | Done |
| 6 | `phase-6-analyst` | Claude conversational analyst with tool calling (19 tools), goals, charts, briefing and search | Done |
| 6.5 | `fix/*` | Fixes from the external audit (privacy, month coverage, figure check, phone layout, scaling) | In progress |
| 7 | `phase-7-production` | Deployment (no Docker), monitoring, backups, sign-up limits, POPIA notice, release checklist | Planned |

## Phase 1: ETL pipeline (done)

- Extract: Capitec CSV and text PDF. Scanned PDFs are detected and refused with a clear message (OCR comes later).
- Transform: integer cents, standard dates, cleaned descriptions, merchant names, transaction types
  (card, debit order, ATM, cash send, PayShap, EFT, prepaid, fee, interest, refund, own transfer).
- Own-account transfers: marked only on strong evidence (bank transfer category, savings pockets).
  Payments that mention your first name are flagged for review, never assumed.
- Load: fingerprint per transaction, unique constraint, one database transaction per import,
  lineage of which files contained each row, possible duplicates recorded separately, nothing deleted.
- Enrichment: a CSV row fills in detail (exact time, original description, bank category) for the
  same row first seen in a PDF.
- Integrity checks: daily running-balance reconciliation, PDF opening and closing balances,
  Capitec's 2,000-row export cap, pending transactions left out.

Done when: importing all statements twice gives the same database, and the sum of all
transactions equals the latest closing balance. Both were verified on a real six-year statement history.

## Phase 2: Financial intelligence engine (done, see ANALYTICS.md)

All numbers come from deterministic Python, never from an LLM.

- Category taxonomy (own, stable) mapped from Capitec categories plus merchant rules, with
  `category_source` = rule, model or user. User corrections always win.
- Income: monthly totals, sources, salary versus other income (only when evidence supports it),
  consistency (coefficient of variation), changes over time.
- Expenses: monthly totals, essential versus discretionary, by category and merchant, daily average,
  month-on-month change, internal transfers excluded.
- Behaviour signals with evidence: frequent small purchases, takeaway share of food, subscriptions,
  repeated ATM withdrawals and their fees, spending right after payday, month-end spending, avoidable fees,
  lifestyle inflation (spend growth versus income growth).
- Health: income-to-expense ratio, surplus or deficit, fixed and discretionary ratios, estimated
  savings rate (clearly labelled as an estimate, separate from money actually moved to savings).
- The "behaviour timeline": per category, what changed between two periods and which merchants drove it.
- API endpoints for each metric, every response carrying a plain-English explanation and the data behind it.

## Phase 3: Machine learning service (done, see ML.md)

- Transaction classifier: TF-IDF on normalised descriptions plus amount and type features, logistic
  regression. Trained on bank categories and user corrections. Not trained below a minimum of labelled
  rows per class; below that, rules only. Every prediction stores its confidence; low confidence means review.
- Anomaly detection: Isolation Forest on amount, merchant rarity, time of day and category, plus simple
  robust z-scores for small data. Statistical flags and ML flags are labelled separately.
- Behaviour clustering: K-Means on monthly spending profiles; the number of clusters chosen by silhouette
  score, with a minimum of 12 months of data.
- Recurring payments: grouping by merchant and amount band, interval regularity, next expected date.
- Forecasting: exponential smoothing (statsmodels) on monthly income and spending, with ranges from real
  backtest errors; simple baselines are always tested, and the model is only shown when it beats them.
  Per-category forecasts were deferred: most categories are too irregular.
- Model registry table (`ml_model_runs`): training size, metrics, status. Retrained on demand after corrections.
- Trends: linear regression slope with a significance test, so noise is not reported as a trend.

## Phase 4: Security and Supabase (done, see SECURITY.md and DATABASE.md)

- Sign-in verified with Supabase's asymmetric signing keys (JWKS), legacy shared secret as fallback;
  algorithm confusion, missing claims and anonymous tokens refused.
- Production safety checks at startup: sign-in configured, Postgres with sslmode=require, no wildcard
  or localhost CORS; API docs hidden in production.
- Security headers, request ids, privacy-safe request logs, no stack traces or echoed input in errors.
- Per-user rate limits on uploads, model training, exports and all requests.
- Upload hardening: PDF page cap, cleaned file names.
- Your data: record counts, audit trail, export (JSON or CSV zip), full deletion with confirmation.
- Migration runner with checksums (`python -m scripts.migrate`), tested against Postgres in CI.
- Field-level encryption considered and declined, with the reasoning in SECURITY.md.

## Phase 5: Frontend observatory (done, see FRONTEND.md)

React, TypeScript, Vite, Tailwind, Recharts, Lucide. Mobile first with its own bottom navigation.
Overview, Spending, Behaviour, Timeline, Anomalies and Forecast observatories, the transaction explorer
(search, filters, category correction, transfer marking, notes, flags, audit history) and the upload screen.
Every chart answers a stated question and carries a plain-English explanation and tooltip.

## Between phases 5 and 6: Supabase only and learned rules (done)

- No SQLite anywhere: the app needs Postgres (Supabase), adds encryption for remote connections, handles
  both Supabase poolers, and refuses to start with migrations pending. Tests use a throwaway Postgres only.
- Stricter lockdown (migration 003): row level security with no policies, no privileges for Supabase's
  public roles; switch off the Data API.
- Rules learned from the user, stored per user in the database, replacing the git-ignored
  local_rules.json: offered after a correction, applied to past and future imports, deletable, audited.

## Phase 6: Conversational analyst (done, see ANALYST.md)

- The **Ask** screen: questions in plain words, answered by Claude through 12 read-only tools that reuse
  the dashboard's analytics and models, for the signed-in user only.
- People's names never reach Claude (aliases such as "Person 1"); raw descriptions and account numbers
  are never sent.
- Every rand amount in an answer is checked against the tool results; anything else is flagged.
- Conversations are stored (migration `004`), listed, deletable, exported and deleted with your data.
- Daily token budget and hourly question limit per person.
- Then: answers stream word by word, goals are remembered between conversations, charts drawn from the
  data appear in answers, and new tools cover the briefing, biggest payments, days of the week and
  balances (migration `005`).
- Search across your money, and a "What's new" briefing on Home. Neither uses Claude.
- The category model learns by itself after uploads, corrections and deleted rules (see ML.md).

## Phase 7: Production

Deployment without Docker (managed Python host or a VM with systemd, static frontend host, Supabase),
health checks, structured logs, error tracking, database backups and a release checklist.
