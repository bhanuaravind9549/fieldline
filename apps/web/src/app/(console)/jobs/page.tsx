"use client";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";
import { formatStamp } from "@/lib/format";

type Task = {
  number: string;
  store_code: string;
  kind: string;
  status: string;
  due: string;
  title: string;
  steps: { time: string; batch?: string; name: string; units: number; note: string }[];
  created_at: string;
};

export default function TasksPage() {
  return (
    <RecordTable<Task>
      title="Store tasks"
      description="Cook plans and markdowns published to the store's task list on approval."
      path="/v1/jobs"
      empty="No store tasks yet. Approving an order publishes the cook plan and markdowns."
      columns={[
        { key: "number", label: "Task", render: (row) => <span className="font-mono text-xs text-accent">{row.number}</span> },
        { key: "kind", label: "Type", render: (row) => <StatusPill value={row.kind} /> },
        { key: "store_code", label: "Store" },
        {
          key: "title",
          label: "Task",
          render: (row) => (
            <div>
              <p className="text-ink">{row.title}</p>
              {row.kind === "cook_plan" ? (
                <ul className="mt-1 space-y-0.5 text-[12px] text-mute">
                  {row.steps.map((s, i) => (
                    <li key={i}>
                      <span className="font-mono">{s.time}</span> · {s.units} × {s.name} · {s.note}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ),
        },
        { key: "due", label: "Due" },
        { key: "status", label: "Status", render: (row) => <StatusPill value={row.status} /> },
        { key: "created_at", label: "Created", render: (row) => formatStamp(row.created_at) },
      ]}
    />
  );
}
