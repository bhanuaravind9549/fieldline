"use client";

import Link from "next/link";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";
import { formatDay, formatMoney, formatStamp } from "@/lib/format";

type PurchaseOrder = {
  id: string;
  number: string;
  case_id: string;
  store_code: string;
  store_name: string;
  supplier: string;
  delivery_date: string;
  status: string;
  lines: { sku: string; name: string; qty: number }[];
  total_units: number;
  total_cost_usd: number;
  created_at: string;
};

export default function OrdersPage() {
  return (
    <RecordTable<PurchaseOrder>
      title="Submitted orders"
      description="Purchase orders written to the commissary queue when a manager approves an order review."
      path="/v1/orders"
      empty="No orders submitted yet. Approve an order review to create one."
      columns={[
        {
          key: "number",
          label: "PO",
          render: (row) => (
            <Link href={`/cases/${row.case_id}`} className="font-mono text-xs text-accent hover:underline">
              {row.number}
            </Link>
          ),
        },
        { key: "store_name", label: "Store", render: (row) => `${row.store_code} · ${row.store_name}` },
        { key: "delivery_date", label: "Delivery", render: (row) => formatDay(row.delivery_date) },
        {
          key: "lines",
          label: "Lines",
          render: (row) => (
            <ul className="space-y-0.5 text-[13px]">
              {row.lines.map((l) => (
                <li key={l.sku}>
                  <span className="font-mono">{l.qty}</span> × {l.name}
                </li>
              ))}
            </ul>
          ),
        },
        { key: "total_cost_usd", label: "Total", render: (row) => `${row.total_units} units · ${formatMoney(row.total_cost_usd, true)}` },
        { key: "status", label: "Status", render: (row) => <StatusPill value={row.status} /> },
        { key: "created_at", label: "Submitted", render: (row) => formatStamp(row.created_at) },
      ]}
    />
  );
}
