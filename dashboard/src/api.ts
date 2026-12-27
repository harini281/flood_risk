// Calls to the flood alert API. Public pages read only /public/*; the admin page sends the
// admin token in a header, and the token is never stored by this module.

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export const TELEGRAM_BOT = import.meta.env.VITE_TELEGRAM_BOT ?? "nexor_flood_alert_bot";

/** The link behind "Get Telegram alerts": the bot subscribes the chat to this place. */
export function telegramSignUpUrl(locationId: number): string {
  return `https://t.me/${TELEGRAM_BOT}?start=sub_${locationId}`;
}

export interface PublicLocation {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  river_latitude: number;
  river_longitude: number;
  highest_level: string | null;
  highest_level_date: string | null;
  computed_at: string | null;
  stale: boolean;
  /** The level on each forecast day, for the 7 day strip. */
  strip: { date: string; level: string }[];
  /** "pilot", or "showcase" for a well known river on the world map. */
  kind: string;
  river_name: string | null;
  continent: string;
  /** The place's own time zone, for tooltips. */
  timezone: string | null;
  /** Highest forecast mean flow in the next 7 days, as % of the 2 year flood level. */
  peak_pct_2y: number | null;
}

/** Model estimates and forecasts for the hydrograph. None of it is a measurement. */
export interface Series {
  timezone: string;
  utc_offset_seconds: number;
  /** GloFAS river discharge for the last 30 days, ending yesterday (m³/s). */
  past_discharge: { date: string; m3s: number | null }[];
  /** Daily rain, as days in the place's time zone (mm). */
  past_rain: { date: string; mm: number | null }[];
  forecast_rain: { date: string; mm: number | null }[];
  rain_last_24h_mm: number | null;
  /** The next 48 hours; times are local to the place (see utc_offset_seconds). */
  hourly_rain: { time: string; mm: number | null }[];
}

/** A nearby 5 km river cell. */
export interface Cell {
  river_lat: number;
  river_lon: number;
  mean_discharge_m3s: number;
  distance_km: number;
  is_nearest: boolean;
}

export interface ForecastDay {
  date: string;
  p2: number;
  p5: number;
  p20: number;
  level: string;
  closest_approach_pct: number | null;
  discharge: { mean: number; max: number; p25: number; p75: number } | null;
}

export interface PublicLocationDetail extends PublicLocation {
  flood_levels: FloodLevels | null;
  days: ForecastDay[];
  series: Series | null;
  candidates: Cell[];
  /** Names the official warning service for this place, where we know it. */
  authority_line?: string | null;
}

export interface FloodLevels {
  level_2y: number;
  level_5y: number;
  level_20y: number;
}

export interface SubscriberCount {
  location_id: number;
  name: string;
  river_confirmed: boolean;
  active_telegram: number;
  active_email: number;
  stopped: number;
}

export interface JobRun {
  id: number;
  job_name: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  summary: Record<string, unknown> | null;
  error: string | null;
}

export interface JobsResponse {
  scheduler_enabled: boolean;
  next_run_at: string | null;
  runs: JobRun[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError("Could not reach the flood alert service. Check your connection and try again.", 0);
  }
  if (!response.ok) {
    let detail = "";
    try {
      detail = (await response.json()).detail ?? "";
    } catch {
      /* not JSON */
    }
    const messages: Record<number, string> = {
      401: "The admin token is missing.",
      403: "That admin token is not valid.",
      404: "That place was not found.",
      409: "Another alert check is already running. Try again in a minute.",
      429: "Too many requests. Please wait a minute and try again.",
      503: "The forecast service is busy right now. Please try again in a minute.",
    };
    // The explorer's own words ("no river data near this point") are clearer than ours.
    const own = [404, 422, 502].includes(response.status) && typeof detail === "string" && detail.length > 20;
    throw new ApiError(
      (own ? detail : messages[response.status]) ?? `The service returned an error (${response.status})${detail ? `: ${detail}` : ""}.`,
      response.status,
    );
  }
  return response.json() as Promise<T>;
}

export const fetchLocations = () => request<PublicLocation[]>("/public/locations");

export const fetchLocation = (id: number) => request<PublicLocationDetail>(`/public/locations/${id}`);

const admin = (token: string) => ({ headers: { "X-Admin-Token": token } });

export const fetchSubscriberCounts = (token: string) =>
  request<SubscriberCount[]>("/admin/subscriber-counts", admin(token));

export const fetchJobs = (token: string) => request<JobsResponse>("/admin/jobs", admin(token));

export const runAlertCheck = (token: string) =>
  request<Record<string, unknown>>("/admin/alerts/run", { method: "POST", ...admin(token) });

/** A point explored on demand: never saved as a location. */
export interface ExploreResult {
  requested_latitude: number;
  requested_longitude: number;
  river_latitude: number;
  river_longitude: number;
  candidates: Cell[];
  small_stream: { message: string; larger: Cell | null } | null;
  warning: string | null;
  highest_level: string | null;
  highest_level_date: string | null;
  computed_at: string;
  flood_levels: FloodLevels;
  days: ForecastDay[];
  strip: { date: string; level: string }[];
  series: Series | null;
  /** Names the official warning service for this place, where we know it. */
  authority_line?: string | null;
}

export interface Place {
  name: string | null;
  region: string | null;
  subregion: string | null;
  country: string | null;
  country_code: string | null;
  lat: number;
  lon: number;
}

export function exploreAt(lat: number, lon: number, river?: { lat: number; lon: number }) {
  const q = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  if (river) {
    q.set("river_lat", String(river.lat));
    q.set("river_lon", String(river.lon));
  }
  return request<ExploreResult>(`/public/explore?${q.toString()}`);
}

export const searchPlacesPublic = (query: string) =>
  request<Place[]>(`/public/places/search?q=${encodeURIComponent(query)}`);

/** "Hanwella, Western, Sri Lanka": enough to pick the right one of several. */
export function placeLabel(p: Place): string {
  return [p.name, p.region, p.country].filter(Boolean).join(", ");
}

/** The fixed "what to do" checklist per level, and whether an expert has reviewed it. */
export interface Checklist {
  levels: Record<string, string[]>;
  reviewed_by: string | null;
  reviewed_on: string | null;
}

export const fetchChecklist = () => request<Checklist>("/public/prepare");

export interface Overview {
  last_updated: string | null;
  stale: boolean;
  latest_check: { status: string; started_at: string; finished_at: string | null } | null;
  activity_days: number;
  activity: { alert: number; all_clear: number; test: number; failed: number };
}

export const fetchOverview = () => request<Overview>("/public/overview");

/** A past flood that can be replayed. */
export interface ReplayChoice {
  id: string;
  name: string;
  river: string;
  place: string;
}

/** The past US floods that can be replayed, then one of them, day by day. */
export const fetchReplays = () => request<ReplayChoice[]>("/public/replays");
export const fetchReplay = (id: string) => request<import("./mission").Replay>(`/public/replays/${encodeURIComponent(id)}`);
