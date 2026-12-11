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

Signed-out visitors see the front page at `/`, and the email form at `/sign-in`. Without Supabase settings
(local mode) there is no sign-in, so the app opens straight away; the front page can still be previewed at
`/welcome`.

**Sign-in emails.** Supabase sends a plain email by default. Branded versions are in `docs/email/`:
`magic-link.html` (returning users) and `confirm-signup.html` (first sign-in). In the Supabase dashboard,
open Authentication, then Email Templates, pick the matching template, and paste the file's contents.
The subject line to use is in the comment at the top of each file. They use only `{{ .ConfirmationURL }}`
and inline styles, with no images, so they look the same in every mail app.

## Screens

| Screen | Answers |
|---|---|
| Front page | Signed out only. What the app does, a preview with sample data (labelled as such), how it works, exactly what happens to your data, and one way in. No invented numbers or testimonials |
| Sign in | Email address, then a one-time link. No password |
| Home | How did your latest month go, in one sentence? Balance, money in, money out and left over, each against last month. Money in and out per month, where it went, what's new, recent payments, health, and what is worth a look |
| Spending | What kind of spending takes the most? Which categories? Where do you spend most often? How has each kind moved? Where does your money come from? |
| Patterns | Habits (behaviour signals), What changed (compare two months), Unusual (anomalies, with "I know this one" and "Worth checking"), Repeating (subscriptions, bills, habits, income) |
| Future | What might next month look like? Income and spending forecasts with tested ranges, real trends versus noise, month types, and whether each model has enough data |
| Transactions | Search and filter; open one to change its category (then optionally do the same for every payment to that merchant), answer "is this your own account?", flag it, add a note, see which statement it came from and every change made to it |
| Ask | A chat. Questions in plain words, answered from your own data, word by word. Shows which tools were used, whether every amount was checked, charts drawn from your data, saved goals, and past conversations (fold-out on phones, a side column on wide screens) |
| Search | A shop, a person, a category or any word: totals, who and where, and the newest matches. Questions go to the analyst. Also a search box on Home |
| Add statements | Upload CSV or PDF (several at once), with a plain summary of what was new, known or worth a look |
| Your data | What is stored, your rules (with delete), the change history, download (JSON or CSV zip), delete everything |

## Design

- **Colour:** deep forest green `#163d32` for the side menu, hero and highlight cards; fresh lime
  `#a3e635` for the main action buttons and active menu item (always with dark green text on it, never
  lime text on white). Links and focus rings use a darker green `#1f6447` so they meet contrast on white.
  Light page `#f2f5f3`, white cards. A dark theme follows the device setting. All text colours meet WCAG
  AA (4.5:1) in both themes.
- **Type:** Plus Jakarta Sans, one family for everything, bundled with the app, not loaded from a third
  party.
- **Look:** follows the device setting until you pick Light or Dark, from the menu or on Your data. The
  choice is saved in this browser only. The menu on wide screens folds down to icons, and that is
  remembered too.
- **Layout:** a clear order on every screen: the headline figure, then the main chart, then the detail.
  Home opens with the month as a sentence, then four figure tiles.
- **Ask** looks like a chat app: your questions in green bubbles on the right, answers on the left with
  headings, lists and bold amounts, and a fixed message box at the bottom. Answers never render HTML.
- **Status** always shows an icon and a word ("Concern", "Worth watching", "Going well"), never colour alone.

## Charts

Every chart has a question as its title, a plain answer under it, a hover tooltip, a legend when it has
two or more series, and a **Show table** button for the exact numbers.

Money in and money out use two greens that were checked to stay apart for colour-blind readers: light
theme `#65a30d` and `#047857`, dark theme `#6fae22` and `#00876a`. "Spent less" and "spent more" keep
blue and orange, because a red and green pair fails those checks.

The series colours and their order come from a tested palette: they pass colour-blindness and
normal-vision separation checks in both themes. Some light-theme colours are below 3:1 contrast on white,
which is why every chart offers the table view and names its series in words. Charts never use two y-axes;
spending kinds are shown as small multiples, each with its own scale, so small categories stay visible.

## Accessibility

Keyboard reachable everywhere with a visible focus ring; a "Skip to content" link; tabs that follow the
arrow-key pattern; a dialog that traps Escape and returns focus; 44px touch targets; respects reduced
motion. An automated axe scan of every screen runs in the test suite (`src/a11y.test.tsx`), so CI runs it on
every change. It cannot see colour, so colour contrast was checked separately: every text colour in both
themes meets WCAG AA (4.5:1). Every screen was also measured at 360 px and 390 px wide: nothing scrolls
sideways. On narrow phones the top bar shows icons only, with names kept for screen readers.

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
