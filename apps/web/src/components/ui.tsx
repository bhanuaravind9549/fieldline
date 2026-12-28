"use client";

import Link from "next/link";
import { useState } from "react";

import { formatDay } from "@/lib/format";

export function Card({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-panel p-5 shadow-sm">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="font-mono text-[11px] uppercase tracking-[0.18em] text-blue">{title}</h2>
        {aside}
      </div>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Kpi({
  label,
  value,
  sub,
  tone = "ink",
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "ink" | "accent" | "blue";
}) {
  const color = { ink: "text-ink", accent: "text-accent", blue: "text-blue" }[tone];
  return (
    <div className="rounded-xl border border-line bg-panel px-4 py-3 shadow-sm">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-mute">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tracking-tight ${color}`}>{value}</p>
      {sub ? <p className="mt-0.5 text-xs text-mute">{sub}</p> : null}
    </div>
  );
}

export function PageHeader({ eyebrow, title, children }: { eyebrow: string; title: string; children?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-6">
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-blue">{eyebrow}</p>
        <h1 className="mt-1 text-3xl tracking-tight text-ink">{title}</h1>
      </div>
      {children}
    </header>
  );
}

export function RecordLink({ k, v, href }: { k: string; v: string; href: string }) {
  return (
    <Link href={href} className="flex items-baseline justify-between gap-4 rounded-md bg-canvas px-3 py-2 hover:text-accent">
      <span className="whitespace-nowrap font-mono text-[10px] uppercase tracking-[0.14em] text-mute">{k}</span>
      <span className="text-right text-sm">{v}</span>
    </Link>
  );
}

export function Sparkline({
  values,
  days,
  width = 96,
  height = 28,
}: {
  values: number[];
  days?: string[];
  width?: number;
  height?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  if (values.length < 2) return <span className="font-mono text-[10px] text-mute">new</span>;
  const max = Math.max(...values, 1);
  const step = width / (values.length - 1);
  const px = (i: number) => i * step;
  const py = (v: number) => height - (v / max) * (height - 4) - 2;
  const points = values.map((v, i) => `${px(i).toFixed(1)},${py(v).toFixed(1)}`);

  function onMove(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = (event.clientX - rect.left) / rect.width;
    setHover(Math.max(0, Math.min(values.length - 1, Math.round(ratio * (values.length - 1)))));
  }

  return (
    <div className="relative inline-block">
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        className="cursor-crosshair overflow-visible"
        aria-label="Units sold, last 14 days"
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
      >
        <polyline points={points.join(" ")} fill="none" stroke="#1F4E8C" strokeWidth="1.5" strokeLinejoin="round" />
        {hover !== null ? (
          <>
            <line x1={px(hover)} x2={px(hover)} y1={0} y2={height} stroke="#E2E6ED" />
            <circle cx={px(hover)} cy={py(values[hover])} r={3} fill="#D0122D" />
          </>
        ) : null}
      </svg>
      {hover !== null ? (
        <div
          className="pointer-events-none absolute bottom-full z-10 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md bg-ink px-2 py-1 text-[11px] text-white shadow-lg"
          style={{ left: px(hover) }}
        >
          {days?.[hover] ? `${formatDay(days[hover])} · ` : ""}
          <span className="font-semibold">{values[hover]}</span> sold
        </div>
      ) : null}
    </div>
  );
}

export function LoadingBlock({ label }: { label: string }) {
  return (
    <div className="mt-8 flex items-center gap-3 text-sm text-mute">
      <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
      {label}
    </div>
  );
}

export function ErrorBlock({ message }: { message: string }) {
  return <p className="mt-4 rounded-md border border-danger/20 bg-danger/5 px-3 py-2 text-sm text-danger">{message}</p>;
}
