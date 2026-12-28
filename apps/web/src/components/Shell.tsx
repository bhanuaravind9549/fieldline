"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, type User } from "@/lib/api";

const NAV = [
  { href: "/stores", label: "Today" },
  { href: "/cases", label: "Order reviews" },
  { href: "/orders", label: "Submitted orders" },
  { href: "/jobs", label: "Store tasks" },
  { href: "/inventory", label: "Inventory" },
  { href: "/tickets", label: "Waste reviews" },
  { href: "/outbox", label: "Notices" },
  { href: "/audit", label: "Audit" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api<User>("/v1/me")
      .then(setUser)
      .catch(() => router.replace("/login"));
  }, [router]);

  async function logout() {
    await api("/v1/logout", { method: "POST" });
    router.replace("/login");
  }

  async function resetDemo() {
    if (!window.confirm("Reset the demo tenant? Orders, tasks and reviews will be cleared and history re-seeded.")) return;
    await api("/v1/demo/reset", { method: "POST" });
    window.location.href = "/stores";
  }

  return (
    <div className="min-h-screen bg-canvas">
      <header className="flex items-center justify-between bg-accent px-6 py-3 text-white">
        <div className="flex items-baseline gap-3">
          <p className="text-sm font-semibold tracking-wide">WorldLink</p>
          <span className="text-white/50">/</span>
          <p className="text-sm font-medium">Fieldline</p>
        </div>
        <p className="hidden text-xs text-white/80 sm:block">7-Eleven · North Texas · isolated tenant</p>
      </header>
      <div className="grid min-h-[calc(100vh-48px)] grid-cols-[240px_1fr]">
        <aside className="flex flex-col border-r border-line bg-ink px-4 py-5 text-white">
          <div className="px-2">
            <p className="font-mono text-[10px] uppercase tracking-[0.28em] text-white/60">Fresh food copilot</p>
            <h1 className="mt-1 text-xl font-medium tracking-tight">Fieldline</h1>
            <p className="mt-2 text-xs leading-5 text-white/70">
              Tomorrow&apos;s fresh order, cook plan and markdowns, built from each store&apos;s sales, weather and
              local events.
            </p>
          </div>
          <nav className="mt-8 flex flex-1 flex-col gap-1">
            {NAV.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-md px-3 py-2 text-sm ${active ? "bg-accent text-white" : "text-white/80 hover:bg-white/10"}`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="rounded-lg border border-white/15 bg-white/5 p-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-white/50">Signed in</p>
            <p className="mt-1 text-sm">{user?.name ?? "…"}</p>
            <p className="text-xs text-white/60">{user?.title}</p>
            <div className="mt-3 flex gap-4">
              <button onClick={logout} className="text-xs text-white/70 underline-offset-4 hover:text-white hover:underline">
                Sign out
              </button>
              <button onClick={resetDemo} className="text-xs text-white/70 underline-offset-4 hover:text-white hover:underline">
                Reset demo data
              </button>
            </div>
          </div>
        </aside>
        <main className="min-w-0 px-8 py-6">{children}</main>
      </div>
    </div>
  );
}
