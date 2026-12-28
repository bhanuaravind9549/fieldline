export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (response.status === 401 && typeof window !== "undefined" && !path.startsWith("/v1/login")) {
    window.location.href = "/login";
    throw new Error("Sign in required");
  }
  if (!response.ok) {
    if (response.status >= 500) {
      throw new Error("Fieldline API is not running. Start it on port 8000, then sign in again.");
    }
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return response.json() as Promise<T>;
}

export type TraceFact = { label: string; value: string };

export type TraceEvent = {
  ts: string;
  agent: string;
  kind: string;
  title: string;
  facts: TraceFact[];
};

export type ProposedWrite = {
  tool: string;
  summary: string;
};

export type Driver = { label: string; pct: number };

export type OrderLine = {
  sku: string;
  name: string;
  category: string;
  program: "fresh" | "hot";
  price_cents: number;
  unit_cost: number;
  min_display: number;
  forecast: number;
  low: number;
  high: number;
  model_qty: number;
  suggested: number;
  target: number;
  habit_qty: number | null;
  on_hand: number;
  usable_carryover: number;
  expiring_today: number;
  inbound: number;
  confidence: "high" | "medium" | "low";
  training_days: number;
  drivers: Driver[];
  reasons: string[];
  flags: string[];
  policy_refs: string[];
  history: number[];
  history_days?: string[];
  daypart_mix: Record<string, number>;
  batches?: Record<string, number>;
};

export type Markdown = { sku: string; name: string; units: number; pct: number; at: string; recovered_usd: number };

export type Anomaly = {
  sku: string;
  name: string;
  program?: "fresh" | "hot";
  recent_rate_pct: number;
  baseline_rate_pct: number;
  units_wasted: number;
  waste_usd: number;
};

export type Impact = {
  label: string;
  amount_usd: number;
  annual_usd: number;
  waste_reduction_pct: number;
  habit_waste_usd: number;
  model_waste_usd: number;
  habit_lost_usd: number;
  model_lost_usd: number;
  markdown_recovery_usd: number;
  basis: string;
};

export type Totals = {
  order_units: number;
  order_cost_usd: number;
  habit_units: number;
  cook_units: number;
  expected_sales_usd: number;
};

export type Proposal = {
  decision: string;
  for_date: string;
  summary: string;
  context: { high_f: number | null; rain: boolean | null; event: string | null; promos: string[]; headline?: string };
  lines: OrderLine[];
  markdowns: Markdown[];
  anomalies: Anomaly[];
  totals: Totals;
  impact: Impact;
  citations: { doc: string; section: string }[];
  writes: ProposedWrite[];
  needs_human: boolean;
  critic_status: "pass" | "pass_with_flags" | "abstain";
  critic_notes: string[];
};

export type Execution = {
  orders: { number: string; units: number; cost_usd: number }[];
  tasks: { number: string; title: string }[];
  tickets: { number: string; title: string }[];
  outbox: { recipient: string; subject: string }[];
  inventory: { sku: string; name: string; on_hand: number; inbound: number }[];
  overrides: { sku: string; name: string; from: number; to: number }[];
};

export type Store = {
  id: string;
  code: string;
  name: string;
  kind: string;
  franchisee: string;
  manager_email: string;
  profile: string;
};

export type CaseSummary = {
  id: string;
  number: string;
  status: string;
  title: string;
  for_date: string;
  store: Store;
  correlation_id: string | null;
  actor: string;
  totals: Totals | null;
  impact_usd: number | null;
  created_at: string;
  updated_at: string;
};

export type Case = CaseSummary & {
  trace: TraceEvent[];
  proposal: Proposal | null;
  execution: Execution | null;
};

export type Backtest = {
  window_days: number;
  habit_waste_usd: number;
  model_waste_usd: number;
  habit_lost_usd: number;
  model_lost_usd: number;
  weekly_savings_usd: number;
  annual_savings_usd: number;
  waste_reduction_pct: number;
};

export type BacktestDetail = Backtest & {
  per_sku: {
    sku: string;
    name: string;
    program: string;
    habit_waste_usd: number;
    model_waste_usd: number;
    habit_lost_usd: number;
    model_lost_usd: number;
    habit_error_pct: number;
    model_error_pct: number;
  }[];
  daily: { day: string; habit_waste_usd: number; model_waste_usd: number }[];
};

export type StoreSummary = Store & {
  tomorrow: { date: string; high_f: number | null; rain: boolean | null; event: string | null };
  last_28_days: { sales_usd: number; waste_usd: number; waste_rate_pct: number; stockout_days: number };
  backtest: Backtest;
  anomalies: Anomaly[];
  order: CaseSummary | null;
};

export type StoreDetail = StoreSummary & { backtest_detail: BacktestDetail };

export type User = { id: string; email: string; name: string; title: string };

export const WRITE_LABELS: Record<string, string> = {
  submit_fresh_order: "Submit commissary order",
  publish_cook_plan: "Publish cook plan",
  schedule_markdown: "Schedule markdown",
  create_ticket: "Open waste review",
  send_notice: "Send notice",
};

export const AGENT_LABELS: Record<string, string> = {
  supervisor: "Supervisor",
  forecast: "Forecast",
  catalog: "Catalog",
  knowledge: "Knowledge",
  policy: "Policy",
  action: "Action",
  critic: "Critic",
};

export async function startOrder(storeCode: string): Promise<Case> {
  const created = await api<Case>("/v1/cases", { method: "POST", body: JSON.stringify({ store_code: storeCode }) });
  if (created.status === "draft") {
    return api<Case>(`/v1/cases/${created.id}/run`, { method: "POST" });
  }
  return created;
}
