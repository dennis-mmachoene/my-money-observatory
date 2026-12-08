/**
 * Chart bodies (Recharts). Thin marks, 4px rounded bar ends on the baseline, 2px lines,
 * a 2px gap between neighbouring bars, recessive grid, one y-axis per chart.
 */
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { monthLabel } from "../lib/dates";
import { compactRands, wholeRands } from "../lib/money";
import type { ForecastPoint, MonthSummary } from "../lib/types";
import { TooltipBox } from "./ChartCard";
import type { ChartColors } from "./theme";

const axisProps = { tickLine: false, axisLine: false } as const;

/** Money in and money spent, side by side for each month. */
export function InOutChart({ months, colors }: { months: MonthSummary[]; colors: ChartColors }) {
  const data = months.map((m) => ({ ...m, label: monthLabel(m.month, true) + (m.partial ? "*" : "") }));
  const [inColor, outColor] = colors.series as [string, string];
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} barGap={2} barCategoryGap="22%" margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={8} />
        <YAxis {...axisProps} tickFormatter={compactRands} width={52} />
        <Tooltip
          cursor={{ fill: colors.grid, opacity: 0.5 }}
          content={({ active, payload }) => {
            const m = payload?.[0]?.payload as MonthSummary | undefined;
            if (!active || !m) return null;
            return (
              <TooltipBox
                title={monthLabel(m.month) + (m.partial ? " (partial)" : "")}
                rows={[
                  { label: "Money in", value: wholeRands(m.income), color: inColor },
                  { label: "Spent", value: wholeRands(m.spending), color: outColor },
                  { label: "Left over", value: wholeRands(m.estimated_surplus) },
                ]}
              />
            );
          }}
        />
        <Bar dataKey="income" name="Money in" fill={inColor} radius={[4, 4, 0, 0]} maxBarSize={22} />
        <Bar dataKey="spending" name="Spent" fill={outColor} radius={[4, 4, 0, 0]} maxBarSize={22} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** One series of horizontal bars, labelled directly with its value. */
export function HorizontalBars({
  rows,
  color,
  valueLabel = wholeRands,
}: {
  rows: { label: string; value: number }[];
  color: string;
  valueLabel?: (v: number) => string;
}) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span>{r.label}</span>
            <span className="tabular font-semibold">{valueLabel(r.value)}</span>
          </div>
          <div className="mt-1 h-2.5 rounded-full bg-page" aria-hidden>
            <div className="h-2.5 rounded-full" style={{ width: `${Math.max(2, (100 * r.value) / max)}%`, background: color }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** A small line for one series: used in small multiples, each with its own scale and title. */
export function MiniLine({
  values,
  months,
  color,
  colors,
  height = 90,
}: {
  values: number[];
  months: string[];
  color: string;
  colors: ChartColors;
  height?: number;
}) {
  const data = values.map((v, i) => ({ v, month: months[i] ?? "" }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 6, right: 6, left: 6, bottom: 0 }}>
        <YAxis hide domain={[0, "auto"]} />
        <XAxis dataKey="month" hide />
        <Tooltip
          cursor={{ stroke: colors.axis }}
          content={({ active, payload }) => {
            const p = payload?.[0]?.payload as { v: number; month: string } | undefined;
            if (!active || !p) return null;
            return <TooltipBox title={monthLabel(p.month)} rows={[{ label: "Amount", value: wholeRands(p.v), color }]} />;
          }}
        />
        <Line type="monotone" dataKey="v" stroke={color} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: colors.surface, strokeWidth: 2 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

interface ForecastRow {
  label: string;
  month: string;
  actual?: number;
  expected?: number;
  range?: [number, number];
}

/** Recent actual months, then the forecast with its tested range as a shaded band. */
export function ForecastChart({
  history,
  forecast,
  color,
  colors,
  name,
}: {
  history: { month: string; value: number }[];
  forecast: ForecastPoint[];
  color: string;
  colors: ChartColors;
  name: string;
}) {
  const rows: ForecastRow[] = history.map((h) => ({ label: monthLabel(h.month, true), month: h.month, actual: h.value }));
  const last = rows[rows.length - 1];
  if (last) {
    last.expected = last.actual; // join the dashed forecast to the last real month
    last.range = [last.actual!, last.actual!];
  }
  for (const f of forecast) {
    rows.push({ label: monthLabel(f.month, true), month: f.month, expected: f.expected, range: [f.low, f.high] });
  }
  return (
    <ResponsiveContainer width="100%" height={240}>
      <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={8} />
        <YAxis {...axisProps} tickFormatter={compactRands} width={52} />
        <Tooltip
          cursor={{ stroke: colors.axis }}
          content={({ active, payload }) => {
            const r = payload?.[0]?.payload as ForecastRow | undefined;
            if (!active || !r) return null;
            const isForecast = r.actual === undefined;
            return (
              <TooltipBox
                title={monthLabel(r.month) + (isForecast ? " (forecast)" : "")}
                rows={
                  isForecast
                    ? [
                        { label: `Expected ${name.toLowerCase()}`, value: wholeRands(r.expected!), color },
                        { label: "Likely range", value: `${wholeRands(r.range![0])} to ${wholeRands(r.range![1])}` },
                      ]
                    : [{ label: name, value: wholeRands(r.actual!), color }]
                }
              />
            );
          }}
        />
        <Area dataKey="range" stroke="none" fill={color} fillOpacity={0.16} isAnimationActive={false} />
        <Line dataKey="actual" stroke={color} strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line dataKey="expected" stroke={color} strokeWidth={2} strokeDasharray="5 4" dot={{ r: 4, fill: color, stroke: colors.surface, strokeWidth: 2 }} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/** Change per category between two periods: below zero spent less, above zero spent more. */
export function ChangeBars({
  rows,
  colors,
}: {
  rows: { label: string; change: number }[];
  colors: ChartColors;
}) {
  const more = colors.series[1]!; // spent more
  const less = colors.series[0]!; // spent less
  return (
    <ResponsiveContainer width="100%" height={Math.max(120, rows.length * 38)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 12, left: 4, bottom: 0 }} barCategoryGap={6}>
        <CartesianGrid horizontal={false} />
        <XAxis type="number" {...axisProps} tickFormatter={compactRands} />
        <YAxis type="category" dataKey="label" {...axisProps} width={128} tick={{ fontSize: 12 }} />
        <ReferenceLine x={0} stroke={colors.axis} />
        <Tooltip
          cursor={{ fill: colors.grid, opacity: 0.5 }}
          content={({ active, payload }) => {
            const r = payload?.[0]?.payload as { label: string; change: number } | undefined;
            if (!active || !r) return null;
            return (
              <TooltipBox
                title={r.label}
                rows={[{ label: r.change >= 0 ? "Spent more a month" : "Spent less a month", value: wholeRands(Math.abs(r.change)) }]}
              />
            );
          }}
        />
        <Bar dataKey="change" radius={4} maxBarSize={18}>
          {rows.map((r) => (
            <Cell key={r.label} fill={r.change >= 0 ? more : less} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Money in above the line, money out below it, month by month. Partial months carry a star. */
export function CashflowChart({ months, colors }: { months: MonthSummary[]; colors: ChartColors }) {
  const data = months.map((m) => ({
    label: monthLabel(m.month, true) + (m.partial ? "*" : ""),
    month: m.month,
    partial: m.partial,
    in: m.income,
    out: -m.spending,
    left: m.estimated_surplus,
  }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} stackOffset="sign" barCategoryGap="28%" margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={6} />
        <YAxis {...axisProps} tickFormatter={(v: number) => compactRands(Math.abs(v)) } width={52} />
        <ReferenceLine y={0} stroke={colors.axis} />
        <Tooltip
          cursor={{ fill: colors.grid, opacity: 0.5 }}
          content={({ active, payload }) => {
            const r = payload?.[0]?.payload as (typeof data)[number] | undefined;
            if (!active || !r) return null;
            return (
              <TooltipBox
                title={monthLabel(r.month) + (r.partial ? " (partial)" : "")}
                rows={[
                  { label: "Money in", value: wholeRands(r.in), color: colors.moneyIn },
                  { label: "Spent", value: wholeRands(-r.out), color: colors.moneyOut },
                  { label: "Left over", value: wholeRands(r.left) },
                ]}
              />
            );
          }}
        />
        <Bar dataKey="in" stackId="flow" name="Money in" fill={colors.moneyIn} radius={[4, 4, 0, 0]} maxBarSize={30} />
        <Bar dataKey="out" stackId="flow" name="Spent" fill={colors.moneyOut} radius={[4, 4, 0, 0]} maxBarSize={30} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export interface Slice {
  label: string;
  value: number;
  color: string;
}

/** A ring of shares with the total in the middle. Always shown next to a list of the same figures. */
export function ShareRing({ slices, total, colors }: { slices: Slice[]; total: number; colors: ChartColors }) {
  return (
    <div className="relative mx-auto aspect-square w-full max-w-52">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={slices}
            dataKey="value"
            nameKey="label"
            innerRadius="68%"
            outerRadius="100%"
            paddingAngle={2}
            stroke={colors.surface}
            strokeWidth={2}
            isAnimationActive={false}
          >
            {slices.map((s) => (
              <Cell key={s.label} fill={s.color} />
            ))}
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="text-xs text-muted">Spent a month</p>
          <p className="tabular font-display text-xl font-bold">{wholeRands(total)}</p>
        </div>
      </div>
    </div>
  );
}
