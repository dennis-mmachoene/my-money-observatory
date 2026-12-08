# Frontend

React, TypeScript, Vite, Tailwind, Recharts and Lucide, in `frontend/`. Mobile first.

## Run it locally (Windows, PowerShell)

Start the API first (see the main README), then in a second window:

```powershell
cd frontend
npm ci
npm run dev        # open http://localhost:5173
```

The dev server forwards `/api` to the API on port 8000, so nothing else needs setting up. Without
Supabase settings the app runs in **local mode**: no sign-in, and a yellow notice says so.

Checks (the same ones CI runs):

```powershell
npm run lint
npm run typecheck
npm test -- --run
npm run build
```

## Sign-in

Copy `frontend/.env.example` to `frontend/.env.local` and set `VITE_SUPABASE_URL` and
`VITE_SUPABASE_PUBLISHABLE_KEY` (the `sb_publishable_...` key, never a secret key). Sign-in is by email
link: no password. Set the same project URL on the API (`MMO_SUPABASE_URL`). Everything starting with
`VITE_` is built into the page and visible to anyone, so nothing secret goes there.

## Screens

| Screen | Answers |
|---|---|
| Home | How did your latest month go, in one sentence? Did more come in than went out each month? How healthy are your finances? What is worth a look? |
| Spending | What kind of spending takes the most? Which categories? Where do you spend most often? How has each kind moved? Where does your money come from? |
| Patterns | Habits (behaviour signals), What changed (compare two months), Unusual (anomalies, with "I know this one" and "Worth checking"), Repeating (subscriptions, bills, habits, income) |
| Future | What might next month look like? Income and spending forecasts with tested ranges, real trends versus noise, month types, and whether each model has enough data |
| Transactions | Search and filter; open one to change its category (then optionally do the same for every payment to that merchant), answer "is this your own account?", flag it, add a note, see which statement it came from and every change made to it |
| Ask | Questions in plain words, answered from your own data, word by word. Shows which tools were used, whether every amount was checked, charts drawn from your data, saved goals, and past conversations (fold-out on phones, a side column on wide screens) |
| Search | A shop, a person, a category or any word: totals, who and where, and the newest matches. Questions go to the analyst. Also a search box on Home |
| Add statements | Upload CSV or PDF (several at once), with a plain summary of what was new, known or worth a look |
| Your data | What is stored, your rules (with delete), the change history, download (JSON or CSV zip), delete everything |

## Design

- **Colour:** daylight page `#f5f7fa`, navy ink `#14213d`, jacaranda purple `#6b4fd8` for the brand and
  actions, sunshine yellow `#f2a600` as a sparing highlight. A dark theme follows the device setting. All
  text colours meet WCAG AA (4.5:1) in both themes.
- **Type:** Bricolage Grotesque for headings; Atkinson Hyperlegible, designed for low-vision readers, for
  everything else. Fonts are bundled, not loaded from a third party.
- **One bold element:** Home opens with the month as a sentence, the figures set large inside it.
- **Status** always shows an icon and a word ("Concern", "Worth watching", "Going well"), never colour alone.

## Charts

Every chart has a question as its title, a plain answer under it, a hover tooltip, a legend when it has
two or more series, and a **Show table** button for the exact numbers.

The series colours and their order come from a tested palette: they pass colour-blindness and
normal-vision separation checks in both themes. Some light-theme colours are below 3:1 contrast on white,
which is why every chart offers the table view and names its series in words. Charts never use two y-axes;
spending kinds are shown as small multiples, each with its own scale, so small categories stay visible.

## Accessibility

Keyboard reachable everywhere with a visible focus ring; a "Skip to content" link; tabs that follow the
arrow-key pattern; a dialog that traps Escape and returns focus; 44px touch targets; respects reduced
motion. An automated axe scan of every screen in both themes reports no violations.

## How it talks to the API

All calls go through `src/lib/api.ts`, which adds the sign-in token, turns error replies into readable
messages and never logs response bodies. Data hooks are in `src/lib/queries.ts` (TanStack Query); any
change (an upload, a correction, a deletion) refreshes everything computed from your transactions.
Response types in `src/lib/types.ts` were written from real API responses, kept as test fixtures in
`src/test/fixtures` (synthetic data only).

## Library versions

The newest major versions of TypeScript, ESLint, Vite, Vitest and React Router were released very
recently. The project pins the previous, well-proven major of each, except Vitest, which is on 4.x
because older versions have security advisories. Dependabot proposes upgrades as pull requests.
