"use client";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";
import { formatStamp } from "@/lib/format";

type Ticket = {
  number: string;
  severity: string;
  title: string;
  body: string;
  status: string;
  created_at: string;
};

export default function WasteReviewsPage() {
  return (
    <RecordTable<Ticket>
      title="Waste reviews"
      description="Opened when an item's waste rate doubles against its prior four weeks."
      path="/v1/tickets"
      empty="No waste reviews open."
      columns={[
        { key: "number", label: "Review", render: (row) => <span className="font-mono text-xs text-accent">{row.number}</span> },
        { key: "severity", label: "Severity", render: (row) => <StatusPill value={row.severity} /> },
        {
          key: "title",
          label: "Finding",
          render: (row) => (
            <div className="max-w-2xl">
              <p className="text-ink">{row.title}</p>
              <p className="mt-1 text-[13px] leading-5 text-mute">{row.body}</p>
            </div>
          ),
        },
        { key: "status", label: "Status", render: (row) => <StatusPill value={row.status} /> },
        { key: "created_at", label: "Opened", render: (row) => formatStamp(row.created_at) },
      ]}
    />
  );
}
