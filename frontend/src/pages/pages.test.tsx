import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import App from "../App";
import { calls, fixtures, mockApi, renderApp } from "../test/utils";
import Account from "./Account";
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
    const table = screen.getByRole("table");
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
