/**
 * A chart under one of the analyst's answers. Its figures come from the app (computed from your
 * data when Claude asked for the chart), never from Claude. Like every chart here it can be read
 * as a table instead.
 */
import { BarChart3, Table2 } from "lucide-react";
import { useId, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { monthLabel } from "../lib/dates";
import { compactRands, wholeRands } from "../lib/money";
import type { AnswerChart as Chart } from "../lib/types";
import { TooltipBox } from "./ChartCard";
import { useChartColors } from "./theme";

const MONTH = /^\d{4}-\d{2}$/;
const axisProps = { tickLine: false, axisLine: false } as const;
const label = (x: string, short = false) => (MONTH.test(x) ? monthLabel(x, short) : x);
const money = (v: number | null | undefined) => (v === null || v === undefined ? "No data" : wholeRands(v));

export function AnswerChart({ chart }: { chart: Chart }) {
  const [asTable, setAsTable] = useState(false);
  const colors = useChartColors();
  const id = useId();
  const data = chart.x.map((x, i) => ({
    x,
    label: label(x, true),
    ...Object.fromEntries(chart.series.map((s, j) => [`s${j}`, s.values[i]])),
  }));
  // Money charts wear the money colours: one series reads as spending; two read as in, then out.
  const palette = chart.series.length === 1 ? [colors.moneyOut] : [colors.moneyIn, colors.moneyOut, ...colors.series];
  const color = (j: number) => palette[j % palette.length]!;
  const tooltip = (
    <Tooltip
      cursor={{ fill: colors.grid, opacity: 0.5 }}
      content={({ active, payload }) => {
        const row = payload?.[0]?.payload as Record<string, number | string> | undefined;
        if (!active || !row) return null;
        return (
          <TooltipBox
            title={label(String(row.x))}
            rows={chart.series.map((s, j) => ({ label: s.name, value: money(row[`s${j}`] as number), color: color(j) }))}
          />
        );
      }}
    />
  );
  const many = data.length > 8;
  return (
    <figure className="mt-4 rounded-xl border border-line p-3">
      <div className="flex items-start justify-between gap-3">
        <figcaption id={`${id}-t`} className="font-semibold">
          {chart.title}
        </figcaption>
        <button
          type="button"
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-brand-ink hover:bg-brand-soft"
        >
          {asTable ? <BarChart3 aria-hidden size={16} /> : <Table2 aria-hidden size={16} />}
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>
      {chart.series.length > 1 && !asTable && (
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Legend">
          {chart.series.map((s, j) => (
            <li key={s.name} className="inline-flex items-center gap-2">
              <span aria-hidden className="inline-block h-2.5 w-4 rounded-sm" style={{ background: color(j) }} />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-2">
        {asTable ? (
          <div className="overflow-x-auto">
            <table className="tabular w-full text-left text-sm">
              <caption className="sr-only">{chart.title}</caption>
              <thead>
                <tr className="border-b border-line text-muted">
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    {MONTH.test(chart.x[0] ?? "") ? "Month" : "Item"}
                  </th>
                  {chart.series.map((s) => (
                    <th key={s.name} scope="col" className="py-2 pr-3 text-right font-semibold">
                      {s.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {chart.x.map((x, i) => (
                  <tr key={x} className="border-b border-line last:border-0">
                    <th scope="row" className="py-2 pr-3 font-normal">
                      {label(x)}
                    </th>
                    {chart.series.map((s) => (
                      <td key={s.name} className="py-2 pr-3 text-right">
                        {money(s.values[i])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div role="img" aria-labelledby={`${id}-t`}>
            <ResponsiveContainer width="100%" height={220}>
              {chart.kind === "bar" ? (
                <BarChart data={data} barGap={2} barCategoryGap="22%" margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="label" {...axisProps} interval={many ? "preserveStartEnd" : 0} minTickGap={8} />
                  <YAxis {...axisProps} tickFormatter={compactRands} width={52} />
                  {tooltip}
                  {chart.series.map((s, j) => (
                    <Bar key={s.name} dataKey={`s${j}`} name={s.name} fill={color(j)} radius={[4, 4, 0, 0]} maxBarSize={28} />
                  ))}
                </BarChart>
              ) : (
                <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={8} />
                  <YAxis {...axisProps} tickFormatter={compactRands} width={52} />
                  {tooltip}
                  {chart.series.map((s, j) => (
                    <Line key={s.name} dataKey={`s${j}`} name={s.name} stroke={color(j)} strokeWidth={2} dot={{ r: 3 }} connectNulls />
                  ))}
                </LineChart>
              )}
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </figure>
  );
}
