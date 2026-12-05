# My Money Observatory

A personal financial intelligence platform. It turns bank statements into clean data, honest
analytics, machine learning insights and plain-English explanations of how your money behaves over time.

> Educational and analytical tool only. Not financial, investment, tax or planning advice.

**Status:** Phase 1 (statement import pipeline) is complete. See [docs/PLAN.md](docs/PLAN.md).

## What works today

- Upload Capitec CSV or PDF statements, in any order, as often as you like.
- Overlapping statements are merged; nothing is duplicated and nothing is deleted.
- Each import reports what was new, already known, enriched, skipped or worth a look.
- Built-in checks: running balance reconciliation, statement opening and closing balances,
  Capitec's 2,000-row CSV limit, pending transactions.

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

To check the pipeline against your own statements (never runs in CI):

```powershell
$env:MMO_REAL_DATA_DIR="C:\path\to\your\statements"; pytest -m realdata
```

## Docs

- [Build plan](docs/PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [How imports and deduplication work](docs/ETL.md)
- [Security and privacy](docs/SECURITY.md)
- [Supabase setup](docs/DATABASE.md)
