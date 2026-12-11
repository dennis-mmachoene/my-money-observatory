# Security and privacy

Bank statements are highly sensitive. These rules apply to every phase.

## What we protect against

| Threat | Main defences |
|---|---|
| Someone else reads your data | Verified sign-in on every request; every query filtered by your user id; database tables locked against all browser access |
| A forged or stolen sign-in token | Signature checked with Supabase's public keys; issuer, audience and expiry required; short-lived tokens |
| A hostile upload | Size and page caps, file-type checks by content, files processed in memory and never stored, cleaned file names |
| Abuse or a runaway script | Per-user rate limits on uploads, model training, exports and all requests |
| Data leaking through errors or logs | No stack traces or submitted values in error replies; the app's log records method, path, status and user id only; run uvicorn with `--no-access-log`; search terms travel in the request body, not the URL |
| Leaked secrets or committed statements | Secrets in server environment only; CI secret scanning; CI check that no statement files are committed |
| Data kept longer than wanted | Full export and full deletion at any time |

## Sign-in (authentication)

Every API route needs a valid Supabase access token. Two ways to verify it, set in `backend/.env`:

- **Signing keys (recommended).** Set `MMO_SUPABASE_URL=https://<project-ref>.supabase.co`. Tokens
  must be signed with one of the project's asymmetric keys (ES256 or RS256). The API fetches the public
  keys from `<project>/auth/v1/.well-known/jwks.json` and caches them for 10 minutes. The issuer must be
  `<project>/auth/v1`. A key revoked in Supabase disappears from that list, so its tokens stop working
  with no change here.
- **Legacy shared secret.** `MMO_SUPABASE_JWT_SECRET` verifies HS256 tokens. Supabase recommends
  moving off this, because anyone holding the secret can create valid tokens.

Each method accepts only its own algorithms, so a token cannot switch method by editing its header
(tested, including an HS256 token signed with the public key). Tokens without expiry, audience or a
user id are refused, as are anonymous-key tokens. If the key list cannot be fetched the API answers
503, never "let them in". Up to 30 seconds of clock difference is allowed.

Without either setting the API refuses every request (503), so a missing or misspelt setting locks
the app rather than opening it. For development on your own computer, set `MMO_LOCAL_MODE=true`:
requests then run as a fixed dev user, but only when both the caller and the address used are this
computer (localhost). A request arriving through a public address, even via a proxy on the same
machine, is refused. The API refuses to start in production with local mode on.

## Authorisation

Every query filters by the user id from the verified token, never from anything the client sends.
Tests prove one user cannot see, export or delete another's data.

## Production safety checks

With `MMO_ENVIRONMENT=production` the API refuses to start unless:

- sign-in is configured, and the Supabase URL uses https
- the database is Postgres, with `sslmode=require` (encrypted connection)
- allowed browser origins (CORS) are real site addresses, not `*` or localhost

It also hides the interactive API docs.

## Uploads

- Only `.csv` and `.pdf`. The content is checked too: PDF magic bytes, and the Capitec CSV header.
- Size cap (`MMO_MAX_UPLOAD_MB`, default 15) and PDF page cap (`MMO_MAX_PDF_PAGES`, default 300). An
  upload bigger than the cap, or without a stated size, is refused before any of it is read. Other
  requests are capped at 256 KB. In production, set the same cap on the reverse proxy as well.
- Processed in memory and never written to disk: the form reader keeps files up to the cap in memory
  (by default it would write anything over 1 MB to a temporary file). Only a SHA-256 of the file is
  kept, to recognise re-uploads.
- A PDF without "Capitec" on its first page is refused before the other pages are read. Reading runs in
  a worker thread, so a large statement does not hold up anyone else.
- File names are reduced to the name itself: no folders, control or reserved characters, at most 200 characters.

## HTTP hardening

Every response carries: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, a strict `Content-Security-Policy` (the API serves only JSON),
`Cache-Control: no-store` (financial data must not sit in browser or proxy caches), a
`Permissions-Policy` and an `X-Request-ID`. Production adds `Strict-Transport-Security`. The server
banner is removed.

Errors never include stack traces. A crash returns a generic message and the request id; the details
go to the server log under that id. Validation errors name the field but do not echo what was sent.

## Rate limits

Per signed-in user, sliding window:

| What | Default | Setting |
|---|---|---|
| Statement uploads | 30 per hour | `MMO_RATE_LIMIT_UPLOADS_PER_HOUR` |
| Model training | 10 per hour | `MMO_RATE_LIMIT_TRAINING_PER_HOUR` |
| Data exports | 10 per hour | `MMO_RATE_LIMIT_EXPORTS_PER_HOUR` |
| All API requests | 300 per minute | `MMO_RATE_LIMIT_REQUESTS_PER_MINUTE` |
| Questions to the analyst | 30 per hour | `MMO_RATE_LIMIT_QUESTIONS_PER_HOUR` |

Over the limit: HTTP 429 with a `Retry-After` header. Counters live in the API process's memory.
That suits one API process, which is how this app runs. Several processes would each count separately;
that setup would need a shared store such as Redis.

## Your data: audit, export, deletion

- `GET /api/v1/account`: how many records are kept about you, per table.
- `GET /api/v1/account/audit`: every change made to your data (category edits, notes, flags, anomaly
  feedback, model re-categorisation, exports), newest first. The audit log has no update or delete path,
  except full account deletion.
- `GET /api/v1/account/export?format=json|csv`: everything stored about you, as one JSON file or a zip
  with one CSV per table. Exports are audited.
- `DELETE /api/v1/account` with `{"confirm": "delete all my data"}`: permanently deletes every row you
  own, across every table, in one database transaction. It cannot be undone.

The sign-in account itself is held by Supabase Auth, outside this database. Delete it in the Supabase
dashboard (Authentication > Users). The frontend (Phase 5) will offer both steps together.

## Encryption

- **In transit:** HTTPS to the API (HSTS in production); `sslmode=require` to the database, enforced at startup.
- **At rest:** Supabase encrypts its disks (AES-256).
- **Field-level encryption: decided against for now.** Every analysis reads descriptions and amounts,
  so the API would need the decryption key on the same server that holds the database password. An
  attacker who reaches that server gets both, so field encryption would add complexity without stopping
  that attacker. The real risks are covered by: no raw account numbers stored (only a mask and a hash),
  statement files never stored, server-only database credentials, row level security, and deletion on
  demand. If the API and database ever run under different trust boundaries, revisit this.

## Database (Supabase)

Only the API talks to the database, as the table owner. The browser uses Supabase for sign-in only.
Every table has row level security **on with no policies**, and Supabase's public roles (`anon`,
`authenticated`) have no privileges at all (migration `003`), so a leaked browser key or a forgotten
Data API reads nothing. The Data API should also be switched off (DATABASE.md). The API refuses
non-Postgres databases, adds `sslmode=require` to any remote connection and refuses weaker settings, and
will not start until every migration has been applied.

Tests never touch Supabase: they need a throwaway Postgres, refuse Supabase hosts, and ignore `backend/.env`.

## Your rules

What you teach the app ("payments to X are groceries", "X is my own account") is stored per user in the
database, never in files or in the public repository. Rules are listed under Your data, can be deleted,
are included in exports and full deletion, and every change is audited. Rules from the API match plain
text only; regular expressions are accepted only from the one-time import of the old rules file, so no
request can submit a pattern built to stall the server.

## Secrets and key rotation

- Secrets are read from environment variables on the server. `.env` is git-ignored. Nothing secret is
  sent to the frontend. Statement files are git-ignored; tests use synthetic statements.
- **Signing key (Supabase):** create a standby key, make it active, wait for old tokens to expire
  (default 1 hour), then revoke the old key. The API picks up the change within 10 minutes. No restart.
- **Database password:** reset it in Supabase, update `MMO_DATABASE_URL`, restart the API.
- **Legacy JWT secret:** cannot be rotated in place. Move to signing keys instead.
- **Anthropic API key (Phase 6):** create a new key, update the server setting, restart, delete the old key.

## CI

Every push and pull request: gitleaks secret scan, a check that no statement or database files are
committed, `pip-audit` on dependencies, Dependabot for library and action updates, and the full test
suite on a throwaway Postgres for every Python version (including migrations and the lockdown).

**Locked Python packages.** `backend/requirements.in` and `requirements-dev.in` list what the app
needs; `requirements.txt` and `requirements-dev.txt` pin every package, for every platform and Python
version, with SHA-256 hashes, so each install gets exactly the tested files. To update, from `backend/`:

```bash
pip install uv
uv pip compile requirements.in --universal --python-version 3.11 --generate-hashes -o requirements.txt --upgrade
uv pip compile requirements-dev.in --universal --python-version 3.11 --generate-hashes -o requirements-dev.txt --upgrade
```

Then run the tests and commit all four files. Dependabot may not refresh hashed lock files; the weekly
`pip-audit` check still flags any pinned package with a known vulnerability.

## The analyst (Phase 6)

Full detail in [ANALYST.md](ANALYST.md).

- The Anthropic API key lives on the server only (`MMO_ANTHROPIC_API_KEY`). Without it the analyst is off.
- Claude never receives statement files, raw descriptions, account numbers (not even the last four
  digits: accounts are "Your account" or "Account 1"), the full transaction table or people's names.
  People appear as "Person 1", "Person 2"; your employer as "Your employer".
- Who counts as a person is decided by how the money moved (instant payment, PayShap, EFT, cash
  send), not by its category, so a tutor filed under Education stays hidden. Card payments and debit
  orders keep their business names. A payment with no payee name is sent as "A card payment",
  "A bank fee" and so on, never as its description.
- Tools run for the user in the verified sign-in token, never a user Claude names. They only read,
  except `remember_goal`, which suggests a goal the person must confirm before it is used.
- Every amount and percentage in an answer is looked up in the tool results, sign included. Anything
  else is shown as "Not found in your data" next to the answer. Business names sent to Claude are cut
  to 40 characters, since payment references are written by whoever pays you.
- Cost and abuse limits: a daily token budget per person (`MMO_AI_DAILY_TOKEN_BUDGET`) and an hourly
  question limit (`MMO_RATE_LIMIT_QUESTIONS_PER_HOUR`). Tokens are saved after every call to Claude,
  in their own transaction, so answers that fail or are abandoned mid-way still count.
- No database connection is held while Claude is answering: the data is read in one short session and
  the answer saved in another, so many people asking at once cannot use up the connection pool.
- If the Anthropic API fails, the person sees a plain message; the error class goes to the log, never
  the response. Nothing from a failed question is saved.
- Answers are labelled as educational analysis, not financial advice.
- Goals are suggested only when the person states or agrees to one, wait for the person to confirm
  them, are listed with a delete button, and are
  included in export and "delete everything". Charts in answers are computed by the app, not by Claude.
- Search and the What's new briefing run on the person's data inside the app; nothing from them is sent
  to Claude.
