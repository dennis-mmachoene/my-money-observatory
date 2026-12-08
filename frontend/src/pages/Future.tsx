import { CheckCircle2, CircleDashed, Sparkles, TrendingDown, TrendingUp, Minus } from "lucide-react";
import { ChartCard } from "../charts/ChartCard";
import { ForecastChart, MiniLine } from "../charts/charts";
import { useChartColors } from "../charts/theme";
import { Button, Card, Disclaimer, ErrorNote, NotYet, PageHeader, Query, QuestionCard } from "../components/ui";
import { dateTimeLabel, monthLabel } from "../lib/dates";
import { wholeRands } from "../lib/money";
import { useCategorise, useClusters, useForecast, useModelStatus, useMonthly, useTrends } from "../lib/queries";
import type { ForecastData, ForecastSeries, ModelStatus, MonthSummary, TrendItem } from "../lib/types";

export default function Future() {
  return (
    <>
      <PageHeader
        title="Looking ahead"
        intro="Forecasts, real trends and the kinds of months you have. Every estimate here was tested on months that already happened."
      />
      <div className="space-y-5">
        <ForecastSection />
        <TrendsSection />
        <MonthTypes />
        <Models />
      </div>
    </>
  );
}

function ForecastSection() {
  const forecast = useForecast(3);
  const monthly = useMonthly();
  return (
    <Query q={forecast} loading="Testing forecast methods">
      {(f) =>
        !f.available ? (
          <QuestionCard question="What might the next few months look like?">
            <NotYet result={f} />
          </QuestionCard>
        ) : (
          <Query q={monthly}>{(m) => <ForecastCards f={f} history={m.months.filter((x) => !x.partial).slice(-9)} />}</Query>
        )
      }
    </Query>
  );
}

function methodNote(s: ForecastSeries): string {
  const tested = `Typical error in testing: ${wholeRands(s.average_backtest_error)} (about ${s.error_as_pct_of_typical_month}% of a usual month).`;
  return s.beats_simple_baseline_by_pct !== null
    ? `Method: ${s.method_name}, ${s.beats_simple_baseline_by_pct}% more accurate than the best simple method in testing. ${tested}`
    : `Method: ${s.method_name}. The more advanced models did not beat it in testing, so the simple method is used. ${tested}`;
}

function ForecastCards({ f, history }: { f: ForecastData; history: MonthSummary[] }) {
  const colors = useChartColors();
  const series = [
    { key: "income" as const, name: "Money in", data: f.income, color: colors.series[0]! },
    { key: "spending" as const, name: "Spending", data: f.spending, color: colors.series[1]! },
  ];
  const s = f.estimated_surplus.forecast[0];
  return (
    <>
      <Card tone="brand">
        <h2 className="text-lg font-semibold text-brand-ink">What might next month look like?</h2>
        {s && (
          <p className="mt-2 font-display text-xl leading-snug text-ink sm:text-2xl">
            In {monthLabel(s.month)} you could have about <span className="tabular font-bold">{wholeRands(s.expected)}</span> left over,
            likely between <span className="tabular">{wholeRands(s.low)}</span> and <span className="tabular">{wholeRands(s.high)}</span>.
          </p>
        )}
        <details className="mt-3 text-brand-ink">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold">How this was worked out</summary>
          <p className="max-w-prose">{f.explanation}</p>
        </details>
      </Card>
      <div className="grid gap-5 lg:grid-cols-2">
        {series.map(({ key, name, data, color }) => (
          <ChartCard
            key={key}
            question={key === "income" ? "How much is likely to come in?" : "How much are you likely to spend?"}
            answer={`Solid line: what happened. Dashed line: the forecast. Shaded band: where about 8 in 10 outcomes fell when this was tested.`}
            legend={[
              { label: `${name}, actual`, color, line: true },
              { label: "Forecast", color, dashed: true },
            ]}
            chart={
              <ForecastChart
                history={history.map((h) => ({ month: h.month, value: h[key] }))}
                forecast={data.forecast}
                color={color}
                colors={colors}
                name={name}
              />
            }
            table={{
              caption: `${name} forecast`,
              columns: ["Month", "Expected", "Low", "High"],
              rows: data.forecast.map((p) => [monthLabel(p.month), wholeRands(p.expected), wholeRands(p.low), wholeRands(p.high)]),
            }}
            note={methodNote(data) + (data.range_reliable ? "" : " Few past months to test on, so treat the range as rough.")}
          />
        ))}
      </div>
      <Disclaimer text="Forecasts assume the near future looks like the recent past. A new job, a move or a big change makes them unreliable for a while. Not financial advice." />
    </>
  );
}

const DIRECTION = {
  rising: { icon: TrendingUp, word: "Rising" },
  falling: { icon: TrendingDown, word: "Falling" },
  no_clear_trend: { icon: Minus, word: "No clear trend" },
} as const;

const VERDICT = {
  improving: "bg-good-soft text-good",
  deteriorating: "bg-concern-soft text-concern",
  steady: "bg-page text-muted",
} as const;

function TrendRow({ t, color }: { t: TrendItem; color: string }) {
  const colors = useChartColors();
  const d = DIRECTION[t.direction];
  const Icon = d.icon;
  return (
    <li className="grid gap-2 py-3 sm:grid-cols-[1fr_180px] sm:items-center">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{t.label}</span>
          <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-sm font-semibold ${VERDICT[t.verdict]}`}>
            <Icon aria-hidden size={14} />
            {d.word}
            {t.verdict !== "steady" && `, ${t.verdict === "improving" ? "improving" : "worsening"}`}
          </span>
        </div>
        {t.direction !== "no_clear_trend" && <p className="mt-0.5 text-sm text-muted">{t.explanation}</p>}
      </div>
      <MiniLine values={t.values} months={t.months} color={color} colors={colors} height={56} />
    </li>
  );
}

function TrendsSection() {
  const q = useTrends();
  const colors = useChartColors();
  return (
    <QuestionCard
      question="Are things really changing, or is it noise?"
      answer="A trend only counts when it is clearly more than normal month-to-month ups and downs (statistically significant)."
    >
      <Query q={q}>
        {(t) =>
          !t.available ? (
            <NotYet result={t} />
          ) : (
            <>
              <p className="font-semibold">{t.explanation}</p>
              <ul className="mt-2 divide-y divide-line">
                {t.items.map((item) => (
                  <TrendRow key={item.key} t={item} color={colors.series[0]!} />
                ))}
              </ul>
            </>
          )
        }
      </Query>
    </QuestionCard>
  );
}

function MonthTypes() {
  const q = useClusters();
  return (
    <QuestionCard question="What kinds of months do you have?">
      <Query q={q}>
        {(c) =>
          !c.available ? (
            <NotYet result={c} />
          ) : !c.found_clear_types ? (
            <p className="max-w-prose text-muted">{c.explanation}</p>
          ) : (
            <>
              <p className="max-w-prose text-muted">{c.explanation}</p>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {c.clusters.map((cl) => (
                  <li key={cl.id} className={`rounded-xl border p-3 ${cl.name === c.latest_cluster ? "border-brand bg-brand-soft" : "border-line"}`}>
                    <p className="font-semibold">{cl.name}</p>
                    {cl.name === c.latest_cluster && <p className="text-sm font-semibold text-brand-ink">Your latest month</p>}
                    <p className="mt-1 text-sm text-muted">{cl.description}</p>
                    <p className="mt-1 text-sm text-muted">{cl.months.map((m) => monthLabel(m, true)).join(", ")}</p>
                  </li>
                ))}
              </ul>
            </>
          )
        }
      </Query>
    </QuestionCard>
  );
}

function Models() {
  const status = useModelStatus();
  const categorise = useCategorise();
  return (
    <QuestionCard
      question="Do the models have enough data?"
      answer="Each model waits until it has enough of your data to be trustworthy. Until then it says so instead of guessing."
    >
      <Query q={status}>
        {(s) => (
          <>
            <ul className="divide-y divide-line">
              {s.models.map((m) => (
                <li key={m.name} className="flex items-start gap-3 py-2.5">
                  {m.ready ? (
                    <CheckCircle2 aria-hidden className="mt-0.5 shrink-0 text-good" size={20} />
                  ) : (
                    <CircleDashed aria-hidden className="mt-0.5 shrink-0 text-muted" size={20} />
                  )}
                  <span className="flex-1">
                    {m.name}
                    <span className="block text-sm text-muted">
                      {m.ready ? "Ready" : "Not yet"}: {m.have.toLocaleString("en-ZA")} of {m.need.toLocaleString("en-ZA")} {m.unit} needed.
                    </span>
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-4 rounded-xl border border-line p-4">
              <h3 className="font-sans text-base font-semibold">
                {s.learns_automatically ? "The category model learns by itself" : "Teach the category model"}
              </h3>
              <p className="mt-1 text-sm text-muted">
                {s.learns_automatically
                  ? "It learns again after each upload, after you correct a few categories, and after you delete a rule. "
                  : ""}
                It learns from the categories you correct ({s.user_corrections} so far). It only changes transactions the rules were unsure
                about, marks each one for your review, and never changes a category you set.
              </p>
              {s.classifier_last_run && <p className="mt-2 text-sm">{lastRun(s.classifier_last_run)}</p>}
              <Button className="mt-3" variant={s.learns_automatically ? "quiet" : "primary"} onClick={() => categorise.mutate()} disabled={categorise.isPending}>
                <Sparkles aria-hidden size={18} />
                {categorise.isPending ? "Learning…" : s.learns_automatically ? "Learn now" : "Learn from my corrections"}
              </Button>
              {categorise.error && <div className="mt-3"><ErrorNote error={categorise.error} /></div>}
              {categorise.data && <p className="mt-3 max-w-prose" role="status">{categorise.data.explanation}</p>}
            </div>
          </>
        )}
      </Query>
    </QuestionCard>
  );
}

const TRIGGER_TEXT: Record<string, string> = {
  manual: "when you asked it to",
  upload: "automatically, after an upload",
  correction: "automatically, after your corrections",
  rule_removed: "automatically, after you deleted a rule",
};

const RESULT_TEXT: Record<string, string> = {
  accepted: "It passed its test and is in use",
  rejected: "It did not beat the built-in rules, so it was not used",
  insufficient_data: "There was not enough data yet",
};

function lastRun(run: NonNullable<ModelStatus["classifier_last_run"]>): string {
  const how = TRIGGER_TEXT[run.trigger] ?? "";
  const result = RESULT_TEXT[run.status] ?? run.status;
  const changed = run.status === "accepted" ? ` and changed ${run.applied.toLocaleString("en-ZA")} transaction(s)` : "";
  return `Last learned ${dateTimeLabel(run.at)}, ${how}. ${result}${changed}.`;
}
