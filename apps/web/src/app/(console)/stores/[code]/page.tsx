"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { StatusPill } from "@/components/StatusPill";
import { Card, ErrorBlock, Kpi, LoadingBlock } from "@/components/ui";
import { api, type StoreDetail } from "@/lib/api";
import { formatDay, formatMoney } from "@/lib/format";

export default function StoreDetailPage() {
  const params = useParams<{ code: string }>();
  const [store, setStore] = useState<StoreDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<StoreDetail>(`/v1/stores/${params.code}`)
      .then(setStore)
      .catch((err) => setError(err.message));
  }, [params.code]);

  if (!store) return error ? <ErrorBlock message={error} /> : <LoadingBlock label="Running backtest…" />;
  const bt = store.backtest_detail;

  return (
    <div>
      <Link href="/stores" className="font-mono text-[11px] uppercase tracking-[0.16em] text-blue">
        ← Today
      </Link>
      <header className="mt-4">
        <p className="font-mono text-xs text-accent">Store {store.code} · forecast accuracy</p>
        <h1 className="mt-1 text-3xl tracking-tight text-ink">{store.name}</h1>
        <p className="mt-1 text-sm text-mute">
          {store.profile} · {store.franchisee}
        </p>
      </header>

      <section className="mt-6 grid gap-3 md:grid-cols-4">
        <Kpi label={`Waste · habit · ${bt.window_days}d`} value={formatMoney(bt.habit_waste_usd)} sub="At cost" tone="accent" />
        <Kpi label={`Waste · Fieldline · ${bt.window_days}d`} value={formatMoney(bt.model_waste_usd)} sub={`${bt.waste_reduction_pct}% less`} />
        <Kpi
          label="Lost sales · habit → Fieldline"
          value={`${formatMoney(bt.habit_lost_usd)} → ${formatMoney(bt.model_lost_usd)}`}
          sub="At unit margin"
        />
        <Kpi label="Net savings" value={`${formatMoney(bt.weekly_savings_usd)} / wk`} sub={`${formatMoney(bt.annual_savings_usd)} a year`} tone="blue" />
      </section>

      <div className="mt-6">
        <Card title="Daily waste at cost · last 28 days" aside={<Legend />}>
          <WasteChart data={bt.daily} />
          <p className="mt-3 text-xs text-mute">
            Each day, the model only sees history before the 28-day window. Both strategies are scored against the same
            simulated demand on the demo tenant.
          </p>
        </Card>
      </div>

      <div className="mt-6">
        <Card title="By item">
          <div className="-mx-5 overflow-x-auto">
            <table className="data-table w-full min-w-[860px] text-left text-sm">
              <thead className="border-y border-line bg-canvas font-mono text-[10px] uppercase tracking-[0.14em] text-mute">
                <tr>
                  <th>Item</th>
                  <th>Program</th>
                  <th>
                    Forecast error<span className="sub">habit → Fieldline</span>
                  </th>
                  <th>
                    Waste<span className="sub">habit → Fieldline</span>
                  </th>
                  <th>
                    Lost sales<span className="sub">habit → Fieldline</span>
                  </th>
                  <th className="text-right">
                    Net saved<span className="sub">28 days</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {bt.per_sku.map((row) => {
                  const net = row.habit_waste_usd + row.habit_lost_usd - row.model_waste_usd - row.model_lost_usd;
                  return (
                    <tr key={row.sku} className="border-b border-line">
                      <td className="px-5 py-2.5">
                        <p className="text-ink">{row.name}</p>
                        <p className="font-mono text-[11px] text-mute">{row.sku}</p>
                      </td>
                      <td>
                        <StatusPill value={row.program} />
                      </td>
                      <td>
                        <span className="text-mute line-through">{row.habit_error_pct}%</span>{" "}
                        <span className="font-medium text-ink">{row.model_error_pct}%</span>
                      </td>
                      <td>
                        <span className="text-mute">{formatMoney(row.habit_waste_usd)}</span> → {formatMoney(row.model_waste_usd)}
                      </td>
                      <td>
                        <span className="text-mute">{formatMoney(row.habit_lost_usd)}</span> → {formatMoney(row.model_lost_usd)}
                      </td>
                      <td className={`pr-5 text-right font-medium ${net >= 0 ? "text-blue" : "text-accent"}`}>{formatMoney(net)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-mute">
            Forecast error is weighted absolute error versus demand. The habit forecast is last week&apos;s same-day sales.
            New items with under three weeks of sales are excluded.
          </p>
        </Card>
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex gap-4 text-xs text-mute">
      <span className="flex items-center gap-1.5">
        <span className="h-0.5 w-4 bg-mute/60" /> Same as last week
      </span>
      <span className="flex items-center gap-1.5">
        <span className="h-0.5 w-4 bg-accent" /> Fieldline
      </span>
    </div>
  );
}

function WasteChart({ data }: { data: { day: string; habit_waste_usd: number; model_waste_usd: number }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  if (data.length < 2) return <p className="text-sm text-mute">Not enough history to chart.</p>;
  const width = 960;
  const height = 220;
  const pad = { l: 44, r: 12, t: 12, b: 28 };
  const max = Math.max(...data.flatMap((d) => [d.habit_waste_usd, d.model_waste_usd]), 1);
  const x = (i: number) => pad.l + (i * (width - pad.l - pad.r)) / (data.length - 1);
  const y = (v: number) => pad.t + (1 - v / max) * (height - pad.t - pad.b);
  const path = (key: "habit_waste_usd" | "model_waste_usd") =>
    data.map((d, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(d[key]).toFixed(1)}`).join(" ");
  const ticks = [0, max / 2, max];

  function onMove(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const svgX = ((event.clientX - rect.left) / rect.width) * width;
    const ratio = (svgX - pad.l) / (width - pad.l - pad.r);
    setHover(Math.max(0, Math.min(data.length - 1, Math.round(ratio * (data.length - 1)))));
  }

  const point = hover !== null ? data[hover] : null;
  const saved = point ? point.habit_waste_usd - point.model_waste_usd : 0;
  const leftPct = hover !== null ? (x(hover) / width) * 100 : 0;

  return (
    <div className="relative">
      {point ? (
        <div
          className="pointer-events-none absolute top-0 z-10 w-52 rounded-lg border border-line bg-panel px-3 py-2 text-xs shadow-lg"
          style={leftPct > 70 ? { right: `${100 - leftPct + 1.5}%` } : { left: `${leftPct + 1.5}%` }}
        >
          <p className="font-medium text-ink">{formatDay(point.day, true)}</p>
          <p className="mt-1 flex justify-between gap-3">
            <span className="text-mute">Same as last week</span>
            <span className="font-mono">{formatMoney(point.habit_waste_usd, true)}</span>
          </p>
          <p className="flex justify-between gap-3">
            <span className="text-accent">Fieldline</span>
            <span className="font-mono">{formatMoney(point.model_waste_usd, true)}</span>
          </p>
          <p className="mt-1 flex justify-between gap-3 border-t border-line pt-1">
            <span className="text-mute">{saved >= 0 ? "Waste avoided" : "Extra waste"}</span>
            <span className={`font-mono font-medium ${saved >= 0 ? "text-blue" : "text-accent"}`}>{formatMoney(Math.abs(saved), true)}</span>
          </p>
        </div>
      ) : null}
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full cursor-crosshair"
      role="img"
      aria-label="Daily waste chart"
      onMouseMove={onMove}
      onMouseLeave={() => setHover(null)}
    >
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} stroke="#E2E6ED" />
          <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#5C6778">
            ${Math.round(t)}
          </text>
        </g>
      ))}
      {data.map((d, i) =>
        i % 7 === 0 ? (
          <text key={d.day} x={x(i)} y={height - 8} textAnchor="middle" fontSize="11" fill="#5C6778">
            {formatDay(d.day)}
          </text>
        ) : null,
      )}
      <path d={path("habit_waste_usd")} fill="none" stroke="#5C6778" strokeOpacity="0.6" strokeWidth="2" />
      <path d={path("model_waste_usd")} fill="none" stroke="#D0122D" strokeWidth="2.5" />
      {point && hover !== null ? (
        <g>
          <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={height - pad.b} stroke="#0F2744" strokeOpacity="0.25" strokeDasharray="3 3" />
          <circle cx={x(hover)} cy={y(point.habit_waste_usd)} r={4} fill="#fff" stroke="#5C6778" strokeWidth="2" />
          <circle cx={x(hover)} cy={y(point.model_waste_usd)} r={4} fill="#fff" stroke="#D0122D" strokeWidth="2" />
        </g>
      ) : null}
      <rect x={pad.l} y={pad.t} width={width - pad.l - pad.r} height={height - pad.t - pad.b} fill="transparent" />
    </svg>
    </div>
  );
}
