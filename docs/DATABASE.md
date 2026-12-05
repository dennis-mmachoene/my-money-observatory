# Database setup

## Local development

Nothing to set up. The default `MMO_DATABASE_URL=sqlite:///./mmo_dev.db` creates a local file, and the
API creates its tables on start.

## Supabase

1. **Create the project** in the Supabase dashboard. Note the project URL
   (`https://<project-ref>.supabase.co`).
2. **Encrypt connections.** In **Database > Settings**, turn on **Enforce SSL on incoming connections**.
3. **Connection string.** In **Connect**, copy the session pooler string and add `?sslmode=require`:
   `MMO_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`
4. **Apply the migrations** from your computer, in `backend/` with that URL in `.env`:

   ```bash
   python -m scripts.migrate --status   # shows what will run
   python -m scripts.migrate            # creates tables, indexes and row level security
   ```

5. **Sign-in keys.** In **Project Settings > JWT Keys**, make sure the project uses the new signing
   keys (an ECC or RSA key is "Current"). Set `MMO_SUPABASE_URL=https://<project-ref>.supabase.co`. The
   API finds the public keys from that URL by itself. No secret needs copying.
6. **Production mode.** Set `MMO_ENVIRONMENT=production` and `MMO_CORS_ORIGINS` to your site address on
   the server. The API then checks its own settings and refuses to start if anything is unsafe
   (see SECURITY.md), and it never creates tables by itself.

## Migrations

Schema changes are numbered SQL files in `backend/migrations/` (`001_initial.sql`, `002_ml.sql`, ...).
`python -m scripts.migrate` applies, in order, every file not yet applied, and records each one with a
checksum in the `schema_migrations` table. Each file runs in one transaction with its record, so a
failure changes nothing.

To change the schema:

1. Change `backend/app/models.py`.
2. Run `python -m scripts.dump_schema` to print the matching Postgres DDL.
3. Put the new parts in the next numbered file, with row level security for any new table.
4. Never edit a file that has been applied. The runner stops if it sees one changed.

CI applies every migration to an empty Postgres schema and checks the result matches the models
column for column, with row level security on every table.

We use this small runner instead of Alembic on purpose: the migrations are plain SQL you can read and
run in the Supabase editor if ever needed, and the runner is about 100 lines with no extra dependency.
