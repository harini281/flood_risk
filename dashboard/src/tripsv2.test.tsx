// @vitest-environment jsdom
// How it works (visual page) and the trip planner v2: content, the example trip,
// the planner form, the results and their accessibility.
import axe from "axe-core";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Place, PlanView } from "./account";
import { PlanResults, TripBanner, BestDay, RiversTable, RiverHistory, RouteMap, TripChecklist } from "./components/TripPlan";

const RouteMapProbe = RouteMap;
import { AboutPage } from "./pages/AboutPage";
import { ExampleTrip, PlannerForm } from "./pages/TripsPage";

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => <div data-testid="map">{children}</div>,
  TileLayer: () => null,
  Polyline: () => null,
  CircleMarker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Tooltip: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
  useMap: () => ({ fitBounds: () => undefined }),
}));

afterEach(() => cleanup());

async function serious(): Promise<string[]> {
  const result = await axe.run(document.body, { rules: { "color-contrast": { enabled: false } }, resultTypes: ["violations"] });
  return result.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id);
}

const D = ["2026-12-24", "2026-12-25", "2026-12-26"];

function view(over: Partial<PlanView["plan"]> = {}): PlanView {
  return {
    name: "Hill country",
    start: D[0],
    end: D[2],
    regular: false,
    travel_mode: "car",
    travelers: ["adults"],
    alert_level: "High",
    places: [
      { name: "Colombo", region: null, country: "Sri Lanka", lat: 6.93, lon: 79.85 },
      { name: "Kandy", region: null, country: "Sri Lanka", lat: 7.29, lon: 80.63 },
    ],
    plan: {
      window: { start: D[0], end: D[2] },
      forecast_days: D,
      days_beyond_forecast: 0,
      route: { label: "Approximate route. Rivers on your actual road may differ.", source: "straight", note: "Road routing is not set up.", attribution: null, length_km: 94, points: [[6.93, 79.85], [7.29, 80.63]] },
      crossings: [
        {
          river_lat: 6.975,
          river_lon: 80.075,
          mean_discharge_m3s: 120,
          km: 25,
          name: "River at km 25 from Colombo",
          days: { [D[0]]: "Low", [D[1]]: "High", [D[2]]: "Low" },
          history: null,
          error: null,
        },
      ],
      error: null,
      day_levels: { [D[0]]: "Low", [D[1]]: "High", [D[2]]: "Low" },
      worst: { date: D[1], level: "High" },
      best_day: { date: D[0], level: "Low" },
      history_title: null,
      history_note: null,
      ...over,
    },
    checklist: {
      reviewed: false,
      label: "Draft, waiting for expert review",
      level: "High",
      sections: [{ title: "For everyone", items: ["Check official warnings before you leave."] }],
    },
    official_line: "Follow official warnings from your national disaster authority",
    authority_line: "In Sri Lanka, that is the Disaster Management Centre (DMC).",
    generated_at: "2026-12-24T06:00:00Z",
    sources: ["GloFAS river forecasts via the Open-Meteo Flood API"],
  };
}

describe("How it works page", () => {
  it("shows the hero, four steps, four levels and the order of flood sizes", () => {
    render(<AboutPage />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("From a rain cloud to an alert on your phone");
    expect(screen.getByText("Four simple steps, repeated every 6 hours for every river we watch.")).toBeTruthy();
    for (const step of ["Get the forecast", "Compare with its past", "Decide the risk", "Alert you"])
      expect(screen.getByRole("heading", { name: new RegExp(step) })).toBeTruthy();
    for (const t of ["Normal", "Keep an eye on it", "Get ready", "Act now"]) expect(screen.getByRole("heading", { name: new RegExp(t) })).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "How big is a flood?" }));
    expect(screen.getByRole("img", { name: /Flood sizes from small to large/ })).toBeTruthy();
  });

  it("gives every step icon an accessible name", () => {
    render(<AboutPage />);
    for (const name of ["A rain cloud", "A chart of past river flow", "Four risk levels, from low to severe", "A phone with a message"])
      expect(screen.getByRole("img", { name })).toBeTruthy();
  });

  it("has the result and limit cards, data chips and a link to the full results", () => {
    render(<AboutPage />);
    const open = (tab: string) => fireEvent.click(screen.getByRole("tab", { name: tab }));
    open("What it cannot do");
    for (const t of ["Small streams and sudden storms", "Not your street", "Not an official warning"]) expect(screen.getByRole("heading", { name: t })).toBeTruthy();
    open("How well does it work?");
    for (const t of ["Tested on 28 US rivers", "What it got wrong", "Tested: a machine learning model"]) expect(screen.getByRole("heading", { name: t })).toBeTruthy();
    expect(screen.getByRole("link", { name: "See the full results" }).getAttribute("href")).toBe("#/transparency");
    open("Data");
    const chips = document.querySelector(".hiw-chips") as HTMLElement;
    for (const chip of ["GloFAS (Copernicus)", "Open-Meteo", "USGS", "OpenStreetMap"]) expect(within(chips).getByRole("link", { name: chip })).toBeTruthy();
  });

  it("keeps the expert details in a tab of their own", () => {
    const { container } = render(<AboutPage />);
    expect(container.querySelector(".hiw-experts")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Details for experts" }));
    const details = container.querySelector(".hiw-experts") as HTMLElement;
    expect(details.textContent).toContain("CSI");
    expect(details.textContent).toContain("Brier");
    expect(within(details).getByRole("link", { name: "model card" })).toBeTruthy();
  });

  it("has no serious accessibility problems", async () => {
    render(<AboutPage />);
    expect(await serious()).toEqual([]);
  });
});

describe("trip planner v2", () => {
  it("labels the signed-out example trip as an example, Nashville to Memphis", async () => {
    render(<ExampleTrip />);
    expect(screen.getByText("Example")).toBeTruthy();
    expect(screen.getByText(/Nashville to Memphis/)).toBeTruthy();
    expect(await serious()).toEqual([]);
  });

  it("offers only Elevated, High and Severe as the warning level, and four travel modes", () => {
    render(<PlannerForm search={async () => []} />);
    const level = screen.getByLabelText("Warn me at") as HTMLSelectElement;
    expect([...level.options].map((o) => o.value)).toEqual(["Elevated", "High", "Severe"]);
    const mode = screen.getByLabelText("How are you travelling?") as HTMLSelectElement;
    expect(mode.options.length).toBe(4);
  });

  it("allows at most 3 extra stops", () => {
    render(<PlannerForm search={async () => []} />);
    for (let i = 0; i < 3; i++) fireEvent.click(screen.getByRole("button", { name: "Add a stop on the way" }));
    expect(screen.queryByRole("button", { name: "Add a stop on the way" })).toBeNull();
    expect(screen.getByLabelText("Stop 3 on the way")).toBeTruthy();
  });

  it("asks for From and To before checking the route", () => {
    render(<PlannerForm search={async () => []} />);
    fireEvent.click(screen.getByRole("button", { name: "Check my route" }));
    expect(screen.getByRole("alert").textContent).toMatch(/From.*To/);
  });

  it("picks a searched place", async () => {
    const colombo: Place = { name: "Colombo", region: "Western", subregion: null, country: "Sri Lanka", country_code: "LK", lat: 6.93, lon: 79.85 };
    render(<PlannerForm search={async () => [colombo]} />);
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "Colombo" } });
    fireEvent.click(screen.getByRole("button", { name: "Search for From" }));
    fireEvent.click(await screen.findByRole("button", { name: "Colombo, Western, Sri Lanka" }));
    expect(screen.getByText("Colombo, Western, Sri Lanka").tagName).toBe("STRONG");
  });

  it("the planner form has no serious accessibility problems", async () => {
    render(<PlannerForm search={async () => []} />);
    expect(await serious()).toEqual([]);
  });

  it("shows the worst level and day, and the best day to travel", () => {
    render(
      <>
        <TripBanner view={view()} />
        <BestDay view={view()} />
      </>,
    );
    expect(screen.getAllByText(/High/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Best day to travel/)).toBeTruthy();
  });

  it("shows one level word per river per day, never colour alone", () => {
    render(<RiversTable view={view()} />);
    const table = screen.getByRole("table");
    expect(within(table).getByText("River at km 25 from Colombo")).toBeTruthy();
    expect(within(table).getAllByText("Low").length).toBe(2);
    expect(within(table).getByText("High")).toBeTruthy();
  });

  it("labels history beyond 7 days as history, not a forecast", () => {
    const v = view({
      forecast_days: [],
      days_beyond_forecast: 3,
      worst: null,
      best_day: null,
      day_levels: {},
      history_title: "How often these rivers flooded in this month",
      history_note: "History, not a forecast. Check again within 7 days of your trip.",
      crossings: [
        {
          ...view().plan.crossings[0],
          days: {},
          history: [{ month: 1, years_with_data: 26, years_above_2y: 3, first_year: 1997, last_year: 2022 }],
        },
      ],
    });
    render(<RiverHistory view={v} />);
    expect(screen.getByText("How often these rivers flooded in this month")).toBeTruthy();
    expect(screen.getAllByText(/History, not a forecast/).length).toBeGreaterThan(0);
  });

  it("marks the checklist as a draft waiting for expert review", () => {
    render(<TripChecklist view={view()} />);
    expect(screen.getByText("Draft, waiting for expert review")).toBeTruthy();
  });

  it("labels a straight-line route as approximate, and the results pass axe", async () => {
    render(<PlanResults view={view()} />);
    expect(screen.getAllByText("Approximate route. Rivers on your actual road may differ.").length).toBeGreaterThan(0);
    expect(screen.queryByText(/openrouteservice/)).toBeNull();
    expect(await serious()).toEqual([]);
  });

  it("credits OpenRouteService and OpenStreetMap on a road route", () => {
    const v = view();
    v.plan.route = {
      ...v.plan.route!,
      label: "Road route from OpenRouteService",
      source: "road",
      note: null,
      attribution: "Route © openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors",
    };
    render(<RouteMapProbe view={v} />);
    expect(screen.getByRole("link", { name: "openrouteservice.org" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "OpenStreetMap" }).length).toBeGreaterThan(0);
  });

  it("never shows an overall Low while rivers are unchecked, and says how many", () => {
    const v = view({ worst: null, best_day: null, complete: false, unchecked_count: 3, failed_count: 0,
      day_levels: { [D[0]]: "Low", [D[1]]: "Low", [D[2]]: "Low" } });
    v.plan.crossings[0].days = { [D[0]]: "Low", [D[1]]: "Low", [D[2]]: "Low" };
    const { container } = render(
      <>
        <TripBanner view={v} />
        <BestDay view={v} />
      </>,
    );
    const banner = container.querySelector(".trip-banner") as HTMLElement;
    expect(banner.textContent).toContain("We could not check every river on your route");
    expect(banner.textContent).toContain("3 more rivers on your route were not checked");
    expect(banner.textContent).toContain("can't say your route is Low");
    expect(within(banner).queryByText("Low")).toBeNull();
    expect(screen.getByText(/can't pick a best day/)).toBeTruthy();
  });

  it("counts rivers that failed to load", () => {
    const v = view({ worst: null, best_day: null, complete: false, unchecked_count: 0, failed_count: 1 });
    render(<TripBanner view={v} />);
    expect(screen.getByText(/1 river failed to load/)).toBeTruthy();
  });
});
