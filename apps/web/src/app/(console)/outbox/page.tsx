"use client";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";
import { formatStamp } from "@/lib/format";

type Message = {
  recipient: string;
  subject: string;
  status: string;
  created_at: string;
};

export default function OutboxPage() {
  return (
    <RecordTable<Message>
      title="Notices"
      path="/v1/outbox"
      empty="No notices sent."
      columns={[
        { key: "recipient", label: "To" },
        { key: "subject", label: "Subject" },
        { key: "status", label: "Status", render: (row) => <StatusPill value={row.status} /> },
        { key: "created_at", label: "Sent", render: (row) => formatStamp(row.created_at) },
      ]}
    />
  );
}
