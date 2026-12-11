/**
 * Shapes returned by the API, written from real responses (see src/test/fixtures).
 * Money is always integer cents. A model or metric that cannot run returns
 * `available: false` and an explanation instead of numbers.
 */

export type Unavailable = { available: false; explanation: string; reason?: string; needed?: string | null };
export type Maybe<T> = (T & { available: true }) | Unavailable;

export interface Disclaimed {
  disclaimer: string;
}

export interface MonthSummary {
  month: string;
  partial: boolean;
  days_with_data: number;
  income: number;
  income_by_category: Record<string, number>;
  refunds: number;
  spending: number;
  spending_by_group: Record<SpendingGroup, number>;
  fees: number;
  invested: number;
  moved_to_own_accounts: number;
  estimated_surplus: number;
  estimated_savings_rate_pct: number | null;
  balance_change: number;
  transactions: number;
}

export type SpendingGroup = "essential" | "obligation" | "discretionary" | "unclear" | "fees";
export const SPENDING_GROUPS: SpendingGroup[] = ["essential", "obligation", "discretionary", "unclear", "fees"];

export interface Income {
  months: string[];
  average_monthly: number;
  median_monthly: number;
  variation_coefficient: number | null;
  trend_pct: number | null;
  by_source: { category: string; label: string; total: number; share_pct: number | null }[];
  top_payers: { payer: string; total: number; payments: number }[];
  explanation: string;
}

export interface Spending {
  months: string[];
  average_monthly: number;
  daily_average: number;
  month_on_month_pct: number | null;
  by_group: { group: string; label: string; total: number; share_pct: number | null }[];
  by_category: { category: string; label: string; group: string; total: number; monthly_average: number; share_pct: number | null }[];
  top_merchants: { merchant: string; total: number; transactions: number }[];
  explanation: string;
}

export interface Health {
  months: string[];
  income_to_expense_ratio: number | null;
  estimated_savings_rate_pct: number | null;
  average_monthly_surplus: number;
  surplus_months: number;
  fixed_expense_ratio_pct: number | null;
  discretionary_ratio_pct: number | null;
  actually_moved_to_own_accounts: number;
  actually_invested: number;
  emergency_fund: { available: boolean; reason?: string };
  explanation: string;
}

export interface Overview extends Disclaimed {
  data_range: { first: string | null; last: string | null; transactions: number };
  income: Maybe<Income>;
  spending: Maybe<Spending>;
  health: Maybe<Health>;
  recent_months: MonthSummary[];
}

export interface Monthly extends Disclaimed {
  months: MonthSummary[];
  explanation: string;
}

export type SignalKind = "concern" | "watch" | "neutral" | "positive";

export interface Signal {
  id: string;
  title: string;
  kind: SignalKind;
  headline: string;
  explanation: string;
  evidence: Record<string, unknown>;
}

export interface Behaviour extends Disclaimed {
  available: boolean;
  months: string[];
  signals: Signal[];
  explanation: string;
}

export interface Compare extends Disclaimed {
  scope: string;
  scope_label: string;
  period_a: string[];
  period_b: string[];
  a_monthly_average: number;
  b_monthly_average: number;
  change: number;
  change_pct: number | null;
  by_category: { category: string; label: string; a_monthly: number; b_monthly: number; change: number; b_share_pct: number | null }[];
  top_merchant_changes: { merchant: string; a_monthly: number; b_monthly: number; change: number }[];
  explanation: string;
  note: string;
}

export interface CategoryTrends extends Disclaimed {
  months: string[];
  partial_months: string[];
  series: Record<string, number[]>;
  labels: Record<string, string>;
}

export interface Category {
  key: string;
  label: string;
  group: string;
  fixed: boolean;
}

export interface Categories {
  groups: Record<string, string>;
  categories: Category[];
}

export interface AnomalyTx {
  key: string;
  kind: "transaction";
  transaction_id: string;
  date: string;
  merchant: string;
  description: string;
  category: string;
  label: string;
  amount: number;
  detectors: ("robust_statistics" | "isolation_forest")[];
  reasons: string[];
  strength: "strong" | "moderate";
  explanation: string;
}

export interface MonthSpike {
  key: string;
  kind: "month_spike";
  method: string;
  month: string;
  category: string;
  label: string;
  amount: number;
  typical: number;
  ratio: number | null;
  explanation: string;
}

export interface Anomalies extends Disclaimed {
  available: boolean;
  window_days?: number;
  since?: string;
  transactions: AnomalyTx[];
  month_spikes: MonthSpike[];
  isolation_forest?: { used: boolean; reason?: string; payments_analysed?: number };
  explanation: string;
}

export interface RecurringItem {
  merchant: string;
  direction: "in" | "out";
  category: string;
  label: string;
  cadence: string;
  regularity: number;
  occurrences: number;
  first_seen: string;
  last_seen: string;
  next_expected: string | null;
  status: "active" | "stopped";
  usual_amount: number;
  amount_type: "fixed" | "variable";
  kind: "subscription_or_bill" | "habit" | "regular_income";
  monthly_cost: number;
  amount_change: { from: number; to: number; date: string } | null;
  explanation: string;
}

export interface Recurring extends Disclaimed {
  available: boolean;
  as_of: string | null;
  items: RecurringItem[];
  active_monthly_outgoing?: number;
  explanation: string;
}

export interface ForecastPoint {
  month: string;
  expected: number;
  low: number;
  high: number;
}

export interface ForecastSeries {
  method: string;
  method_name: string;
  beats_simple_baseline_by_pct: number | null;
  average_backtest_error: number;
  error_as_pct_of_typical_month: number;
  range_reliable: boolean;
  candidate_errors: Record<string, number>;
  forecast: ForecastPoint[];
}

export interface ForecastData {
  method: string;
  history_months: number;
  history_from: string;
  history_to: string;
  months: string[];
  income: ForecastSeries;
  spending: ForecastSeries;
  estimated_surplus: { method_name: string; range_reliable: boolean; forecast: ForecastPoint[] };
  explanation: string;
}
export type Forecast = Maybe<ForecastData> & Disclaimed;

export interface Cluster {
  id: number;
  name: string;
  months: string[];
  average_spending: number;
  average_income: number;
  shares_pct: Record<SpendingGroup, number>;
  description: string;
}

export type Clusters = Disclaimed &
  (
    | Unavailable
    | { available: true; found_clear_types: false; method: string; explanation: string }
    | {
        available: true;
        found_clear_types: true;
        method: string;
        k: number;
        silhouette: number;
        clusters: Cluster[];
        latest_month: string;
        latest_cluster: string;
        explanation: string;
      }
  );

export interface TrendItem {
  key: string;
  label: string;
  slope: number;
  p_value: number;
  r_squared: number;
  monthly_change_pct: number | null;
  direction: "rising" | "falling" | "no_clear_trend";
  verdict: "improving" | "deteriorating" | "steady";
  values: number[];
  months: string[];
  explanation: string;
}
export type Trends = Maybe<{ method: string; months: number; items: TrendItem[]; explanation: string }> & Disclaimed;

export interface ModelStatus extends Disclaimed {
  models: { name: string; method: string; have: number; need: number; unit: string; ready: boolean }[];
  classifier_last_run: {
    status: string;
    at: string;
    samples: number;
    applied: number;
    metrics: Record<string, unknown>;
    /** What started the run: the Learn button, an upload, corrections, or a deleted rule. */
    trigger: "manual" | "upload" | "correction" | "rule_removed";
  } | null;
  user_corrections: number;
  learns_automatically: boolean;
}

export interface CategoriseResult extends Disclaimed {
  available: boolean;
  status: string;
  accepted?: boolean;
  changed?: number;
  explanation: string;
}

export interface Transaction {
  id: string;
  posting_date: string;
  transaction_at: string | null;
  description: string;
  merchant: string | null;
  amount_cents: number;
  balance_cents: number | null;
  direction: string;
  tx_type: string;
  bank_category: string | null;
  category: string | null;
  category_source: "rule" | "model" | "user_rule" | "user" | null;
  category_confidence: number | null;
  rule_id: string | null;
  user_note: string | null;
  user_flag: "suspicious" | "unfamiliar" | null;
  is_fee: boolean;
  is_internal_transfer: boolean;
  needs_review: boolean;
  review_reasons: string[];
}

export interface TransactionPage {
  total: number;
  items: Transaction[];
}

export interface TransactionDetail {
  transaction: Transaction;
  original_description: string | null;
  best_source: string;
  sources: { import_id: string; filename: string; source_type: string; imported_at: string; row: number }[];
  history: { at: string; action: string; before: Record<string, unknown> | null; after: Record<string, unknown> | null }[];
}

export interface TransactionUpdate {
  category?: string;
  is_internal_transfer?: boolean;
  note?: string;
  flag?: "suspicious" | "unfamiliar" | "none";
  mark_reviewed?: boolean;
}

export interface ImportRecord {
  id: string;
  filename: string;
  source_type: string;
  status: string;
  period_start: string | null;
  period_end: string | null;
  rows_extracted: number;
  rows_inserted: number;
  rows_duplicate: number;
  rows_enriched: number;
  rows_skipped: number;
  rows_possible_duplicate: number;
  rows_needing_review: number;
  warnings: string[];
  error: string | null;
  created_at: string;
}

export interface ImportSummary {
  import_id: string;
  filename: string;
  source_type: string;
  period_start: string | null;
  period_end: string | null;
  rows_extracted: number;
  rows_inserted: number;
  rows_duplicate: number;
  rows_enriched: number;
  rows_skipped: number;
  rows_possible_duplicate: number;
  rows_needing_review: number;
  previously_imported_file: boolean;
  warnings: string[];
}

export interface AccountSummary {
  user_id: string;
  email: string | null;
  stored_rows: Record<string, number>;
  explanation: string;
}

export interface AuditPage {
  total: number;
  items: { id: number; at: string; entity: string; entity_id: string; action: string; before: unknown; after: unknown }[];
}

export type RuleAction = "category" | "own_account" | "not_own_account";

export interface Rule {
  id: string;
  action: RuleAction;
  category: string | null;
  category_label: string | null;
  match_type: "merchant" | "contains" | "regex";
  pattern: string;
  label: string;
  direction: "any" | "in" | "out";
  source: "user" | "imported";
  transactions: number;
  created_at: string | null;
  description: string;
}

export interface RuleRequest {
  action: RuleAction;
  category?: string;
  transaction_id?: string;
  pattern?: string;
  direction?: "any" | "in" | "out";
}

export interface RulePreview {
  would_change: number;
  description: string;
  examples: { id: string; date: string; description: string; amount_cents: number }[];
}

// ---- Analyst (Phase 6)

export interface AnalystStatus {
  configured: boolean;
  model: string | null;
  daily_allowance_used_pct: number;
  disclaimer: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string;
}

export interface AnalystMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  /** Rand amounts in the answer that no tool produced. Shown as a warning. */
  unchecked: string[];
  tools_used: string[];
  /** Charts drawn under the answer. Values are in cents and computed by the app, not by Claude. */
  charts: AnswerChart[];
  /** Goals this answer suggested; they wait for you to confirm them. */
  goals_saved: string[];
  created_at: string;
}

export interface AnswerChart {
  kind: "bar" | "line";
  title: string;
  x: string[];
  series: { name: string; values: (number | null)[] }[];
}

export interface Goal {
  id: string;
  text: string;
  /** False while the analyst's suggestion waits for you. Only confirmed goals guide answers. */
  confirmed: boolean;
  created_at: string;
}

export interface BriefingItem {
  kind: "stale" | "month" | "upcoming" | "change" | "unusual";
  title: string;
  text: string;
  link: string | null;
}

export interface Briefing extends Disclaimed {
  as_of: string | null;
  items: BriefingItem[];
}

export interface SearchResult {
  query: string;
  looks_like_question: boolean;
  matches: number;
  total_out: number;
  total_in: number;
  first_date: string | null;
  last_date: string | null;
  categories: { key: string; label: string }[];
  payees: { name: string; transactions: number; total_out: number; total_in: number; last_date: string | null }[];
  recent: { id: string; date: string; merchant: string; amount_cents: number; category: string; label: string }[];
}

export interface ConversationDetail {
  id: string;
  title: string;
  messages: AnalystMessage[];
  disclaimer: string;
}

export interface AskResult {
  conversation_id: string;
  title: string;
  message: AnalystMessage;
  disclaimer: string;
}

export interface Balances extends Disclaimed {
  accounts: { account: string; balance: number; as_of: string; month_end: { month: string; balance: number }[] }[];
}
