"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { StatusPill } from "@/components/StatusPill";
import { Card, ErrorBlock, Kpi, LoadingBlock, RecordLink, Sparkline } from "@/components/ui";
import { AGENT_LABELS, WRITE_LABELS, api, type Case, type OrderLine, type Proposal, type TraceEvent } from "@/lib/api";
import { formatDay, formatMoney, formatTime, weatherLabel } from "@/lib/format";

const DAYPARTS = [
  { key: "morning", label: "Breakfast", time: "cook 6:00 AM" },
  { key: "midday", label: "Lunch", time: "cook 11:00 AM" },
  { key: "evening", label: "Evening", time: "cook 4:30 PM" },
];

function splitBatches(total: number, mix: Record<string, number>) {
  const parts = Object.entries(mix).filter(([, share]) => share > 0);
  const floors: Record<string, number> = {};
  const rema: [string, number][] = [];
  for (const [key, share] of parts) {
    floors[key] = Math.floor(total * share);
    rema.push([key, total * share - floors[key]]);
  }
  let left = total - Object.values(floors).reduce((a, b) => a + b, 0);
  rema.sort((a, b) => b[1] - a[1]);
  for (const [key] of rema) {
    if (left <= 0) break;
    floors[key] += 1;
    left -= 1;
  }
  return floors;
}

export default function OrderReviewPage() {
  const params = useParams<{ id: string }>();
  const [item, setItem] = useState<Case | null>(null);
  const [edits, setEdits] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  const load = useCallback(async () => {
    setItem(await api<Case>(`/v1/cases/${params.id}`));
  }, [params.id]);

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, [load]);

  const proposal = item?.proposal ?? null;
  const editable = item?.status === "awaiting_approval";

  const qty = useCallback(
    (line: OrderLine) => (edits[line.sku] !== undefined ? edits[line.sku] : line.suggested),
    [edits],
  );

  const changed = useMemo(
    () => (proposal ? proposal.lines.filter((l) => edits[l.sku] !== undefined && edits[l.sku] !== l.suggested) : []),
    [edits, proposal],
  );

  async function approve() {
    if (!proposal) return;
    setPending(true);
    setError("");
    const quantities = Object.fromEntries(changed.map((l) => [l.sku, edits[l.sku]]));
    try {
      setItem(await api<Case>(`/v1/cases/${params.id}/approve`, { method: "POST", body: JSON.stringify({ quantities }) }));
      setEdits({});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setPending(false);
    }
  }

  async function rerun() {
    setPending(true);
    setError("");
    try {
      setItem(await api<Case>(`/v1/cases/${params.id}/run`, { method: "POST" }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Run failed");
    } finally {
      setPending(false);
    }
  }

  if (!item) return error ? <ErrorBlock message={error} /> : <LoadingBlock label="Loading order review…" />;

  if (!proposal) {
    return (
      <div>
        <Header item={item} />
        <Card title="Draft not built yet">
          <p className="text-sm text-mute">The agents have not run for this order.</p>
          <button onClick={rerun} disabled={pending} className="mt-4 rounded-md bg-accent px-4 py-2 text-sm text-white disabled:opacity-60">
            {pending ? "Agents drafting…" : "Run agents"}
          </button>
        </Card>
      </div>
    );
  }

  const fresh = proposal.lines.filter((l) => l.program === "fresh");
  const hot = proposal.lines.filter((l) => l.program === "hot");
  const orderUnits = fresh.reduce((sum, l) => sum + qty(l), 0);
  const orderCost = fresh.reduce((sum, l) => sum + (qty(l) * l.unit_cost) / 100, 0);
  const cookUnits = hot.reduce((sum, l) => sum + qty(l), 0);
  const flagged = proposal.lines.filter((l) => l.flags.length);

  return (
    <div>
      <Header item={item}>
        {editable ? (
          <div className="text-right">
            <button
              onClick={approve}
              disabled={pending}
              className="rounded-md bg-accent px-5 py-2.5 text-sm font-medium text-white shadow-sm disabled:opacity-60"
            >
              {pending ? "Submitting…" : `Approve and submit order${changed.length ? ` · ${changed.length} edit${changed.length > 1 ? "s" : ""}` : ""}`}
            </button>
            <p className="mt-1.5 text-[11px] text-mute">Sends the PO, publishes the cook plan, schedules markdowns</p>
          </div>
        ) : null}
      </Header>

      {error ? <ErrorBlock message={error} /> : null}

      <section className="mt-6 grid gap-3 md:grid-cols-4">
        <Kpi
          label="Fresh order"
          value={`${orderUnits} units`}
          sub={`${formatMoney(orderCost, true)} at cost · habit ${proposal.totals.habit_units} units`}
        />
        <Kpi label="Hot food to cook" value={`${cookUnits} units`} sub="3 batches, 4-hour hold" />
        <Kpi label="Expected sales tomorrow" value={formatMoney(proposal.totals.expected_sales_usd)} sub="Fresh + hot food" />
        <Kpi
          label="Projected savings"
          value={`${formatMoney(proposal.impact.amount_usd)} / wk`}
          sub={`${formatMoney(proposal.impact.annual_usd)} a year for this store`}
          tone="blue"
        />
      </section>

      <section className="mt-6 rounded-xl border border-line bg-panel p-5 shadow-sm">
        <div className="flex flex-wrap gap-2">
          <Chip label={weatherLabel(proposal.context.high_f, proposal.context.rain)} />
          {proposal.context.event ? <Chip label={proposal.context.event} tone="accent" /> : null}
          {proposal.context.promos.map((p) => (
            <Chip key={p} label={p} tone="blue" />
          ))}
        </div>
        <p className="mt-3 max-w-4xl text-[15px] leading-7 text-ink">{proposal.summary}</p>
        {flagged.length || proposal.critic_status === "abstain" ? (
          <div className="mt-4 rounded-md border border-warn/30 bg-warn/5 px-4 py-3 text-sm text-warn">
            <p className="font-medium">Critic: {proposal.critic_notes[0]}</p>
            {flagged.map((l) => (
              <p key={l.sku} className="mt-1 text-[13px]">
                {l.name}: {l.flags.join(" ")}
              </p>
            ))}
          </div>
        ) : null}
      </section>

      <div className="mt-6 space-y-6">
        <Card title="Fresh order · DFW Fresh Commissary" aside={<span className="text-xs text-mute">Delivers before 5:00 AM {formatDay(proposal.for_date)}</span>}>
          <div className="-mx-5 overflow-x-auto">
            <table className="data-table w-full min-w-[1040px] text-left text-sm">
              <thead className="border-y border-line bg-canvas font-mono text-[10px] uppercase tracking-[0.14em] text-mute">
                <tr>
                  <th>Item</th>
                  <th>
                    Last 14 days<span className="sub">units sold · hover</span>
                  </th>
                  <th title="Expected units, with the range demand lands in 8 days out of 10">
                    Forecast<span className="sub">80% range</span>
                  </th>
                  <th>
                    On hand<span className="sub">good tomorrow</span>
                  </th>
                  <th>
                    Habit<span className="sub">same as last wk</span>
                  </th>
                  <th>
                    Order<span className="sub">units</span>
                  </th>
                  <th className="w-[32%]">Why</th>
                </tr>
              </thead>
              <tbody>
                {fresh.map((line) => (
                  <tr key={line.sku} className={`border-b border-line align-top ${line.flags.length ? "bg-warn/5" : ""}`}>
                    <td className="px-5 py-3">
                      <p className="text-ink">{line.name}</p>
                      <p className="font-mono text-[11px] text-mute">
                        {line.sku} · sells {formatMoney(line.price_cents / 100, true)} · costs {formatMoney(line.unit_cost / 100, true)} · min display {line.min_display}
                      </p>
                    </td>
                    <td className="py-3">
                      <Sparkline values={line.history} days={line.history_days} />
                    </td>
                    <td className="py-3">
                      <p className="font-medium text-ink">{line.forecast.toFixed(0)}</p>
                      <p className="font-mono text-[11px] text-mute">
                        {line.low.toFixed(0)}–{line.high.toFixed(0)}
                      </p>
                    </td>
                    <td className="py-3">
                      <p>{line.usable_carryover} usable</p>
                      {line.expiring_today ? <p className="text-[11px] text-accent">{line.expiring_today} expire today</p> : null}
                    </td>
                    <td className="py-3 text-mute">{line.habit_qty ?? "—"}</td>
                    <td className="py-3">
                      <QtyInput line={line} value={qty(line)} editable={editable} onChange={(v) => setEdits((e) => ({ ...e, [line.sku]: v }))} />
                    </td>
                    <td className="py-3 pr-5">
                      <Reasons line={line} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Hot food cook plan" aside={<span className="text-xs text-mute">Cook by daypart · discard after 4 hours</span>}>
          <div className="-mx-5 overflow-x-auto">
            <table className="data-table w-full min-w-[1040px] text-left text-sm">
              <thead className="border-y border-line bg-canvas font-mono text-[10px] uppercase tracking-[0.14em] text-mute">
                <tr>
                  <th>Item</th>
                  <th title="Expected units, with the range demand lands in 8 days out of 10">
                    Forecast<span className="sub">80% range</span>
                  </th>
                  <th>
                    Habit<span className="sub">same as last wk</span>
                  </th>
                  <th>
                    Cook<span className="sub">total units</span>
                  </th>
                  {DAYPARTS.map((d) => (
                    <th key={d.key}>
                      {d.label}
                      <span className="sub">{d.time}</span>
                    </th>
                  ))}
                  <th className="w-[30%]">Why</th>
                </tr>
              </thead>
              <tbody>
                {hot.map((line) => {
                  const batches = splitBatches(qty(line), line.daypart_mix);
                  return (
                    <tr key={line.sku} className="border-b border-line align-top">
                      <td className="px-5 py-3">
                        <p className="text-ink">{line.name}</p>
                        <p className="font-mono text-[11px] text-mute">
                          {line.sku} · sells {formatMoney(line.price_cents / 100, true)} · costs {formatMoney(line.unit_cost / 100, true)}
                        </p>
                      </td>
                      <td className="py-3">
                        <p className="font-medium text-ink">{line.forecast.toFixed(0)}</p>
                        <p className="font-mono text-[11px] text-mute">
                          {line.low.toFixed(0)}–{line.high.toFixed(0)}
                        </p>
                      </td>
                      <td className="py-3 text-mute">{line.habit_qty ?? "—"}</td>
                      <td className="py-3">
                        <QtyInput line={line} value={qty(line)} editable={editable} onChange={(v) => setEdits((e) => ({ ...e, [line.sku]: v }))} />
                      </td>
                      {DAYPARTS.map((d) => (
                        <td key={d.key} className="py-3 font-mono text-[13px]">
                          {batches[d.key] ?? "—"}
                        </td>
                      ))}
                      <td className="py-3 pr-5">
                        <Reasons line={line} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>

        <div className="grid gap-6 xl:grid-cols-2">
          <div className="space-y-6">
            <Card title="Tonight's markdowns">
              {proposal.markdowns.length === 0 ? (
                <p className="text-sm text-mute">Nothing expires today.</p>
              ) : (
                <ul className="space-y-2">
                  {proposal.markdowns.map((m) => (
                    <li key={m.sku} className="flex items-baseline justify-between gap-4 rounded-md bg-canvas px-3 py-2 text-sm">
                      <span>
                        {m.units} × {m.name} <span className="text-accent">{m.pct}% off at 6 PM</span>
                      </span>
                      <span className="whitespace-nowrap text-xs text-mute">recovers ~{formatMoney(m.recovered_usd, true)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card title="Waste reviews">
              {proposal.anomalies.length === 0 ? (
                <p className="text-sm text-mute">No item is wasting more than usual this week.</p>
              ) : (
                proposal.anomalies.map((a) => (
                  <div key={a.sku} className="rounded-md border border-accent/20 bg-accent/5 px-3 py-2 text-sm">
                    <p className="font-medium text-accent">{a.name}</p>
                    <p className="mt-1 text-ink">
                      {a.units_wasted} units ({formatMoney(a.waste_usd, true)} at cost) thrown away in the last 7 days. That&apos;s{" "}
                      {a.recent_rate_pct}% of what was {a.program === "hot" ? "cooked" : "ordered"}, against {a.baseline_rate_pct}%
                      over the four weeks before.
                    </p>
                    <p className="mt-1 text-[13px] text-mute">
                      Approving logs this on Waste reviews as a follow-up, so someone checks the cause and closes it out.
                    </p>
                  </div>
                ))
              )}
            </Card>
          </div>

          {item.status === "submitted" && item.execution ? (
            <Card title="Records created on approval">
              <div className="space-y-2">
                {item.execution.orders.map((o) => (
                  <RecordLink key={o.number} k="Purchase order" v={`${o.number} · ${o.units} units · ${formatMoney(o.cost_usd, true)}`} href="/orders" />
                ))}
                {item.execution.tasks.map((t) => (
                  <RecordLink key={t.number} k="Store task" v={`${t.number} · ${t.title}`} href="/jobs" />
                ))}
                {item.execution.tickets.map((t) => (
                  <RecordLink key={t.number} k="Waste review" v={`${t.number} · ${t.title}`} href="/tickets" />
                ))}
                {item.execution.outbox.map((m) => (
                  <RecordLink key={m.subject} k="Notice" v={m.subject} href="/outbox" />
                ))}
                {item.execution.overrides.map((o) => (
                  <RecordLink key={o.sku} k="Manager edit" v={`${o.name}: ${o.from} → ${o.to}`} href="/audit" />
                ))}
              </div>
              <p className="mt-4 font-mono text-[10px] uppercase tracking-[0.14em] text-mute">Inbound for tomorrow</p>
              <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                {item.execution.inventory.map((row) => (
                  <p key={row.sku} className="flex justify-between gap-2">
                    <span className="truncate text-mute">{row.name}</span>
                    <span className="font-mono">+{row.inbound}</span>
                  </p>
                ))}
              </div>
            </Card>
          ) : (
            <Card title="What approval will do">
              {proposal.writes.length === 0 ? (
                <p className="text-sm text-warn">The critic suppressed all writes. Nothing can be submitted.</p>
              ) : (
                <ul className="space-y-2">
                  {proposal.writes.map((w) => (
                    <li key={w.tool + w.summary} className="rounded-md border border-line bg-canvas px-3 py-2">
                      <p className="text-xs font-medium text-accent">{WRITE_LABELS[w.tool] || w.tool}</p>
                      <p className="mt-0.5 text-sm">{w.summary}</p>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-xs text-mute">Each write runs in one transaction with an audit row. If any write fails, none are kept.</p>
            </Card>
          )}
        </div>

        <ImpactCard proposal={proposal} />

        <div className="grid gap-6 xl:grid-cols-[1.4fr_0.6fr]">
          <Card title="What the agents did" aside={item.correlation_id ? <span className="font-mono text-[10px] text-mute">run {item.correlation_id.slice(0, 8)}</span> : null}>
            <ol className="space-y-4">
              {item.trace.map((event, index) => (
                <TraceRow key={`${event.ts}-${index}`} event={event} />
              ))}
            </ol>
          </Card>
          <Card title="Cited procedures">
            <ul className="space-y-2 text-sm">
              {proposal.citations.map((c) => (
                <li key={c.doc + c.section}>
                  <p className="text-ink">{c.section}</p>
                  <p className="font-mono text-[11px] text-mute">{c.doc.replace(".md", "")}</p>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Header({ item, children }: { item: Case; children?: React.ReactNode }) {
  return (
    <>
      <Link href="/stores" className="font-mono text-[11px] uppercase tracking-[0.16em] text-blue">
        ← Today
      </Link>
      <header className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs text-accent">
            {item.number} · store {item.store.code}
          </p>
          <h1 className="mt-1 text-3xl tracking-tight text-ink">
            {item.store.name} · {formatDay(item.for_date, true)}
          </h1>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <StatusPill value={item.status} />
            {item.proposal ? <StatusPill value={item.proposal.critic_status} /> : null}
            <span className="text-xs text-mute">{item.store.franchisee}</span>
          </div>
        </div>
        {children}
      </header>
    </>
  );
}

function QtyInput({
  line,
  value,
  editable,
  onChange,
}: {
  line: OrderLine;
  value: number;
  editable: boolean;
  onChange: (value: number) => void;
}) {
  const edited = value !== line.suggested;
  if (!editable) return <span className="text-base font-semibold text-ink">{value}</span>;
  return (
    <div>
      <input
        type="number"
        min={0}
        max={500}
        value={value}
        onChange={(e) => onChange(Math.max(0, Math.min(500, Number(e.target.value) || 0)))}
        className={`w-16 rounded-md border px-2 py-1 text-base font-semibold outline-none focus:border-accent ${edited ? "border-accent bg-accent/5 text-accent" : "border-line text-ink"}`}
      />
      {edited ? <p className="mt-0.5 font-mono text-[10px] text-mute">was {line.suggested}</p> : null}
    </div>
  );
}

function Reasons({ line }: { line: OrderLine }) {
  return (
    <ul className="space-y-0.5 text-[12px] leading-5 text-mute">
      {line.reasons.map((r) => (
        <li key={r}>{r}</li>
      ))}
    </ul>
  );
}

function Chip({ label, tone = "ink" }: { label: string; tone?: "ink" | "accent" | "blue" }) {
  const cls = {
    ink: "border-line bg-canvas text-ink",
    accent: "border-accent/25 bg-accent/5 text-accent",
    blue: "border-blue/25 bg-blue/5 text-blue",
  }[tone];
  return <span className={`rounded-full border px-2.5 py-0.5 text-xs ${cls}`}>{label}</span>;
}

function ImpactCard({ proposal }: { proposal: Proposal }) {
  const i = proposal.impact;
  const rows = [
    { label: "Thrown away (at cost)", habit: i.habit_waste_usd, model: i.model_waste_usd },
    { label: "Lost sales (at margin)", habit: i.habit_lost_usd, model: i.model_lost_usd },
  ];
  const max = Math.max(...rows.flatMap((r) => [r.habit, r.model]), 1);
  return (
    <Card title="Why this order beats the current habit">
      <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
        <div className="space-y-4">
          {rows.map((r) => (
            <div key={r.label}>
              <p className="text-sm text-ink">{r.label}</p>
              <Bar label="Same as last week" value={r.habit} max={max} tone="bg-mute/40" />
              <Bar label="Fieldline" value={r.model} max={max} tone="bg-accent" />
            </div>
          ))}
        </div>
        <div className="rounded-lg border border-blue/20 bg-blue/5 p-4">
          <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-blue">Net, this store</p>
          <p className="mt-1 text-3xl font-semibold text-ink">{formatMoney(i.amount_usd)}<span className="text-base font-normal text-mute"> / week</span></p>
          <p className="mt-1 text-sm text-mute">
            {formatMoney(i.annual_usd)} a year · {i.waste_reduction_pct}% less waste at cost
          </p>
          {i.markdown_recovery_usd ? (
            <p className="mt-2 text-sm text-mute">Plus ~{formatMoney(i.markdown_recovery_usd, true)} recovered from tonight&apos;s markdowns.</p>
          ) : null}
        </div>
      </div>
      <p className="mt-4 text-xs text-mute">{i.basis}</p>
    </Card>
  );
}

function Bar({ label, value, max, tone }: { label: string; value: number; max: number; tone: string }) {
  return (
    <div className="mt-1.5 grid grid-cols-[130px_1fr_80px] items-center gap-3 text-xs">
      <span className="text-mute">{label}</span>
      <span className="h-2.5 rounded-full bg-canvas">
        <span className={`block h-2.5 rounded-full ${tone}`} style={{ width: `${(value / max) * 100}%` }} />
      </span>
      <span className="text-right font-mono">{formatMoney(value)}</span>
    </div>
  );
}

function TraceRow({ event }: { event: TraceEvent }) {
  return (
    <li className="grid grid-cols-[72px_1fr] gap-3">
      <span className="pt-0.5 font-mono text-[11px] text-mute">{formatTime(event.ts)}</span>
      <div>
        <p className="text-xs font-medium text-blue">
          {AGENT_LABELS[event.agent] || event.agent}
          <span className="ml-2 font-normal text-mute">{event.kind}</span>
        </p>
        <p className="mt-0.5 text-sm text-ink">{event.title}</p>
        {event.facts.length > 0 ? (
          <dl className="mt-2 overflow-hidden rounded-md border border-line bg-canvas">
            {event.facts.map((fact, index) => (
              <div key={`${fact.label}-${index}`} className="grid grid-cols-[180px_1fr] gap-2 border-t border-line px-3 py-1.5 first:border-t-0">
                <dt className="text-[11px] uppercase tracking-[0.08em] text-mute">{fact.label}</dt>
                <dd className="text-sm">{fact.value}</dd>
              </div>
            ))}
          </dl>
        ) : null}
      </div>
    </li>
  );
}
