import type { Assignment, ComparatorType, GradingPolicy } from "./types";

const STATUS_LABELS: Record<string, string> = {
  passed: "Passed",
  partial: "Partly passed",
  failed: "Failed",
  timeout: "Timed out",
  runtime_error: "Crashed",
  compile_error: "Did not compile",
  pass: "Passed",
  fail: "Wrong output",
  ok: "Finished",
};

export type Tone = "good" | "warn" | "bad";

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

export function statusTone(status: string): Tone {
  if (["passed", "pass", "ok"].includes(status)) return "good";
  return status === "partial" ? "warn" : "bad";
}

export const COMPARATORS: Record<ComparatorType, string> = {
  whitespace_normalized: "Ignore trailing spaces",
  exact: "Exact match",
  unordered_lines: "Lines in any order",
  float_tolerance: "Numbers within a tolerance",
};

export const POLICIES: Record<GradingPolicy, string> = {
  best: "Best attempt counts",
  latest: "Latest attempt counts",
};

const dateTime = new Intl.DateTimeFormat(undefined, {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});
const dateOnly = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });

export const formatDateTime = (iso: string) => dateTime.format(new Date(iso));
export const formatDate = (iso: string) => dateOnly.format(new Date(iso));

export function formatNumber(value: number): string {
  return String(Math.round(value * 100) / 100);
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}

export function formatMemory(kb: number): string {
  return `${Math.max(1, Math.round(kb / 1024))} MB`;
}

/** "in 3 days" or "2 hours ago" */
export function relativeTime(iso: string): string {
  const minutes = (new Date(iso).getTime() - Date.now()) / 60000;
  const format = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  if (Math.abs(minutes) < 60) return format.format(Math.round(minutes), "minute");
  if (Math.abs(minutes) < 60 * 24) return format.format(Math.round(minutes / 60), "hour");
  return format.format(Math.round(minutes / 1440), "day");
}

export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

/** What a submission sent right now would face, given the due date, grace period and cutoff. */
export function lateState(a: Assignment): { kind: "open" } | { kind: "late"; penalty: number } | { kind: "closed" } {
  const now = Date.now();
  if (a.hard_cutoff_at && now > new Date(a.hard_cutoff_at).getTime()) return { kind: "closed" };
  if (!a.due_at) return { kind: "open" };
  const overdue = now - new Date(a.due_at).getTime() - a.grace_minutes * 60000;
  if (overdue <= 0) return { kind: "open" };
  const days = Math.max(1, Math.ceil(overdue / 86400000));
  return { kind: "late", penalty: Math.min(100, days * a.late_penalty_per_day_pct) };
}
