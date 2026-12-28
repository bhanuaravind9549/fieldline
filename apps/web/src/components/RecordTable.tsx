"use client";

import { useEffect, useState } from "react";

import { ErrorBlock } from "@/components/ui";
import { api } from "@/lib/api";

export function RecordTable<T extends object>({
  eyebrow = "System of record",
  title,
  description,
  path,
  empty,
  columns,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  path: string;
  empty: string;
  columns: { key: keyof T | string; label: string; render?: (row: T) => React.ReactNode }[];
}) {
  const [rows, setRows] = useState<T[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<T[]>(path)
      .then(setRows)
      .catch((err) => setError(err.message));
  }, [path]);

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-blue">{eyebrow}</p>
          <h1 className="mt-1 text-3xl tracking-tight text-ink">{title}</h1>
        </div>
        {description ? <p className="max-w-md text-right text-sm text-mute">{description}</p> : null}
      </div>
      {error ? <ErrorBlock message={error} /> : null}
      <div className="mt-8 overflow-x-auto rounded-xl border border-line bg-panel shadow-sm">
        <table className="data-table w-full text-left text-sm">
          <thead className="bg-canvas font-mono text-[10px] uppercase tracking-[0.16em] text-mute">
            <tr>
              {columns.map((col) => (
                <th key={String(col.key)} className="px-4 py-3">
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows === null ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-10 text-center text-mute">
                  {error ? "Unable to load." : "Loading…"}
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-10 text-center text-mute">
                  {empty}
                </td>
              </tr>
            ) : (
              rows.map((row, index) => (
                <tr key={index} className="border-t border-line align-top">
                  {columns.map((col) => (
                    <td key={String(col.key)} className="px-4 py-3">
                      {col.render ? col.render(row) : String((row as Record<string, unknown>)[String(col.key)] ?? "—")}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
