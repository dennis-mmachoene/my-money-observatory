# The analyst (Phase 6)

Ask questions about your money in plain words, on the **Ask** screen. Claude answers by calling
read-only tools over your own data. It does the explaining; the app does the maths.

> Educational analysis of your own data. Not financial, investment or tax advice.

## Turn it on

1. Create an API key in the Anthropic Console (https://console.anthropic.com).
2. Add it to `backend/.env`:

   ```
   MMO_ANTHROPIC_API_KEY=sk-ant-...
   ```

3. Restart the API. The Ask screen says "switched off" until a key is set.

The key stays on the server. It is never sent to the browser, never logged, and never committed
(`.env` is git-ignored).

| Setting | Default | What it does |
|---|---|---|
| `MMO_ANTHROPIC_API_KEY` | empty (off) | Your Anthropic API key |
| `MMO_ANTHROPIC_MODEL` | `claude-sonnet-5-5` | The Claude model used |
| `MMO_AI_DAILY_TOKEN_BUDGET` | `400000` | Most tokens one person can use per day (UTC). Keeps the bill predictable |
| `MMO_RATE_LIMIT_QUESTIONS_PER_HOUR` | `30` | Most questions one person can ask per hour |

## How an answer is made

1. You ask a question.
2. The app swaps every person's name for an alias (see below) and sends the question to Claude, with
   the list of tools.
3. Claude asks for the tools it needs. The app runs each one on **your** data only (the user comes from
   your verified sign-in token, never from anything Claude says) and sends back a small JSON result.
4. When Claude has what it needs, it writes the answer.
5. The app turns aliases back into names, checks every rand amount in the answer, and saves the answer.

This is Anthropic's documented tool-use loop: assistant content is sent back unchanged, every tool call
gets exactly one result, and a failed call is marked as an error so Claude can correct itself. After 8
rounds of tool calls the app stops and asks for a narrower question.

## The tools

| Tool | Answers |
|---|---|
| `data_overview` | What dates and months your statements cover |
| `monthly_totals` | Income, spending, surplus, invested, moved and fees per month |
| `spending_breakdown` | Spending by group, category and payee for a period |
| `income_breakdown` | Money received by category and payer for a period |
| `compare_periods` | What changed between two periods, overall or for one category |
| `find_transactions` | Matching transactions by payee, category, period, direction, with totals |
| `recurring_payments` | Regular payments and income, usual amounts, cadence |
| `unusual_payments` | Payments and months that stand out (respects what you dismissed) |
| `forecast` | Expected income, spending and surplus, with tested ranges |
| `financial_health` | Ratios, savings rate estimate, surplus months |
| `habits` | Behaviour signals with their evidence |
| `category_trend` | Month-by-month spending in one category |
| `briefing` | What is going on right now (the same briefing as Home's "What's new") |
| `biggest_payments` | The largest single payments out or in for a period |
| `weekday_pattern` | Average spending per day of the week, and by time of day when times are known |
| `balances` | The balance on the newest statement, and at each month end |
| `remember_goal` | Suggests a goal you stated or agreed to; you confirm it (see Goals) |
| `list_goals` | Your confirmed goals |
| `add_chart` | Draws a chart under the answer (see Charts) |

The tools reuse the same analytics and models as the dashboard, so the Ask screen and the charts never
disagree. Every result says what kind of finding it is: actual, calculated, statistical, machine
learning or estimate.

## Answers appear word by word

The Ask screen uses `POST /api/v1/analyst/ask/stream`, which sends server-sent events:

| Event | Meaning |
|---|---|
| `status` | What is being looked at ("Breaking down your spending"). Any text shown before it was a short preamble and is cleared |
| `text` | The next piece of the answer, with names already turned back from aliases |
| `done` | The saved answer after the figure check. It replaces the streamed text |
| `error` | A plain message. Nothing from that question was saved |

Checks that can fail early (no data, daily allowance used up, someone else's conversation) are answered
before the stream starts, with the usual status codes. `POST /api/v1/analyst/ask` still answers in one go.

## Goals

When you state a goal ("I want to keep takeaways under R700 a month") or agree to one the analyst
suggests, it **suggests** saving it. The answer says so, and the goal appears under **Your goals** on
the Ask screen with a **Yes, keep it** button. Only confirmed goals are given to the analyst in later
conversations, so a payment reference written by someone else cannot plant a goal. Delete any goal
there. At most 20. Goals that mention a person are stored with the real name; Claude still only sees
the alias.

## Charts

Claude can ask for a chart (income and spending by month, one category over time, spending by
category, or month-end balances). It never supplies the numbers: the app computes them from your data
and draws them under the answer, with a table view like every other chart. At most two per answer.

## What Claude sees, and what it never sees

**Sees:** your question (with names swapped), totals, averages, categories, business names, dates, and
small lists of matching transactions.

**Never sees:**

- people's names. Anyone you pay or who pays you appears as "Person 1", "Person 2" and so on, numbered
  by how much money moved (largest first). Whoever pays your salary appears as "Your employer". Your own
  other accounts appear as "Your own account".
- raw statement descriptions, account numbers (even the last four digits) or reference numbers (long
  digit runs become `#`). A payment with no payee name is sent as "A card payment", "A bank fee" and
  so on.
- your statement files or the full transaction table.

Names are swapped in your questions, in earlier messages of the conversation, and in every tool result,
as a safety net over the whole text. You read the real names in the answer; Claude only ever had aliases.

**Limits of the name swap.** It knows the names that appear in your statements, and also catches one
word of a name on its own ("Zandi" for "Zandi Mokoena", or a three-letter name like "Ann") when only
one person has that word. A name you
type that is not in your statements (for example someone you have never paid) is sent as you typed it.
A business that shares a word with a person's name may show that word as the alias; the swap leans
towards hiding too much rather than too little. Businesses
keep their names on purpose, because "Pick n Pay" is not personal data and the analysis needs it.

**Who counts as a person** is decided by how the money moved, not by its category. Anyone paid or
paying by instant payment, PayShap, EFT or cash send is hidden, even after you file the payment under
Education, Rent or Groceries (a tutor, a landlord, a spaza owner). Card payments and debit orders keep
their business names. Salaries and institutional payments (grants, interest, refunds) are not people.
The cost: a business you pay by EFT is also shown to Claude as "Person N". You still read its real name.

What you send to Claude is handled under your Anthropic account's terms. See Anthropic's privacy and
commercial terms for how API data is retained.

## Checking the figures

Claude is told never to calculate. Every amount a tool returns is a ready-formatted string such as
"R1 234.56" and every share as a percentage, and the app remembers them. After the answer is written,
the app finds every amount and percentage in it and looks it up in:

- what the tools returned in this answer, and
- what they returned for the last few answers in the same conversation.

Amounts are recognised however they are written: R1 234.56, R1 234,56, -R400, R5k, R1.2 million or
9 999 rand. A rounding of a known figure passes when the figure rounds to what was written ("about
R1 235", "R5k"). A minus sign must match: "-R400" passes only if a tool gave -R400. Amounts you typed in
the question do not count, because they are not data.

What this proves is limited, and the screen says so honestly: **Every figure was found in your data**
means each figure appears in the app's own results. It does not prove the figure was used for the right
thing. Anything else is listed under the answer as **Not found in your data**, with a warning. Claude is
told not to add figures up or work out percentages itself, so a total it invents is flagged.

## What is stored

| Table | Holds |
|---|---|
| `conversations` | One row per conversation: title (the start of your first question), dates |
| `conversation_messages` | Each question and answer, which tools ran, the checked and unchecked amounts, the model, and the tokens used |

Answers are stored with the real names, like everything else in your data. Conversations are included in
your export and removed by "delete everything". Deleting one conversation removes its messages and adds
an entry to the change history (that it was deleted, not what it said).

## Errors you may see

| Message | Meaning |
|---|---|
| The analyst is switched off | No API key on the server |
| Upload a statement first | There is no data to analyse yet |
| You have used today's question allowance | The daily token budget is used up; it resets at midnight UTC |
| Too many requests | The hourly question limit was reached |
| Claude could not be reached just now | The Anthropic API failed or timed out. Nothing was saved; ask again |

## Tests

`tests/test_analyst_api.py` runs the whole flow with a fake Claude: no network, no key, nothing billed.
It proves that names never reach Claude, that the loop sends tool results correctly, that made-up amounts
are flagged, that other people's conversations are invisible, and that the daily allowance holds.
`tests/test_ai_tools.py` runs every tool and checks that no name or raw description leaks.

## Search and What's new

These two do not use Claude at all.

- **Search** (`GET /api/v1/search?q=`, the Search screen and the box on Home): a shop, a person, a
  category or any word from your statements gives the number of matches, money out and in, the date
  range, who and where, and the newest matches. Text that looks like a question goes to the analyst.
- **What's new** (`GET /api/v1/analytics/briefing`, on Home): whether your data is up to date, spending
  this month so far against what you usually spend by the same day, regular payments due in the next
  two weeks, the category that changed most last month, and recent unusual payments. The analyst's
  `briefing` tool returns the same findings, so both say the same thing.
