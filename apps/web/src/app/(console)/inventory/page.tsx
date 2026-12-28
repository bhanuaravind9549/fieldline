"use client";

import { RecordTable } from "@/components/RecordTable";
import { StatusPill } from "@/components/StatusPill";

type Row = {
  store_code: string;
  store_name: string;
  sku: string;
  name: string;
  program: string;
  on_hand: number;
  expiring_today: number;
  inbound: number;
  shelf_life_days: number;
};

export default function InventoryPage() {
  return (
    <RecordTable<Row>
      title="Inventory"
      description="On-hand, expiring and inbound units per store. Inbound rises when an order is approved."
      path="/v1/inventory"
      empty="No inventory records."
      columns={[
        { key: "store_code", label: "Store" },
        {
          key: "name",
          label: "Item",
          render: (row) => (
            <div>
              <p className="text-ink">{row.name}</p>
              <p className="font-mono text-[11px] text-mute">{row.sku}</p>
            </div>
          ),
        },
        { key: "program", label: "Program", render: (row) => <StatusPill value={row.program} /> },
        { key: "on_hand", label: "On hand" },
        {
          key: "expiring_today",
          label: "Expiring today",
          render: (row) => (row.expiring_today ? <span className="text-accent">{row.expiring_today}</span> : "—"),
        },
        {
          key: "inbound",
          label: "Inbound tomorrow",
          render: (row) => (row.inbound ? <span className="font-semibold text-blue">+{row.inbound}</span> : "—"),
        },
        {
          key: "shelf_life_days",
          label: "Shelf life",
          render: (row) => (row.program === "hot" ? "Frozen · 4 h hot hold" : `${row.shelf_life_days} days`),
        },
      ]}
    />
  );
}
