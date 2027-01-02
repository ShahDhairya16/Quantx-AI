import type { Direction, Kind, MetricValue } from "./types";

const number = (digits: number) => new Intl.NumberFormat("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const two = number(2);
const whole = number(0);

export function formatValue(value: MetricValue | undefined, kind: Kind): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return value;
  if (kind === "price") return (value < 0 ? "-₹" : "₹") + two.format(Math.abs(value));
  if (kind === "percent") return two.format(value) + "%";
  if (kind === "integer") return whole.format(value);
  return two.format(value);
}

export function formatDate(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function formatTimestamp(iso: string | null): string {
  if (!iso) return "Never";
  return new Date(iso).toLocaleString("en-IN", {
    day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata",
  }) + " IST";
}

export const DIRECTIONS: Record<Direction, { label: string; className: string; icon: string }> = {
  BULLISH: { label: "Bullish", className: "buy", icon: "▲" },
  BEARISH: { label: "Bearish", className: "sell", icon: "▼" },
  NEUTRAL: { label: "Neutral", className: "hold", icon: "●" },
};

export function errorMessage(reason: unknown, fallback: string): string {
  return reason instanceof Error ? reason.message : fallback;
}
