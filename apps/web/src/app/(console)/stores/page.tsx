"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { StatusPill } from "@/components/StatusPill";
import { ErrorBlock, Kpi, LoadingBlock, PageHeader } from "@/components/ui";
import { api, startOrder, type StoreSummary } from "@/lib/api";
import { formatDay, formatMoney, weatherLabel } from "@/lib/format";

export default function StoresPage() {
  const router = useRouter();
  const [stores, setStores] = useState<StoreSummary[] | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<string | null>(null);

  useEffect(() => {
    api<StoreSummary[]>("/v1/stores")
      .then(setStores)
      .catch((err) => setError(err.message));
  }, []);

  async function build(code: string) {
    setPending(code);
    setError("");
    try {
      const order = await startOrder(code);
      router.push(`/cases/${order.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to build the order");
      setPending(null);
    }
  }

  if (!stores) {
    return error ? <ErrorBlock message={error} /> : <LoadingBlock label="Loading stores and backtests…" />;
  }

  const sales = stores.reduce((sum, s) => sum + s.last_28_days.sales_usd, 0);
  const waste = stores.reduce((sum, s) => sum + s.last_28_days.waste_usd, 0);
  const annual = stores.reduce((sum, s) => sum + s.backtest.annual_savings_usd, 0);
  const tomorrow = stores[0]?.tomorrow.date;

  return (
    <div>
      <PageHeader eyebrow="Franchise network · North Texas" title={tomorrow ? `Orders for ${formatDay(tomorrow, true)}` : "Today"}>
        <p className="max-w-md text-right text-sm text-mute">
          Fresh orders are due to the commissary by 11:00 AM. Each store&apos;s draft is forecast from its own sales,
          tomorrow&apos;s weather and local events. Nothing is submitted until you approve.
        </p>
      </PageHeader>

      <section className="mt-8 grid gap-3 md:grid-cols-3">
        <Kpi label="Fresh + hot food sales · 28 days" value={formatMoney(sales)} sub={`${stores.length} stores`} />
        <Kpi label="Thrown away at cost · 28 days" value={formatMoney(waste)} sub="Current ordering habit" tone="accent" />
        <Kpi
          label="Projected savings with Fieldline"
          value={`${formatMoney(annual)} / yr`}
          sub="Less waste and fewer sell-outs · backtest on simulated demand"
          tone="blue"
        />
      </section>

      {error ? <ErrorBlock message={error} /> : null}

      <section className="mt-8 grid gap-4 xl:grid-cols-3">
        {stores.map((store) => (
          <article key={store.code} className="flex flex-col rounded-xl border border-line bg-panel shadow-sm">
            <div className="border-b border-line px-5 py-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-mono text-xs text-accent">Store {store.code}</p>
                  <h2 className="mt-0.5 text-lg text-ink">{store.name}</h2>
                  <p className="text-xs text-mute">{store.kind}</p>
                </div>
                {store.order ? <StatusPill value={store.order.status} /> : <StatusPill value="draft" />}
              </div>
              <p className="mt-3 text-xs text-mute">{store.franchisee}</p>
            </div>

            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4 text-sm">
              <Fact label="Tomorrow" value={weatherLabel(store.tomorrow.high_f, store.tomorrow.rain)} />
              <Fact label="Local event" value={store.tomorrow.event?.split(" · ")[0] ?? "None"} />
              <Fact label="Waste rate · 28d" value={`${store.last_28_days.waste_rate_pct}% of units`} />
              <Fact label="Sell-out days · 28d" value={`${store.last_28_days.stockout_days} item-days`} />
              <Fact label="Savings / week" value={formatMoney(store.backtest.weekly_savings_usd)} strong />
              <Fact label="Waste cut" value={`${store.backtest.waste_reduction_pct}% at cost`} />
            </dl>

            {store.anomalies.length ? (
              <div className="mx-5 mb-4 rounded-md border border-accent/20 bg-accent/5 px-3 py-2 text-xs text-accent">
                Waste spike: {store.anomalies.map((a) => `${a.name} ${a.recent_rate_pct}% this week (normally ${a.baseline_rate_pct}%)`).join("; ")}
              </div>
            ) : null}

            <div className="mt-auto flex items-center justify-between gap-3 border-t border-line px-5 py-3">
              <Link href={`/stores/${store.code}`} className="text-xs text-blue hover:underline">
                Forecast accuracy →
              </Link>
              {store.order && store.order.status !== "draft" ? (
                <Link
                  href={`/cases/${store.order.id}`}
                  className="rounded-md border border-accent px-3 py-1.5 text-sm font-medium text-accent hover:bg-accent/5"
                >
                  {store.order.status === "submitted" ? "View submitted order" : "Review order"}
                </Link>
              ) : (
                <button
                  onClick={() => build(store.code)}
                  disabled={pending !== null}
                  className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white disabled:opacity-60"
                >
                  {pending === store.code ? "Agents drafting…" : "Draft tomorrow's order"}
                </button>
              )}
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}

function Fact({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div>
      <dt className="font-mono text-[10px] uppercase tracking-[0.14em] text-mute">{label}</dt>
      <dd className={`mt-0.5 ${strong ? "font-semibold text-blue" : "text-ink"}`}>{value}</dd>
    </div>
  );
}
