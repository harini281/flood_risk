// Calls for the admin dashboard. They use the signed-in admin's own session: the server refuses
// everyone else, so nothing here is a secret.
import { call, type RiverCandidate } from "./account";
import type { JobRun, JobsResponse } from "./api";

export interface Overview {
  computed_at: string;
  locations: { total: number; confirmed: number; levels: Record<string, number> };
  users: { total: number; new_7d: number; verified: number; telegram_linked: number; admins: number; signed_in: number };
  saved: { properties: number; reports: number; places: number; trips: number };
  alerts: { days: AlertDay[] };
  system: {
    scheduler_enabled: boolean;
    next_check_at: string | null;
    last_check: JobRun | null;
    checks_7d: number;
    failed_checks_7d: number;
    telegram_ready: boolean;
    email_ready: boolean;
  };
}
export interface AlertDay { date: string; sent: number; failed: number }
export interface Watched {
  id: number; name: string; river_confirmed: boolean; on_map: boolean; lat: number; lon: number;
  level: string | null; risk_date: string | null; checked_at: string | null; subscribers: number;
}
export interface AlertRow {
  source: string; name: string | null; kind: string; level: string | null; risk_date: string | null; status: string; sent_at: string;
}
export interface UserRow {
  id: number; email: string; is_admin: boolean; verified: boolean; telegram_linked: boolean;
  properties: number; places: number; trips: number; created_at: string; last_sign_in: string | null;
}
export interface UserPage { total: number; page: number; page_size: number; users: UserRow[] }

export const fetchOverview = () => call<Overview>("/admin/overview");
export const fetchWatchlist = () => call<Watched[]>("/admin/watchlist");
export const fetchAlerts = () => call<AlertRow[]>("/admin/alerts");
export const fetchUsers = (page: number) => call<UserPage>(`/admin/users?page=${page}`);
export const fetchJobs = () => call<JobsResponse>("/admin/jobs");
export const runAlertCheck = () => call<Record<string, unknown>>("/admin/alerts/run", "POST");

export const riverChoices = (lat: number, lon: number) =>
  call<{ candidates: RiverCandidate[]; warning: string | null }>(`/river-candidates?lat=${lat}&lon=${lon}`);
export const addWatched = (place: { name: string; lat: number; lon: number; river_lat: number; river_lon: number }) =>
  call<{ id: number }>("/locations", "POST", { ...place, on_map: true });
export const changeRiver = (id: number, river: { river_lat: number; river_lon: number }) =>
  call<{ id: number }>(`/locations/${id}/river`, "PATCH", river);
export const removeWatched = (id: number) => call<void>(`/locations/${id}`, "DELETE");
