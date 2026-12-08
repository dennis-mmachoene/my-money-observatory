import { CheckCircle2, FileUp, TriangleAlert } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { Card, Disclaimer, ErrorNote, PageHeader, Query, QuestionCard } from "../components/ui";
import { dateTimeLabel, dayLabel } from "../lib/dates";
import { useImports, useUpload } from "../lib/queries";
import type { ImportSummary } from "../lib/types";

const MAX_MB = 15;

interface Outcome {
  name: string;
  result?: ImportSummary;
  error?: unknown;
}

export default function Upload() {
  const upload = useUpload();
  const imports = useImports();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [outcomes, setOutcomes] = useState<Outcome[]>([]);
  const [busy, setBusy] = useState(false);

  async function handle(files: FileList | File[]) {
    const list = Array.from(files);
    if (!list.length) return;
    setBusy(true);
    setOutcomes([]);
    for (const file of list) {
      if (!/\.(csv|pdf)$/i.test(file.name)) {
        setOutcomes((o) => [...o, { name: file.name, error: new Error("Only Capitec .csv or .pdf statements can be added.") }]);
        continue;
      }
      if (file.size > MAX_MB * 1024 * 1024) {
        setOutcomes((o) => [...o, { name: file.name, error: new Error(`This file is larger than ${MAX_MB} MB.`) }]);
        continue;
      }
      try {
        const result = await upload.mutateAsync(file);
        setOutcomes((o) => [...o, { name: file.name, result }]);
      } catch (error) {
        setOutcomes((o) => [...o, { name: file.name, error }]);
      }
    }
    setBusy(false);
    if (input.current) input.current.value = "";
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    void handle(e.dataTransfer.files);
  };

  return (
    <>
      <PageHeader
        title="Add statements"
        intro="Add Capitec statements as CSV or PDF, in any order and as often as you like. Overlapping statements are merged; nothing is counted twice."
      />
      <div className="space-y-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`rounded-2xl border-2 border-dashed p-8 text-center ${dragging ? "border-brand bg-brand-soft" : "border-line bg-card"}`}
        >
          <FileUp aria-hidden className="mx-auto text-brand-ink" size={36} />
          <p className="mt-2 font-semibold">Drop statement files here</p>
          <p className="text-sm text-muted">CSV or PDF, up to {MAX_MB} MB each</p>
          <label className="mt-4 inline-flex min-h-11 cursor-pointer items-center rounded-xl bg-brand px-4 font-semibold text-on-brand focus-within:outline focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-brand-ink">
            {busy ? "Adding…" : "Choose files"}
            <input
              ref={input}
              type="file"
              accept=".csv,.pdf,text/csv,application/pdf"
              multiple
              className="sr-only"
              disabled={busy}
              onChange={(e) => e.target.files && void handle(e.target.files)}
            />
          </label>
          <p className="mx-auto mt-4 max-w-prose text-sm text-muted">
            The file is read on the server and then discarded. Only the transactions are kept, and never your full account number.
          </p>
        </div>

        {outcomes.length > 0 && (
          <div className="space-y-3" aria-live="polite">
            {outcomes.map((o, i) => (
              <OutcomeCard key={i} o={o} />
            ))}
          </div>
        )}

        <QuestionCard question="What have you added so far?">
          <Query q={imports}>
            {(rows) =>
              rows.length === 0 ? (
                <p className="text-muted">No statements yet.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {rows.map((r) => (
                    <li key={r.id} className="py-2.5">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="min-w-0 truncate font-semibold">{r.filename}</span>
                        <span className="text-sm text-muted">{dateTimeLabel(r.created_at)}</span>
                      </div>
                      <p className="text-sm text-muted">
                        {r.status === "failed"
                          ? `Could not be added: ${r.error}`
                          : `${r.period_start ? `${dayLabel(r.period_start)} to ${dayLabel(r.period_end!)}. ` : ""}${r.rows_inserted} new, ${r.rows_duplicate} already known.`}
                      </p>
                    </li>
                  ))}
                </ul>
              )
            }
          </Query>
        </QuestionCard>
        <Disclaimer />
      </div>
    </>
  );
}

function OutcomeCard({ o }: { o: Outcome }) {
  if (o.error) {
    return (
      <div>
        <p className="mb-1 font-semibold">{o.name}</p>
        <ErrorNote error={o.error} />
      </div>
    );
  }
  const r = o.result!;
  return (
    <Card>
      <p className="flex items-center gap-2 font-semibold">
        <CheckCircle2 aria-hidden className="text-good" size={20} />
        {r.filename} added
      </p>
      {r.period_start && (
        <p className="text-sm text-muted">
          Covers {dayLabel(r.period_start)} to {dayLabel(r.period_end!)}
        </p>
      )}
      <ul className="mt-2 space-y-0.5">
        <li>{r.rows_inserted} new transactions</li>
        <li>{r.rows_duplicate} already known (not counted twice)</li>
        {r.rows_enriched > 0 && <li>{r.rows_enriched} existing transactions got more detail</li>}
        {r.rows_skipped > 0 && <li>{r.rows_skipped} skipped (pending or empty rows)</li>}
        {r.rows_possible_duplicate > 0 && <li>{r.rows_possible_duplicate} look like possible duplicates; kept and marked for you to check</li>}
        {r.rows_needing_review > 0 && <li>{r.rows_needing_review} marked as worth a look</li>}
      </ul>
      {r.previously_imported_file && <p className="mt-2 text-sm text-muted">You had added this exact file before. Nothing was duplicated.</p>}
      {r.warnings.length > 0 && (
        <div className="mt-3 rounded-xl bg-watch-soft p-3 text-watch">
          {r.warnings.map((w) => (
            <p key={w} className="flex gap-2">
              <TriangleAlert aria-hidden className="mt-0.5 shrink-0" size={16} />
              {w}
            </p>
          ))}
        </div>
      )}
    </Card>
  );
}
