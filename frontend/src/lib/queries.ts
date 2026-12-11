/** Data hooks. Each wraps one API call; changes invalidate whatever they affect. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post, qs } from "./api";
import type {
  AccountSummary,
  AnalystStatus,
  Balances,
  Briefing,
  Goal,
  SearchResult,
  AskResult,
  Anomalies,
  AuditPage,
  Behaviour,
  Categories,
  CategoriseResult,
  CategoryTrends,
  Clusters,
  Compare,
  ConversationDetail,
  ConversationSummary,
  Forecast,
  ImportRecord,
  ImportSummary,
  ModelStatus,
  Monthly,
  Overview,
  Recurring,
  Rule,
  RulePreview,
  RuleRequest,
  Transaction,
  TransactionDetail,
  TransactionPage,
  TransactionUpdate,
  Trends,
} from "./types";

export const useOverview = () => useQuery({ queryKey: ["overview"], queryFn: () => get<Overview>("/analytics/overview") });
export const useMonthly = () => useQuery({ queryKey: ["monthly"], queryFn: () => get<Monthly>("/analytics/monthly") });
export const useCategories = () =>
  useQuery({ queryKey: ["categories"], queryFn: () => get<Categories>("/analytics/categories"), staleTime: Infinity });
export const useBehaviour = () => useQuery({ queryKey: ["behaviour"], queryFn: () => get<Behaviour>("/analytics/behaviour") });
export const useCategoryTrends = (months = 12) =>
  useQuery({ queryKey: ["category-trends", months], queryFn: () => get<CategoryTrends>(`/analytics/trends${qs({ months })}`) });

export const useCompare = (a: string, b: string, scope: string) =>
  useQuery({
    queryKey: ["compare", a, b, scope],
    queryFn: () => get<Compare>(`/analytics/compare${qs({ a, b, scope: scope === "all" ? undefined : scope })}`),
    enabled: Boolean(a && b),
  });

export const useAnomalies = (days: number) =>
  useQuery({ queryKey: ["anomalies", days], queryFn: () => get<Anomalies>(`/ml/anomalies${qs({ days })}`) });
export const useRecurring = () => useQuery({ queryKey: ["recurring"], queryFn: () => get<Recurring>("/ml/recurring") });
export const useForecast = (horizon = 3) =>
  useQuery({ queryKey: ["forecast", horizon], queryFn: () => get<Forecast>(`/ml/forecast${qs({ horizon })}`) });
export const useClusters = () => useQuery({ queryKey: ["clusters"], queryFn: () => get<Clusters>("/ml/clusters") });
export const useTrends = () => useQuery({ queryKey: ["trends"], queryFn: () => get<Trends>("/ml/trends") });
export const useModelStatus = () => useQuery({ queryKey: ["ml-status"], queryFn: () => get<ModelStatus>("/ml/status") });

export interface TransactionFilters {
  q?: string;
  category?: string;
  direction?: "in" | "out" | "";
  date_from?: string;
  date_to?: string;
  needs_review?: boolean;
  flagged?: boolean;
  category_source?: "rule" | "model" | "user_rule" | "user" | "";
}

export const PAGE_SIZE = 50;

export const useTransactions = (filters: TransactionFilters, page: number) =>
  useQuery({
    queryKey: ["transactions", filters, page],
    queryFn: () => get<TransactionPage>(`/transactions${qs({ ...filters, limit: PAGE_SIZE, offset: page * PAGE_SIZE })}`),
    placeholderData: keepPreviousData,
  });

export const useTransaction = (id: string | null) =>
  useQuery({
    queryKey: ["transaction", id],
    queryFn: () => get<TransactionDetail>(`/transactions/${id}`),
    enabled: Boolean(id),
  });

export const useImports = () => useQuery({ queryKey: ["imports"], queryFn: () => get<ImportRecord[]>("/imports") });
export const useAccount = () => useQuery({ queryKey: ["account"], queryFn: () => get<AccountSummary>("/account") });
export const useAudit = (offset = 0) =>
  useQuery({ queryKey: ["audit", offset], queryFn: () => get<AuditPage>(`/account/audit${qs({ limit: 50, offset })}`) });

/** Everything computed from transactions: refetch after data changes. */
const DERIVED = ["rules", "overview", "monthly", "behaviour", "category-trends", "compare", "anomalies", "recurring", "forecast", "clusters", "trends", "ml-status", "transactions", "account", "audit", "briefing", "search", "balances"];

function useInvalidateAll() {
  const client = useQueryClient();
  return () => Promise.all(DERIVED.map((key) => client.invalidateQueries({ queryKey: [key] })));
}

export function useUpdateTransaction() {
  const client = useQueryClient();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TransactionUpdate }) =>
      patch<Partial<Transaction> & { id: string }>(`/transactions/${id}`, body),
    onSuccess: async (_data, { id }) => {
      await client.invalidateQueries({ queryKey: ["transaction", id] });
      await invalidate();
    },
  });
}

export function useUpload() {
  const client = useQueryClient();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return post<ImportSummary>("/imports", form);
    },
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: ["imports"] });
      await invalidate();
    },
  });
}

export function useAnomalyFeedback() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ key, action }: { key: string; action: "dismiss" | "confirm" | "reset" }) =>
      action === "reset"
        ? del(`/ml/anomalies/${encodeURIComponent(key)}/feedback`)
        : post(`/ml/anomalies/${encodeURIComponent(key)}/${action}`),
    onSuccess: () => Promise.all(["anomalies", "audit"].map((k) => client.invalidateQueries({ queryKey: [k] }))),
  });
}

export function useCategorise() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: () => post<CategoriseResult>("/ml/categorise"),
    onSuccess: () => invalidate(),
  });
}

export function useDeleteAll() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (confirm: string) => del<{ deleted: Record<string, number>; explanation: string }>("/account", { confirm }),
    onSuccess: () => client.invalidateQueries(),
  });
}

export const useRules = () =>
  useQuery({ queryKey: ["rules"], queryFn: () => get<{ rules: Rule[]; explanation: string }>("/rules") });

/** What a rule would change, before saving it. */
export const useRulePreview = (body: RuleRequest | null) =>
  useQuery({
    queryKey: ["rule-preview", body],
    queryFn: () => post<RulePreview>("/rules/preview", body),
    enabled: body !== null,
    staleTime: 0,
  });

export function useCreateRule() {
  const client = useQueryClient();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (body: RuleRequest) => post<{ rule: Rule; changed: number }>("/rules", body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["transaction"] });
      await invalidate();
    },
  });
}

export function useDeleteRule() {
  const client = useQueryClient();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (id: string) => del<{ deleted: string; changed: number }>(`/rules/${id}`),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["transaction"] });
      await invalidate();
    },
  });
}

// ---- Analyst

export const useAnalystStatus = () =>
  useQuery({ queryKey: ["analyst-status"], queryFn: () => get<AnalystStatus>("/analyst/status") });
export const useConversations = () =>
  useQuery({
    queryKey: ["conversations"],
    queryFn: () => get<{ conversations: ConversationSummary[] }>("/analyst/conversations"),
  });
export const useConversation = (id: string | null) =>
  useQuery({
    queryKey: ["conversation", id],
    queryFn: () => get<ConversationDetail>(`/analyst/conversations/${encodeURIComponent(id!)}`),
    enabled: Boolean(id),
  });

export function useAsk() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { question: string; conversation_id?: string | null }) =>
      post<AskResult>("/analyst/ask", { question: body.question, conversation_id: body.conversation_id ?? undefined }),
    onSuccess: async (result) => {
      const id = result.conversation_id;
      await Promise.all([
        // Fetch the conversation now, so a new one shows straight away instead of loading again.
        client.fetchQuery({
          queryKey: ["conversation", id],
          queryFn: () => get<ConversationDetail>(`/analyst/conversations/${encodeURIComponent(id)}`),
          staleTime: 0,
        }),
        client.invalidateQueries({ queryKey: ["conversations"] }),
        client.invalidateQueries({ queryKey: ["analyst-status"] }),
      ]);
    },
  });
}

export function useDeleteConversation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => del<{ deleted: string }>(`/analyst/conversations/${encodeURIComponent(id)}`),
    onSuccess: () => Promise.all(["conversations", "audit", "account"].map((k) => client.invalidateQueries({ queryKey: [k] }))),
  });
}

export const useGoals = () => useQuery({ queryKey: ["goals"], queryFn: () => get<{ goals: Goal[] }>("/analyst/goals") });

export function useDeleteGoal() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => del<{ deleted: string }>(`/analyst/goals/${encodeURIComponent(id)}`),
    onSuccess: () => Promise.all(["goals", "audit", "account"].map((k) => client.invalidateQueries({ queryKey: [k] }))),
  });
}

export function useConfirmGoal() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => post<{ confirmed: string }>(`/analyst/goals/${encodeURIComponent(id)}/confirm`, {}),
    onSuccess: () => Promise.all(["goals", "audit"].map((k) => client.invalidateQueries({ queryKey: [k] }))),
  });
}

export const useBriefing = () => useQuery({ queryKey: ["briefing"], queryFn: () => get<Briefing>("/analytics/briefing") });

export const useSearch = (q: string) =>
  useQuery({
    queryKey: ["search", q],
    queryFn: () => post<SearchResult>("/search", { q }), // POST keeps names out of URLs and logs
    enabled: q.length >= 2,
  });

export const useBalances = () => useQuery({ queryKey: ["balances"], queryFn: () => get<Balances>("/analytics/balances") });
