/**
 * Ask about your money in plain words. Claude answers from your own data through read-only tools,
 * never sees people's names, and every rand amount in an answer is checked against what the tools found.
 */
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ChevronDown, Flag, Loader2, MessageSquarePlus, SendHorizontal, Trash2 } from "lucide-react";
import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { AnswerChart } from "../charts/AnswerChart";
import { Button, Card, Disclaimer, ErrorNote, Loading, PageHeader, Query } from "../components/ui";
import { ApiError, get, streamPost } from "../lib/api";
import { dateTimeLabel } from "../lib/dates";
import {
  useAnalystStatus,
  useConversation,
  useConversations,
  useDeleteConversation,
  useDeleteGoal,
  useGoals,
} from "../lib/queries";
import type { AnalystMessage, AnalystStatus, AskResult, ConversationDetail } from "../lib/types";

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
  briefing: "what is new",
  biggest_payments: "biggest payments",
  weekday_pattern: "days of the week",
  balances: "balances",
  remember_goal: "your goals",
  list_goals: "your goals",
  add_chart: "a chart",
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

interface Live {
  question: string;
  text: string;
  status: string | null;
}

function Analyst({ status }: { status: AnalystStatus }) {
  const [params, setParams] = useSearchParams();
  const conversationId = params.get("c");
  const conversation = useConversation(conversationId);
  const client = useQueryClient();
  const [live, setLive] = useState<Live | null>(null);
  const [error, setError] = useState<unknown>(null);
  const busy = live !== null;

  const open = (id: string | null) => {
    setError(null);
    setParams(id ? { c: id } : {}, { replace: true });
  };

  const send = async (question: string) => {
    setError(null);
    setLive({ question, text: "", status: null });
    try {
      let result: AskResult | null = null;
      await streamPost("/analyst/ask/stream", { question, conversation_id: conversationId ?? undefined }, (event, data) => {
        const d = data as { text?: string; detail?: string };
        if (event === "text") setLive((l) => l && { ...l, text: l.text + (d.text ?? ""), status: null });
        else if (event === "status") setLive((l) => l && { ...l, text: "", status: d.text ?? null }); // earlier text was a preamble
        else if (event === "done") result = data as AskResult;
        else if (event === "error") throw new ApiError(0, d.detail ?? "Something went wrong. Try again.");
      });
      const done = result as AskResult | null;
      if (done) {
        const id = done.conversation_id;
        await client.fetchQuery({
          queryKey: ["conversation", id],
          queryFn: () => get<ConversationDetail>(`/analyst/conversations/${encodeURIComponent(id)}`),
          staleTime: 0,
        });
        void Promise.all(["conversations", "analyst-status", "goals"].map((k) => client.invalidateQueries({ queryKey: [k] })));
        if (id !== conversationId) setParams({ c: id }, { replace: true });
      }
    } catch (e) {
      setError(e);
    } finally {
      setLive(null);
    }
  };

  // A question handed over from search (/ask?q=...) is asked straight away, once.
  const handed = useRef(false);
  useEffect(() => {
    const q = params.get("q");
    if (!q || handed.current) return;
    handed.current = true;
    setParams({}, { replace: true });
    void send(q.slice(0, MAX_LENGTH));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const messages = conversationId ? (conversation.data?.messages ?? []) : [];
  const empty = !conversationId && !live;

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_16rem]">
      <div className="min-w-0 space-y-4">
        {conversationId && conversation.isLoading && <Loading label="Opening the conversation" />}
        {conversationId && conversation.error && <ErrorNote error={conversation.error} onRetry={() => conversation.refetch()} />}

        {empty && <Suggestions onPick={send} disabled={busy} />}

        <ol aria-label="Conversation" className="space-y-4">
          {messages.map((m) => (
            <li key={m.id}>{m.role === "user" ? <Question text={m.text} /> : <Answer m={m} />}</li>
          ))}
          {live && (
            <>
              <li>
                <Question text={live.question} />
              </li>
              <li>
                <LiveAnswer live={live} />
              </li>
            </>
          )}
        </ol>
        {Boolean(error) && <ErrorNote error={error} />}

        <Composer onSend={send} disabled={busy} />
        {status.daily_allowance_used_pct >= 50 && (
          <p className="text-sm text-muted">You have used {status.daily_allowance_used_pct}% of today's question allowance.</p>
        )}
        <Disclaimer text={status.disclaimer} />
      </div>
      <History current={conversationId} onOpen={open} />
    </div>
  );
}

function LiveAnswer({ live }: { live: Live }) {
  return (
    <Card>
      <h2 className="sr-only">Answer, still being written</h2>
      {live.text ? (
        <div className="max-w-prose space-y-3">
          <RichText text={live.text} />
        </div>
      ) : (
        <p role="status" className="flex items-center gap-2 text-muted">
          <Loader2 aria-hidden size={18} className="animate-spin motion-reduce:animate-none" />
          {live.status ?? "Looking at your data"}
        </p>
      )}
    </Card>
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
      {m.charts.map((c, i) => (
        <AnswerChart key={i} chart={c} />
      ))}
      {m.goals_saved.length > 0 && (
        <p className="mt-4 flex gap-2 rounded-xl bg-brand-soft p-3 text-sm text-brand-ink">
          <Flag aria-hidden className="mt-0.5 shrink-0" size={18} />
          <span>
            Saved as {m.goals_saved.length === 1 ? "a goal" : "goals"}: {m.goals_saved.join("; ")}. You can delete{" "}
            {m.goals_saved.length === 1 ? "it" : "them"} under Your goals.
          </span>
        </p>
      )}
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
      <Goals />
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

/** Goals the analyst remembers between conversations. Only saved when you state or agree to one. */
function Goals() {
  const goals = useGoals();
  const remove = useDeleteGoal();
  const list = goals.data?.goals ?? [];
  if (!list.length) return null;
  return (
    <section aria-labelledby="goals-h" className="rounded-2xl border border-line bg-card p-3">
      <h2 id="goals-h" className="flex items-center gap-2 px-1 font-semibold">
        <Flag aria-hidden size={16} /> Your goals
      </h2>
      <p className="px-1 text-sm text-muted">The analyst keeps these in mind in every conversation.</p>
      <ul className="mt-2 space-y-1">
        {list.map((g) => (
          <li key={g.id} className="flex items-start gap-1">
            <span className="flex-1 px-1 py-2.5 text-sm">{g.text}</span>
            <button
              type="button"
              aria-label={`Delete goal: ${g.text}`}
              disabled={remove.isPending}
              onClick={() => remove.mutate(g.id)}
              className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-concern-soft hover:text-concern"
            >
              <Trash2 aria-hidden size={18} />
            </button>
          </li>
        ))}
      </ul>
      {remove.error && <ErrorNote error={remove.error} />}
    </section>
  );
}
