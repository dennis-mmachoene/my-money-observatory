import { BarChart3, Table2 } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { Card } from "../components/ui";

export interface LegendItem {
  label: string;
  color: string;
  dashed?: boolean;
  /** Draw the swatch as a line (for line series) instead of a filled block (for bars). */
  line?: boolean;
}

/**
 * Every chart answers a stated question, explains the answer in words, and can be read as a
 * table instead (for screen readers, colour-blind readers and anyone who wants exact numbers).
 */
export function ChartCard({
  question,
  answer,
  legend,
  chart,
  table,
  note,
}: {
  question: string;
  answer: ReactNode;
  legend?: LegendItem[];
  chart: ReactNode;
  table: { columns: string[]; rows: (string | number)[][]; caption: string };
  note?: ReactNode;
}) {
  const [asTable, setAsTable] = useState(false);
  const id = useId();
  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-semibold" id={`${id}-q`}>
          {question}
        </h2>
        <button
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-brand-ink hover:bg-brand-soft"
        >
          {asTable ? <BarChart3 aria-hidden size={16} /> : <Table2 aria-hidden size={16} />}
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>
      <p className="mt-1 max-w-prose text-muted">{answer}</p>
      {legend && legend.length > 1 && !asTable && (
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Legend">
          {legend.map((l) => (
            <li key={l.label} className="inline-flex items-center gap-2">
              <svg width="18" height="10" aria-hidden>
                {l.dashed || l.line ? (
                  <line x1="0" y1="5" x2="18" y2="5" stroke={l.color} strokeWidth="2" strokeDasharray={l.dashed ? "4 3" : undefined} />
                ) : (
                  <rect width="18" height="10" rx="3" fill={l.color} />
                )}
              </svg>
              {l.label}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3">
        {asTable ? (
          <div className="overflow-x-auto">
            <table className="tabular w-full text-left text-sm">
              <caption className="sr-only">{table.caption}</caption>
              <thead>
                <tr className="border-b border-line text-muted">
                  {table.columns.map((c, i) => (
                    <th key={c} scope="col" className={`py-2 pr-3 font-semibold ${i ? "text-right" : ""}`}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((r, ri) => (
                  <tr key={ri} className="border-b border-line last:border-0">
                    {r.map((cell, ci) =>
                      ci === 0 ? (
                        <th key={ci} scope="row" className="py-2 pr-3 font-normal">
                          {cell}
                        </th>
                      ) : (
                        <td key={ci} className="py-2 pr-3 text-right">
                          {cell}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div role="img" aria-labelledby={`${id}-q`} aria-describedby={`${id}-a`}>
            {chart}
            <span id={`${id}-a`} className="sr-only">
              Use the Show table button to read the exact numbers.
            </span>
          </div>
        )}
      </div>
      {note && <p className="mt-3 text-sm text-muted">{note}</p>}
    </Card>
  );
}

/** Hover tooltip in the interface's own inks; the coloured swatch carries identity. */
export function TooltipBox({ title, rows }: { title: string; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="rounded-xl border border-line bg-card px-3 py-2 text-sm shadow-lg">
      <p className="font-semibold">{title}</p>
      <ul className="mt-1 space-y-0.5">
        {rows.map((r) => (
          <li key={r.label} className="tabular flex items-center gap-2">
            {r.color && <span aria-hidden className="inline-block size-2.5 rounded-sm" style={{ background: r.color }} />}
            <span className="text-muted">{r.label}</span>
            <span className="ml-auto pl-3 font-semibold">{r.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
