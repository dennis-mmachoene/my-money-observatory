import { AlertCircle, BookCheck, Flag, Search, SlidersHorizontal, Sparkles, UserCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Sheet } from "../components/Sheet";
import { Button, Card, ErrorNote, Loading, PageHeader, Query } from "../components/ui";
import { dateTimeLabel, dayLabel } from "../lib/dates";
import { rands } from "../lib/money";
import {
  PAGE_SIZE,
  useCategories,
  useCreateRule,
  useRulePreview,
  useTransaction,
  useTransactions,
  useUpdateTransaction,
  type TransactionFilters,
} from "../lib/queries";
import type { Categories, Transaction, TransactionDetail } from "../lib/types";

function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

const field = "min-h-11 w-full rounded-xl border border-line bg-card px-3";

export default function Transactions() {
  const [params] = useSearchParams();
  const [search, setSearch] = useState(() => (params.get("q") ?? "").slice(0, 100));
  const [filters, setFilters] = useState<TransactionFilters>({});
  const [showFilters, setShowFilters] = useState(false);
  const [page, setPage] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const q = useDebounced(search.trim());
  const query = useMemo(() => ({ ...filters, q: q || undefined }), [filters, q]);
  const list = useTransactions(query, page);
  const categories = useCategories();

  const set = (patch: Partial<TransactionFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(0);
  };
  const activeCount = Object.values(filters).filter((v) => v !== undefined && v !== "").length;

  return (
    <>
      <PageHeader title="Transactions" intro="Search, check and correct any transaction. Every change you make is recorded." />
      <div className="space-y-3">
        <div className="flex gap-2">
          <label className="relative flex-1">
            <span className="sr-only">Search transactions</span>
            <Search aria-hidden className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={18} />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="Search shops or people"
              className={`${field} pl-10`}
              maxLength={100}
            />
          </label>
          <Button variant="quiet" aria-expanded={showFilters} aria-controls="tx-filters" onClick={() => setShowFilters((v) => !v)}>
            <SlidersHorizontal aria-hidden size={18} />
            Filters{activeCount ? ` (${activeCount})` : ""}
          </Button>
        </div>

        {showFilters && (
          <Card>
            <div id="tx-filters" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label>
                <span className="text-sm text-muted">Category</span>
                <select className={field} value={filters.category ?? ""} onChange={(e) => set({ category: e.target.value || undefined })}>
                  <option value="">Any category</option>
                  {categories.data && <CategoryOptions c={categories.data} />}
                </select>
              </label>
              <label>
                <span className="text-sm text-muted">Money</span>
                <select className={field} value={filters.direction ?? ""} onChange={(e) => set({ direction: (e.target.value || undefined) as TransactionFilters["direction"] })}>
                  <option value="">In and out</option>
                  <option value="in">Money in</option>
                  <option value="out">Money out</option>
                </select>
              </label>
              <label>
                <span className="text-sm text-muted">Category set by</span>
                <select
                  className={field}
                  value={filters.category_source ?? ""}
                  onChange={(e) => set({ category_source: (e.target.value || undefined) as TransactionFilters["category_source"] })}
                >
                  <option value="">Anyone</option>
                  <option value="rule">Rules</option>
                  <option value="model">Learning model</option>
                  <option value="user_rule">Your rules</option>
                  <option value="user">You, one by one</option>
                </select>
              </label>
              <label>
                <span className="text-sm text-muted">From</span>
                <input type="date" className={field} value={filters.date_from ?? ""} onChange={(e) => set({ date_from: e.target.value || undefined })} />
              </label>
              <label>
                <span className="text-sm text-muted">To</span>
                <input type="date" className={field} value={filters.date_to ?? ""} onChange={(e) => set({ date_to: e.target.value || undefined })} />
              </label>
              <fieldset className="flex flex-col justify-end gap-2">
                <legend className="sr-only">Show only</legend>
                <label className="flex min-h-11 items-center gap-2">
                  <input type="checkbox" className="size-5 accent-brand" checked={filters.needs_review === true} onChange={(e) => set({ needs_review: e.target.checked || undefined })} />
                  Needs a look
                </label>
                <label className="flex min-h-11 items-center gap-2">
                  <input type="checkbox" className="size-5 accent-brand" checked={filters.flagged === true} onChange={(e) => set({ flagged: e.target.checked || undefined })} />
                  Flagged by me
                </label>
              </fieldset>
            </div>
            {activeCount > 0 && (
              <Button variant="quiet" className="mt-3" onClick={() => { setFilters({}); setPage(0); }}>
                Clear filters
              </Button>
            )}
          </Card>
        )}

        <Query q={list} loading="Loading transactions">
          {(p) => (
            <>
              <p className="text-sm text-muted" aria-live="polite">
                {p.total === 0
                  ? "No transactions match."
                  : `Showing ${page * PAGE_SIZE + 1} to ${Math.min((page + 1) * PAGE_SIZE, p.total)} of ${p.total.toLocaleString("en-ZA")}.`}
              </p>
              <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-card">
                {p.items.map((t) => (
                  <TransactionRow key={t.id} t={t} label={labelFor(categories.data, t.category)} onOpen={() => setOpenId(t.id)} />
                ))}
              </ul>
              {p.total > PAGE_SIZE && (
                <div className="flex justify-between gap-2">
                  <Button variant="quiet" disabled={page === 0} onClick={() => setPage((x) => x - 1)}>
                    Newer
                  </Button>
                  <Button variant="quiet" disabled={(page + 1) * PAGE_SIZE >= p.total} onClick={() => setPage((x) => x + 1)}>
                    Older
                  </Button>
                </div>
              )}
            </>
          )}
        </Query>
      </div>
      <Sheet title="Transaction" open={openId !== null} onClose={() => setOpenId(null)}>
        {openId && categories.data && <TransactionPanel id={openId} categories={categories.data} />}
      </Sheet>
    </>
  );
}

function labelFor(c: Categories | undefined, key: string | null): string {
  if (!key) return "Uncategorised";
  return c?.categories.find((x) => x.key === key)?.label ?? key;
}

function CategoryOptions({ c }: { c: Categories }) {
  return (
    <>
      {Object.entries(c.groups).map(([group, label]) => (
        <optgroup key={group} label={label}>
          {c.categories
            .filter((x) => x.group === group)
            .map((x) => (
              <option key={x.key} value={x.key}>
                {x.label}
              </option>
            ))}
        </optgroup>
      ))}
    </>
  );
}

function TransactionRow({ t, label, onOpen }: { t: Transaction; label: string; onOpen: () => void }) {
  const incoming = t.amount_cents > 0;
  return (
    <li>
      <button onClick={onOpen} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-brand-soft/50">
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{t.merchant ?? t.description}</span>
          <span className="block text-sm text-muted">
            {dayLabel(t.posting_date)}, {label}
          </span>
          <span className="mt-1 flex flex-wrap gap-1.5">
            {t.needs_review && <Tag icon={AlertCircle} text="Needs a look" />}
            {t.user_flag && <Tag icon={Flag} text={t.user_flag === "suspicious" ? "Suspicious" : "Unfamiliar"} />}
            {t.category_source === "user" && <Tag icon={UserCheck} text="Set by you" />}
            {t.category_source === "model" && <Tag icon={Sparkles} text="Suggested by model" />}
            {t.category_source === "user_rule" && <Tag icon={BookCheck} text="Your rule" />}
          </span>
        </span>
        <span className={`tabular shrink-0 font-semibold ${incoming ? "text-good" : ""}`}>
          {incoming ? "+" : ""}
          {rands(t.amount_cents)}
        </span>
      </button>
    </li>
  );
}

function Tag({ icon: Icon, text }: { icon: typeof Flag; text: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-page px-2 py-0.5 text-xs font-semibold text-muted">
      <Icon aria-hidden size={12} />
      {text}
    </span>
  );
}

const SOURCE_TEXT = {
  user: "You chose this category.",
  user_rule: "Set by one of your rules.",
  rule: "Chosen by the built-in rules.",
  model: "Suggested by the learning model.",
} as const;

const FIELD_LABEL: Record<string, string> = {
  category: "Category",
  category_source: "Set by",
  is_internal_transfer: "Own-account move",
  user_note: "Note",
  user_flag: "Flag",
  needs_review: "Needs a look",
};

function TransactionPanel({ id, categories }: { id: string; categories: Categories }) {
  const detail = useTransaction(id);
  // Which category to offer as a rule after a correction. Kept here because the body below
  // re-mounts after every save.
  const [offer, setOffer] = useState<string | null>(null);
  if (detail.isLoading) return <Loading />;
  if (detail.error) return <ErrorNote error={detail.error} onRetry={() => detail.refetch()} />;
  if (!detail.data) return null;
  return (
    <PanelBody
      key={detail.data.transaction.id + detail.data.history.length}
      d={detail.data}
      categories={categories}
      offer={offer}
      setOffer={setOffer}
    />
  );
}

const TRANSFER_QUESTION = "is this a transfer between your own accounts";

/** After a correction: offer to do the same for every other payment to this merchant. */
function RuleOffer({ t, category, label, onDone }: { t: Transaction; category: string; label: string; onDone: () => void }) {
  const preview = useRulePreview({ action: "category", category, transaction_id: t.id });
  const create = useCreateRule();
  if (create.isSuccess) {
    return (
      <p role="status" className="rounded-xl bg-good-soft p-3 text-good">
        Done. {create.data.changed} other transaction{create.data.changed === 1 ? "" : "s"} now use {label}, and new statements
        will too. <Link to="/account" className="font-semibold underline underline-offset-4">Manage your rules</Link>
      </p>
    );
  }
  const n = preview.data?.would_change ?? 0;
  if (preview.isLoading || preview.error || n === 0) return null;
  return (
    <div className="rounded-xl border border-brand bg-brand-soft p-3 text-brand-ink">
      <p className="font-semibold">
        Use {label} for the other {n} payment{n === 1 ? "" : "s"} to {t.merchant ?? "this merchant"}?
      </p>
      <p className="text-sm">New statements will follow the same rule. You can change or delete it under Your data.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button onClick={() => create.mutate({ action: "category", category, transaction_id: t.id })} disabled={create.isPending}>
          Yes, all {n}
        </Button>
        <Button variant="quiet" onClick={onDone}>
          Just this one
        </Button>
      </div>
      {create.error && <div className="mt-2"><ErrorNote error={create.error} /></div>}
    </div>
  );
}

/** "Is this one of your own accounts?" The answer becomes a rule for every transfer with this party. */
function TransferQuestion({ t }: { t: Transaction }) {
  const create = useCreateRule();
  const name = t.merchant ?? "this account";
  return (
    <div className="rounded-xl border border-line p-3">
      <p className="font-semibold">Is {name} one of your own accounts?</p>
      <p className="text-sm text-muted">Your answer applies to every transfer with {name}, now and in future statements.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="quiet" disabled={create.isPending} onClick={() => create.mutate({ action: "own_account", transaction_id: t.id, direction: "any" })}>
          Yes, it's mine
        </Button>
        <Button variant="quiet" disabled={create.isPending} onClick={() => create.mutate({ action: "not_own_account", transaction_id: t.id, direction: "any" })}>
          No, someone else
        </Button>
      </div>
      {create.error && <div className="mt-2"><ErrorNote error={create.error} /></div>}
    </div>
  );
}

function PanelBody({
  d,
  categories,
  offer,
  setOffer,
}: {
  d: TransactionDetail;
  categories: Categories;
  offer: string | null;
  setOffer: (c: string | null) => void;
}) {
  const t = d.transaction;
  const update = useUpdateTransaction();
  const [note, setNote] = useState(t.user_note ?? "");
  const save = (body: Parameters<typeof update.mutate>[0]["body"]) => update.mutate({ id: t.id, body });
  const confidence = t.category_confidence !== null && t.category_source !== "user" ? ` Confidence ${Math.round(t.category_confidence * 100)}%.` : "";

  return (
    <div className="space-y-5">
      <div>
        <p className={`tabular font-display text-3xl font-bold ${t.amount_cents > 0 ? "text-good" : ""}`}>{rands(t.amount_cents)}</p>
        <p className="font-semibold">{t.merchant ?? t.description}</p>
        <p className="text-sm text-muted">{t.transaction_at ? dateTimeLabel(t.transaction_at) : dayLabel(t.posting_date)}</p>
        <p className="mt-1 text-sm text-muted">{t.description}</p>
        {t.balance_cents !== null && <p className="tabular text-sm text-muted">Balance after: {rands(t.balance_cents)}</p>}
      </div>

      {t.needs_review && (
        <div className="rounded-xl bg-watch-soft p-3 text-watch">
          <p className="font-semibold">Worth a look</p>
          <ul className="list-disc pl-5 text-sm">
            {t.review_reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <Button variant="quiet" className="mt-2" onClick={() => save({ mark_reviewed: true })} disabled={update.isPending}>
            Mark as checked
          </Button>
        </div>
      )}

      <label className="block">
        <span className="font-semibold">Category</span>
        <select
          className={`${field} mt-1`}
          value={t.category ?? ""}
          onChange={(e) => {
            save({ category: e.target.value });
            setOffer(e.target.value);
          }}
          disabled={update.isPending}
        >
          {!t.category && <option value="">Uncategorised</option>}
          <CategoryOptions c={categories} />
        </select>
        <span className="mt-1 block text-sm text-muted">
          {t.category_source ? SOURCE_TEXT[t.category_source] : ""}
          {confidence} Your choice is never overwritten.
        </span>
      </label>

      {offer && offer === t.category && t.category_source === "user" && (
        <RuleOffer t={t} category={offer} label={labelFor(categories, offer)} onDone={() => setOffer(null)} />
      )}
      {t.review_reasons.some((r) => r.includes(TRANSFER_QUESTION)) && <TransferQuestion t={t} />}

      <label className="flex min-h-11 items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 size-5 accent-brand"
          checked={t.is_internal_transfer}
          onChange={(e) => save({ is_internal_transfer: e.target.checked })}
          disabled={update.isPending}
        />
        <span>
          <span className="font-semibold">Move between my own accounts</span>
          <span className="block text-sm text-muted">Not counted as income or spending.</span>
        </span>
      </label>

      <fieldset>
        <legend className="font-semibold">Flag</legend>
        <div className="mt-1 flex flex-wrap gap-2">
          {(["none", "unfamiliar", "suspicious"] as const).map((f) => {
            const current = (t.user_flag ?? "none") === f;
            return (
              <label key={f} className={`inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border px-3 ${current ? "border-brand bg-brand-soft" : "border-line"}`}>
                <input type="radio" name="flag" className="accent-brand" checked={current} onChange={() => save({ flag: f })} disabled={update.isPending} />
                {f === "none" ? "No flag" : f === "unfamiliar" ? "I don't recognise this" : "Looks suspicious"}
              </label>
            );
          })}
        </div>
      </fieldset>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          save({ note });
        }}
      >
        <label className="block">
          <span className="font-semibold">Note</span>
          <textarea className={`${field} mt-1 min-h-20 py-2`} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
        </label>
        <Button variant="quiet" className="mt-2" type="submit" disabled={update.isPending || note === (t.user_note ?? "")}>
          Save note
        </Button>
      </form>

      {update.error && <ErrorNote error={update.error} />}
      {update.isSuccess && (
        <p role="status" className="text-sm text-good">
          Saved.
        </p>
      )}

      <section>
        <h3 className="font-sans text-base font-semibold">Where it came from</h3>
        <ul className="mt-1 space-y-1 text-sm text-muted">
          {d.sources.map((s) => (
            <li key={s.import_id}>
              {s.filename} ({s.source_type.toUpperCase()}, row {s.row}), added {dayLabel(s.imported_at)}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="font-sans text-base font-semibold">Change history</h3>
        {d.history.length === 0 ? (
          <p className="mt-1 text-sm text-muted">No changes yet.</p>
        ) : (
          <ol className="mt-1 space-y-2 text-sm">
            {d.history.map((h, i) => (
              <li key={i} className="rounded-xl border border-line p-2.5">
                <p className="font-semibold">{dateTimeLabel(h.at)}</p>
                <ul className="text-muted">
                  {Object.keys(h.after ?? {})
                    .filter((k) => JSON.stringify(h.before?.[k]) !== JSON.stringify(h.after?.[k]))
                    .map((k) => (
                      <li key={k}>
                        {FIELD_LABEL[k] ?? k}: {show(h.before?.[k], k, categories)} to {show(h.after?.[k], k, categories)}
                      </li>
                    ))}
                </ul>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}

function show(v: unknown, field: string, categories: Categories): string {
  if (v === null || v === undefined || v === "") return "none";
  if (field === "category") return labelFor(categories, String(v));
  if (field === "category_source")
    return { user: "you", rule: "built-in rules", model: "learning model", user_rule: "your rule" }[String(v)] ?? String(v);
  if (typeof v === "boolean") return v ? "yes" : "no";
  return String(v);
}
