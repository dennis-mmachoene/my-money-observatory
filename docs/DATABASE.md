# Database setup

## Local development

Nothing to set up. The default `MMO_DATABASE_URL=sqlite:///./mmo_dev.db` creates a local file.

## Supabase

1. In the Supabase dashboard, open **SQL Editor** and run each file in `backend/migrations/` once,
   in number order (`001_initial.sql`, then `002_ml.sql`). They create the tables, indexes and row
   level security policies.
2. In **Project Settings > Database**, copy the session pooler connection string and set
   `MMO_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`
3. In **Project Settings > API**, copy the JWT secret into `MMO_SUPABASE_JWT_SECRET`.
4. Set `MMO_ENVIRONMENT=production` on the deployed server. The API then refuses to start serving
   without a JWT secret and does not create tables by itself.

When models change, regenerate the DDL with `python -m scripts.dump_schema` and add a new numbered
migration file. Alembic migrations replace this in Phase 4.
