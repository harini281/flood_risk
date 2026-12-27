// Pure logic for the command centre: KPI counts, the map's 3D or 2D choice, the alert
// activity donut and the historical replay. Every number comes from the API or the
// exported backtest file; nothing here makes data up.
import { isRiskLevel, LEVELS, type RiskLevel } from "./risk";

export interface Kpi {
  total: number;
  counts: Record<RiskLevel | "unknown", number>;
  /** Share of all monitored places, 0 to 1. */
  shares: Record<RiskLevel | "unknown", number>;
}

/** Counts of places by their highest level in the next 7 days ("unknown" before a check or when stale). */
export function kpis(places: { highest_level: string | null; stale?: boolean }[]): Kpi {
  const counts = { Low: 0, Elevated: 0, High: 0, Severe: 0, unknown: 0 } as Record<RiskLevel | "unknown", number>;
  for (const p of places) {
    const level = !p.stale && isRiskLevel(p.highest_level) ? p.highest_level : "unknown";
    counts[level] += 1;
  }
  const total = places.length;
  const shares = Object.fromEntries(
    Object.entries(counts).map(([k, n]) => [k, total ? n / total : 0]),
  ) as Record<RiskLevel | "unknown", number>;
  return { total, counts, shares };
}

export type MapMode = "3d" | "2d" | "leaflet";

export interface DeviceInfo {
  webgl: boolean;
  reducedMotion: boolean;
  /** navigator.hardwareConcurrency, when the browser says. */
  cores?: number;
  /** The browser's data-saver setting. */
  saveData?: boolean;
}

/**
 * Which map to start with. No WebGL: the Leaflet map. Slow device, data saver or a
 * request for less motion: the flat (2D) WebGL map. Otherwise 3D with terrain.
 */
export function startMode(d: DeviceInfo): MapMode {
  if (!d.webgl) return "leaflet";
  if (d.reducedMotion || d.saveData || (d.cores !== undefined && d.cores <= 2)) return "2d";
  return "3d";
}

export function detectDevice(): DeviceInfo {
  let webgl = false;
  try {
    const canvas = document.createElement("canvas");
    webgl = !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    webgl = false;
  }
  const nav = typeof navigator !== "undefined" ? (navigator as Navigator & { connection?: { saveData?: boolean } }) : undefined;
  return {
    webgl,
    reducedMotion: typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
    cores: nav?.hardwareConcurrency,
    saveData: nav?.connection?.saveData,
  };
}

/** Which columns get a name label: rivers at Elevated or above, and the selected one. Labelling
 *  every river crowds the world view until names overlap and get cut off. */
export function labelled<T extends { id: number; level: string | null }>(columns: T[], selected?: number | null): T[] {
  return columns.filter((c) => c.id === selected || (c.level !== null && c.level !== "Low"));
}

/** Column height in metres for a % of the 2 year level: 100% is 600 km tall on the world view. */
export const METRES_PER_PCT = 6000;
export function columnHeight(pct: number | null | undefined, scale = 1): number {
  return pct == null || !Number.isFinite(pct) ? 0 : Math.max(0, Math.min(pct, 400)) * METRES_PER_PCT * scale;
}

export interface Activity {
  alert: number;
  all_clear: number;
  test: number;
  failed: number;
}

export interface DonutSlice {
  key: keyof Activity;
  label: string;
  value: number;
  /** Start and end as fractions of the circle. */
  from: number;
  to: number;
}

const ACTIVITY_LABELS: Record<keyof Activity, string> = {
  alert: "Alerts sent",
  all_clear: "All clears sent",
  test: "Test messages",
  failed: "Failed sends",
};

export function donutSlices(a: Activity): { total: number; slices: DonutSlice[] } {
  const keys: (keyof Activity)[] = ["alert", "all_clear", "test", "failed"];
  const total = keys.reduce((n, k) => n + a[k], 0);
  let at = 0;
  const slices = keys.map((key) => {
    const value = a[key];
    const from = at;
    at += total ? value / total : 0;
    return { key, label: ACTIVITY_LABELS[key], value, from, to: at };
  });
  return { total, slices };
}

// --- historical replay -------------------------------------------------------------

export interface ReplayDay {
  date: string;
  discharge: number | null;
  pct_2y: number | null;
  level: string | null;
  rain_mm: number | null;
}

export interface Replay {
  id: string;
  label: string;
  name: string;
  river: string;
  place: string;
  cell: { lat: number; lon: number };
  flood_levels: { level_2y: number; level_5y: number; level_20y: number };
  years_used: number;
  known_flood_periods: [string, string][];
  source: string;
  /** The gauge's real crest, from the National Weather Service. */
  crest?: { date: string; feet: number; source: string };
  days: ReplayDay[];
}

export interface ReplayFrame {
  day: ReplayDay;
  index: number;
  /** Days up to and including this one, for the charts. */
  soFar: ReplayDay[];
  /** The highest level so far in the replay. */
  highestSoFar: RiskLevel | null;
  inKnownFlood: boolean;
}

export function replayFrame(replay: Replay, index: number): ReplayFrame {
  const i = Math.max(0, Math.min(index, replay.days.length - 1));
  const soFar = replay.days.slice(0, i + 1);
  let highest: RiskLevel | null = null;
  for (const d of soFar) {
    if (isRiskLevel(d.level) && (highest === null || LEVELS.indexOf(d.level) > LEVELS.indexOf(highest))) highest = d.level;
  }
  const day = replay.days[i];
  return {
    day,
    index: i,
    soFar,
    highestSoFar: highest,
    inKnownFlood: replay.known_flood_periods.some(([s, e]) => s <= day.date && day.date <= e),
  };
}
