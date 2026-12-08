# The financial intelligence engine (Phase 2)

All numbers are calculated in Python from your transactions. Nothing here is guessed by an AI.
Every API response carries a plain-English `explanation` and a `disclaimer`.

## How money is counted

Every transaction lands in exactly one bucket, so the totals always add up:

```
balance change = income - spending - invested - moved to own accounts
```

| Bucket | What is in it |
|---|---|
| Income | Salary, stipends, grants, money from people, interest, cash deposits. Not refunds, not own transfers. |
| Spending | Everything spent, after refunds and reversals |
| Invested | Money sent to investing or trading platforms |
| Moved to own accounts | Net money sent to your savings pockets and other accounts |

The **estimated surplus** is income minus spending. It is labelled an estimate because it is what was
left over, not money you deliberately saved. What you actually moved or invested is shown separately.

Months not fully covered by your statements are marked **partial** and left out of averages.
Coverage comes from each statement's period (for a Capitec CSV, the dates in its file name when they
contain every transaction), per account. A month is complete only when every account in use that month
is covered for all of it, so a gap between two statements, or a savings account with a shorter history,
makes the month partial. Gaps of up to 3 days between statements are forgiven, because a CSV with no
dates in its name starts at its first transaction. The newest month gets no such allowance.

Checked on the real history: the identity holds in every month, and the sum over all months equals
the latest closing balance to the cent.

## Categories

Money Observatory has its own stable category list (`app/analytics/categories.py`), grouped into
income, essentials, obligations, lifestyle, unclear, fees, saving and transfers.

Order of trust: your correction, then merchant rules, then the bank's category, then a fallback.
Merchant rules fix known bank mistakes, for example a staff canteen can arrive labelled
"Doctors & Therapists" and is treated as takeaways. On a real six-year history fewer than 1% of transactions
stay uncategorised.

**Your rules** (your employer's payroll reference, family names, local shops) are taught in the app: correct a
transaction and it offers to do the same for every payment to that merchant, or asks whether a named transfer is
your own account. Rules are stored per user in the database, private to you, applied to past and future imports,
and they win over the built-in rules and the learning model. See `app/analytics/rules.py`.

Correct a category with `PATCH /api/v1/transactions/{id}`. Your choice is stored as `category_source = user`,
is never overwritten by rule updates (`POST /api/v1/analytics/recategorise`), and is written to `audit_log`.

## Behaviour signals

Each signal has a kind (`concern`, `watch`, `neutral`, `positive`), a headline, an explanation and its
evidence. None of them labels a purchase as irresponsible.

| Signal | What it looks at |
|---|---|
| Bank fees | Fees by type; which ones are avoidable |
| Cash withdrawals | How often, how small, the fee cost, and the visibility lost |
| Small purchases | Lifestyle purchases under R50 |
| Small airtime top-ups | Many tiny top-ups that cost more than a bundle |
| Takeaways versus groceries | Eating-out share of food, compared with the period before |
| Repeating payments | Payments seen in at least two of the last three months (rides excluded) |
| Spending after payday | Share of lifestyle and cash spending in the 4 days from payday |
| Spending versus income growth | Lifestyle inflation, with context when income itself jumped |
| Betting | Staked, won, net |
| Running low | Declined and insufficient-funds events, days under R50 |
| Unclear spending | Share of cash and payments to people, which limits analysis |
| Round-up savings | How much was saved and how much came back |

## Behaviour timeline

`GET /api/v1/analytics/compare?a=2025-11:2026-03&b=2026-06:2026-10&scope=food` compares monthly averages
(fair for periods of different length) and names what drove the change:

> You spent R1 200.00 a month on food in January 2026 to March 2026. In June 2026 to August 2026 this rose
> to R2 400.00 a month (+100.0%). The biggest change came from takeaways, which grew by R900.00 a month and
> now makes up 55.0% of it.

Every comparison notes that correlation is not cause.

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /analytics/overview` | Date range, income, spending, health, recent months |
| `GET /analytics/monthly` | Every month with buckets and coverage |
| `GET /analytics/income` | Average, steadiness, sources, top payers, trend |
| `GET /analytics/spending` | By group, category and merchant; daily average; month-on-month |
| `GET /analytics/health` | Ratios, estimated savings rate, actual moves, surplus months |
| `GET /analytics/behaviour` | Behaviour signals with evidence |
| `GET /analytics/compare` | The behaviour timeline between two periods |
| `GET /analytics/trends` | Monthly spend per category for charts |
| `GET /analytics/categories` | The category list |
| `POST /analytics/recategorise` | Re-apply rules, keeping your corrections |

## Known limits

- Only the main Capitec account is imported. Money moved to other accounts and spent there is not visible yet.
- Cash and payments to people (often a quarter or more of spending) cannot be broken down further
  until they are labelled.
- Repeating-payment detection here is simple. Phase 3 adds proper recurring detection, ML categorisation,
  anomaly detection and forecasts.
