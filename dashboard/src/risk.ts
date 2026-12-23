// Risk levels, colours, labels and the stale rule (pure functions, tested in risk.test.ts).

export type RiskLevel = "Low" | "Watch" | "Warning" | "Severe";

export const LEVELS: RiskLevel[] = ["Low", "Watch", "Warning", "Severe"];

export const STALE_AFTER_HOURS = 12;

export const OFFICIAL_WARNINGS = "Follow official warnings from your national disaster authority";

/**
 * Fill colours, the same in light and dark mode. Chosen for colour-blind readers: Low is
 * blue (never confused with the warm levels), and Watch, Warning and Severe get darker in
 * that order, so they differ in brightness as well as hue. Every use also shows the level
 * as a word and a shape, so colour is never the only cue.
 */
export const COLOURS: Record<RiskLevel | "unknown", string> = {
  Low: "#2b7a99",
  Watch: "#f5c342",
  Warning: "#e8772e",
  Severe: "#a50f2d",
  unknown: "#8a8f98",
};

/** Text colour that stays readable on each fill (contrast 4.5:1 or more). */
export const TEXT_ON: Record<RiskLevel | "unknown", string> = {
  Low: "#ffffff",
  Watch: "#1a1a1a",
  Warning: "#1a1a1a",
  Severe: "#ffffff",
  unknown: "#111111",
};

/** A short marker shape per level, as a second cue next to the colour. */
export const SYMBOLS: Record<RiskLevel | "unknown", string> = {
  Low: "●",
  Watch: "▲",
  Warning: "◆",
  Severe: "■",
  unknown: "?",
};

export const MEANINGS: Record<RiskLevel, string> = {
  Low: "No flood expected in the next 7 days.",
  Watch: "A flood is possible: 30% or more of forecasts reach the 2 year flood level.",
  Warning:
    "A flood is likely: 60% or more of forecasts reach the 2 year level, or 30% or more the 5 year level.",
  Severe: "A large flood is possible: 30% or more of forecasts reach the 20 year flood level.",
};

export function isRiskLevel(value: unknown): value is RiskLevel {
  return typeof value === "string" && (LEVELS as string[]).includes(value);
}

/** True when there is no time, or it is more than 12 hours before `now`. */
export function isStale(computedAt: string | null | undefined, now: Date = new Date()): boolean {
  if (!computedAt) return true;
  const ageHours = (now.getTime() - new Date(computedAt).getTime()) / 3_600_000;
  return !(ageHours <= STALE_AFTER_HOURS);
}

/** "3 hours ago", "1 day ago", "just now". */
export function ageLabel(computedAt: string, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(computedAt).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? "" : "s"} ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.round(hours / 24);
  return `${days} days ago`;
}

/** A date and time in the viewer's own time zone. */
export function localTime(iso: string): string {
  const d = new Date(iso);
  const zone = d.toLocaleTimeString(undefined, { timeZoneName: "short" }).split(" ").pop();
  return `${d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} ${zone ?? ""}`.trim();
}

/** A forecast date (YYYY-MM-DD) without shifting it across time zones. */
export function dayLabel(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

/** The newest of several times, or null. */
export function latest(times: (string | null)[]): string | null {
  const valid = times.filter((t): t is string => !!t);
  if (!valid.length) return null;
  return valid.reduce((a, b) => (new Date(a) > new Date(b) ? a : b));
}

export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

export interface WorldSummary {
  total: number;
  counts: Record<RiskLevel | "unknown", number>;
}

/** How many places are at each level today (the first forecast day), stale ones as unknown. */
export function worldSummary(places: { strip: { level: string }[]; stale: boolean }[]): WorldSummary {
  const counts: Record<RiskLevel | "unknown", number> = { Low: 0, Watch: 0, Warning: 0, Severe: 0, unknown: 0 };
  for (const p of places) {
    const today = p.strip[0]?.level;
    counts[!p.stale && isRiskLevel(today) ? today : "unknown"] += 1;
  }
  return { total: places.length, counts };
}

/** The continents present, in a fixed order, for the filter. */
export function continentsOf(places: { continent: string }[]): string[] {
  const order = ["Africa", "Asia", "Europe", "North America", "South America", "Oceania", "Antarctica"];
  const present = new Set(places.map((p) => p.continent));
  return order.filter((c) => present.has(c));
}
