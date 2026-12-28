"use client";

import { RecordTable } from "@/components/RecordTable";
import { formatStamp } from "@/lib/format";

type Event = {
  actor: string;
  action: string;
  payload: Record<string, unknown>;
  created_at: string;
};

const ACTIONS: Record<string, string> = {
  "order.created": "Order review opened",
  "order.drafted": "Agents drafted order",
  "order.override": "Manager edited a line",
  "order.approved": "Order approved",
  "write.submit_fresh_order": "PO submitted",
  "write.publish_cook_plan": "Cook plan published",
  "write.schedule_markdown": "Markdown scheduled",
  "write.create_ticket": "Waste review opened",
  "write.send_notice": "Notice sent",
};

function summary(row: Event) {
  const p = row.payload;
  if (row.action === "order.override") return `${p.name}: ${p.from} → ${p.to}`;
  if (row.action === "order.drafted") return `${p.order_units} fresh units · run ${String(p.correlation_id ?? "").slice(0, 8)}`;
  if (row.action === "order.created") return `${p.number} · store ${p.store}`;
  if (row.action === "order.approved") return `${p.overrides} manager edit(s)`;
  return typeof p.summary === "string" ? p.summary : "—";
}

export default function AuditPage() {
  return (
    <RecordTable<Event>
      title="Audit"
      description="Every draft, manager edit and write, with the user who made it."
      path="/v1/audit"
      empty="No audit events yet."
      columns={[
        { key: "created_at", label: "When", render: (row) => formatStamp(row.created_at) },
        { key: "actor", label: "User" },
        { key: "action", label: "Event", render: (row) => ACTIONS[row.action] ?? row.action },
        { key: "payload", label: "Detail", render: (row) => summary(row) },
      ]}
    />
  );
}
