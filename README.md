# My Money Observatory

A personal financial intelligence platform. It turns bank statements into clean data, honest
analytics, machine learning insights and plain-English explanations of how your money behaves over time.

> Educational and analytical tool only. Not financial, investment, tax or planning advice.

**Status:** Phases 1 to 5 (statement import, analytics, machine learning, security, the web app) are complete. See [docs/PLAN.md](docs/PLAN.md).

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

## Run it locally (Windows, PowerShell)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env

# run the tests
pytest

# import your statements into a local database
python -m scripts.import_statements ..\*.csv ..\*.pdf

# start the API, then open http://127.0.0.1:8000/docs
uvicorn app.main:app --reload
```

Then start the web app in a second window and open http://localhost:5173 (details in
[docs/FRONTEND.md](docs/FRONTEND.md)):

```powershell
cd frontend
npm ci
npm run dev
```

To check the pipeline against your own statements (never runs in CI):

```powershell
$env:MMO_REAL_DATA_DIR="C:\path\to\your\statements"; pytest -m realdata
```

## Docs

- [Build plan](docs/PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [How imports and deduplication work](docs/ETL.md)
- [How the analytics work](docs/ANALYTICS.md)
- [How the machine learning works](docs/ML.md)
- [The web app](docs/FRONTEND.md)
- [Security and privacy](docs/SECURITY.md)
- [Supabase setup](docs/DATABASE.md)
