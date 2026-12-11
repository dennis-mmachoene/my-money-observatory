# Machine learning and statistical models

Code: `backend/app/ml/`. Endpoints: `/api/v1/ml/...`.

## Ground rules

Every model follows the same rules:

1. **Enough data or no answer.** Each model has a minimum (below). Below it, the endpoint returns
   `available: false`, says what you have and what is needed. It never guesses.
2. **Beat a simple baseline.** The classifier must beat "always guess the most common category".
   The forecast must beat "last month repeated" and "average of the last six months", or one of those
   is used instead and the result says so.
3. **Name the method.** Every result carries a `method` field that says whether it is statistics,
   time series or machine learning. They are never mixed up.
4. **Say how reliable it is.** Scores, ranges and their meaning are in every response, in plain words.
5. **The user wins.** No model ever changes a category the user set.

## Minimum data

| Model | Kind | Needs |
|---|---|---|
| Category classifier | Machine learning | 200 trusted examples, 3 categories, 5 examples per category |
| Isolation Forest | Machine learning | 200 payments out |
| Robust z-score | Statistics | 8 payments in a category |
| Recurring payments | Statistics | 3 payments to the same place |
| Forecast | Time series | 12 complete months in a row (seasonal model: 36) |
| Month types (K-Means) | Machine learning | 12 complete months |
| Trends | Statistics | 6 complete months |

`GET /ml/status` shows each of these against your data.

## Category classifier (`classifier.py`)

**What it learns from.** Categories you set yourself (counted three times) and rule categories with
confidence 0.8 or more. Rows the model labelled earlier are never used, so it cannot learn from its
own guesses. A category with fewer than 5 examples is left out.

**Features.** Letter groups of 3 to 5 characters from the merchant and cleaned description (so
"PNP Fam" and "Pick n Pay Family" share evidence), plus transaction type, money in or out, and amount size.

**Model.** Logistic regression with balanced class weights, wrapped in probability calibration
(Platt scaling, 3-fold), so that "85% sure" should mean right about 85% of the time.

**Testing.** About 20% of **merchants** are held back: every row for a held-back merchant stays out
of training, so the test asks whether it can place a merchant it has never seen, not whether it
remembers one. The result reports accuracy and macro F1 (a score that treats rare and common
categories equally, over the categories present on both sides), next to the baseline. It also
checks the calibration: of the held-back rows it was at least 85% sure about, how many it got right. Once you have corrected about
100 transactions, it also reports accuracy on your corrections alone, next to how the rules do on
the same rows. That is the honest measure: most labels come from the rules, so the general score
partly measures how well the model copies them. The explanation says so.

**When it is used.** Only if it beats the baseline, has macro F1 of at least 0.6, (when measurable)
does at least as well as the rules on your corrections, and (once it was at least 85% sure about 20
or more held-back rows) was right at least 80% of those times. Then it changes only rows the
rules were unsure about (confidence below 0.8), only when its probability is at least 0.85, and
never fees, interest or moves between your own accounts. Each change is marked `category_source =
model`, flagged for review, and audited. `dry_run=true` shows the changes without saving.

**Storage.** The model is retrained on demand and not saved to disk, so it always reflects your
latest corrections and no pickled code is ever loaded. Each run's scores are kept in `ml_model_runs`.

**Learning by itself** (`autolearn.py`). Nobody has to press a button. The model trains again in the
background, after the response is sent:

| When | Why |
|---|---|
| An upload added new transactions | New examples, and new rows the rules were unsure about |
| You corrected 5 or more categories since the last run (one by one, or with a rule) | Your corrections are the strongest examples |
| You deleted a rule that had changed transactions | So the model forgets what that rule taught it |

Every safety rule above still applies: the model is tested on your past data and only used if it beats
the built-in rules, it only changes rows the rules were unsure about, and it never touches a category you
set. Each person's runs take turns (a Postgres advisory lock, so this holds across server processes), and
a run only starts if something is new since the last one began. Eight uploads in a row lead to one or two
trainings, and none is missed. A failure is logged and never affects the upload or correction that
started it. The Future screen shows when it last learned and why, and keeps a **Learn now** button.
Switch it off with `MMO_AUTO_LEARN=false`.

## Unusual payments (`anomalies.py`)

Three detectors, each named in the results:

- **Robust statistics.** Per category, the modified z-score (Iglewicz and Hoaglin) on the log of the
  amount, using the median and median absolute deviation, which a few extreme values cannot distort.
  Log scale because spending varies by multiples: a R40 and a R400 taxi are both normal. Flag at 3.5.
- **Isolation Forest.** Looks at amount, day of week and month, time of day (when known), and how
  familiar the merchant, category and payment type are. About 1% of payments are flagged. Reasons
  are worked out afterwards by checking which features were at the extremes, for example "a merchant
  you rarely or never pay".
- **Month spikes.** A category's month total against the median of the six complete months before.
  Flagged at 1.5 times usual and at least R500 more.

Payments under R200 are never flagged. A payment matching a known fixed recurring payment (a debit
order) is not flagged, however rare its category. A payment flagged by both detectors is "strong".
Dismissed items stay hidden (`anomaly_feedback`); dismissing, confirming and resetting are audited.

## Recurring payments (`recurring.py`)

Payments are grouped by merchant (numbers removed). A group is recurring when it has three or more
payments and at least 70% of the gaps fit one cadence: weekly, fortnightly, monthly, quarterly or
yearly. For each item: usual amount, fixed or variable, kind (subscription or bill, habit, regular
income), cost per month, next expected date, and whether it has stopped. An amount change is reported
only when the two payments before agree, the new amount differs by more than 5%, and every payment
after keeps the new amount, which separates a new price from a one-off.

"Today" is the last date in your statements, not the calendar date.

## Forecasts (`forecast.py`)

Monthly income and spending, from up to the last 36 complete months in a row (a missing month starts
the count again, because the models assume each month follows the last). Candidates:

- last month repeated
- average of the last six months
- exponential smoothing with a damped trend (statsmodels)
- same month last year (24+ months)
- exponential smoothing with a yearly pattern (36+ months)

Each is backtested: from each of the last 12 months, it forecasts from the data before, and errors
are recorded. All candidates are compared on the same months. The smallest average error wins.

The range is the 10th to 90th percentile of the winner's real backtest errors, so "80% range" means
how wrong it has actually been, not a textbook assumption. Estimated surplus is income minus
spending, with a range backtested against the surplus that really happened.

With irregular income it is common for a simple method to win. When that happens the simple method
is shown and the explanation says the advanced models did not beat it. Totals only for now: most
single categories are too irregular to forecast usefully.

## Month types (`clusters.py`)

K-Means on each complete month's profile: total spending (log scale), spending compared with income,
and the share going to essentials, obligations, lifestyle, unclear and fees. Values are put on one
scale; 2, 3 and 4 groups are tried; the silhouette score picks the best. Below 0.25 the honest
answer is "your months do not fall into clear types". Groups are named from how they differ from a
typical month, for example "Heavy spending, more on lifestyle".

## Trends (`trends.py`)

A straight line through the last 12 complete months (at least 6) of income, spending, surplus and
each spending group. A trend counts only with p below 0.05; otherwise "no clear trend". Rising
spending is marked deteriorating; rising income or surplus, improving.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/ml/status` | Each model's data needs against yours, and the last classifier run |
| POST | `/ml/categorise?dry_run=` | Train, test, and (if trusted) apply the classifier |
| GET | `/ml/anomalies?days=&include_dismissed=` | Unusual payments and month spikes |
| POST | `/ml/anomalies/{key}/dismiss` | Hide an item |
| POST | `/ml/anomalies/{key}/confirm` | Mark an item as genuinely unusual |
| DELETE | `/ml/anomalies/{key}/feedback` | Undo a dismiss or confirm |
| GET | `/ml/recurring` | Recurring payments and income |
| GET | `/ml/forecast?horizon=` | 1 to 6 months ahead |
| GET | `/ml/clusters` | Month types |
| GET | `/ml/trends?months=` | Clear trends versus noise |

## Known limits

- Re-running the category rules (`POST /analytics/recategorise`) resets model categories to rule
  categories. Run `POST /ml/categorise` again afterwards.
- Isolation Forest results can shift slightly as new statements are added, because it is refitted on
  all history each time.
- Forecasts assume the near future looks like the recent past. A new job, a move or a big life change
  makes them unreliable until a few months of new data exist.
