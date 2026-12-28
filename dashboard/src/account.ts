// Calls for signed-in users: accounts, place search and trips.
// The session lives in an httpOnly cookie the page cannot read. The CSRF token comes back
// from sign-in and /auth/me and is kept in this module's memory only, never in storage.
import { API_URL, ApiError } from "./api";
import type { Property } from "./property";

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export interface Me {
  email: string;
  email_verified: boolean;
  telegram_linked: boolean;
  created_at: string;
  /** May open the admin dashboard. The server checks this again on every admin request. */
  is_admin?: boolean;
  csrf_token: string;
}

export interface Place {
  name: string;
  region: string | null;
  subregion: string | null;
  country: string | null;
  country_code: string | null;
  lat: number;
  lon: number;
}

export interface RiverCandidate {
  river_lat: number;
  river_lon: number;
  mean_discharge_m3s: number;
  distance_km: number;
  is_nearest: boolean;
}

export interface Stop {
  id: number;
  position: number;
  name: string;
  region: string | null;
  country: string | null;
  country_code: string | null;
  lat: number;
  lon: number;
  arrive: string;
  leave: string;
  river: { lat: number; lon: number; mean_discharge_m3s: number | null; distance_km: number | null };
  river_candidates: RiverCandidate[];
  river_warning: string | null;
  /** Set when the stop may follow a small stream; `larger` is the river to switch to. */
  small_stream: { message: string; larger: RiverCandidate | null } | null;
}

export interface Trip {
  id: number;
  name: string;
  alerts_enabled: boolean;
  created_at: string;
  start: string | null;
  end: string | null;
  stops: Stop[];
  /** 2 for trips made with the planner (route rivers), 1 for older stop-by-stop trips. */
  version?: 1 | 2;
  travel_mode?: TravelMode;
  travelers?: Traveler[];
  alert_level?: AlertLevel;
  regular?: boolean;
  share_expires_at?: string | null;
}

export type TravelMode = "car" | "bus_train" | "walking" | "bike";
export type Traveler = "adults" | "children" | "older" | "pets";
export type AlertLevel = "Elevated" | "High" | "Severe";

export interface NewPlan {
  name: string;
  places: Pick<Place, "name" | "region" | "country" | "country_code" | "lat" | "lon">[];
  start_date: string;
  end_date: string;
  travel_mode: TravelMode;
  travelers: Traveler[];
  alert_level: AlertLevel;
  regular: boolean;
}

export interface MonthHistoryRow {
  month: number;
  years_with_data: number;
  years_above_2y: number;
  first_year: number | null;
  last_year: number | null;
}

export interface Crossing {
  river_lat: number;
  river_lon: number;
  mean_discharge_m3s: number;
  km: number;
  name: string;
  /** Level per forecast day (ISO date), within the trip window. */
  days: Record<string, string | null>;
  history: MonthHistoryRow[] | null;
  error: string | null;
}

export interface PlanView {
  name: string;
  start: string | null;
  end: string | null;
  regular: boolean;
  travel_mode: TravelMode | null;
  travelers: Traveler[];
  alert_level: AlertLevel | null;
  places: { name: string; region: string | null; country: string | null; lat: number; lon: number }[];
  plan: {
    window: { start: string; end: string };
    forecast_days: string[];
    days_beyond_forecast: number;
    route: {
      label: string;
      /** "road" from OpenRouteService, or "straight" when routing was not available. */
      source?: "road" | "straight";
      /** Why the straight line was used, in plain words. */
      note?: string | null;
      /** Required credit for OpenRouteService routes. */
      attribution?: string | null;
      length_km: number;
      points: [number, number][];
    } | null;
    crossings: Crossing[];
    error: string | null;
    day_levels?: Record<string, string | null>;
    /** Rivers on the route beyond the ones checked (only the largest are checked). */
    unchecked_count?: number;
    /** Checked rivers whose forecast did not load. */
    failed_count?: number;
    /** False when any river is unchecked or failed: then there is never an overall Low. */
    complete?: boolean;
    worst?: { date: string; level: string } | null;
    best_day?: { date: string; level: string } | null;
    history_title?: string | null;
    history_note?: string | null;
  };
  checklist: { reviewed: boolean; label: string | null; level: string; sections: { title: string; items: string[] }[] };
  official_line: string;
  authority_line: string | null;
  generated_at: string;
  sources: string[];
  /** Owner only. */
  trip?: Trip;
  telegram_linked?: boolean;
  /** Share link only. */
  shared?: boolean;
  expires_at?: string;
}

export interface OutlookDay {
  date: string;
  level: string | null;
  p2?: number;
  p5?: number;
  closest_approach_pct?: number | null;
  rain_mm?: number | null;
  note?: string;
}

export interface MonthHistory {
  month: number;
  years_with_data: number;
  years_above_2y: number;
  first_year: number | null;
  last_year: number | null;
}

export interface StopOutlook extends Stop {
  mode: "past" | "forecast" | "history";
  official_line: string;
  days?: OutlookDay[];
  highest?: { level: string; date: string } | null;
  prepare?: string[];
  flood_levels?: { level_2y: number; level_5y: number; level_20y: number };
  history?: { note: string; level_2y: number; months: MonthHistory[] };
  error?: string;
}

export interface TripOutlook {
  trip: Trip;
  today: string;
  stops: StopOutlook[];
  summary: {
    highest: { level: string; date: string; stop_id: number; stop_name: string } | null;
    stops_beyond_forecast: number;
    stops_with_errors: number;
  };
  prepare: { level: string | null; items: string[]; reviewed_by: string | null; reviewed_on: string | null };
  official_line: string;
  authority_line: string | null;
  telegram_linked: boolean;
}

export interface NewStop {
  name: string;
  region?: string | null;
  country?: string | null;
  country_code?: string | null;
  lat: number;
  lon: number;
  arrive: string;
  leave: string;
}

export async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      credentials: "include",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Could not reach the flood alert service. Check your connection and try again.", 0);
  }
  if (response.status === 204) return undefined as T;
  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    /* not JSON */
  }
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    let message: string;
    if (typeof detail === "string") message = detail;
    else if (Array.isArray(detail) && response.status === 422) message = "Please check the form: some values are not valid.";
    else message = `The service returned an error (${response.status}).`;
    if (response.status === 429 && typeof detail !== "string") message = "Too many requests. Please wait a minute.";
    throw new ApiError(message, response.status);
  }
  return data as T;
}

export const getMe = () => call<{ user: Me | null }>("/auth/me");
export const signUp = (email: string, password: string) =>
  call<{ message: string }>("/auth/signup", "POST", { email, password });
export const signIn = (email: string, password: string) => call<Me>("/auth/signin", "POST", { email, password });
export const signOut = () => call<{ message: string }>("/auth/signout", "POST");
export const verifyEmail = (token: string) => call<{ message: string }>("/auth/verify", "POST", { token });
export const resendVerification = () => call<{ message: string }>("/auth/verify/resend", "POST");
export const forgotPassword = (email: string) => call<{ message: string }>("/auth/password/forgot", "POST", { email });
export const resetPassword = (token: string, password: string) =>
  call<{ message: string }>("/auth/password/reset", "POST", { token, password });
export const changePassword = (current_password: string, new_password: string) =>
  call<{ message: string }>("/me/password", "POST", { current_password, new_password });
export const telegramLink = () => call<{ url: string; expires_in_minutes: string }>("/me/telegram/link", "POST");
export const telegramUnlink = () => call<{ message: string }>("/me/telegram/unlink", "POST");
export const deleteAccount = (password: string) => call<{ message: string }>("/me/delete", "POST", { password });

/** The fields Telegram's login widget passes to its callback, signed by Telegram. */
export interface TelegramAuthData {
  id: number;
  first_name?: string;
  last_name?: string;
  username?: string;
  photo_url?: string;
  auth_date: number;
  hash: string;
}

export const getAuthConfig = () => call<{ telegram_login: boolean; telegram_bot: string | null }>("/auth/config");
export const telegramLogin = (data: TelegramAuthData) => call<Me>("/auth/telegram", "POST", data);
export const telegramWidgetLink = (data: TelegramAuthData) => call<Me>("/me/telegram/widget", "POST", data);

export const searchPlaces = (q: string) => call<Place[]>(`/places/search?q=${encodeURIComponent(q)}`);
export const listTrips = () => call<Trip[]>("/trips");
export const createTrip = (name: string) => call<Trip>("/trips", "POST", { name });
export const getTripOutlook = (id: number) => call<TripOutlook>(`/trips/${id}/outlook`);
export const updateTrip = (
  id: number,
  change: { name?: string; alerts_enabled?: boolean; regular?: boolean; alert_level?: AlertLevel },
) => call<Trip>(`/trips/${id}`, "PATCH", change);
export const getTrip = (id: number) => call<Trip>(`/trips/${id}`);
export const createPlan = (plan: NewPlan) => call<Trip>("/trips/plan", "POST", plan);
export const getTripPlan = (id: number) => call<PlanView>(`/trips/${id}/plan`);
export const shareTrip = (id: number) => call<{ token: string; expires_at: string }>(`/trips/${id}/share`, "POST");
export const unshareTrip = (id: number) => call<void>(`/trips/${id}/share`, "DELETE");
export const getSharedTrip = (token: string) => call<PlanView>(`/shared-trips/${encodeURIComponent(token)}`);
export const deleteTrip = (id: number) => call<void>(`/trips/${id}`, "DELETE");
export const addStop = (tripId: number, stop: NewStop) => call<Stop>(`/trips/${tripId}/stops`, "POST", stop);
export const updateStop = (
  tripId: number,
  stopId: number,
  change: { arrive?: string; leave?: string; river_lat?: number; river_lon?: number },
) => call<Stop>(`/trips/${tripId}/stops/${stopId}`, "PATCH", change);
export const deleteStop = (tripId: number, stopId: number) => call<void>(`/trips/${tripId}/stops/${stopId}`, "DELETE");

export const MIN_PASSWORD_LENGTH = 10;

/** A short hint about a new password; null when it is long enough. */
export function passwordHint(password: string): { ok: boolean; text: string } {
  if (password.length === 0) return { ok: false, text: `Use at least ${MIN_PASSWORD_LENGTH} characters.` };
  if (password.length < MIN_PASSWORD_LENGTH)
    return { ok: false, text: `${MIN_PASSWORD_LENGTH - password.length} more character${MIN_PASSWORD_LENGTH - password.length === 1 ? "" : "s"} needed.` };
  if (password.length < 14) return { ok: true, text: "Long enough. A few more words make it stronger." };
  return { ok: true, text: "Strong length." };
}

// --- saved places, warnings and Telegram alerts -----------------------------------------

export interface SavedPlace {
  id: number;
  label: string;
  /** Rounded to about 1 km before it was stored. */
  lat: number;
  lon: number;
  river_lat: number | null;
  river_lon: number | null;
  alerts_enabled: boolean;
}

export interface SavedPlaceOutlook extends SavedPlace {
  level: string | null;
  date: string | null;
  followed_lat: number | null;
  followed_lon: number | null;
}

export interface WarningItem {
  source: "place" | "trip" | "location";
  id: number | null;
  name: string;
  level: string;
  date: string;
  lat: number;
  lon: number;
  river_lat?: number;
  river_lon?: number;
}

export interface Warnings {
  items: WarningItem[];
  unchecked: number;
  checked_at: string;
}

export interface TelegramStatus {
  /** False when the server has no bot token, so nothing can be sent. */
  ready?: boolean;
  connected: boolean;
  first_name: string | null;
  email_verified: boolean;
  places: { id: number; label: string; alerts_enabled: boolean }[];
  trips: { id: number; name: string; alerts_enabled: boolean }[];
}

export const listSavedPlaces = () => call<SavedPlace[]>("/me/places");
export const savedPlacesOutlook = () => call<SavedPlaceOutlook[]>("/me/places/outlook");
export const savePlace = (place: { label: string; lat: number; lon: number; river_lat?: number; river_lon?: number }) =>
  call<SavedPlace>("/me/places", "POST", place);
export const updateSavedPlace = (id: number, change: { label?: string; alerts_enabled?: boolean }) =>
  call<SavedPlace>(`/me/places/${id}`, "PATCH", change);
export const deleteSavedPlace = (id: number) => call<void>(`/me/places/${id}`, "DELETE");
export const getWarnings = () => call<Warnings>("/me/warnings");
export const getTelegramStatus = () => call<TelegramStatus>("/me/telegram");
export const sendTelegramTest = () => call<{ message: string }>("/me/telegram/test", "POST");

// --- saved properties and their reports ---------------------------------------------------

export interface ReportSummary {
  id: number;
  score: number | null;
  band: string | null;
  zone: string | null;
  created_at: string;
}

export interface SavedProperty {
  id: number;
  address: string;
  lat: number;
  lon: number;
  created_at: string;
  /** Newest first. */
  reports: ReportSummary[];
}

export const listProperties = () => call<SavedProperty[]>("/me/properties");
export const saveProperty = (property: { address: string; lat: number; lon: number }) =>
  call<SavedProperty>("/me/properties", "POST", property);
export const removeProperty = (id: number) => call<void>(`/me/properties/${id}`, "DELETE");
export const checkPropertyAgain = (id: number) => call<ReportSummary>(`/me/properties/${id}/reports`, "POST");
export const getPropertyReport = (id: number, reportId: number) =>
  call<ReportSummary & { address: string; result: Property }>(`/me/properties/${id}/reports/${reportId}`);
