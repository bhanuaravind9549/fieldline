import { STATUS_LABELS } from "@/lib/format";

const TONES: Record<string, string> = {
  draft: "border-line text-mute bg-canvas",
  awaiting_approval: "border-accent/30 text-accent bg-accent/5",
  needs_review: "border-warn/40 text-warn bg-warn/5",
  submitted: "border-blue/25 text-blue bg-blue/5",
  scheduled: "border-blue/25 text-blue bg-blue/5",
  open: "border-accent/30 text-accent bg-accent/5",
  sent: "border-blue/25 text-blue bg-blue/5",
  pass: "border-blue/30 text-blue bg-blue/5",
  pass_with_flags: "border-warn/40 text-warn bg-warn/5",
  abstain: "border-warn/40 text-warn bg-warn/5",
  high: "border-accent/30 text-accent bg-accent/5",
  cook_plan: "border-blue/30 text-blue bg-blue/5",
  markdown: "border-accent/30 text-accent bg-accent/5",
  fresh: "border-blue/30 text-blue bg-blue/5",
  hot: "border-accent/30 text-accent bg-accent/5",
};

export function StatusPill({ value }: { value: string }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.14em] ${TONES[value] || "border-line text-mute bg-canvas"}`}
    >
      {STATUS_LABELS[value] ?? value.replaceAll("_", " ")}
    </span>
  );
}
