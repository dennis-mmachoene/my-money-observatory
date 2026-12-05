import { ChartCard } from "../charts/ChartCard";
import { HorizontalBars, MiniLine } from "../charts/charts";
import { GROUP_LABEL, GROUP_SLOT, useChartColors } from "../charts/theme";
import { Disclaimer, NotYet, PageHeader, Query, QuestionCard } from "../components/ui";
import { monthLabel } from "../lib/dates";
import { wholeRands } from "../lib/money";
import { useMonthly, useOverview } from "../lib/queries";
import { SPENDING_GROUPS, type Income, type MonthSummary, type Spending as SpendingT } from "../lib/types";

export default function Spending() {
  const overview = useOverview();
  const monthly = useMonthly();
  return (
    <>
      <PageHeader title="Spending and income" intro="Where your money comes from and where it goes, over your last 12 complete months." />
      <Query q={overview}>
        {(o) => (
          <div className="space-y-5">
            {o.spending.available ? <SpendingCards s={o.spending} /> : <NotYet result={o.spending} />}
            <Query q={monthly}>{(m) => <GroupMultiples months={m.months.filter((x) => !x.partial).slice(-12)} />}</Query>
            {o.income.available ? <IncomeCards i={o.income} /> : <NotYet result={o.income} />}
            <Disclaimer text={o.disclaimer} />
          </div>
        )}
      </Query>
    </>
  );
}

function SpendingCards({ s }: { s: SpendingT }) {
  const colors = useChartColors();
  const months = s.months.length;
  const groups = s.by_group.filter((g) => g.total > 0);
  const top = s.by_category.slice(0, 10);
  const biggest = groups[0];
  return (
    <>
      <ChartCard
        question="What kind of spending takes the most?"
        answer={
          biggest
            ? `${biggest.label} took the biggest share: ${Math.round(biggest.share_pct ?? 0)}% of the ${wholeRands(s.average_monthly)} you spent in an average month.`
            : s.explanation
        }
        chart={<HorizontalBars rows={groups.map((g) => ({ label: g.label, value: Math.round(g.total / months) }))} color={colors.series[0]!} />}
        table={{
          caption: "Average monthly spending by kind",
          columns: ["Kind", "A month", "Share"],
          rows: groups.map((g) => [g.label, wholeRands(g.total / months), `${Math.round(g.share_pct ?? 0)}%`]),
        }}
        note="Amounts are monthly averages. Moves to your own accounts and investments are not spending."
      />
      <ChartCard
        question="Which categories cost the most?"
        answer={`Your top ${top.length} categories, as a monthly average. About ${wholeRands(s.daily_average)} a day overall.`}
        chart={<HorizontalBars rows={top.map((c) => ({ label: c.label, value: c.monthly_average }))} color={colors.series[0]!} />}
        table={{
          caption: "Top categories by monthly average",
          columns: ["Category", "A month", "Share"],
          rows: top.map((c) => [c.label, wholeRands(c.monthly_average), `${Math.round(c.share_pct ?? 0)}%`]),
        }}
      />
      <QuestionCard question="Where do you spend most often?" answer="The places you paid most over the period, and how many times.">
        <ol className="divide-y divide-line">
          {s.top_merchants.slice(0, 8).map((m) => (
            <li key={m.merchant} className="flex items-baseline justify-between gap-3 py-2.5">
              <span className="min-w-0 truncate">{m.merchant}</span>
              <span className="tabular shrink-0 text-right">
                <span className="font-semibold">{wholeRands(m.total)}</span>
                <span className="block text-sm text-muted">{m.transactions} payments</span>
              </span>
            </li>
          ))}
        </ol>
      </QuestionCard>
    </>
  );
}

/** Small multiples: each kind of spending gets its own chart and scale, so none is hidden by a bigger one. */
function GroupMultiples({ months }: { months: MonthSummary[] }) {
  const colors = useChartColors();
  if (months.length < 2) return null;
  const labels = months.map((m) => m.month);
  const active = SPENDING_GROUPS.filter((g) => months.some((m) => m.spending_by_group[g] > 0));
  return (
    <ChartCard
      question="How has each kind of spending moved?"
      answer="Each chart has its own scale, so a small category's ups and downs stay visible next to a big one."
      chart={
        <div className="grid gap-4 sm:grid-cols-2">
          {active.map((g) => {
            const values = months.map((m) => m.spending_by_group[g]);
            const color = colors.series[GROUP_SLOT[g]]!;
            return (
              <div key={g} className="rounded-xl border border-line p-3">
                <div className="flex items-baseline justify-between gap-2">
                  <h3 className="flex items-center gap-2 font-sans text-base font-semibold">
                    <span aria-hidden className="inline-block size-2.5 rounded-sm" style={{ background: color }} />
                    {GROUP_LABEL[g]}
                  </h3>
                  <span className="tabular text-sm text-muted">{wholeRands(values[values.length - 1] ?? 0)} last month</span>
                </div>
                <MiniLine values={values} months={labels} color={color} colors={colors} />
              </div>
            );
          })}
        </div>
      }
      table={{
        caption: "Monthly spending by kind",
        columns: ["Month", ...active.map((g) => GROUP_LABEL[g])],
        rows: months.map((m) => [monthLabel(m.month), ...active.map((g) => wholeRands(m.spending_by_group[g]))]),
      }}
    />
  );
}

function IncomeCards({ i }: { i: Income }) {
  const colors = useChartColors();
  return (
    <>
      <ChartCard
        question="Where does your money come from?"
        answer={i.explanation}
        chart={<HorizontalBars rows={i.by_source.map((s) => ({ label: s.label, value: Math.round(s.total / i.months.length) }))} color={colors.series[0]!} />}
        table={{
          caption: "Average monthly income by source",
          columns: ["Source", "A month", "Share"],
          rows: i.by_source.map((s) => [s.label, wholeRands(s.total / i.months.length), `${Math.round(s.share_pct ?? 0)}%`]),
        }}
      />
      <QuestionCard question="Who pays you?" answer="The people and organisations that sent you the most money.">
        <ol className="divide-y divide-line">
          {i.top_payers.slice(0, 6).map((p) => (
            <li key={p.payer} className="flex items-baseline justify-between gap-3 py-2.5">
              <span className="min-w-0 truncate">{p.payer}</span>
              <span className="tabular shrink-0 text-right">
                <span className="font-semibold">{wholeRands(p.total)}</span>
                <span className="block text-sm text-muted">{p.payments} payments</span>
              </span>
            </li>
          ))}
        </ol>
      </QuestionCard>
    </>
  );
}
