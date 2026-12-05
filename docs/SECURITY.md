# Security and privacy

Bank statements are highly sensitive. These rules apply to every phase.

## In place now (Phase 1)

- **Authentication.** Every API route needs a valid Supabase access token (HS256, audience
  `authenticated`). Without `MMO_SUPABASE_JWT_SECRET` the API runs as a local dev user, and refuses
  to serve at all when `MMO_ENVIRONMENT=production`.
- **Authorisation.** Every query filters by the signed-in user's id. Tests prove one user cannot see
  another's imports or transactions.
- **Uploads.** Only `.csv` and `.pdf`; size capped (`MMO_MAX_UPLOAD_MB`); the PDF magic bytes and the
  Capitec CSV header are checked; the file is processed in memory and never written to disk.
  Only its SHA-256 is kept, to recognise re-uploads.
- **Account numbers.** Stored only as a mask (`******1234`) and a one-way hash.
- **Secrets.** Read from environment variables on the server. `.env` is git-ignored. Nothing secret is
  ever sent to the frontend.
- **Statements are never committed.** `.gitignore` excludes `*.csv`, `*.pdf` and database files.
  Tests use synthetic statements built in `tests/helpers.py`.
- **CI** scans every push for leaked secrets and audits Python dependencies.

## Database (Supabase)

`backend/migrations/001_initial.sql` enables row level security on every table with a policy of
`user_id = auth.uid()`. The API connects with a server-side role and filters itself; RLS is a second
wall in case a browser key is ever misused. `audit_log` has no update or delete path.

Encryption: Supabase encrypts data at rest and all connections use TLS. Field-level encryption for
descriptions is planned for Phase 4 if the threat model needs it.

## The AI analyst (Phase 6)

- The Claude API key lives on the server only.
- Claude never receives raw statements, account numbers or the full transaction table. It calls
  backend tools that return aggregated results or small, specific transaction lists for the signed-in user.
- Every tool checks the user id from the verified token, not from anything the model says.
- Outputs are labelled as educational analysis, not financial advice.

## Planned (Phase 4)

Data export, full account deletion, audit trail UI, rate limiting, security headers, and key rotation steps.
