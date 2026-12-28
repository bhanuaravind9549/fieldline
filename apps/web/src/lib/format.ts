export function formatTime(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

export function formatStamp(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

export function formatDay(value: string, long = false) {
  const [y, m, d] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("en-US", {
    weekday: long ? "long" : "short",
    month: "short",
    day: "numeric",
  }).format(new Date(y, m - 1, d));
}

export function formatMoney(value: number, cents = false) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents ? 2 : 0,
    maximumFractionDigits: cents ? 2 : 0,
  }).format(value);
}

export function weatherLabel(highF: number | null, rain: boolean | null) {
  if (highF === null) return "No forecast";
  return `${Math.round(highF)}°F · ${rain ? "Rain" : "Dry"}`;
}

export const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  awaiting_approval: "Ready to approve",
  needs_review: "Needs review",
  submitted: "Submitted",
  scheduled: "Scheduled",
  open: "Open",
  sent: "Sent",
  pass: "Grounded",
  pass_with_flags: "Lines to confirm",
  abstain: "Abstained",
  high: "High",
  medium: "Medium",
  cook_plan: "Cook plan",
  markdown: "Markdown",
};
