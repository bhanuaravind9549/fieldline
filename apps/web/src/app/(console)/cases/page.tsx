"use client";

import Link from "next/link";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";
import type { CaseSummary } from "@/lib/api";
import { formatDay, formatMoney, formatStamp } from "@/lib/format";

export default function OrderReviewsPage() {
  return (
    <RecordTable<CaseSummary>
      eyebrow="Agent drafts"
      title="Order reviews"
      path="/v1/cases"
      empty="No order drafts yet. Draft one from Today."
      columns={[
        {
          key: "number",
          label: "Review",
          render: (row) => (
            <Link href={`/cases/${row.id}`} className="block hover:text-accent">
              <span className="font-mono text-xs text-accent">{row.number}</span>
              <span className="mt-0.5 block">{row.store.name}</span>
            </Link>
          ),
        },
        { key: "for_date", label: "For", render: (row) => formatDay(row.for_date) },
        { key: "status", label: "Status", render: (row) => <StatusPill value={row.status} /> },
        {
          key: "totals",
          label: "Fresh order",
          render: (row) =>
            row.totals ? `${row.totals.order_units} units · ${formatMoney(row.totals.order_cost_usd, true)}` : "—",
        },
        { key: "impact_usd", label: "Savings / wk", render: (row) => (row.impact_usd != null ? formatMoney(row.impact_usd) : "—") },
        { key: "updated_at", label: "Updated", render: (row) => formatStamp(row.updated_at) },
      ]}
    />
  );
}
