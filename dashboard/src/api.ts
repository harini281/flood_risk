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
  flood_levels: { level_2y: number; level_5y: number; level_20y: number } | null;
  days: ForecastDay[];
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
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
    };
    throw new ApiError(
      messages[response.status] ?? `The service returned an error (${response.status})${detail ? `: ${detail}` : ""}.`,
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
