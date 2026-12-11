import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import App from "../App";
import type { TransactionDetail } from "../lib/types";
import { Route, Routes } from "react-router";
import { calls, fixtures, mockApi, renderApp, sse } from "../test/utils";
import Account from "./Account";
import Ask from "./Ask";
import Search from "./Search";
import Future from "./Future";
import Home from "./Home";
import Patterns from "./Patterns";
import Transactions from "./Transactions";
import Upload from "./Upload";

const nb = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ");

describe("Home", () => {
  it("opens with the latest complete month as a sentence", async () => {
    mockApi();
    renderApp(<Home />);
    const summary = await screen.findByRole("region", { name: /May 2025 summary/ });
    // Figures from the fixture's latest complete month (2025-05), in whole rands.
    const latest = fixtures.overview.recent_months.filter((m) => !m.partial).at(-1)!;
    expect(latest.month).toBe("2025-05");
    expect(nb(summary.textContent)).toContain(`received R${Math.round(latest.income / 100).toLocaleString("en-ZA").replace(/[\s,]/g, " ")}`);
    expect(nb(summary.textContent)).toMatch(/was left over/);
  });

  it("shows every chart as a table on request", async () => {
    mockApi();
    const user = userEvent.setup();
    renderApp(<Home />);
    await user.click(await screen.findByRole("button", { name: "Show table" }));
    const table = screen.getByRole("table", { name: "Money in, spent and left over per month" });
    expect(within(table).getAllByRole("row")).toHaveLength(fixtures.overview.recent_months.length + 1);
    expect(within(table).getByText("June 2025 (partial)")).toBeInTheDocument();
  });

  it("invites a first upload when there is no data", async () => {
    mockApi({
      "GET /api/v1/analytics/overview": () => ({ ...fixtures.overview, data_range: { first: null, last: null, transactions: 0 } }),
    });
    renderApp(<Home />);
    expect(await screen.findByRole("link", { name: /Add your first statement/ })).toHaveAttribute("href", "/upload");
  });

  it("shows a clear error with a way to retry", async () => {
    mockApi({ "GET /api/v1/analytics/overview": { status: 500, body: {} } });
    renderApp(<Home />);
    expect(await screen.findByRole("alert")).toHaveTextContent("The server had a problem");
    expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
  });
});

describe("Navigation", () => {
  it("has five main destinations and a skip link", async () => {
    mockApi();
    renderApp(<App />);
    const navs = await screen.findAllByRole("navigation", { name: "Main" });
    const bottom = navs.at(-1)!;
    expect(within(bottom).getAllByRole("link").map((a) => a.textContent)).toEqual(["Home", "Spending", "Patterns", "Future", "Transactions"]);
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
    expect(screen.getByText(/Local mode/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Ask" })[0]).toHaveAttribute("href", "/ask");
  });
});

describe("Transactions", () => {
  it("searches as you type (after a short pause)", async () => {
    const api = mockApi();
    const user = userEvent.setup();
    renderApp(<Transactions />);
    await screen.findByText(/Showing 1 to/);
    await user.type(screen.getByRole("searchbox", { name: "Search transactions" }), "pick n");
    await waitFor(() => expect(calls(api)).toContainEqual(expect.stringMatching(/GET \/api\/v1\/transactions\?q=pick\+n&limit=50&offset=0/)));
  });

  it("filters by direction and flags", async () => {
    const api = mockApi();
    const user = userEvent.setup();
    renderApp(<Transactions />);
    await user.click(await screen.findByRole("button", { name: /Filters/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Money" }), "out");
    await user.click(screen.getByRole("checkbox", { name: "Flagged by me" }));
    await waitFor(() => expect(calls(api).at(-1)).toMatch(/direction=out/));
    expect(calls(api).at(-1)).toMatch(/flagged=true/);
    expect(screen.getByRole("button", { name: "Filters (2)" })).toBeInTheDocument();
  });

  it("opens a transaction, shows its history, and saves a category correction", async () => {
    const tx = fixtures.txdetail.transaction;
    const api = mockApi({ [`PATCH /api/v1/transactions/${tx.id}`]: () => ({ id: tx.id, category: "groceries" }) });
    const user = userEvent.setup();
    renderApp(<Transactions />);
    const rows = await screen.findAllByRole("button", { name: /Pick n Pay|SMS|Zandi|Uber|ATM|Netflix|Payment/ });
    await user.click(rows[0]!);
    const dialog = await screen.findByRole("dialog", { name: "Transaction" });
    expect(await within(dialog).findByText("Change history")).toBeInTheDocument();
    expect(within(dialog).getByText(/Note: none to x/)).toBeInTheDocument();
    expect(within(dialog).getByText(/h\.csv \(CSV, row/)).toBeInTheDocument();

    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Category/ }), "groceries");
    await waitFor(() => expect(calls(api)).toContain(`PATCH /api/v1/transactions/${tx.id}`));
    const patch = api.mock.calls.find(([, init]) => init?.method === "PATCH")!;
    expect(JSON.parse(String(patch[1]!.body))).toEqual({ category: "groceries" });

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Patterns", () => {
  it("lets you dismiss an unusual payment", async () => {
    const item = fixtures.anomalies.transactions[0]!;
    const api = mockApi({ [`POST /api/v1/ml/anomalies/${encodeURIComponent(item.key)}/dismiss`]: () => ({ key: item.key, status: "dismissed" }) });
    const user = userEvent.setup();
    renderApp(<Patterns />);
    await user.click(screen.getByRole("tab", { name: "Unusual" }));
    const buttons = await screen.findAllByRole("button", { name: /I know this one/ });
    await user.click(buttons[0]!);
    await waitFor(() => expect(calls(api)).toContain(`POST /api/v1/ml/anomalies/${encodeURIComponent(item.key)}/dismiss`));
  });

  it("moves between tabs with the arrow keys", async () => {
    mockApi();
    const user = userEvent.setup();
    renderApp(<Patterns />);
    screen.getByRole("tab", { name: "Habits" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "What changed" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "What changed" })).toHaveFocus();
  });

  it("lists habits most important first", async () => {
    mockApi();
    renderApp(<Patterns />);
    const titles = await screen.findAllByRole("heading", { level: 2 });
    expect(titles[0]).toHaveTextContent("Spending growth compared with income growth"); // the only "watch" signal
  });
});

describe("Future", () => {
  it("says plainly when a model does not have enough data", async () => {
    mockApi({
      "GET /api/v1/ml/forecast": () => ({
        available: false,
        method: "x",
        reason: "You have 5 complete months of statements.",
        needed: "Forecasts need at least 12.",
        explanation: "You have 5 complete months of statements. Forecasts need at least 12.",
        disclaimer: "d",
      }),
    });
    renderApp(<Future />);
    expect(await screen.findByText(/Forecasts need at least 12/)).toBeInTheDocument();
  });

  it("leads with the expected surplus and its range", async () => {
    mockApi();
    renderApp(<Future />);
    const next = fixtures.forecast.estimated_surplus.forecast[0]!;
    expect(await screen.findByText(/could have about/)).toBeInTheDocument();
    expect(nb(document.body.textContent)).toContain(`R${Math.round(next.expected / 100).toLocaleString("en-ZA").replace(/[\s,]/g, " ")}`);
  });
});

describe("Upload", () => {
  it("refuses files that are not statements before sending them", async () => {
    const api = mockApi();
    const user = userEvent.setup({ applyAccept: false });
    renderApp(<Upload />);
    await user.upload(screen.getByLabelText(/Choose files/), new File(["x"], "notes.txt", { type: "text/plain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only Capitec .csv or .pdf statements");
    expect(calls(api).filter((c) => c.startsWith("POST"))).toEqual([]);
  });

  it("uploads a statement and explains the result", async () => {
    const api = mockApi({
      "POST /api/v1/imports": () => ({
        import_id: "i1",
        filename: "march.csv",
        source_type: "csv",
        period_start: "2026-03-01",
        period_end: "2026-03-31",
        rows_extracted: 40,
        rows_inserted: 30,
        rows_duplicate: 10,
        rows_enriched: 0,
        rows_skipped: 0,
        rows_possible_duplicate: 0,
        rows_needing_review: 2,
        previously_imported_file: false,
        warnings: ["Running balance does not reconcile on 1 day(s)."],
      }),
    });
    const user = userEvent.setup();
    renderApp(<Upload />);
    await user.upload(screen.getByLabelText(/Choose files/), new File(["a,b"], "march.csv", { type: "text/csv" }));
    expect(await screen.findByText("march.csv added")).toBeInTheDocument();
    expect(screen.getByText("30 new transactions")).toBeInTheDocument();
    expect(screen.getByText("10 already known (not counted twice)")).toBeInTheDocument();
    expect(screen.getByText(/does not reconcile/)).toBeInTheDocument();
    const post = api.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(post[1]!.body).toBeInstanceOf(FormData);
  });
});

describe("Your data", () => {
  it("only deletes after the exact phrase is typed", async () => {
    const api = mockApi({ "DELETE /api/v1/account": () => ({ deleted: { transactions: 270 }, explanation: "All your data was permanently deleted." }) });
    const user = userEvent.setup();
    renderApp(<Account />);
    const button = await screen.findByRole("button", { name: /Delete everything/ });
    expect(button).toBeDisabled();
    const input = screen.getByRole("textbox", { name: /to confirm/ });
    await user.type(input, "delete all my dat");
    expect(button).toBeDisabled();
    await user.type(input, "a");
    expect(button).toBeEnabled();
    await user.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent("permanently deleted");
    const del = api.mock.calls.find(([, init]) => init?.method === "DELETE")!;
    expect(JSON.parse(String(del[1]!.body))).toEqual({ confirm: "delete all my data" });
  });

  it("shows what is stored, in words", async () => {
    mockApi();
    renderApp(<Account />);
    expect(await screen.findByText("Transactions")).toBeInTheDocument();
    expect(screen.getByText("Bank accounts (masked)")).toBeInTheDocument();
  });
});

describe("Rules", () => {
  const tx = fixtures.txdetail.transaction;
  const detailPath = `/api/v1/transactions/${tx.id}`;

  it("offers a rule after a correction, and creates it for every similar payment", async () => {
    let current = { ...fixtures.txdetail, transaction: { ...tx, merchant: "Zandi Spaza" } } as TransactionDetail;
    const api = mockApi({
      [`GET ${detailPath}`]: () => current,
      [`PATCH ${detailPath}`]: (_u, init) => {
        const body = JSON.parse(String(init.body));
        current = {
          ...current,
          transaction: { ...current.transaction, category: body.category, category_source: "user" },
          history: [{ at: "2026-12-05T10:00:00", action: "update", before: {}, after: {} }, ...current.history],
        };
        return { id: tx.id };
      },
      "POST /api/v1/rules/preview": () => ({ would_change: 35, description: "x", examples: [] }),
      "POST /api/v1/rules": () => ({ rule: { id: "r1" }, changed: 35 }),
    });
    const user = userEvent.setup();
    renderApp(<Transactions />);
    const rows = await screen.findAllByRole("button", { name: /Pick n Pay|SMS|Zandi|Uber|ATM|Netflix|Payment/ });
    await user.click(rows[0]!);
    const dialog = await screen.findByRole("dialog", { name: "Transaction" });
    await user.selectOptions(await within(dialog).findByRole("combobox", { name: /Category/ }), "groceries");
    expect(await within(dialog).findByText(/Use Groceries for the other 35 payments to Zandi Spaza\?/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Yes, all 35" }));
    expect(await within(dialog).findByRole("status")).toHaveTextContent("35 other transactions now use Groceries");
    const post = api.mock.calls.find(([input, init]) => String(input).endsWith("/api/v1/rules") && init?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ action: "category", category: "groceries", transaction_id: tx.id });
  });

  it("asks whether a named transfer is your own account", async () => {
    const api = mockApi({
      [`GET ${detailPath}`]: () => ({
        ...fixtures.txdetail,
        transaction: {
          ...tx,
          merchant: "D Mokoena",
          needs_review: true,
          review_reasons: ["Counterparty name matches yours; is this a transfer between your own accounts?"],
        },
      }),
      "POST /api/v1/rules": () => ({ rule: { id: "r2" }, changed: 4 }),
    });
    const user = userEvent.setup();
    renderApp(<Transactions />);
    const rows = await screen.findAllByRole("button", { name: /Pick n Pay|SMS|Zandi|Uber|ATM|Netflix|Payment/ });
    await user.click(rows[0]!);
    const dialog = await screen.findByRole("dialog", { name: "Transaction" });
    expect(await within(dialog).findByText("Is D Mokoena one of your own accounts?")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Yes, it's mine" }));
    await waitFor(() => expect(calls(api)).toContain("POST /api/v1/rules"));
    const post = api.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ action: "own_account", transaction_id: tx.id, direction: "any" });
  });

  it("lists your rules and deletes one", async () => {
    const rule = {
      id: "r1",
      action: "category",
      category: "groceries",
      category_label: "Groceries",
      match_type: "merchant",
      pattern: "zandi spaza",
      label: "Zandi Spaza",
      direction: "out",
      source: "user",
      transactions: 36,
      created_at: "2026-12-05T10:00:00",
      description: "Payments to Zandi Spaza: Groceries.",
    };
    const api = mockApi({
      "GET /api/v1/rules": () => ({ rules: [rule], explanation: "" }),
      "DELETE /api/v1/rules/r1": () => ({ deleted: "r1", changed: 36 }),
    });
    const user = userEvent.setup();
    renderApp(<Account />);
    expect(await screen.findByText(rule.description)).toBeInTheDocument();
    expect(screen.getByText("36 transactions")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: `Delete rule: ${rule.description}` }));
    await waitFor(() => expect(calls(api)).toContain("DELETE /api/v1/rules/r1"));
  });
});

describe("Ask", () => {
  const answer = (over: Partial<{ text: string; unchecked: string[]; charts: unknown[]; goals_saved: string[] }> = {}) => ({
    id: 2,
    role: "assistant" as const,
    text: "You spent R3 000.00 on groceries.\n\n- Most of it at Pick n Pay\n- Zandi got R500.00",
    unchecked: [],
    tools_used: ["spending_breakdown"],
    charts: [],
    goals_saved: [],
    created_at: "2026-12-06T10:00:00Z",
    ...over,
  });
  const detail = (over = {}) => ({
    id: "c1",
    title: "Where did my money go?",
    disclaimer: "Educational analysis of your own data.",
    messages: [
      { id: 1, role: "user", text: "Where did my money go?", unchecked: [], tools_used: [], charts: [], goals_saved: [], created_at: "2026-12-06T10:00:00Z" },
      answer(over),
    ],
  });

  it("says how to switch it on when there is no key", async () => {
    mockApi({ "GET /api/v1/analyst/status": () => ({ configured: false, model: null, daily_allowance_used_pct: 0, disclaimer: "" }) });
    renderApp(<Ask />, "/ask");
    expect(await screen.findByRole("heading", { name: "The analyst is switched off" })).toBeInTheDocument();
    expect(screen.getByText("MMO_ANTHROPIC_API_KEY")).toBeInTheDocument();
  });

  it("streams the answer, then shows it with its checks", async () => {
    const api = mockApi({
      "POST /api/v1/analyst/ask/stream": () =>
        sse([
          ["text", { text: "Let me look." }],
          ["status", { text: "Breaking down your spending" }],
          ["text", { text: "You spent R3 000.00 " }],
          ["text", { text: "on groceries." }],
          ["done", { conversation_id: "c1", title: "Where did my money go?", message: answer() }],
        ]),
      "GET /api/v1/analyst/conversations/c1": () => detail(),
    });
    const user = userEvent.setup();
    renderApp(<Ask />, "/ask");
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "Where did my money go?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/Every figure was found in your data/)).toBeInTheDocument();
    expect(screen.getByText(/You spent R3 000.00 on groceries/)).toBeInTheDocument();
    expect(screen.getByText("Most of it at Pick n Pay")).toBeInTheDocument(); // the list is a real list
    expect(screen.getByText(/Looked at: spending breakdown/)).toBeInTheDocument();
    expect(screen.queryByText("Let me look.")).not.toBeInTheDocument();
    const post = api.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ question: "Where did my money go?" });
  });

  it("shows a plain message when the answer fails part way", async () => {
    mockApi({
      "POST /api/v1/analyst/ask/stream": () =>
        sse([["error", { detail: "Claude could not be reached just now. Try again in a minute." }]]),
    });
    const user = userEvent.setup();
    renderApp(<Ask />, "/ask");
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), "Spending?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/Claude could not be reached just now/)).toBeInTheDocument();
  });

  it("shows charts and saved goals with the answer, and lists goals to delete", async () => {
    const api = mockApi({
      "GET /api/v1/analyst/conversations/c1": () =>
        detail({
          goals_saved: ["Spend under R1 000 a month on takeaways"],
          charts: [{ kind: "bar", title: "Income and spending by month", x: ["2026-01", "2026-02"], series: [{ name: "Income", values: [900000, 950000] }, { name: "Spending", values: [400000, 410000] }] }],
        }),
      "GET /api/v1/analyst/goals": () => ({
        goals: [{ id: "g1", text: "Spend under R1 000 a month on takeaways", confirmed: false, created_at: "2026-12-07T10:00:00Z" }],
      }),
      "POST /api/v1/analyst/goals/g1/confirm": () => ({ confirmed: "g1" }),
      "DELETE /api/v1/analyst/goals/g1": () => ({ deleted: "g1" }),
    });
    const user = userEvent.setup();
    renderApp(<Ask />, "/ask?c=c1");
    expect(await screen.findByText(/Suggested as a goal: Spend under R1 000 a month on takeaways/)).toBeInTheDocument();
    expect(screen.getByText("Income and spending by month")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show table" }));
    expect(screen.getByRole("cell", { name: /^R9.500$/ })).toBeInTheDocument();
    // A suggested goal waits for you: confirm it, or say it is not yours.
    await user.click(await screen.findByRole("button", { name: "Confirm goal: Spend under R1 000 a month on takeaways" }));
    await waitFor(() => expect(calls(api)).toContain("POST /api/v1/analyst/goals/g1/confirm"));
    await user.click(screen.getByRole("button", { name: "Not my goal: Spend under R1 000 a month on takeaways" }));
    await waitFor(() => expect(calls(api)).toContain("DELETE /api/v1/analyst/goals/g1"));
  });

  it("asks a question handed over from search straight away", async () => {
    const api = mockApi({
      "POST /api/v1/analyst/ask/stream": () => sse([["done", { conversation_id: "c1", title: "t", message: answer() }]]),
      "GET /api/v1/analyst/conversations/c1": () => detail(),
    });
    renderApp(<Ask />, "/ask?q=how%20much%20on%20fuel%3F");
    await waitFor(() => expect(calls(api)).toContain("POST /api/v1/analyst/ask/stream"));
    const post = api.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ question: "how much on fuel?" });
  });

  it("warns about amounts that did not come from your data", async () => {
    mockApi({ "GET /api/v1/analyst/conversations/c1": () => detail({ text: "You could save R4 321.00.", unchecked: ["R4 321.00"] }) });
    renderApp(<Ask />, "/ask?c=c1");
    expect(await screen.findByText(/Not found in your data: R4 321.00/)).toBeInTheDocument();
    expect(screen.queryByText(/Every figure was found in your data/)).not.toBeInTheDocument();
  });

  it("asks a suggested question in one tap", async () => {
    const api = mockApi({
      "POST /api/v1/analyst/ask/stream": () => sse([["done", { conversation_id: "c1", title: "t", message: answer() }]]),
      "GET /api/v1/analyst/conversations/c1": () => detail(),
    });
    const user = userEvent.setup();
    renderApp(<Ask />, "/ask");
    await user.click(await screen.findByRole("button", { name: "How am I doing this month?" }));
    await waitFor(() => expect(calls(api)).toContain("POST /api/v1/analyst/ask/stream"));
  });

  it("deletes a past conversation", async () => {
    const api = mockApi({
      "GET /api/v1/analyst/conversations": () => ({ conversations: [{ id: "c1", title: "Where did my money go?", updated_at: "2026-12-06T10:00:00Z" }] }),
      "DELETE /api/v1/analyst/conversations/c1": () => ({ deleted: "c1" }),
    });
    const user = userEvent.setup();
    renderApp(<Ask />, "/ask");
    await user.click(await screen.findByRole("button", { name: "Delete conversation: Where did my money go?" }));
    await waitFor(() => expect(calls(api)).toContain("DELETE /api/v1/analyst/conversations/c1"));
  });
});

describe("Learning", () => {
  it("says the category model learns by itself and when it last did", async () => {
    mockApi({
      "GET /api/v1/ml/status": () => ({
        ...fixtures.status,
        classifier_last_run: { status: "accepted", at: "2026-12-07T19:10:00Z", samples: 900, applied: 42, metrics: {}, trigger: "upload" },
      }),
    });
    renderApp(<Future />, "/future");
    expect(await screen.findByRole("heading", { name: "The category model learns by itself" })).toBeInTheDocument();
    expect(screen.getByText(/automatically, after an upload\. It passed its test and is in use and changed 42 transaction/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Learn now" })).toBeInTheDocument();
  });
});

describe("Search", () => {
  const result = {
    query: "pick n pay",
    looks_like_question: false,
    matches: 7,
    total_out: 560000,
    total_in: 0,
    first_date: "2026-01-02",
    last_date: "2026-07-02",
    categories: [],
    payees: [{ name: "Pick n Pay", transactions: 7, total_out: 560000, total_in: 0, last_date: "2026-07-02" }],
    recent: [{ id: "t1", date: "2026-07-02", merchant: "Pick n Pay", amount_cents: -80000, category: "groceries", label: "Groceries" }],
  };

  it("shows totals, who and where, and the newest matches", async () => {
    mockApi({ "POST /api/v1/search": () => result });
    renderApp(<Search />, "/search?q=pick%20n%20pay");
    expect(await screen.findByRole("heading", { name: /7 transactions from/ })).toBeInTheDocument();
    expect(screen.getByText("R5 600 went out and R0 came in.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See all 7 in Transactions" })).toHaveAttribute("href", "/transactions?q=pick%20n%20pay");
  });

  it("sends a question to the analyst instead of searching", async () => {
    const api = mockApi({});
    const user = userEvent.setup();
    renderApp(
      <Routes>
        <Route path="/search" element={<Search />} />
        <Route path="/ask" element={<p>The analyst</p>} />
      </Routes>,
      "/search",
    );
    await user.type(screen.getByRole("searchbox", { name: /Search your money/ }), "how much did I spend on fuel?");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("The analyst")).toBeInTheDocument();
    expect(calls(api).some((c) => c.startsWith("POST /api/v1/search"))).toBe(false);
  });

  it("says when nothing matched", async () => {
    mockApi({ "POST /api/v1/search": () => ({ ...result, matches: 0, payees: [], recent: [], first_date: null, last_date: null }) });
    renderApp(<Search />, "/search?q=yacht");
    expect(await screen.findByRole("heading", { name: /Nothing matched/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ask the analyst instead/ })).toBeInTheDocument();
  });
});

describe("What's new", () => {
  it("lists what is going on, with a link for each", async () => {
    mockApi({
      "GET /api/v1/analytics/briefing": () => ({
        as_of: "2026-11-28",
        disclaimer: "",
        items: [
          { kind: "month", title: "November so far", text: "By day 28 you have spent R9 000.00.", link: "/spending" },
          { kind: "stale", title: "Your newest transaction is from 28 November 2026", text: "That is 30 days ago.", link: "/upload" },
        ],
      }),
    });
    renderApp(<Home />, "/");
    expect(await screen.findByRole("heading", { name: "What's new" })).toBeInTheDocument();
    expect(screen.getByText("November so far")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Add a statement/ })).toHaveAttribute("href", "/upload");
  });
});
