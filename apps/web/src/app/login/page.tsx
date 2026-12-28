"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setPending(true);
    const form = new FormData(event.currentTarget);
    try {
      await api("/v1/login", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      router.replace("/stores");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in");
      setPending(false);
    }
  }

  return (
    <div className="grid min-h-screen bg-white lg:grid-cols-[1.05fr_0.95fr]">
      <section className="hidden flex-col justify-between bg-accent px-12 py-10 text-white lg:flex">
        <p className="text-sm font-semibold tracking-wide">WorldLink</p>
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.22em] text-white/70">7-Eleven fresh food</p>
          <h1 className="mt-3 max-w-xl text-5xl font-medium leading-tight tracking-tight">
            Order what sells tomorrow. Throw away less tonight.
          </h1>
          <p className="mt-6 max-w-md text-sm leading-6 text-white/80">
            Fieldline forecasts every fresh and hot food item for every store from its own sales, the weather
            and local events. Agents draft the order, the cook plan and tonight&apos;s markdowns. The manager
            reviews in five minutes and approves.
          </p>
        </div>
        <p className="text-xs text-white/70">Isolated demonstration tenant · not connected to 7-Eleven production systems</p>
      </section>
      <section className="flex items-center justify-center bg-canvas px-6">
        <form onSubmit={onSubmit} className="w-full max-w-sm rounded-2xl border border-line bg-panel p-6 shadow-sm">
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-blue">Sign in</p>
          <h2 className="mt-2 text-2xl text-ink">Fieldline</h2>
          <label className="mt-6 block text-xs text-mute">Email</label>
          <input
            name="email"
            type="email"
            required
            defaultValue="maya.chen@worldlink-us.com"
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm outline-none focus:border-accent"
          />
          <label className="mt-4 block text-xs text-mute">Password</label>
          <input
            name="password"
            type="password"
            required
            defaultValue={process.env.NODE_ENV === "development" ? "fieldline-demo" : ""}
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm outline-none focus:border-accent"
          />
          {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}
          <button
            disabled={pending}
            className="mt-6 w-full rounded-md bg-accent py-2.5 text-sm font-medium text-white disabled:opacity-60"
          >
            {pending ? "Signing in…" : "Continue"}
          </button>
          <p className="mt-4 text-[11px] leading-5 text-mute">
            Pre-provisioned franchise operator access for the WorldLink demonstration tenant.
          </p>
        </form>
      </section>
    </div>
  );
}
