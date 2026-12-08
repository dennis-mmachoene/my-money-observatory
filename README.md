# My Money Observatory

A personal financial intelligence platform. It turns bank statements into clean data, honest
analytics, machine learning insights and plain-English explanations of how your money behaves over time.

> Educational and analytical tool only. Not financial, investment, tax or planning advice.

**Status:** Phases 1 to 6 (statement import, analytics, machine learning, security, the web app, the analyst) are complete. See [docs/PLAN.md](docs/PLAN.md).

## What works today

- Upload Capitec CSV or PDF statements, in any order, as often as you like.
- Overlapping statements are merged; nothing is duplicated and nothing is deleted.
- Each import reports what was new, already known, enriched, skipped or worth a look.
- Built-in checks: running balance reconciliation, statement opening and closing balances,
  Capitec's 2,000-row CSV limit, pending transactions.
- Every transaction gets a category; your corrections always win and are audited.
- Monthly income, spending, surplus and health indicators that always add up to the bank balance.
- Behaviour signals (fees, cash, payday spending, takeaways, lifestyle inflation and more), each with evidence.
- A behaviour timeline that explains what changed between two periods and why.
- A category model that learns from your corrections, used only when it beats a baseline.
- Unusual payments (robust statistics and Isolation Forest), recurring payments, month types (K-Means),
  forecasts with tested ranges, and trends that separate real change from noise.
- Supabase sign-in, per-user rate limits, security headers, and a full export or deletion of your data
  at any time.

- A mobile-first web app: every chart answers a question in plain words and can be read as a table.
- Ask about your money in plain words. Claude answers from your own data through read-only tools, never
  sees people's names, and every rand amount in an answer is checked. Answers appear word by word, can
  include charts drawn from your data, and remember goals you set. Optional: needs an Anthropic API key
  (see [docs/ANALYST.md](docs/ANALYST.md)).
- Search across your money (shops, people, categories) and a "What's new" briefing on Home.
- The category model learns by itself from your uploads and corrections.

## Run it locally

You need Python 3.11 or newer, Node 20 or newer, and a Supabase project (free tier is fine). The app
uses your Supabase database even on your laptop; there is no SQLite. Set-up steps for Supabase are in
[docs/DATABASE.md](docs/DATABASE.md).

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash; PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env                  # then put your Supabase connection string in it
                                      # (and, for the Ask screen, your Anthropic API key).
                                      # No sign-in set up yet? Set MMO_LOCAL_MODE=true to try it on this computer.

python -m scripts.migrate             # create the tables in Supabase (once, and after updates)
uvicorn app.main:app --reload --no-access-log   # the API, on http://127.0.0.1:8000
                                      # (--no-access-log: the app writes its own log without URLs or search terms)
```

In a second window, start the web app and open http://localhost:5173 (details in
[docs/FRONTEND.md](docs/FRONTEND.md)):

```bash
cd frontend
npm ci
npm run dev
```

Add statements from the app's "Add statements" screen, or in bulk from the command line:

```bash
python -m scripts.import_statements ../data/*.csv ../data/*.pdf --user YOUR_SUPABASE_USER_ID
```

Tests: `pytest` runs everything that needs no database. Database tests need a throwaway Postgres in
`MMO_TEST_DATABASE_URL` (CI provides one); they never touch Supabase.

## Docs

- [Build plan](docs/PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [How imports and deduplication work](docs/ETL.md)
- [How the analytics work](docs/ANALYTICS.md)
- [How the machine learning works](docs/ML.md)
- [The web app](docs/FRONTEND.md)
- [The analyst (Ask screen)](docs/ANALYST.md)
- [Security and privacy](docs/SECURITY.md)
- [Supabase setup](docs/DATABASE.md)
