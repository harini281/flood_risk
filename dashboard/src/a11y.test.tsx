// @vitest-environment jsdom
// Automated accessibility check (axe-core) on every page, signed out, with sample API
// answers. jsdom has no layout, so colour contrast is checked in a real browser instead
// (scripts/a11y-browser.mjs); everything else axe checks here: names, labels, roles,
// headings, landmarks, lists, tables and ARIA.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import axe from "axe-core";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { memoryStorage } from "./testStorage";

const today = new Date();
const iso = (offset: number) => {
  const d = new Date(today);
  d.setDate(d.getDate() + offset);
  return d.toISOString().slice(0, 10);
};
const days = [0, 1, 2, 3, 4, 5, 6].map((i) => ({
  date: iso(i),
  p2: i === 2 ? 0.7 : 0.1,
  p5: i === 2 ? 0.2 : 0,
  p20: 0,
  level: i === 2 ? "High" : "Low",
  closest_approach_pct: 90,
  discharge: { mean: 400 + i * 10, max: 600, p25: 350, p75: 450 },
}));
const place = (id: number, name: string, level: string) => ({
  id,
  name,
  latitude: 6.9,
  longitude: 80.0,
  river_latitude: 6.925,
  river_longitude: 80.025,
  highest_level: level,
  highest_level_date: iso(2),
  computed_at: new Date().toISOString(),
  stale: false,
  strip: days.map((d) => ({ date: d.date, level: d.level })),
  kind: "showcase",
  river_name: name,
  continent: "Asia",
  timezone: "Asia/Colombo",
  peak_pct_2y: 104,
});
const detail = {
  ...place(1, "Kelani Ganga at Kaduwela", "High"),
  flood_levels: { level_2y: 475, level_5y: 607, level_20y: 777 },
  days,
  series: {
    timezone: "Asia/Colombo",
    utc_offset_seconds: 19800,
    past_discharge: [-3, -2, -1].map((i) => ({ date: iso(i), m3s: 300 })),
    past_rain: [-3, -2, -1].map((i) => ({ date: iso(i), mm: 5 })),
    forecast_rain: days.map((d) => ({ date: d.date, mm: 12 })),
    rain_last_24h_mm: 4,
    hourly_rain: [0, 1, 2].map((h) => ({ time: `${iso(0)}T0${h}:00`, mm: 1 })),
  },
  candidates: [],
};
const replay = JSON.parse(readFileSync(join(__dirname, "testData", "replay.json"), "utf8"));

const ROUTES: Record<string, unknown> = {
  "/auth/me": { user: null },
  "/auth/config": { telegram_login: false, telegram_bot: null },
  "/public/brand": { name: "Flood Intelligence", logo_url: "", primary_colour: "#1f8fb3", contact: "" },
  "/public/locations": [place(1, "Kelani Ganga at Kaduwela", "High"), place(2, "Rhine at Dusseldorf", "Low")],
  "/public/locations/1": detail,
  "/public/overview": {
    last_updated: new Date().toISOString(),
    stale: false,
    latest_check: { status: "success", started_at: new Date().toISOString(), finished_at: new Date().toISOString() },
    activity_days: 7,
    activity: { alert: 1, all_clear: 0, test: 2, failed: 0 },
  },
  "/public/replays": [{ id: "test-2016", name: replay.name, river: replay.river, place: replay.place }],
  "/public/replays/test-2016": replay,
  "/public/prepare": { levels: {}, reviewed: false },
  "/shared-trips/abcdefghijklmnop": {
    name: "Hill country",
    start: iso(0),
    end: iso(2),
    regular: false,
    travel_mode: "car",
    travelers: ["adults", "children"],
    alert_level: "High",
    places: [
      { name: "Colombo", region: "Western", country: "Sri Lanka", lat: 6.93, lon: 79.85 },
      { name: "Kandy", region: "Central", country: "Sri Lanka", lat: 7.29, lon: 80.63 },
    ],
    plan: {
      window: { start: iso(0), end: iso(2) },
      forecast_days: [iso(0), iso(1), iso(2)],
      days_beyond_forecast: 0,
      route: { label: "Approximate route. Rivers on your actual road may differ.", source: "straight", note: "Road routing is not set up.", attribution: null, length_km: 94, points: [[6.93, 79.85], [7.29, 80.63]] },
      crossings: [
        {
          river_lat: 6.975,
          river_lon: 80.075,
          mean_discharge_m3s: 120,
          km: 25,
          name: "River at km 25 from Colombo",
          days: { [iso(0)]: "Low", [iso(1)]: "Elevated", [iso(2)]: "Low" },
          history: null,
          error: null,
        },
      ],
      error: null,
      day_levels: { [iso(0)]: "Low", [iso(1)]: "Elevated", [iso(2)]: "Low" },
      worst: { date: iso(1), level: "Elevated" },
      best_day: { date: iso(0), level: "Low" },
      history_title: null,
      history_note: null,
    },
    checklist: {
      reviewed: false,
      label: "Draft, waiting for expert review",
      level: "Elevated",
      sections: [{ title: "For everyone", items: ["Check official warnings before you leave."] }],
    },
    official_line: "Follow official warnings from your national disaster authority",
    authority_line: "In Sri Lanka, that is the Disaster Management Centre (DMC).",
    generated_at: new Date().toISOString(),
    sources: ["GloFAS river forecasts via the Open-Meteo Flood API"],
    shared: true,
    expires_at: new Date(Date.now() + 5 * 86400000).toISOString(),
  },
};

beforeEach(() => {
  vi.stubGlobal("localStorage", memoryStorage());
  vi.stubGlobal("sessionStorage", memoryStorage());
  vi.stubGlobal("print", () => undefined);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = new URL(url, "http://localhost").pathname;
      const body = ROUTES[path];
      return new Response(JSON.stringify(body ?? { detail: "not found" }), { status: body === undefined ? 404 : 200 });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const PAGES: [string, string][] = [
  ["#/", "River flood risk for the next 7 days"],
  ["#/welcome", "River flood risk for the next 7 days"],
  ["#/command", "Command Centre"],
  ["#/map", "River flood risk for the next 7 days"],
  ["#/map3d", "3D Map Explorer"],
  ["#/locations/1", "Kelani Ganga at Kaduwela"],
  ["#/report/1", "Flood situation report"],
  ["#/report", "Flood situation report"],
  ["#/replay", "Historical replay"],
  ["#/transparency", "Model Transparency"],
  ["#/about", "From a rain cloud to an alert on your phone"],
  ["#/shared/abcdefghijklmnop", "Hill country"],
  ["#/shared/abcdefghijklmnop/report", "Trip report: Hill country"],
  ["#/privacy", "Privacy"],
  ["#/places", "My alerts"],
  ["#/trips", "Trips"],
  ["#/signin", "Sign in"],
  ["#/signup", "Create an account"],
  ["#/forgot", "Reset your password"],
  ["#/demo/warnings", "What warnings look like"],
  ["#/admin", "Admin"],
  ["#/nope", "Page not found"],
];

describe("accessibility (axe-core)", () => {
  it("catches real problems (control: an image without alt text and an unnamed button)", async () => {
    render(
      <main>
        <h1>Control</h1>
        <img src="x.png" />
        <button type="button"></button>
      </main>,
    );
    const result = await axe.run(document.body, { rules: { "color-contrast": { enabled: false } } });
    const ids = result.violations.map((v) => v.id);
    expect(ids).toContain("image-alt");
    expect(ids).toContain("button-name");
  });

  it.each(PAGES)("%s has no serious or critical problems", async (hash, heading) => {
    window.location.hash = hash;
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: new RegExp(heading) }, { timeout: 8000 });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 300));
    });
    const result = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
      resultTypes: ["violations"],
    });
    const serious = result.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(", ")})`);
    expect(serious).toEqual([]);
  }, 20000);
});

describe("footer", () => {
  it("links to How it works, not the old landing page", async () => {
    window.location.hash = "#/privacy";
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: /Privacy/ }, { timeout: 8000 });
    const about = screen.getByRole("contentinfo").querySelector("a[href='#/about']");
    expect(about?.textContent).toBe("How it works");
    expect(screen.getByRole("contentinfo").querySelector("a[href='#/welcome']")).toBeNull();
  });
});
