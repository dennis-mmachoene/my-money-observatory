import { Check, EyeOff, RotateCcw } from "lucide-react";
import { useMemo, useState } from "react";
import { ChartCard } from "../charts/ChartCard";
import { ChangeBars } from "../charts/charts";
import { useChartColors } from "../charts/theme";
import { Tabs } from "../components/Tabs";
import { Button, Card, Disclaimer, ErrorNote, KindChip, NotYet, PageHeader, Query, QuestionCard } from "../components/ui";
import { dayLabel, monthLabel } from "../lib/dates";
import { signedPct, wholeRands } from "../lib/money";
import { useAnomalies, useAnomalyFeedback, useBehaviour, useCompare, useMonthly, useRecurring } from "../lib/queries";
import type { AnomalyTx, MonthSpike, RecurringItem } from "../lib/types";

type Tab = "habits" | "changes" | "unusual" | "repeating";

export default function Patterns() {
  const [tab, setTab] = useState<Tab>("habits");
  return (
    <>
      <PageHeader title="Patterns" intro="Habits, changes and surprises in how your money moves." />
      <Tabs
        label="Kinds of pattern"
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "habits", label: "Habits" },
          { id: "changes", label: "What changed" },
          { id: "unusual", label: "Unusual" },
          { id: "repeating", label: "Repeating" },
        ]}
      >
        {tab === "habits" && <Habits />}
        {tab === "changes" && <Changes />}
        {tab === "unusual" && <Unusual />}
        {tab === "repeating" && <Repeating />}
      </Tabs>
    </>
  );
}

const ORDER = { concern: 0, watch: 1, neutral: 2, positive: 3 } as const;

function Habits() {
  const q = useBehaviour();
  return (
    <Query q={q}>
      {(b) =>
        !b.available ? (
          <NotYet result={{ available: false, explanation: b.explanation }} />
        ) : (
          <div className="space-y-4">
            <p className="max-w-prose text-muted">
              Habits found in your last {b.months.length} complete months, most important first. Each one shows the evidence behind it.
            </p>
            {[...b.signals]
              .sort((x, y) => ORDER[x.kind] - ORDER[y.kind])
              .map((s) => (
                <Card key={s.id}>
                  <KindChip kind={s.kind} />
                  <h2 className="mt-2 text-lg font-semibold">{s.title}</h2>
                  <p className="mt-1 font-semibold">{s.headline}</p>
                  <p className="mt-1 max-w-prose text-muted">{s.explanation}</p>
                </Card>
              ))}
            <Disclaimer text={b.disclaimer} />
          </div>
        )
      }
    </Query>
  );
}

const SCOPES = [
  { id: "all", label: "All spending" },
  { id: "food", label: "Food" },
  { id: "transport", label: "Transport" },
  { id: "going_out", label: "Going out" },
  { id: "essential", label: "Essentials" },
  { id: "discretionary", label: "Lifestyle" },
  { id: "unclear", label: "Cash and payments to people" },
];

function Changes() {
  const monthly = useMonthly();
  const months = useMemo(() => (monthly.data?.months ?? []).filter((m) => !m.partial).map((m) => m.month), [monthly.data]);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [scope, setScope] = useState("all");
  const periodA = a || months[months.length - 2] || "";
  const periodB = b || months[months.length - 1] || "";
  const compare = useCompare(periodA, periodB, scope);
  const colors = useChartColors();

  if (monthly.isLoading) return <Query q={monthly}>{() => null}</Query>;
  if (months.length < 2) return <NotYet result={{ available: false, explanation: "Comparing needs at least two complete months of statements." }} />;

  const select = "min-h-11 w-full rounded-xl border border-line bg-card px-3";
  return (
    <div className="space-y-4">
      <Card>
        <h2 className="text-lg font-semibold">Compare two months</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <label className="block">
            <span className="text-sm text-muted">Earlier month</span>
            <select className={select} value={periodA} onChange={(e) => setA(e.target.value)}>
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthLabel(m)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-sm text-muted">Later month</span>
            <select className={select} value={periodB} onChange={(e) => setB(e.target.value)}>
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthLabel(m)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-sm text-muted">What to compare</span>
            <select className={select} value={scope} onChange={(e) => setScope(e.target.value)}>
              {SCOPES.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </Card>
      <Query q={compare}>
        {(c) => {
          const rows = [...c.by_category]
            .filter((r) => r.change !== 0)
            .sort((x, y) => Math.abs(y.change) - Math.abs(x.change))
            .slice(0, 8)
            .map((r) => ({ label: r.label, change: r.change }));
          return (
            <>
              <ChartCard
                question={`What changed in ${c.scope_label.toLowerCase()}?`}
                answer={c.explanation}
                legend={[
                  { label: "Spent less", color: colors.series[0]! },
                  { label: "Spent more", color: colors.series[1]! },
                ]}
                chart={rows.length ? <ChangeBars rows={rows} colors={colors} /> : <p className="text-muted">No change by category.</p>}
                table={{
                  caption: "Monthly spending by category in both periods",
                  columns: ["Category", monthLabel(periodA), monthLabel(periodB), "Change"],
                  rows: c.by_category.map((r) => [r.label, wholeRands(r.a_monthly), wholeRands(r.b_monthly), wholeRands(r.change)]),
                }}
                note={c.note}
              />
              {c.top_merchant_changes.length > 0 && (
                <QuestionCard question="Which places drove the change?" answer="Monthly amounts at the places that changed most.">
                  <ul className="divide-y divide-line">
                    {c.top_merchant_changes.slice(0, 6).map((m) => (
                      <li key={m.merchant} className="flex items-baseline justify-between gap-3 py-2.5">
                        <span className="min-w-0 truncate">{m.merchant}</span>
                        <span className="tabular shrink-0 text-right font-semibold">
                          {m.change >= 0 ? "+" : "-"}
                          {wholeRands(Math.abs(m.change))}
                          <span className="block text-sm font-normal text-muted">
                            {wholeRands(m.a_monthly)} to {wholeRands(m.b_monthly)}
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </QuestionCard>
              )}
              <p className="text-sm text-muted">Overall change: {signedPct(c.change_pct)}.</p>
              <Disclaimer text={c.disclaimer} />
            </>
          );
        }}
      </Query>
    </div>
  );
}

function Unusual() {
  const [days, setDays] = useState(90);
  const q = useAnomalies(days);
  const feedback = useAnomalyFeedback();
  return (
    <div className="space-y-4">
      <label className="flex items-center gap-3">
        <span className="text-muted">Look back</span>
        <select className="min-h-11 rounded-xl border border-line bg-card px-3" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={30}>30 days</option>
          <option value={90}>90 days</option>
          <option value={365}>1 year</option>
        </select>
      </label>
      {feedback.error && <ErrorNote error={feedback.error} />}
      <Query q={q}>
        {(a) =>
          !a.available ? (
            <NotYet result={{ available: false, explanation: a.explanation }} />
          ) : (
            <>
              <p className="max-w-prose text-muted">{a.explanation}</p>
              {a.isolation_forest && !a.isolation_forest.used && a.isolation_forest.reason && (
                <p className="text-sm text-muted">The machine learning check did not run: {a.isolation_forest.reason}</p>
              )}
              {a.transactions.length === 0 && a.month_spikes.length === 0 && (
                <Card>
                  <p>Nothing unusual in this period.</p>
                </Card>
              )}
              {a.transactions.map((t) => (
                <AnomalyCard key={t.key} item={t} onAction={(action) => feedback.mutate({ key: t.key, action })} busy={feedback.isPending} />
              ))}
              {a.month_spikes.map((s) => (
                <AnomalyCard key={s.key} item={s} onAction={(action) => feedback.mutate({ key: s.key, action })} busy={feedback.isPending} />
              ))}
              <Disclaimer text={a.disclaimer} />
            </>
          )
        }
      </Query>
    </div>
  );
}

function AnomalyCard({
  item,
  onAction,
  busy,
}: {
  item: AnomalyTx | MonthSpike;
  onAction: (a: "dismiss" | "confirm" | "reset") => void;
  busy: boolean;
}) {
  const isTx = item.kind === "transaction";
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">{isTx ? item.merchant : `${item.label} in ${monthLabel(item.month)}`}</h2>
        <span className="tabular text-lg font-semibold">{wholeRands(item.amount)}</span>
      </div>
      <p className="text-sm text-muted">
        {isTx ? `${dayLabel(item.date)}, ${item.label}` : `Usually about ${wholeRands(item.typical)} a month`}
      </p>
      <p className="mt-2 max-w-prose">{isTx ? item.reasons.map((r) => r[0]!.toUpperCase() + r.slice(1)).join(". ") + "." : item.explanation}</p>
      <p className="mt-2 text-sm text-muted">
        {isTx
          ? item.strength === "strong"
            ? "Flagged by both the statistics check and the machine learning check."
            : `Flagged by the ${item.detectors[0] === "isolation_forest" ? "machine learning" : "statistics"} check.`
          : "Flagged by comparing this month with the six before it."}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="quiet" disabled={busy} onClick={() => onAction("dismiss")}>
          <EyeOff aria-hidden size={16} /> I know this one
        </Button>
        <Button variant="quiet" disabled={busy} onClick={() => onAction("confirm")}>
          <Check aria-hidden size={16} /> Worth checking
        </Button>
        <Button variant="quiet" disabled={busy} onClick={() => onAction("reset")} aria-label="Undo my choice">
          <RotateCcw aria-hidden size={16} />
        </Button>
      </div>
    </Card>
  );
}

const KIND_LABEL: Record<RecurringItem["kind"], string> = {
  subscription_or_bill: "Subscriptions and bills",
  habit: "Regular habits",
  regular_income: "Regular income",
};

function Repeating() {
  const q = useRecurring();
  return (
    <Query q={q}>
      {(r) =>
        !r.available ? (
          <NotYet result={{ available: false, explanation: r.explanation }} />
        ) : (
          <div className="space-y-4">
            <p className="max-w-prose text-muted">{r.explanation}</p>
            {(Object.keys(KIND_LABEL) as RecurringItem["kind"][]).map((kind) => {
              const items = r.items.filter((i) => i.kind === kind);
              if (!items.length) return null;
              return (
                <QuestionCard key={kind} question={KIND_LABEL[kind]}>
                  <ul className="divide-y divide-line">
                    {items.map((i) => (
                      <li key={i.merchant + i.direction} className="py-3">
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="min-w-0 truncate font-semibold">{i.merchant}</span>
                          <span className="tabular shrink-0 font-semibold">{wholeRands(i.usual_amount)}</span>
                        </div>
                        <p className="text-sm text-muted">
                          {i.cadence[0]!.toUpperCase() + i.cadence.slice(1)}
                          {i.amount_type === "variable" ? ", amount varies" : ""}.{" "}
                          {i.status === "active"
                            ? `Next expected around ${dayLabel(i.next_expected!)}.`
                            : `Seems to have stopped; last seen ${dayLabel(i.last_seen)}.`}
                        </p>
                        {i.amount_change && (
                          <p className="mt-1 text-sm">
                            Amount changed from {wholeRands(i.amount_change.from)} to {wholeRands(i.amount_change.to)} on{" "}
                            {dayLabel(i.amount_change.date)}.
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                </QuestionCard>
              );
            })}
            <p className="text-sm text-muted">Dates are judged against your latest statement ({r.as_of ? dayLabel(r.as_of) : "n/a"}), not today.</p>
            <Disclaimer text={r.disclaimer} />
          </div>
        )
      }
    </Query>
  );
}
