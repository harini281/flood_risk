// Property flood intelligence: the shapes the API returns, and the few sums the pages need.
import { request } from "./api";

/** What sort of information something is. Shown next to every number. */
export type Kind = "official" | "observed" | "estimated" | "forecast" | "simulated";
export const KIND_WORDS: Record<Kind, string> = {
  official: "Official", observed: "Observed", estimated: "Estimated", forecast: "Forecast", simulated: "Simulated",
};

export interface Layer<T> {
  label: string;
  kind: Kind;
  source: string;
  url: string;
  status: "ok" | "none" | "unavailable";
  note: string | null;
  fetched_at: string | null;
  data: T | null;
}
export interface Zone {
  zone: string | null; subtype: string | null; special_flood_hazard_area: boolean;
  base_flood_elevation_ft: number | null; depth_ft: number | null; datum: string | null; map_id: string | null; official: boolean;
}
export type Stage = "no_flooding" | "action" | "minor" | "moderate" | "major";
export interface Gauge {
  id: string; name: string; lat: number; lon: number; distance_mi: number; stage: Stage | null; height_ft?: number | null;
  observed_at: string | null; forecast: { stage: Stage; height_ft: number | null; at: string } | null;
  flood_stage_ft?: number | null; record_crests?: { date: string; height_ft: number }[];
}
export interface FloodAlert {
  event: string; headline: string | null; areaDesc: string | null; severity: string | null; sent: string | null;
  ends: string | null; expires: string | null; senderName: string | null;
}
export interface Factor { key: string; label: string; because: string; weight: number; points: number | null }
export interface Property {
  lat: number; lon: number; computed_at: string;
  layers: {
    county: Layer<{ name: string; state: string }>;
    fema_zone: Layer<Zone>;
    elevation: Layer<{ ground_ft: number; survey_date: string | null; above_surroundings_ft: number | null }>;
    soil: Layer<{ name: string | null; group: string | null; drainage: string | null; flooding: string | null; water_table_ft: number | null }>;
    watershed: Layer<{ code: string; name: string; area_sq_mi: number }>;
    paved: Layer<{ percent: number }>;
    alerts: Layer<{ alerts: FloodAlert[] }>;
    gauges: Layer<{ gauges: Gauge[] }>;
    disasters: Layer<{ events: { date: string; title: string; number: number }[] }>;
  };
  exposure: {
    value: number | null; band: string | null; coverage: number; confidence: "High" | "Medium" | "Low" | null;
    why_not: string | null; adjusted?: string | null; factors: Factor[]; weights_version: string; weights_status: string;
  };
  zone_meaning: string | null;
  flood_depth: { feet: number; how: string } | null;
  estimates: { key: string; label: string; level: "Lower" | "Medium" | "Higher" | null; basis: string }[];
  summary: string[];
}
export interface Monitor {
  computed_at: string; alerts: FloodAlert[] | null; alerts_at: string | null;
  rivers: { name: string; gauge: Gauge | null; failed: boolean }[];
}

/** POST keeps the address out of URLs and logs. */
export const findAddress = (address: string) =>
  request<{ address: string; lat: number; lon: number }[]>("/public/property/find", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ address }),
  });
export const fetchProperty = (lat: number, lon: number) => request<Property>(`/public/property?lat=${lat}&lon=${lon}`);
export const fetchMonitor = () => request<Monitor>("/public/monitor");

export const STAGE_WORDS: Record<Stage, string> = {
  no_flooding: "Below flood stage", action: "Near flood stage", minor: "Minor flooding", moderate: "Moderate flooding", major: "Major flooding",
};
export const STAGES = Object.keys(STAGE_WORDS) as Stage[];

export function when(iso: string | null | undefined): string {
  const d = iso ? new Date(iso) : null;
  return d && !Number.isNaN(+d)
    ? d.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" })
    : "unknown time";
}

/** "2011-05-10" as "May 10, 2011", without shifting the day by time zone. */
export const day = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });

/** Alerts per event type, most urgent type first. */
const URGENCY = ["Flash Flood Warning", "Flood Warning", "Flood Watch", "Flood Advisory"];
export function countEvents(alerts: FloodAlert[]): [string, number][] {
  const counts = new Map<string, number>();
  for (const a of alerts) counts.set(a.event, (counts.get(a.event) ?? 0) + 1);
  const rank = (e: string) => (URGENCY.indexOf(e) + 100) % 100;
  return [...counts].sort((a, b) => rank(a[0]) - rank(b[0]));
}
export const byUrgency = (alerts: FloodAlert[]) => {
  const order = countEvents(alerts).map(([e]) => e);
  return [...alerts].sort((a, b) => order.indexOf(a.event) - order.indexOf(b.event));
};
