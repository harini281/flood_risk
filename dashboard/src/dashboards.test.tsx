// @vitest-environment jsdom
// The user dashboard and the admin dashboard: who sees what, and the main actions.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import axe from "axe-core";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { changeWords } from "./pages/DashboardPage";
import { memoryStorage } from "./testStorage";

const NOW = new Date().toISOString();
const result = JSON.parse(readFileSync(join(__dirname, "testData", "property.json"), "utf8"));
const me = (is_admin: boolean) => ({ user: { email: "ana@example.com", email_verified: true, telegram_linked: false, created_at: NOW, csrf_token: "csrf", is_admin } });
const report = (id: number, score: number) => ({ id, score, band: "Very large", zone: "AE", created_at: NOW });
const saved = { id: 7, address: "100 SAMPLE ST, MEMPHIS, TN", lat: 35.1495, lon: -90.049, created_at: NOW, reports: [report(3, 75), report(2, 70)] };
const run = { id: 1, job_name: "manual_alert_check", started_at: NOW, finished_at: NOW, status: "success", summary: { locations_scored: 16 }, error: null };
const overview = {
  computed_at: NOW,
  locations: { total: 2, confirmed: 1, levels: { Severe: 0, High: 1, Elevated: 0, Low: 0, "Not checked": 1 } },
  users: { total: 30, new_7d: 4, verified: 20, telegram_linked: 5, admins: 1, signed_in: 3 },
  saved: { properties: 9, reports: 12, places: 8, trips: 2 },
  alerts: { days: Array.from({ length: 14 }, (_, i) => ({ date: `2026-12-${String(i + 1).padStart(2, "0")}`, sent: i === 13 ? 3 : 0, failed: i === 13 ? 1 : 0 })) },
  system: { scheduler_enabled: true, next_check_at: NOW, last_check: run, checks_7d: 28, failed_checks_7d: 0, telegram_ready: true, email_ready: false },
};
const river = (lat: number, flow: number, near: boolean, km = 2) => ({ river_lat: lat, river_lon: -90, mean_discharge_m3s: flow, distance_km: km, is_nearest: near });

let answers: Record<string, unknown>;
let sent: { method: string; path: string; body: unknown; csrf: string | null }[];
const base = (admin: boolean): Record<string, unknown> => ({
  "GET /auth/me": me(admin),
  "GET /auth/config": { telegram_login: false, telegram_bot: null },
  "GET /me/properties": [saved],
  "GET /me/properties/7/reports/3": { ...report(3, 75), address: saved.address, result },
  "GET /me/places/outlook": [], "GET /trips": [], "GET /me/warnings": { items: [], unchecked: 0, checked_at: NOW },
  "GET /me/telegram": { connected: false, first_name: null, email_verified: true, places: [], trips: [] },
  "GET /public/property": result,
});
const adminAnswers = {
  "GET /admin/overview": overview,
  "GET /admin/watchlist": [
    { id: 1, name: "Mississippi at Memphis", river_confirmed: true, on_map: true, lat: 35, lon: -90, level: "High", risk_date: "2026-12-30", checked_at: NOW, subscribers: 2 },
    { id: 2, name: "Small Town", river_confirmed: false, on_map: false, lat: 36, lon: -91, level: null, risk_date: null, checked_at: null, subscribers: 0 },
  ],
  "GET /admin/alerts": [{ source: "Saved place", name: null, kind: "alert", level: "High", risk_date: "2026-12-30", status: "failed", sent_at: NOW }],
  "GET /admin/users": { total: 30, page: 1, page_size: 25, users: [{ id: 1, email: "a***@example.com", is_admin: true, verified: true, telegram_linked: false, properties: 1, places: 0, trips: 0, created_at: NOW, last_sign_in: NOW }] },
  "GET /admin/jobs": { scheduler_enabled: true, next_run_at: NOW, runs: [run] },
  "GET /places/search": [{ name: "Memphis", region: "Tennessee", subregion: null, country: "United States", country_code: "US", lat: 35.1, lon: -90 }],
  "GET /river-candidates": { candidates: [river(35.1, 20, true), river(35.2, 12000, false, 5)], warning: null },
  "POST /locations": { id: 3 },
};

beforeEach(() => {
  sent = [];
  vi.stubGlobal("localStorage", memoryStorage());
  vi.stubGlobal("sessionStorage", memoryStorage());
  vi.stubGlobal("confirm", () => true);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = new URL(url, "http://localhost").pathname;
    const method = init.method ?? "GET";
    sent.push({ method, path, body: init.body ? JSON.parse(String(init.body)) : null, csrf: new Headers(init.headers).get("X-CSRF-Token") });
    const body = answers[`${method} ${path}`];
    if (body === null) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(body ?? { detail: "not found" }), { status: body === undefined ? 404 : 200 });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const open = (hash: string) => {
  window.location.hash = hash;
  render(<App />);
};
const title = (name: string) => screen.findByRole("heading", { level: 1, name }, { timeout: 8000 });
const noProblems = async () => {
  const found = await axe.run(document.body, { rules: { "color-contrast": { enabled: false } }, resultTypes: ["violations"] });
  expect(found.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
};
const menu = () => within(screen.getByRole("navigation", { name: "Main" }));

describe("who sees the admin dashboard", () => {
  it("a visitor is asked to sign in, and no admin data is requested", async () => {
    answers = { "GET /auth/me": { user: null } };
    open("#/admin");
    await title("Admin");
    expect(menu().queryByText("Admin")).toBeNull();
    expect(menu().queryByText("My dashboard")).toBeNull();
    expect(sent.some((s) => s.path.startsWith("/admin"))).toBe(false);
  });

  it("a normal user is told it is not for them", async () => {
    answers = base(false);
    open("#/admin");
    await screen.findByText(/your account is not one/, {}, { timeout: 8000 });
    expect(menu().getByText("My dashboard")).toBeTruthy();
    expect(menu().queryByText("Admin")).toBeNull();
    expect(sent.some((s) => s.path.startsWith("/admin"))).toBe(false);
  });
});

describe("admin dashboard", () => {
  beforeEach(() => {
    answers = { ...base(true), ...adminAnswers };
  });

  it("shows totals, and every section passes the accessibility check", async () => {
    open("#/admin");
    await screen.findByText("4 new in 7 days", {}, { timeout: 8000 });
    expect(screen.getByText("1 at Elevated or above")).toBeTruthy();
    expect(screen.getByText("3 sent, 1 failed.")).toBeTruthy();
    await noProblems();
    for (const [tab, words] of [["Monitored places", "Small Town"], ["Alerts", "A saved place"], ["Users", "a***@example.com"], ["System", "Started by an admin"]]) {
      fireEvent.click(screen.getByRole("tab", { name: tab }));
      await screen.findByText(words);
      await noProblems();
    }
  }, 20000);

  it("adds a place on the river the admin picks, largest first", async () => {
    open("#/admin");
    fireEvent.click(await screen.findByRole("tab", { name: "Monitored places" }, { timeout: 8000 }));
    fireEvent.change(screen.getByLabelText("Town or city to monitor"), { target: { value: "Memphis" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByRole("button", { name: "Memphis, Tennessee, United States" }));
    fireEvent.click(await screen.findByRole("button", { name: "Add this place" }));
    await screen.findByText(/Memphis was added/);
    const post = sent.find((s) => s.method === "POST" && s.path === "/locations");
    expect(post).toMatchObject({ csrf: "csrf", body: { name: "Memphis", on_map: true, river_lat: 35.2, river_lon: -90 } });
  });

  it("shows how far each river is in miles, never km", async () => {
    open("#/admin");
    fireEvent.click(await screen.findByRole("tab", { name: "Monitored places" }, { timeout: 8000 }));
    fireEvent.change(screen.getByLabelText("Town or city to monitor"), { target: { value: "Memphis" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByRole("button", { name: "Memphis, Tennessee, United States" }));
    const picker = await screen.findByRole("group", { name: /Which river should Memphis follow/ });
    // 5 km and 2 km from the API.
    expect(within(picker).getAllByRole("radio").map((r) => r.closest("label")?.textContent)).toEqual([
      expect.stringMatching(/^3\.1 mi away, average flow /),
      expect.stringMatching(/^1\.2 mi away, average flow .*\(nearest\)$/),
    ]);
    expect(picker.textContent).not.toMatch(/\bkm\b/);
  });

  it("removes a place", async () => {
    answers["DELETE /locations/2"] = null;
    open("#/admin");
    fireEvent.click(await screen.findByRole("tab", { name: "Monitored places" }, { timeout: 8000 }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove Small Town" }));
    await waitFor(() => expect(sent.some((s) => s.method === "DELETE" && s.path === "/locations/2")).toBe(true));
  });

  it("offers to try again when the totals do not load", async () => {
    delete answers["GET /admin/overview"];
    open("#/admin");
    expect(await screen.findByRole("button", { name: "Try again" }, { timeout: 8000 })).toBeTruthy();
  });
});

describe("my dashboard", () => {
  beforeEach(() => {
    answers = base(false);
  });

  it("lists saved properties with their latest score and older reports", async () => {
    open("#/dashboard");
    await screen.findByRole("heading", { name: saved.address }, { timeout: 8000 });
    expect(screen.getByText("75")).toBeTruthy();
    expect(screen.getByText(/5 higher than the check before/)).toBeTruthy();
    expect(screen.getByText("Older reports (1)")).toBeTruthy();
    await noProblems();
  }, 20000);

  it("says what to do when nothing is saved", async () => {
    answers["GET /me/properties"] = [];
    open("#/dashboard");
    await screen.findByText("No saved properties yet", {}, { timeout: 8000 });
  });

  it("opens a saved report without a forecast that would be out of date", async () => {
    open("#/dashboard/properties/7/reports/3");
    await title(saved.address);
    expect(screen.getByText(/on the day of the report/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: /On that day/ })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: /Next 7 days/ })).toBeNull();
    await noProblems();
  }, 20000);

  it("compares scores only when both are known", () => {
    expect(changeWords([report(2, 60), report(1, 70)])).toBe("10 lower than the check before");
    expect(changeWords([report(2, 60), report(1, 60)])).toBe("Same as the check before");
    expect(changeWords([{ ...report(2, 0), score: null }, report(1, 60)])).toBeNull();
    expect(changeWords([report(1, 60)])).toBeNull();
  });
});

describe("saving a property", () => {
  const page = "#/property?lat=35.1495&lon=-90.049&name=100+SAMPLE+ST";
  it("visitors can check, and are asked to sign in only to save", async () => {
    answers = { "GET /auth/me": { user: null }, "GET /public/property": result };
    open(page);
    await screen.findByText(/out of 100/, {}, { timeout: 8000 });
    expect(await screen.findByRole("link", { name: "Sign in to save this property" })).toBeTruthy();
  });
  it("a signed-in user saves it", async () => {
    answers = { ...base(false), "POST /me/properties": saved };
    open(page);
    fireEvent.click(await screen.findByRole("button", { name: "Save this property" }, { timeout: 8000 }));
    await screen.findByRole("link", { name: /Open my dashboard/ });
    expect(sent.find((s) => s.method === "POST" && s.path === "/me/properties")?.body).toEqual({ address: "100 SAMPLE ST", lat: 35.1495, lon: -90.049 });
  });
});
