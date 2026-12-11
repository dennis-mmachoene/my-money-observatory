/**
 * Ask about your money in plain words, laid out like a chat app: one centred column of messages,
 * a composer fixed at the bottom, past conversations and goals at the side (folded away on phones).
 * Claude answers from your own data through read-only tools, never sees people's names, and every
 * amount and percentage in an answer is looked up in what the tools found ("found in your data").
 */
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  Flag,
  History as HistoryIcon,
  Loader2,
  MessageSquarePlus,
  ShieldCheck,
  Telescope,
  Trash2,
} from "lucide-react";
import { type FormEvent, type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { AnswerChart } from "../charts/AnswerChart";
import { RichText } from "../components/RichText";
import { Card, ErrorNote, Loading, Query } from "../components/ui";
import { ApiError, get, streamPost } from "../lib/api";
import { dateTimeLabel } from "../lib/dates";
import {
  useAnalystStatus,
  useConversation,
  useConversations,
  useDeleteConversation,
  useConfirmGoal,
  useDeleteGoal,
  useGoals,
} from "../lib/queries";
import type { AnalystMessage, AnalystStatus, AskResult, ConversationDetail } from "../lib/types";

const MAX_LENGTH = 1000;

const SUGGESTIONS = [
  "How am I doing this month?",
  "Where did most of my money go last month?",
  "Which payments repeat every month, and what do they cost?",
  "How has my takeaway spending changed this year?",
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
    <Query q={status} loading="Checking the analyst">
      {(s) => (s.configured ? <Analyst status={s} /> : <SwitchedOff />)}
    </Query>
  );
}

function SwitchedOff() {
  return (
    <>
      <h1 className="text-2xl font-bold sm:text-3xl">Ask about your money</h1>
      <Card className="mt-4">
        <h2 className="text-lg font-semibold">The analyst is switched off</h2>
        <p className="mt-1 max-w-prose text-muted">
          It needs an Anthropic API key on the server. Add <code className="rounded bg-brand-soft px-1">MMO_ANTHROPIC_API_KEY</code> to{" "}
          <code className="rounded bg-brand-soft px-1">backend/.env</code> and restart the API. The key stays on the server and is never
          sent to your browser.
        </p>
      </Card>
    </>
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

  // Keep the newest message in view as it arrives, like any chat app.
  const end = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, live?.text, live?.status]);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
      <div className="flex min-h-[calc(100dvh-13rem)] min-w-0 flex-col lg:min-h-[calc(100dvh-7rem)]">
        <h1 className="sr-only">Ask about your money</h1>
        <div className="mx-auto w-full max-w-3xl flex-1">
          {conversationId && conversation.isLoading && <Loading label="Opening the conversation" />}
          {conversationId && conversation.error && <ErrorNote error={conversation.error} onRetry={() => conversation.refetch()} />}

          {empty && <Welcome onPick={send} disabled={busy} />}

          <ol aria-label="Conversation" className="space-y-8 pb-6">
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
          <div ref={end} />
        </div>

        <div className="sticky bottom-20 z-10 mx-auto w-full max-w-3xl bg-gradient-to-t from-page from-70% to-transparent pt-4 lg:bottom-0 lg:pb-2">
          <Composer onSend={send} disabled={busy} />
          <p className="mt-2 text-center text-xs text-muted">
            {status.daily_allowance_used_pct >= 50 && `${status.daily_allowance_used_pct}% of today's allowance used. `}
            {status.disclaimer}
          </p>
        </div>
      </div>
      <History current={conversationId} onOpen={open} />
    </div>
  );
}

/** The empty state: a short greeting, what stays private, and a few questions to start with. */
function Welcome({ onPick, disabled }: { onPick: (q: string) => void; disabled: boolean }) {
  return (
    <div className="flex flex-col items-center py-10 text-center sm:py-16">
      <span className="grid size-14 place-items-center rounded-2xl bg-forest text-brand">
        <Telescope aria-hidden size={28} />
      </span>
      <h2 className="mt-5 text-2xl font-bold sm:text-3xl">What would you like to know?</h2>
      <p className="mt-2 max-w-md text-muted">
        Ask about your money in plain words. Answers come from your own statements, and every amount is checked.
      </p>
      <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1 text-sm text-brand-ink">
        <ShieldCheck aria-hidden size={16} /> Claude never sees people's names
      </p>
      <ul className="mt-8 grid w-full gap-3 text-left sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <li key={s}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onPick(s)}
              className="h-full min-h-14 w-full rounded-2xl border border-line bg-card px-4 py-3 text-left font-medium hover:border-brand-ink hover:bg-brand-soft disabled:opacity-60"
            >
              {s}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Question({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-3xl rounded-br-lg bg-brand-soft px-4 py-2.5 text-ink">
        <span className="sr-only">You asked: </span>
        {text}
      </p>
    </div>
  );
}

/** The analyst's side of the chat: an avatar, then the answer as plain text on the page, no box. */
function AnalystTurn({ children, busy = false }: { children: React.ReactNode; busy?: boolean }) {
  return (
    <article className="flex gap-3" aria-busy={busy || undefined}>
      <span aria-hidden className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl bg-forest text-brand">
        <Telescope size={16} />
      </span>
      <div className="min-w-0 flex-1">{children}</div>
    </article>
  );
}

function LiveAnswer({ live }: { live: Live }) {
  return (
    <AnalystTurn busy>
      <h2 className="sr-only">Answer, still being written</h2>
      {live.text ? (
        <div className="max-w-prose">
          <RichText text={live.text} />
          <span aria-hidden className="ml-0.5 inline-block h-4 w-2 animate-pulse rounded-sm bg-brand-ink align-middle motion-reduce:animate-none" />
        </div>
      ) : (
        <p role="status" className="flex items-center gap-2 pt-1 text-muted">
          <Loader2 aria-hidden size={18} className="animate-spin motion-reduce:animate-none" />
          {live.status ?? "Looking at your data"}
        </p>
      )}
    </AnalystTurn>
  );
}

function Answer({ m }: { m: AnalystMessage }) {
  const hasAmounts = /R\s?\d|\d\s?%|\d\s?rand/i.test(m.text);
  const tools = m.tools_used.map((t) => TOOL_NAMES[t] ?? t);
  return (
    <AnalystTurn>
      <h2 className="sr-only">Answer</h2>
      <div className="max-w-prose">
        <RichText text={m.text} />
      </div>
      {m.charts.map((c, i) => (
        <AnswerChart key={i} chart={c} />
      ))}
      {m.goals_saved.length > 0 && (
        <p className="mt-4 flex gap-2 rounded-xl bg-brand-soft p-3 text-sm text-brand-ink">
          <Flag aria-hidden className="mt-0.5 shrink-0" size={18} />
          <span>
            Suggested as {m.goals_saved.length === 1 ? "a goal" : "goals"}: {m.goals_saved.join("; ")}. Confirm{" "}
            {m.goals_saved.length === 1 ? "it" : "them"} under Your goals, and the analyst will keep{" "}
            {m.goals_saved.length === 1 ? "it" : "them"} in mind.
          </span>
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {m.unchecked.length > 0 ? (
          <p className="flex w-full gap-2 rounded-xl bg-watch-soft p-3 text-watch">
            <AlertTriangle aria-hidden className="mt-0.5 shrink-0" size={18} />
            <span>
              Not found in your data: {m.unchecked.join(", ")}. {m.unchecked.length === 1 ? "This figure" : "These figures"} did not
              come from the app's own calculations. Treat {m.unchecked.length === 1 ? "it" : "them"} with care.
            </span>
          </p>
        ) : (
          hasAmounts && (
            <p className="inline-flex items-center gap-1.5 rounded-full bg-good-soft px-2.5 py-1 font-semibold text-good">
              <CheckCircle2 aria-hidden size={16} /> Every figure was found in your data.
            </p>
          )
        )}
        {tools.length > 0 && <p className="text-muted">Looked at: {tools.join(", ")}.</p>}
      </div>
    </AnalystTurn>
  );
}

/** A rounded box that grows with the text, with the send button inside it. */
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

  // Grow with the text, up to about eight lines.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [text]);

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
    <form
      onSubmit={submit}
      className="flex items-end gap-2 rounded-3xl border border-line bg-card p-2 pl-4 shadow-[0_8px_30px_-12px_rgb(15_36_29/0.25)] focus-within:border-brand-ink"
    >
      <label htmlFor="question" className="sr-only">
        Your question
      </label>
      <textarea
        id="question"
        ref={ref}
        rows={1}
        maxLength={MAX_LENGTH}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
        placeholder="Ask about your money"
        aria-describedby="question-hint"
        className="max-h-56 min-h-11 flex-1 resize-none bg-transparent py-2.5 outline-none placeholder:text-muted focus-visible:outline-none"
      />
      <span id="question-hint" className="sr-only">
        Enter sends. Shift and Enter starts a new line.
      </span>
      <button
        type="submit"
        aria-label="Ask"
        disabled={disabled || !question}
        className="grid size-11 shrink-0 place-items-center rounded-full bg-brand text-on-brand disabled:bg-line disabled:text-muted"
      >
        {disabled ? <Loader2 aria-hidden size={20} className="animate-spin motion-reduce:animate-none" /> : <ArrowUp aria-hidden size={20} />}
      </button>
    </form>
  );
}

const WIDE = "(min-width: 1024px)";

/** Past conversations and goals: a side column on wide screens, a folded panel above the chat on phones. */
function History({ current, onOpen }: { current: string | null; onOpen: (id: string | null) => void }) {
  const list = useConversations();
  const remove = useDeleteConversation();
  const [open, setOpen] = useState(() => Boolean(window.matchMedia?.(WIDE).matches));
  const count = list.data?.conversations.length ?? 0;
  return (
    <aside aria-label="Past conversations" className="order-first space-y-3 lg:sticky lg:top-8 lg:order-none lg:self-start">
      <button
        type="button"
        onClick={() => onOpen(null)}
        className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-forest px-4 font-semibold text-on-forest"
      >
        <MessageSquarePlus aria-hidden size={18} /> New conversation
      </button>
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)} className="group rounded-2xl border border-line bg-card">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-2xl px-3 font-semibold">
          <span className="inline-flex items-center gap-2">
            <HistoryIcon aria-hidden size={16} />
            Past conversations{count ? ` (${count})` : ""}
          </span>
          <ChevronDown aria-hidden size={18} className="transition-transform group-open:rotate-180" />
        </summary>
        <div className="border-t border-line p-1">
          <Query q={list} loading="Loading conversations">
            {(d) =>
              d.conversations.length === 0 ? (
                <p className="p-3 text-sm text-muted">Your conversations will be listed here.</p>
              ) : (
                <ul className="max-h-[50dvh] overflow-y-auto">
                  {d.conversations.map((c) => (
                    <li key={c.id} className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => onOpen(c.id)}
                        aria-current={c.id === current ? "true" : undefined}
                        className={`min-h-11 flex-1 rounded-xl px-3 py-2 text-left text-sm ${c.id === current ? "bg-brand-soft font-semibold text-brand-ink" : "hover:bg-page"}`}
                      >
                        <span className="line-clamp-2">{c.title || "Untitled"}</span>
                        <span className="block text-xs font-normal text-muted">{dateTimeLabel(c.updated_at)}</span>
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
                        <Trash2 aria-hidden size={16} />
                      </button>
                    </li>
                  ))}
                </ul>
              )
            }
          </Query>
          {remove.error && <ErrorNote error={remove.error} />}
        </div>
      </details>
      <Goals />
    </aside>
  );
}

/** Goals the analyst remembers between conversations. It can only suggest one: you confirm it here. */
function Goals() {
  const goals = useGoals();
  const remove = useDeleteGoal();
  const keep = useConfirmGoal();
  const list = goals.data?.goals ?? [];
  if (!list.length) return null;
  return (
    <section aria-labelledby="goals-h" className="rounded-2xl border border-line bg-card p-3">
      <h2 id="goals-h" className="flex items-center gap-2 px-1 font-semibold">
        <Flag aria-hidden size={16} /> Your goals
      </h2>
      <p className="px-1 text-sm text-muted">The analyst keeps confirmed goals in mind in every conversation.</p>
      <ul className="mt-2 space-y-1">
        {list.map((g) => (
          <li key={g.id} className={`flex items-start gap-1 ${g.confirmed ? "" : "rounded-xl bg-brand-soft"}`}>
            <span className="flex-1 px-2 py-2.5 text-sm">
              {g.text}
              {!g.confirmed && (
                <span className="mt-2 flex flex-wrap items-center gap-2">
                  <span className="text-brand-ink">Suggested. Is this your goal?</span>
                  <button
                    type="button"
                    aria-label={`Confirm goal: ${g.text}`}
                    disabled={keep.isPending}
                    onClick={() => keep.mutate(g.id)}
                    className="min-h-9 rounded-lg bg-brand px-3 font-semibold text-on-brand"
                  >
                    Yes, keep it
                  </button>
                </span>
              )}
            </span>
            <button
              type="button"
              aria-label={g.confirmed ? `Delete goal: ${g.text}` : `Not my goal: ${g.text}`}
              disabled={remove.isPending}
              onClick={() => remove.mutate(g.id)}
              className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-concern-soft hover:text-concern"
            >
              <Trash2 aria-hidden size={16} />
            </button>
          </li>
        ))}
      </ul>
      {remove.error && <ErrorNote error={remove.error} />}
      {keep.error && <ErrorNote error={keep.error} />}
    </section>
  );
}
