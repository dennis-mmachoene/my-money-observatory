# Database setup

The app runs on **Supabase Postgres only**. There is no SQLite. Tests use a separate throwaway Postgres
and never touch Supabase.

**Use two Supabase projects once the app is deployed:** one for development on your laptop and one for
the live app. Then test data, local mode and your laptop's `.env` never touch real people's data, and the
live database password never sits on your laptop. Until the app is deployed, one project is fine.

**Plain Postgres for development** (no Supabase) works too. Supabase provides `auth.uid()`, which the
first migration uses, so on plain Postgres run `python -m scripts.migrate --local-postgres`: it adds a
stand-in that returns nothing, then migrates. It refuses to run against a Supabase database.

## Supabase (one time)

1. **Project.** Create it in the Supabase dashboard and note the project URL
   (`https://<project-ref>.supabase.co`). Supabase has no South African region; West EU (Ireland) is close.
2. **Encrypted connections only.** In **Database > Settings**, turn on **Enforce SSL on incoming
   connections**. (The API also adds `sslmode=require` to any remote URL and refuses weaker settings.)
3. **Switch off the Data API.** In the dashboard's Data API settings, turn it off. The browser only uses
   Supabase for sign-in; all data goes through this app's API. The migrations also lock every table
   (see below), so data stays private even if this step is missed.
4. **Connection string.** In **Connect > Session pooler**, copy the string, change the start to
   `postgresql+psycopg://`, and put it in `backend/.env` as `MMO_DATABASE_URL`. The transaction pooler
   (port 6543) also works; the app detects it and adjusts.
5. **Create the tables**, from `backend/` with the virtual environment active:

   ```bash
   python -m scripts.migrate --status   # shows what will run
   python -m scripts.migrate            # creates tables, indexes and the lockdown
   ```

6. **Sign-in keys.** In **Project Settings > JWT Keys**, make sure an ECC or RSA key is "Current". Set
   `MMO_SUPABASE_URL=https://<project-ref>.supabase.co`. No secret needs copying.
7. **Production.** Set `MMO_ENVIRONMENT=production` and `MMO_CORS_ORIGINS` on the server. The API checks
   its own settings at startup and refuses to start if anything is unsafe (see SECURITY.md).

The API never creates tables itself. At startup it checks that every migration has been applied and
refuses to start otherwise, naming what is missing.

## The lockdown

Only the API talks to the database, connecting as the table owner (owners bypass row level security).
Migration `003` therefore leaves row level security **on with no policies** for every table, and removes
every privilege from Supabase's public roles (`anon`, `authenticated`). A leaked browser key, or the Data
API left on, reads nothing. CI proves this against simulated Supabase roles.

## Migrations

Schema changes are numbered SQL files in `backend/migrations/` (`001_initial.sql`, `002_ml.sql`,
`003_rules_and_lockdown.sql`, `004_analyst.sql`, `005_goals_and_charts.sql`, ...). `python -m scripts.migrate` applies, in order, every file not yet
applied and records each with a checksum in `schema_migrations`. Each file runs in one transaction with
its record: if it fails, the runner says which file and why, and nothing from it is kept.

To change the schema:

1. Change `backend/app/models.py`.
2. Run `python -m scripts.dump_schema` to print the matching Postgres DDL.
3. Put the new parts in the next numbered file. New tables get row level security and the lockdown.
4. Never edit a file that has been applied. The runner stops if it sees one changed.

We use this small runner instead of Alembic on purpose: the migrations are plain SQL you can read and
run in the Supabase editor if ever needed, and the runner has no extra dependency.

## Tests

Database tests need a throwaway Postgres named in `MMO_TEST_DATABASE_URL`; CI provides one for every
job. Without it, those tests are skipped and the rest still run. The test setup drops and recreates
tables, so it refuses any URL with a Supabase host or a database name without "test", and it never
reads `backend/.env`.
