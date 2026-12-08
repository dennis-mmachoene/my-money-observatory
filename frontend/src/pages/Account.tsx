import { BookCheck, Download, LogOut, Trash2, X } from "lucide-react";
import { useState } from "react";
import { Button, Card, ErrorNote, PageHeader, Query, QuestionCard } from "../components/ui";
import { ThemeSwitch } from "../components/ThemeSwitch";
import { download } from "../lib/api";
import { useAuth } from "../lib/useAuth";
import { dateTimeLabel } from "../lib/dates";
import { useAccount, useAudit, useDeleteAll, useDeleteRule, useRules } from "../lib/queries";

const PHRASE = "delete all my data";

const TABLE_LABEL: Record<string, string> = {
  transactions: "Transactions",
  imports: "Statements added",
  accounts: "Bank accounts (masked)",
  transaction_sources: "Links to statements",
  possible_duplicates: "Possible duplicates",
  audit_log: "Change history entries",
  ml_model_runs: "Model training runs",
  anomaly_feedback: "Unusual-item choices",
  user_rules: "Your rules",
  conversations: "Conversations with the analyst",
  conversation_messages: "Questions and answers",
  goals: "Goals the analyst remembers",
};

const ACTION_LABEL: Record<string, string> = {
  update: "Changed a transaction",
  export: "Downloaded your data",
  feedback: "Gave feedback on an unusual item",
  ml_recategorise: "Learning model re-categorised transactions",
};

const RULE_ACTION_LABEL: Record<string, string> = {
  create: "Created a rule",
  update: "Changed a rule",
  delete: "Deleted a rule",
  import: "Imported your old rules file",
};

function auditLabel(entity: string, action: string): string {
  if (entity === "rule") return RULE_ACTION_LABEL[action] ?? "Changed your rules";
  if (entity === "conversation") return "Deleted a conversation with the analyst";
  if (entity === "goal") return "Deleted a goal";
  return ACTION_LABEL[action] ?? action;
}

export default function Account() {
  const auth = useAuth();
  const account = useAccount();
  return (
    <>
      <PageHeader title="Your data" intro="Everything kept about you, the history of changes, and full control: download it or delete it." />
      <div className="space-y-5">
        <Query q={account}>
          {(a) => (
            <QuestionCard question="What is kept about you?" answer={a.explanation}>
              {auth.mode === "supabase" && <p className="mb-2">Signed in as {a.email ?? auth.email}</p>}
              <dl className="divide-y divide-line">
                {Object.entries(a.stored_rows).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 py-2">
                    <dt>{TABLE_LABEL[k] ?? k}</dt>
                    <dd className="tabular font-semibold">{v.toLocaleString("en-ZA")}</dd>
                  </div>
                ))}
              </dl>
            </QuestionCard>
          )}
        </Query>
        <RulesCard />
        <ExportCard />
        <AuditCard />
        <Card>
          <h2 className="text-lg font-semibold">Look</h2>
          <p className="mt-1 text-muted">Follow your device, or always use light or dark. Saved in this browser.</p>
          <div className="mt-3 max-w-sm">
            <ThemeSwitch />
          </div>
        </Card>
        <DeleteCard />
        {auth.mode === "supabase" && (
          <Button variant="quiet" onClick={() => void auth.signOut()}>
            <LogOut aria-hidden size={18} /> Sign out
          </Button>
        )}
      </div>
    </>
  );
}

function RulesCard() {
  const rules = useRules();
  const remove = useDeleteRule();
  return (
    <QuestionCard
      question="What have you taught the app?"
      answer="Your rules apply to every past and future transaction that matches. A correction you make to one transaction still wins. Delete a rule and those transactions go back to the built-in rules."
    >
      <Query q={rules}>
        {(r) =>
          r.rules.length === 0 ? (
            <p className="text-muted">
              No rules yet. When you correct a transaction, the app offers to do the same for every payment like it.
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {r.rules.map((rule) => (
                <li key={rule.id} className="flex items-start gap-3 py-2.5">
                  <BookCheck aria-hidden className="mt-0.5 shrink-0 text-brand-ink" size={18} />
                  <span className="min-w-0 flex-1">
                    {rule.description}
                    <span className="block text-sm text-muted">
                      {rule.transactions.toLocaleString("en-ZA")} transaction{rule.transactions === 1 ? "" : "s"}
                      {rule.source === "imported" ? ", imported from your old rules file" : ""}
                    </span>
                  </span>
                  <button
                    onClick={() => remove.mutate(rule.id)}
                    disabled={remove.isPending}
                    aria-label={`Delete rule: ${rule.description}`}
                    className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-concern-soft hover:text-concern"
                  >
                    <X aria-hidden size={18} />
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Query>
      {remove.error && <div className="mt-3"><ErrorNote error={remove.error} /></div>}
    </QuestionCard>
  );
}

function ExportCard() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const get = async (format: "json" | "csv") => {
    setBusy(format);
    setError(null);
    try {
      const stamp = new Date().toISOString().slice(0, 10).replaceAll("-", "");
      await download(`/account/export?format=${format}`, `money-observatory-${stamp}.${format === "csv" ? "zip" : "json"}`);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <QuestionCard question="Download your data" answer="A full copy of everything above. Money values are in cents.">
      <div className="flex flex-wrap gap-2">
        <Button variant="quiet" onClick={() => get("json")} disabled={busy !== null}>
          <Download aria-hidden size={18} /> {busy === "json" ? "Preparing…" : "One JSON file"}
        </Button>
        <Button variant="quiet" onClick={() => get("csv")} disabled={busy !== null}>
          <Download aria-hidden size={18} /> {busy === "csv" ? "Preparing…" : "Spreadsheet files (zip)"}
        </Button>
      </div>
      {error !== null && <div className="mt-3"><ErrorNote error={error} /></div>}
    </QuestionCard>
  );
}

function AuditCard() {
  const [offset, setOffset] = useState(0);
  const audit = useAudit(offset);
  return (
    <QuestionCard question="What has changed?" answer="Every change made to your data, newest first. This record cannot be edited.">
      <Query q={audit}>
        {(a) =>
          a.total === 0 ? (
            <p className="text-muted">No changes yet.</p>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {a.items.map((i) => (
                  <li key={i.id} className="flex flex-wrap justify-between gap-2 py-2">
                    <span>{auditLabel(i.entity, i.action)}</span>
                    <span className="text-sm text-muted">{dateTimeLabel(i.at)}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex justify-between">
                <Button variant="quiet" disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - 50))}>
                  Newer
                </Button>
                <Button variant="quiet" disabled={offset + 50 >= a.total} onClick={() => setOffset((o) => o + 50)}>
                  Older
                </Button>
              </div>
            </>
          )
        }
      </Query>
    </QuestionCard>
  );
}

function DeleteCard() {
  const [typed, setTyped] = useState("");
  const remove = useDeleteAll();
  const ready = typed.trim().toLowerCase() === PHRASE;
  return (
    <Card tone="danger">
      <h2 className="text-lg font-semibold">Delete all your data</h2>
      <p className="mt-1 max-w-prose text-muted">
        Permanently removes every transaction, statement record, model result and history entry. This cannot be undone, so download a copy
        first if you might want it.
      </p>
      {remove.isSuccess ? (
        <p role="status" className="mt-3 font-semibold text-good">
          {remove.data.explanation}
        </p>
      ) : (
        <form
          className="mt-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready) remove.mutate(PHRASE);
          }}
        >
          <label className="block">
            <span>
              Type <strong>{PHRASE}</strong> to confirm
            </span>
            <input
              className="mt-1 min-h-11 w-full rounded-xl border border-line bg-card px-3"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
            />
          </label>
          <Button variant="danger" type="submit" className="mt-3" disabled={!ready || remove.isPending}>
            <Trash2 aria-hidden size={18} /> {remove.isPending ? "Deleting…" : "Delete everything"}
          </Button>
          {remove.error && <div className="mt-3"><ErrorNote error={remove.error} /></div>}
        </form>
      )}
    </Card>
  );
}
