## What this phase or change does

## How it was tested
- [ ] `ruff check` and `ruff format --check` pass
- [ ] `pytest` passes
- [ ] Ran against my own statements with `pytest -m realdata` (if ETL or analytics changed)

## Data and privacy
- [ ] No statements, databases or secrets in the diff
- [ ] Every new query filters by `user_id`
