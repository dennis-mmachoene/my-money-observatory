import { ArrowUpRight, TrendingDown, TrendingUp, Upload, WalletCards } from "lucide-react";
import { Link } from "react-router";
import { ChartCard } from "../charts/ChartCard";
import { CashflowChart, ShareRing, type Slice } from "../charts/charts";
import { useChartColors } from "../charts/theme";
import { Card, Disclaimer, KindChip, Query, QuestionCard } from "../components/ui";
import { dayLabel, monthLabel } from "../lib/dates";
import { rands, signedPct, wholeRands } from "../lib/money";
import { useAnomalies, useBalances, useBehaviour, useBriefing, useCategories, useOverview, useTransactions } from "../lib/queries";
import type { MonthSummary, Overview } from "../lib/types";
import { SearchBox } from "../components/SearchBox";

export default function Home() {
  const overview = useOverview();
  return (
    <Query q={overview} loading="Reading your statements">
      {(o) => (o.data_range.transactions === 0 ? <Welcome /> : <HomeBody o={o} />)}
    </Query>
  );
}

function Welcome() {
  return (
    <Card className="mt-6">
      <h1 className="text-3xl font-bold">Let's look at your money.</h1>
      <p className="mt-2 max-w-prose text-muted">
        Add a Capitec statement (CSV or PDF) and this page will show what came in, what went out, and what changed. Your
        statement file is read and then discarded; only the transactions are kept.
      </p>
      <Link to="/upload" className="mt-5 inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-on-brand">
        <Upload aria-hidden size={18} /> Add your first statement
      </Link>
    </Card>
  );
}

/** The month in one plain sentence, above the tiles that break it down. */
function MonthSentence({ m }: { m: MonthSummary }) {
  const left = m.estimated_surplus;
  return (
    <p className="max-w-3xl text-muted">
      In {monthLabel(m.month)} you received <strong className="tabular text-ink">{wholeRands(m.income)}</strong> and spent{" "}
      <strong className="tabular text-ink">{wholeRands(m.spending)}</strong>.{" "}
      {left >= 0 ? (
        <>
          <strong className="tabular text-good">{wholeRands(left)}</strong> was left over.
        </>
      ) : (
        <>
          You spent <strong className="tabular text-concern">{wholeRands(-left)}</strong> more than came in.
        </>
      )}
      {(m.moved_to_own_accounts > 0 || m.invested > 0) &&
        ` You also moved ${wholeRands(m.moved_to_own_accounts)} to your own accounts${m.invested > 0 ? ` and invested ${wholeRands(m.invested)}` : ""}; that is not counted as spending.`}
    </p>
  );
}

function HomeBody({ o }: { o: Overview }) {
  const colors = useChartColors();
  const complete = o.recent_months.filter((m) => !m.partial);
  const latest = complete[complete.length - 1] ?? o.recent_months[o.recent_months.length - 1];
  const previous = complete.length > 1 ? complete[complete.length - 2] : undefined;
  const hasPartial = o.recent_months.some((m) => m.partial);
  const surplusMonths = complete.filter((m) => m.estimated_surplus >= 0).length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">Your money at a glance</h1>
          <p className="mt-1 text-sm text-muted">
            Up to {dayLabel(o.data_range.last!)}, from {o.data_range.transactions.toLocaleString("en-ZA")} transactions.
          </p>
        </div>
        <div className="lg:w-96">
          <SearchBox />
        </div>
      </div>

      {latest && (
        <section aria-label={`${monthLabel(latest.month)} summary`} className="space-y-3">
          <MonthSentence m={latest} />
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <BalanceCard />
            <Tile label="Money in" month={latest.month} value={latest.income} before={previous?.income} goodWhenUp />
            <Tile label="Money out" month={latest.month} value={latest.spending} before={previous?.spending} goodWhenUp={false} />
            <Tile
              label="Left over"
              month={latest.month}
              value={latest.estimated_surplus}
              before={previous?.estimated_surplus}
              goodWhenUp
            />
          </div>
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="min-w-0 lg:col-span-2">
          <ChartCard
            question="Cashflow: did more come in than went out?"
            answer={
              complete.length
                ? `In ${surplusMonths} of the last ${complete.length} complete months, more came in than went out.`
                : "There is not yet a complete month of statements."
            }
            legend={[
              { label: "Money in (above the line)", color: colors.moneyIn },
              { label: "Spent (below the line)", color: colors.moneyOut },
            ]}
            chart={<CashflowChart months={o.recent_months} colors={colors} />}
            table={{
              caption: "Money in, spent and left over per month",
              columns: ["Month", "Money in", "Spent", "Left over"],
              rows: o.recent_months.map((m) => [
                monthLabel(m.month) + (m.partial ? " (partial)" : ""),
                wholeRands(m.income),
                wholeRands(m.spending),
                wholeRands(m.estimated_surplus),
              ]),
            }}
            note={hasPartial ? "* Partial month: your statements do not cover all of it yet, so compare it with care." : undefined}
          />
        </div>
        <WhereItWent o={o} />
      </div>

      <WhatsNew />
      <RecentTransactions />

      <div className="grid gap-5 lg:grid-cols-2 [&>*]:min-w-0">
        <HealthCard o={o} />
        <WorthALook />
      </div>
      <Disclaimer text={o.disclaimer} />
    </div>
  );
}

/** The balance printed on the newest statement. Dark forest card: the one place with weight. */
function BalanceCard() {
  const balances = useBalances();
  const accounts = balances.data?.accounts ?? [];
  const main = accounts[0];
  return (
    <section aria-labelledby="balance-h" className="flex min-h-36 flex-col justify-between rounded-2xl bg-forest p-5 text-on-forest">
      <div className="flex items-start justify-between gap-3">
        <h2 id="balance-h" className="text-sm font-semibold text-on-forest-muted">
          Balance
        </h2>
        <WalletCards aria-hidden size={20} className="text-brand" />
      </div>
      {main ? (
        <div>
          <p className="tabular font-display text-3xl font-bold tracking-tight">{wholeRands(main.balance)}</p>
          <p className="mt-1 text-xs text-on-forest-muted">
            {main.account}, on {dayLabel(main.as_of)}
            {accounts.length > 1 ? ` (and ${accounts.length - 1} more)` : ""}
          </p>
        </div>
      ) : (
        <p className="text-sm text-on-forest-muted">{balances.isLoading ? "Reading…" : "Your statements do not show a balance."}</p>
      )}
    </section>
  );
}

/** One headline figure for the latest complete month, with the change against the month before. */
function Tile({
  label,
  month,
  value,
  before,
  goodWhenUp,
}: {
  label: string;
  month: string;
  value: number;
  before?: number;
  goodWhenUp: boolean;
}) {
  const change = before !== undefined && before !== 0 ? (100 * (value - before)) / Math.abs(before) : null;
  const up = change !== null && change > 0;
  const good = change === null || Math.abs(change) < 1 ? null : up === goodWhenUp;
  return (
    <section aria-label={label} className="flex min-h-36 flex-col justify-between rounded-2xl border border-line bg-card p-5">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-muted">{label}</h2>
        <span className="text-xs text-muted">{monthLabel(month)}</span>
      </div>
      <p className={`tabular font-display text-3xl font-bold tracking-tight ${value < 0 ? "text-concern" : ""}`}>{wholeRands(value)}</p>
      <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
        {change !== null && (
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold ${
              good === null ? "bg-page text-muted" : good ? "bg-brand text-on-brand" : "bg-concern-soft text-concern"
            }`}
          >
            {up ? <TrendingUp aria-hidden size={14} /> : <TrendingDown aria-hidden size={14} />}
            {signedPct(change)}
          </span>
        )}
        {before !== undefined ? `Month before: ${wholeRands(before)}` : "No earlier month to compare"}
      </p>
    </section>
  );
}

/** Where the money went: the biggest categories as a ring, and the same figures as a list. */
function WhereItWent({ o }: { o: Overview }) {
  const colors = useChartColors();
  if (!o.spending.available) {
    return <QuestionCard question="Where did it go?" answer={o.spending.explanation} />;
  }
  const s = o.spending;
  const cats = s.by_category.filter((c) => c.monthly_average > 0);
  const top = cats.slice(0, 5);
  const rest = cats.slice(5).reduce((sum, c) => sum + c.monthly_average, 0);
  const slices: Slice[] = top.map((c, i) => ({ label: c.label, value: c.monthly_average, color: colors.ramp[i]! }));
  if (rest > 0) slices.push({ label: "Everything else", value: rest, color: colors.other });
  const total = slices.reduce((sum, x) => sum + x.value, 0);
  return (
    <QuestionCard question="Where did it go?" answer={`Average month, over the last ${s.months.length} complete months.`}>
      <ShareRing slices={slices} total={total} colors={colors} />
      <ul className="mt-4 space-y-2 text-sm">
        {slices.map((x) => (
          <li key={x.label} className="flex items-center gap-3">
            <span aria-hidden className="h-3 w-3 shrink-0 rounded-sm" style={{ background: x.color }} />
            <span className="min-w-0 flex-1 truncate">{x.label}</span>
            <span className="tabular text-muted">{total ? Math.round((100 * x.value) / total) : 0}%</span>
            <span className="tabular w-20 text-right font-semibold">{wholeRands(x.value)}</span>
          </li>
        ))}
      </ul>
      <Link to="/spending" className="mt-3 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-brand-ink">
        See all spending <ArrowUpRight aria-hidden size={16} />
      </Link>
    </QuestionCard>
  );
}

/** The newest transactions, as a table on wide screens and a list on phones. */
function RecentTransactions() {
  const page = useTransactions({}, 0);
  const categories = useCategories();
  const items = (page.data?.items ?? []).slice(0, 6);
  const labelOf = (key: string | null) =>
    categories.data?.categories.find((c) => c.key === key)?.label ?? (key ? key.replace(/_/g, " ") : "Uncategorised");
  if (!items.length) return null;
  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Recent transactions</h2>
        <Link to="/transactions" className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-brand-ink">
          See all <ArrowUpRight aria-hidden size={16} />
        </Link>
      </div>
      <table className="mt-2 w-full text-left text-sm">
        <caption className="sr-only">The six newest transactions</caption>
        <thead className="hidden sm:table-header-group">
          <tr className="bg-page text-muted">
            <th scope="col" className="rounded-l-lg px-3 py-2 font-semibold">
              Who or what
            </th>
            <th scope="col" className="px-3 py-2 font-semibold">
              Category
            </th>
            <th scope="col" className="px-3 py-2 font-semibold">
              Date
            </th>
            <th scope="col" className="rounded-r-lg px-3 py-2 text-right font-semibold">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((t) => (
            <tr key={t.id} className="border-b border-line last:border-0">
              <th scope="row" className="px-3 py-3 font-semibold">
                {t.merchant ?? t.description}
                <span className="block text-xs font-normal text-muted sm:hidden">
                  {dayLabel(t.posting_date)}, {labelOf(t.category)}
                </span>
              </th>
              <td className="hidden px-3 py-3 sm:table-cell">
                <span className="inline-flex rounded-full bg-page px-2.5 py-0.5 text-xs font-semibold">{labelOf(t.category)}</span>
              </td>
              <td className="hidden px-3 py-3 text-muted sm:table-cell">{dayLabel(t.posting_date)}</td>
              <td className={`tabular px-3 py-3 text-right font-semibold ${t.amount_cents > 0 ? "text-good" : ""}`}>
                {rands(t.amount_cents)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function HealthCard({ o }: { o: Overview }) {
  if (!o.health.available) {
    return <QuestionCard question="How healthy are your finances?" answer={o.health.explanation} />;
  }
  const h = o.health;
  const spend = o.spending.available ? o.spending : null;
  const rows: [string, string, string][] = [
    ["Left over after spending (estimate)", h.estimated_savings_rate_pct === null ? "n/a" : `${Math.round(h.estimated_savings_rate_pct)}% of income`, "What was left over, not what you deliberately saved."],
    ["Months with more in than out", `${h.surplus_months} of ${h.months.length}`, "Complete months only."],
    ["Fixed costs", h.fixed_expense_ratio_pct === null ? "n/a" : `${Math.round(h.fixed_expense_ratio_pct)}% of spending`, "Contracts and debit orders that rarely change."],
  ];
  if (spend?.month_on_month_pct !== null && spend?.month_on_month_pct !== undefined) {
    rows.push(["Spending change, last month", signedPct(spend.month_on_month_pct), "Compared with the month before."]);
  }
  return (
    <QuestionCard question="How healthy are your finances?" answer={`Based on the last ${h.months.length} complete months.`}>
      <dl className="divide-y divide-line">
        {rows.map(([label, value, help]) => (
          <div key={label} className="flex items-start justify-between gap-4 py-2.5">
            <dt>
              {label}
              <span className="block text-sm text-muted">{help}</span>
            </dt>
            <dd className="tabular shrink-0 text-right font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </QuestionCard>
  );
}

function WorthALook() {
  const behaviour = useBehaviour();
  const anomalies = useAnomalies(90);
  return (
    <QuestionCard question="What is worth a look?">
      <Query q={behaviour}>
        {(b) => {
          const top = b.signals.filter((s) => s.kind === "concern" || s.kind === "watch").slice(0, 3);
          return top.length ? (
            <ul className="space-y-3">
              {top.map((s) => (
                <li key={s.id}>
                  <KindChip kind={s.kind} />
                  <p className="mt-1 font-semibold">{s.title}</p>
                  <p className="text-muted">{s.headline}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted">Nothing stands out as a concern in your recent habits.</p>
          );
        }}
      </Query>
      {anomalies.data?.available && anomalies.data.transactions.length > 0 && (
        <p className="mt-4 rounded-xl bg-brand-soft p-3 text-brand-ink">
          {anomalies.data.transactions.length} payment{anomalies.data.transactions.length === 1 ? "" : "s"} in the last 90 days
          looked unusual.
        </p>
      )}
      <Link to="/patterns" className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand-ink underline underline-offset-4">
        See all patterns
      </Link>
    </QuestionCard>
  );
}

/** What's going on right now: a few findings counted from your transactions. */
function WhatsNew() {
  const briefing = useBriefing();
  const items = briefing.data?.items ?? [];
  if (!items.length) return null;
  return (
    <Card>
      <h2 className="text-lg font-semibold">What's new</h2>
      <ul className="mt-3 grid gap-3 md:grid-cols-2">
        {items.map((i) => (
          <li key={i.kind} className="flex flex-col rounded-xl bg-page p-4">
            <p className="font-semibold">{i.title}</p>
            <p className="mt-0.5 max-w-prose text-muted">{i.text}</p>
            {i.link && (
              <Link to={i.link} className="mt-auto inline-flex min-h-11 items-center gap-1 pt-1 text-sm font-semibold text-brand-ink">
                {LINK_TEXT[i.kind]} <ArrowUpRight aria-hidden size={16} />
              </Link>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const LINK_TEXT: Record<string, string> = {
  stale: "Add a statement",
  month: "See spending",
  upcoming: "See regular payments",
  change: "See spending",
  unusual: "See what stood out",
};
