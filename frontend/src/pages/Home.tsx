import { ArrowUpRight, Upload } from "lucide-react";
import { Link } from "react-router";
import { ChartCard } from "../charts/ChartCard";
import { InOutChart } from "../charts/charts";
import { useChartColors } from "../charts/theme";
import { Card, Disclaimer, KindChip, Query, QuestionCard } from "../components/ui";
import { dayLabel, monthLabel } from "../lib/dates";
import { signedPct, wholeRands } from "../lib/money";
import { useAnomalies, useBehaviour, useBriefing, useOverview } from "../lib/queries";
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

/** The opening sentence: the month in words, with the numbers set large inside it. */
function MonthSentence({ m }: { m: MonthSummary }) {
  const left = m.estimated_surplus;
  const big = "font-display text-[1.15em] font-bold";
  return (
    <section aria-label={`${monthLabel(m.month)} summary`} className="py-2">
      <p className="max-w-3xl font-display text-[1.65rem] leading-snug text-muted sm:text-4xl sm:leading-tight">
        In {monthLabel(m.month)} you received <span className={`tabular ${big} text-ink`}>{wholeRands(m.income)}</span> and spent{" "}
        <span className={`tabular ${big} text-ink`}>{wholeRands(m.spending)}</span>.{" "}
        {left >= 0 ? (
          <>
            <span className={`tabular ${big} text-good`}>{wholeRands(left)}</span> was left over.
          </>
        ) : (
          <>
            You spent <span className={`tabular ${big} text-concern`}>{wholeRands(-left)}</span> more than came in.
          </>
        )}
      </p>
      {(m.moved_to_own_accounts > 0 || m.invested > 0) && (
        <p className="mt-3 max-w-prose text-muted">
          You also moved {wholeRands(m.moved_to_own_accounts)} to your own other accounts
          {m.invested > 0 ? ` and invested ${wholeRands(m.invested)}` : ""}. That is not counted as spending.
        </p>
      )}
    </section>
  );
}

function HomeBody({ o }: { o: Overview }) {
  const colors = useChartColors();
  const complete = o.recent_months.filter((m) => !m.partial);
  const latest = complete[complete.length - 1] ?? o.recent_months[o.recent_months.length - 1];
  const hasPartial = o.recent_months.some((m) => m.partial);
  const surplusMonths = o.recent_months.filter((m) => !m.partial && m.estimated_surplus >= 0).length;

  return (
    <div className="space-y-5">
      <h1 className="sr-only">Home: your money at a glance</h1>
      <SearchBox />
      {latest && <MonthSentence m={latest} />}
      <WhatsNew />

      <ChartCard
        question="Did more come in than went out each month?"
        answer={
          complete.length
            ? `In ${surplusMonths} of the last ${complete.length} complete months, more came in than went out.`
            : "There is not yet a complete month of statements."
        }
        legend={[
          { label: "Money in", color: colors.series[0]! },
          { label: "Spent", color: colors.series[1]! },
        ]}
        chart={<InOutChart months={o.recent_months} colors={colors} />}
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

      <div className="grid gap-5 lg:grid-cols-2">
        <HealthCard o={o} />
        <WorthALook />
      </div>

      <Card>
        <h2 className="text-lg font-semibold">What these numbers are based on</h2>
        <p className="mt-1 max-w-prose text-muted">
          {o.data_range.transactions.toLocaleString("en-ZA")} transactions from {dayLabel(o.data_range.first!)} to{" "}
          {dayLabel(o.data_range.last!)}. Moves between your own accounts are not counted as income or spending.
        </p>
        <Link to="/upload" className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand-ink underline underline-offset-4">
          Add newer statements
        </Link>
      </Card>
      <Disclaimer text={o.disclaimer} />
    </div>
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
      <ul className="mt-2 divide-y divide-line">
        {items.map((i) => (
          <li key={i.kind} className="py-3">
            <p className="font-semibold">{i.title}</p>
            <p className="mt-0.5 max-w-prose text-muted">{i.text}</p>
            {i.link && (
              <Link to={i.link} className="mt-1 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-brand-ink">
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
