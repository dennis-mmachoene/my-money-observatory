/** Small building blocks used on every screen. */
import { AlertTriangle, CheckCircle2, Eye, Info, Loader2, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import type { SignalKind, Unavailable } from "../lib/types";

const TONE = {
  plain: "border-line bg-card",
  brand: "border-brand/30 bg-brand-soft",
  danger: "border-concern/40 bg-card",
} as const;

/** A card. Colour comes from `tone`, never from extra classes, so styles cannot fight each other. */
export function Card({ children, className = "", tone = "plain" }: { children: ReactNode; className?: string; tone?: keyof typeof TONE }) {
  return <section className={`rounded-2xl border p-4 sm:p-5 ${TONE[tone]} ${className}`}>{children}</section>;
}

/** A section that answers one stated question. */
export function QuestionCard({
  question,
  answer,
  children,
  action,
}: {
  question: string;
  answer?: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-semibold">{question}</h2>
        {action}
      </div>
      {answer && <p className="mt-1 max-w-prose text-muted">{answer}</p>}
      {children && <div className="mt-4">{children}</div>}
    </Card>
  );
}

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "quiet" | "danger" }) {
  const styles = {
    primary: "bg-brand text-on-brand hover:opacity-90",
    quiet: "border border-line bg-card text-ink hover:bg-brand-soft",
    danger: "bg-concern text-white hover:opacity-90",
  }[variant];
  return (
    <button
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

const KIND = {
  concern: { icon: AlertTriangle, word: "Concern", cls: "bg-concern-soft text-concern" },
  watch: { icon: Eye, word: "Worth watching", cls: "bg-watch-soft text-watch" },
  neutral: { icon: Info, word: "For information", cls: "bg-brand-soft text-brand-ink" },
  positive: { icon: CheckCircle2, word: "Going well", cls: "bg-good-soft text-good" },
} as const;

/** Status always travels with an icon and a word, never colour alone. */
export function KindChip({ kind }: { kind: SignalKind }) {
  const k = KIND[kind];
  const Icon = k.icon;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold ${k.cls}`}>
      <Icon aria-hidden size={16} />
      {k.word}
    </span>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-muted">
      <Loader2 aria-hidden className="animate-spin" size={20} />
      {label}…
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl bg-concern-soft p-4 text-concern">
      <AlertTriangle aria-hidden size={20} />
      <span className="flex-1">{message}</span>
      {onRetry && (
        <Button variant="quiet" onClick={onRetry}>
          <RefreshCw aria-hidden size={16} /> Try again
        </Button>
      )}
    </div>
  );
}

/** What a model or metric says when it does not have enough data yet. */
export function NotYet({ result }: { result: Unavailable }) {
  return (
    <div className="flex gap-3 rounded-xl bg-brand-soft p-4 text-brand-ink">
      <Info aria-hidden className="mt-0.5 shrink-0" size={20} />
      <p>{result.explanation}</p>
    </div>
  );
}

/** Render a query's loading, error and data states in one place. */
export function Query<T>({
  q,
  children,
  loading,
}: {
  q: { data?: T; error: unknown; isLoading: boolean; refetch: () => unknown };
  children: (data: T) => ReactNode;
  loading?: string;
}) {
  if (q.isLoading) return <Loading label={loading} />;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  if (q.data === undefined) return null;
  return <>{children(q.data)}</>;
}

export function PageHeader({ title, intro }: { title: string; intro?: string }) {
  return (
    <header className="mb-4">
      <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
      {intro && <p className="mt-1 max-w-prose text-muted">{intro}</p>}
    </header>
  );
}

export function Disclaimer({ text }: { text?: string }) {
  return (
    <p className="mt-6 text-sm text-muted">
      {text ?? "Educational analysis only. Not financial, investment or tax advice."}
    </p>
  );
}
