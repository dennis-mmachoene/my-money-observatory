/**
 * Search across your money. A shop, a person, a category or any word from a statement gives instant
 * totals and the newest matches. A question goes to the analyst instead.
 */
import { MessageCircleQuestion } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { SearchBox } from "../components/SearchBox";
import { Card, PageHeader, Query } from "../components/ui";
import { dayLabel } from "../lib/dates";
import { rands, wholeRands } from "../lib/money";
import { useSearch } from "../lib/queries";
import { MAX_QUERY } from "../lib/search";
import type { SearchResult } from "../lib/types";

export default function Search() {
  const [params] = useSearchParams();
  const q = (params.get("q") ?? "").trim().slice(0, MAX_QUERY);
  const result = useSearch(q);
  return (
    <>
      <PageHeader
        title="Search your money"
        intro="Type a shop, a person, a category or any word from your statements. Ask a question and the analyst answers it."
      />
      <div className="space-y-4">
        <SearchBox key={q} initial={q} autoFocus={!q} />
        {q.length >= 2 && (
          <Query q={result} loading="Searching">
            {(r) => <Results r={r} />}
          </Query>
        )}
      </div>
    </>
  );
}

function Results({ r }: { r: SearchResult }) {
  const ask = (
    <Link
      to={`/ask?q=${encodeURIComponent(r.query)}`}
      className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-on-brand"
    >
      <MessageCircleQuestion aria-hidden size={18} /> Ask the analyst instead
    </Link>
  );
  if (r.matches === 0) {
    return (
      <Card>
        <h2 className="text-lg font-semibold">Nothing matched "{r.query}"</h2>
        <p className="mt-1 max-w-prose text-muted">
          Try part of a shop's name, a person's first name or a category. If it is a question, the analyst can answer it.
        </p>
        <div className="mt-3">{ask}</div>
      </Card>
    );
  }
  const range = r.first_date && r.last_date ? `from ${dayLabel(r.first_date)} to ${dayLabel(r.last_date)}` : "";
  return (
    <>
      <Card tone="brand">
        <h2 className="text-lg font-semibold">
          {r.matches.toLocaleString("en-ZA")} transaction{r.matches === 1 ? "" : "s"} {range}
        </h2>
        <p className="mt-1 text-muted">
          {wholeRands(r.total_out)} went out and {wholeRands(r.total_in)} came in.
        </p>
        {r.looks_like_question && <div className="mt-3">{ask}</div>}
      </Card>

      {r.categories.length > 0 && (
        <p className="text-sm">
          Matching categories: {r.categories.map((c) => c.label).join(", ")}.
        </p>
      )}

      <Card>
        <h2 className="text-lg font-semibold">Who and where</h2>
        <ul className="mt-2 divide-y divide-line">
          {r.payees.map((p) => (
            <li key={p.name} className="flex items-baseline justify-between gap-3 py-2.5">
              <span>
                {p.name}
                <span className="block text-sm text-muted">
                  {p.transactions} transaction{p.transactions === 1 ? "" : "s"}
                  {p.last_date ? `, last on ${dayLabel(p.last_date)}` : ""}
                </span>
              </span>
              <span className="tabular text-right text-sm">
                {p.total_out > 0 && <span className="block">{wholeRands(p.total_out)} out</span>}
                {p.total_in > 0 && <span className="block text-good">{wholeRands(p.total_in)} in</span>}
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">Newest matches</h2>
        <ul className="mt-2 divide-y divide-line">
          {r.recent.map((t) => (
            <li key={t.id} className="flex items-baseline justify-between gap-3 py-2.5">
              <span>
                {t.merchant}
                <span className="block text-sm text-muted">
                  {dayLabel(t.date)}, {t.label}
                </span>
              </span>
              <span className={`tabular font-semibold ${t.amount_cents > 0 ? "text-good" : ""}`}>{rands(t.amount_cents)}</span>
            </li>
          ))}
        </ul>
        <Link to={`/transactions?q=${encodeURIComponent(r.query)}`} className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand-ink">
          See all {r.matches.toLocaleString("en-ZA")} in Transactions
        </Link>
      </Card>
    </>
  );
}
