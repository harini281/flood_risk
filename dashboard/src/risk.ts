// Risk levels, colours, labels and the stale rule (pure functions, tested in risk.test.ts).

export type RiskLevel = "Low" | "Elevated" | "High" | "Severe";

export const LEVELS: RiskLevel[] = ["Low", "Elevated", "High", "Severe"];

export const STALE_AFTER_HOURS = 12;

export const OFFICIAL_WARNINGS = "Follow official warnings from the National Weather Service (weather.gov) and your local emergency officials";
// The same lines as app/alerts/authorities.py; tests/test_authorities.py checks they match.
export const NWS_LINE =
  "In the US, follow the National Weather Service (weather.gov) and your local emergency officials. The levels here are not National Weather Service watches or warnings.";
/** Said wherever a level is shown: Watch and Warning are the National Weather Service's words. */
export const NOT_NWS = "The levels here are not National Weather Service watches or warnings.";
/** What a place's own line adds to OFFICIAL_WARNINGS. */
export const extraLine = (line: string | null | undefined) => (!line || line === NWS_LINE ? NOT_NWS : line);
export const DMC_LINE = "In Sri Lanka, follow the Disaster Management Centre (DMC).";

/**
 * Fill colours, the same in light and dark mode: the familiar traffic-light order, Low green,
 * Elevated yellow, High orange and Severe red. They also differ in brightness (the light
 * yellow and orange sit between a dark green and a dark red), and every use shows the level
 * as a word and a shape too, so colour is never the only cue for colour-blind readers.
 */
export const COLOURS: Record<RiskLevel | "unknown", string> = {
  Low: "#1e7a46",
  Elevated: "#f5c342",
  High: "#e8772e",
  Severe: "#b3261e",
  unknown: "#8a8f98",
};

/** Text colour that stays readable on each fill (contrast 4.5:1 or more). */
export const TEXT_ON: Record<RiskLevel | "unknown", string> = {
  Low: "#ffffff",
  Elevated: "#1a1a1a",
  High: "#1a1a1a",
  Severe: "#ffffff",
  unknown: "#111111",
};

/** A short marker shape per level, as a second cue next to the colour. */
export const SYMBOLS: Record<RiskLevel | "unknown", string> = {
  Low: "●",
  Elevated: "▲",
  High: "◆",
  Severe: "■",
  unknown: "?",
};

/** What each level asks of you, in two or three words (the legend). */
export const PLAIN: Record<RiskLevel, string> = {
  Low: "normal",
  Elevated: "keep an eye on it",
  High: "get ready",
  Severe: "act now",
};

export const MEANINGS: Record<RiskLevel, string> = {
  Low: "No flood expected in the next 7 days.",
  Elevated: "A flood is possible: 3 in 10 forecasts or more reach a flood seen about every 2 years.",
  High:
    "A flood is likely: 6 in 10 forecasts or more reach a flood seen about every 2 years, or 3 in 10 a flood seen about every 5 years.",
  Severe: "A large flood is possible: 3 in 10 forecasts or more reach a flood seen about every 20 years.",
};

/** The plain name of each flood level line. */
export const FLOOD_LEVEL_NAMES = {
  "2y": "Flood seen about every 2 years",
  "5y": "Flood seen about every 5 years",
  "20y": "Flood seen about every 20 years",
} as const;

/**
 * A flow compared with a normal flood (one seen about every 2 years), from its % of that
 * level: "2.2× higher than a normal flood", or "47% of a normal flood" below it.
 */
export function vsNormalFlood(pct: number | null | undefined): string | null {
  if (pct == null || !Number.isFinite(pct)) return null;
  if (pct >= 105) return `${(pct / 100).toFixed(1)}× higher than a normal flood`;
  if (pct >= 95) return "about as high as a normal flood";
  return `${Math.round(pct)}% of a normal flood`;
}

/** Names in plain English: "A", "A and B", "A, B and 2 more". */
function nameList(names: string[]): string {
  if (names.length <= 2) return names.join(" and ");
  if (names.length === 3) return `${names[0]}, ${names[1]} and ${names[2]}`;
  return `${names[0]}, ${names[1]} and ${names.length - 2} more`;
}

/**
 * One sentence for the top of the home page: "1 river at High: Parana at Rosario. All
 * others normal." Rivers without a recent forecast are named as such, never counted as normal.
 */
export function statusSentence(places: { name: string; highest_level: string | null; stale: boolean }[]): string {
  if (places.length === 0) return "No rivers are being watched yet.";
  const fresh = places.filter((p) => !p.stale && isRiskLevel(p.highest_level));
  const unknown = places.length - fresh.length;
  const parts: string[] = [];
  for (const level of ["Severe", "High", "Elevated"] as const) {
    const names = fresh.filter((p) => p.highest_level === level).map((p) => p.name);
    if (names.length) parts.push(`${names.length} ${names.length === 1 ? "river" : "rivers"} at ${level}: ${nameList(names)}.`);
  }
  const low = fresh.filter((p) => p.highest_level === "Low").length;
  if (parts.length === 0 && low > 0) parts.push(low === 1 ? "The river we watch is normal for the next 7 days." : `All ${low} rivers are normal for the next 7 days.`);
  else if (low > 0) parts.push(low === 1 ? "The other river is normal." : "All others normal.");
  if (unknown > 0) parts.push(`${unknown} ${unknown === 1 ? "river has" : "rivers have"} no recent forecast.`);
  return parts.join(" ");
}

/** How old the data is, for the top bar; old (over 12 hours) data gets a clear warning. */
export function freshness(computedAt: string | null | undefined, now: Date = new Date()): { text: string; old: boolean } {
  if (!computedAt) return { text: "No forecasts yet", old: true };
  const hours = (now.getTime() - new Date(computedAt).getTime()) / 3_600_000;
  if (!(hours <= STALE_AFTER_HOURS)) {
    const h = Math.floor(hours);
    const age = h >= 48 ? `${Math.floor(h / 24)} days` : `${h} hours`;
    return { text: `Data is ${age} old and may be out of date`, old: true };
  }
  return { text: `Updated ${ageLabel(computedAt, now)}`, old: false };
}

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

/** The highest of several levels; Low when none is known. */
export function worstLevel(levels: (string | null | undefined)[]): RiskLevel {
  return levels.reduce<RiskLevel>((a, l) => (isRiskLevel(l) && LEVELS.indexOf(l) > LEVELS.indexOf(a) ? l : a), "Low");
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
  const counts: Record<RiskLevel | "unknown", number> = { Low: 0, Elevated: 0, High: 0, Severe: 0, unknown: 0 };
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
