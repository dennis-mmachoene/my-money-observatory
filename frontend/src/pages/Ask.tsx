/**
 * Ask about your money in plain words. Claude answers from your own data through read-only tools,
 * never sees people's names, and every rand amount in an answer is checked against what the tools found.
 */
import { AlertTriangle, CheckCircle2, ChevronDown, MessageSquarePlus, SendHorizontal, Trash2 } from "lucide-react";
import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { Button, Card, Disclaimer, ErrorNote, Loading, PageHeader, Query } from "../components/ui";
import { dateTimeLabel } from "../lib/dates";
import { useAnalystStatus, useAsk, useConversation, useConversations, useDeleteConversation } from "../lib/queries";
import type { AnalystMessage, AnalystStatus } from "../lib/types";

const MAX_LENGTH = 1000;

const SUGGESTIONS = [
  "Where did most of my money go last month?",
  "How has my takeaway spending changed this year?",
  "Which payments repeat every month, and what do they cost?",
  "Am I spending more than I earn?",
];

const TOOL_NAMES: Record<string, string> = {
  data_overview: "what data you have",
  monthly_totals: "monthly totals",
  spending_breakdown: "spending breakdown",
  income_breakdown: "income breakdown",
  compare_periods: "period comparison",
  find_transactions: "transaction search",
  recurring_payments: "recurring payments",
  unusual_payments: "unusual payments",
  forecast: "forecast",
  financial_health: "financial health",
  habits: "habits",
  category_trend: "category trend",
};

export default function Ask() {
  const status = useAnalystStatus();
  return (
    <>
      <PageHeader
        title="Ask about your money"
        intro="Ask in plain words. Answers come from your own statements. Claude never sees people's names: it only sees them as Person 1, Person 2 and so on."
      />
      <Query q={status} loading="Checking the analyst">
        {(s) => (s.configured ? <Analyst status={s} /> : <SwitchedOff />)}
      </Query>
    </>
  );
}

function SwitchedOff() {
  return (
    <Card>
      <h2 className="text-lg font-semibold">The analyst is switched off</h2>
      <p className="mt-1 max-w-prose text-muted">
        It needs an Anthropic API key on the server. Add <code className="rounded bg-brand-soft px-1">MMO_ANTHROPIC_API_KEY</code> to{" "}
        <code className="rounded bg-brand-soft px-1">backend/.env</code> and restart the API. The key stays on the server and is never
        sent to your browser.
      </p>
    </Card>
  );
}

function Analyst({ status }: { status: AnalystStatus }) {
  const [params, setParams] = useSearchParams();
  const conversationId = params.get("c");
  const conversation = useConversation(conversationId);
  const ask = useAsk();
  const [pending, setPending] = useState<string | null>(null);

  const open = (id: string | null) => {
    ask.reset();
    setParams(id ? { c: id } : {}, { replace: true });
  };

  const send = (question: string) => {
    setPending(question);
    ask.mutate(
      { question, conversation_id: conversationId },
      {
        onSuccess: (result) => {
          if (result.conversation_id !== conversationId) setParams({ c: result.conversation_id }, { replace: true });
        },
        onSettled: () => setPending(null),
      },
    );
  };

  const messages = conversationId ? (conversation.data?.messages ?? []) : [];
  const empty = !conversationId && !pending;

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_16rem]">
      <div className="min-w-0 space-y-4">
        {conversationId && conversation.isLoading && <Loading label="Opening the conversation" />}
        {conversationId && conversation.error && <ErrorNote error={conversation.error} onRetry={() => conversation.refetch()} />}

        {empty && <Suggestions onPick={send} disabled={ask.isPending} />}

        <ol aria-label="Conversation" className="space-y-4">
          {messages.map((m) => (
            <li key={m.id}>{m.role === "user" ? <Question text={m.text} /> : <Answer m={m} />}</li>
          ))}
          {pending && (
            <li>
              <Question text={pending} />
            </li>
          )}
        </ol>
        {ask.isPending && <Loading label="Looking at your data" />}
        {ask.error && <ErrorNote error={ask.error} />}

        <Composer onSend={send} disabled={ask.isPending} />
        {status.daily_allowance_used_pct >= 50 && (
          <p className="text-sm text-muted">You have used {status.daily_allowance_used_pct}% of today's question allowance.</p>
        )}
        <Disclaimer text={status.disclaimer} />
      </div>
      <History current={conversationId} onOpen={open} />
    </div>
  );
}

function Suggestions({ onPick, disabled }: { onPick: (q: string) => void; disabled: boolean }) {
  return (
    <Card tone="brand">
      <h2 className="text-lg font-semibold">Try one of these</h2>
      <ul className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {SUGGESTIONS.map((s) => (
          <li key={s}>
            <Button variant="quiet" className="w-full text-left sm:w-auto" disabled={disabled} onClick={() => onPick(s)}>
              {s}
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Question({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-on-brand">
        <span className="sr-only">You asked: </span>
        {text}
      </p>
    </div>
  );
}

function Answer({ m }: { m: AnalystMessage }) {
  const hasAmounts = /R\s?\d/.test(m.text);
  const tools = m.tools_used.map((t) => TOOL_NAMES[t] ?? t);
  return (
    <Card>
      <h2 className="sr-only">Answer</h2>
      <div className="max-w-prose space-y-3">
        <RichText text={m.text} />
      </div>
      <div className="mt-4 space-y-2 border-t border-line pt-3 text-sm">
        {m.unchecked.length > 0 ? (
          <p className="flex gap-2 rounded-xl bg-watch-soft p-3 text-watch">
            <AlertTriangle aria-hidden className="mt-0.5 shrink-0" size={18} />
            <span>
              Not checked: {m.unchecked.join(", ")}. {m.unchecked.length === 1 ? "This amount" : "These amounts"} did not come from your
              data. Treat {m.unchecked.length === 1 ? "it" : "them"} with care.
            </span>
          </p>
        ) : (
          hasAmounts && (
            <p className="flex items-center gap-2 text-good">
              <CheckCircle2 aria-hidden size={18} /> Every amount was checked against your data.
            </p>
          )
        )}
        {tools.length > 0 && <p className="text-muted">Looked at: {tools.join(", ")}.</p>}
      </div>
    </Card>
  );
}

/** Paragraphs, simple lists and **bold**, rendered as text: nothing from the answer becomes HTML. */
function RichText({ text }: { text: string }) {
  const blocks = text.split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n").map((l) => l.trim());
        if (lines.every((l) => /^([-*•]|\d+[.)])\s+/.test(l))) {
          const ordered = /^\d/.test(lines[0]!);
          const items = lines.map((l, j) => <li key={j}>{bold(l.replace(/^([-*•]|\d+[.)])\s+/, ""))}</li>);
          return ordered ? (
            <ol key={i} className="list-decimal space-y-1 pl-5">
              {items}
            </ol>
          ) : (
            <ul key={i} className="list-disc space-y-1 pl-5">
              {items}
            </ul>
          );
        }
        return (
          <p key={i} className="whitespace-pre-wrap">
            {bold(block)}
          </p>
        );
      })}
    </>
  );
}

/** Keep "R12 000.00" on one line. */
const keepAmountsTogether = (text: string) => text.replace(/R\s?\d{1,3}(?: \d{3})+(?:\.\d{2})?/g, (m) => m.replace(/ /g, "\u00a0"));

function bold(raw: string): ReactNode[] {
  const text = keepAmountsTogether(raw);
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part,
  );
}

function Composer({ onSend, disabled }: { onSend: (q: string) => void; disabled: boolean }) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const question = text.trim();

  // After an answer arrives, put the cursor back in the box. Not on first load: on a phone that
  // would pop the keyboard up over the page.
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !disabled) ref.current?.focus();
    wasBusy.current = disabled;
  }, [disabled]);

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (!question || disabled) return;
    onSend(question);
    setText("");
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) submit(e);
  };

  return (
    <form onSubmit={submit} className="rounded-2xl border border-line bg-card p-3">
      <label htmlFor="question" className="text-sm font-semibold">
        Your question
      </label>
      <textarea
        id="question"
        ref={ref}
        rows={2}
        maxLength={MAX_LENGTH}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
        placeholder="For example: what did I spend on transport in March?"
        className="mt-1 w-full resize-y rounded-xl border border-line bg-page p-3"
      />
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="text-sm text-muted">Enter sends. Shift and Enter starts a new line.</span>
        <Button type="submit" disabled={disabled || !question}>
          <SendHorizontal aria-hidden size={18} /> Ask
        </Button>
      </div>
    </form>
  );
}

const WIDE = "(min-width: 1024px)";

/** Past conversations: a side column on wide screens, a folded list above the chat on phones. */
function History({ current, onOpen }: { current: string | null; onOpen: (id: string | null) => void }) {
  const list = useConversations();
  const remove = useDeleteConversation();
  const [open, setOpen] = useState(() => Boolean(window.matchMedia?.(WIDE).matches));
  const count = list.data?.conversations.length ?? 0;
  return (
    <aside aria-label="Past conversations" className="order-first space-y-3 lg:order-none">
      <Button variant="quiet" className="w-full" onClick={() => onOpen(null)}>
        <MessageSquarePlus aria-hidden size={18} /> New conversation
      </Button>
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)} className="group rounded-2xl">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between rounded-xl px-3 font-semibold hover:bg-brand-soft">
          Past conversations{count ? ` (${count})` : ""}
          <ChevronDown aria-hidden size={18} className="transition-transform group-open:rotate-180" />
        </summary>
        <div className="mt-2">
          <HistoryList current={current} onOpen={onOpen} list={list} remove={remove} />
        </div>
      </details>
    </aside>
  );
}

function HistoryList({
  current,
  onOpen,
  list,
  remove,
}: {
  current: string | null;
  onOpen: (id: string | null) => void;
  list: ReturnType<typeof useConversations>;
  remove: ReturnType<typeof useDeleteConversation>;
}) {
  return (
    <>
      <Query q={list} loading="Loading conversations">
        {(d) =>
          d.conversations.length === 0 ? (
            <p className="px-3 text-sm text-muted">Your conversations will be listed here.</p>
          ) : (
            <ul className="divide-y divide-line rounded-2xl border border-line bg-card">
              {d.conversations.map((c) => (
                <li key={c.id} className="flex items-center gap-1 p-1">
                  <button
                    type="button"
                    onClick={() => onOpen(c.id)}
                    aria-current={c.id === current ? "true" : undefined}
                    className={`min-h-11 flex-1 rounded-xl px-3 py-2 text-left ${c.id === current ? "bg-brand-soft font-semibold text-brand-ink" : "hover:bg-brand-soft"}`}
                  >
                    <span className="line-clamp-2">{c.title || "Untitled"}</span>
                    <span className="block text-xs text-muted">{dateTimeLabel(c.updated_at)}</span>
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete conversation: ${c.title || "Untitled"}`}
                    disabled={remove.isPending}
                    onClick={() =>
                      remove.mutate(c.id, {
                        onSuccess: () => {
                          if (c.id === current) onOpen(null);
                        },
                      })
                    }
                    className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-concern-soft hover:text-concern"
                  >
                    <Trash2 aria-hidden size={18} />
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Query>
      {remove.error && <ErrorNote error={remove.error} />}
    </>
  );
}
