// @vitest-environment jsdom
// Command centre: KPI counts, the alert donut, the 3D or 2D choice and the replay's
// separation from live data.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import replayFile from "../public/replay/may2016_kelani.json";
import { AlertDonut } from "./components/mission/AlertDonut";
import { KpiCards } from "./components/mission/KpiCards";
import { MapView } from "./components/MapView";
import { columnHeight, donutSlices, kpis, type Replay, replayFrame, startMode } from "./mission";
import { ReplayView } from "./pages/ReplayPage";
import { UnitsProvider } from "./units";
import { memoryStorage } from "./testStorage";

const replay = replayFile as Replay;

beforeEach(() => {
  vi.stubGlobal("localStorage", memoryStorage());
  vi.stubGlobal("sessionStorage", memoryStorage());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("KPI cards", () => {
  const places = [
    { highest_level: "Low", stale: false },
    { highest_level: "Low", stale: false },
    { highest_level: "Warning", stale: false },
    { highest_level: "Severe", stale: true },
    { highest_level: null, stale: true },
  ];

  it("counts places by level, treating stale or unchecked places as no data", () => {
    const k = kpis(places);
    expect(k.total).toBe(5);
    expect(k.counts).toEqual({ Low: 2, Watch: 0, Warning: 1, Severe: 0, unknown: 2 });
    expect(k.shares.Low).toBeCloseTo(0.4);
  });

  it("shows each count with its level name and share", () => {
    render(<KpiCards kpi={kpis(places)} caption="test" />);
    expect(screen.getByText("Monitored rivers").nextSibling?.textContent).toBe("5");
    const warning = screen.getAllByText("Warning").find((el) => el.closest(".kpi"));
    expect(warning?.closest(".kpi")?.textContent).toContain("20% of rivers");
    // The levels are explained next to the counts.
    expect(screen.getByText(/highest level forecast in the next 7 days/)).toBeTruthy();
    expect(screen.getByText("No recent data")).toBeTruthy();
  });
});

describe("alert activity donut", () => {
  it("adds up the real counts and splits the circle by them", () => {
    const { total, slices } = donutSlices({ alert: 3, all_clear: 1, test: 0, failed: 0 });
    expect(total).toBe(4);
    expect(slices[0]).toMatchObject({ key: "alert", value: 3, from: 0, to: 0.75 });
    expect(slices[3].to).toBe(1);
  });

  it("lists every count and says when there were none", () => {
    render(<AlertDonut activity={{ alert: 0, all_clear: 0, test: 0, failed: 0 }} days={7} />);
    expect(screen.getByText(/Alerts sent/).textContent).toContain("0");
    expect(screen.getByText(/No alert messages were needed/)).toBeTruthy();
  });
});

describe("3D or 2D", () => {
  it("falls back to the Leaflet map without WebGL, and to flat 2D on slow devices or less motion", () => {
    expect(startMode({ webgl: false, reducedMotion: false })).toBe("leaflet");
    expect(startMode({ webgl: true, reducedMotion: true })).toBe("2d");
    expect(startMode({ webgl: true, reducedMotion: false, cores: 2 })).toBe("2d");
    expect(startMode({ webgl: true, reducedMotion: false, saveData: true })).toBe("2d");
    expect(startMode({ webgl: true, reducedMotion: false, cores: 8 })).toBe("3d");
  });

  it("renders the fallback map when the browser has no WebGL", () => {
    render(<MapView columns={[]} label="test map" fallback={<p>Flat map here</p>} />);
    expect(screen.getByText("Flat map here")).toBeTruthy();
    expect(screen.getByText(/no WebGL/)).toBeTruthy();
  });

  it("scales column height by the % of the 2 year level, with a cap", () => {
    expect(columnHeight(null)).toBe(0);
    expect(columnHeight(100)).toBe(600000);
    expect(columnHeight(100, 0.5)).toBe(300000);
    expect(columnHeight(10000)).toBe(columnHeight(400));
  });
});

describe("historical replay", () => {
  it("matches the backtest: Severe first on 15 May 2016", () => {
    const i = replay.days.findIndex((d) => d.date === "2016-05-15");
    expect(replayFrame(replay, i - 1).highestSoFar).toBe("Low");
    const f = replayFrame(replay, i);
    expect(f.day.level).toBe("Severe");
    expect(f.inKnownFlood).toBe(true);
    expect(f.soFar).toHaveLength(i + 1);
  });

  it("always shows the replay label, and never calls the live API", () => {
    const fetchSpy = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", fetchSpy);
    render(<ReplayView replay={replay} />);
    expect(screen.getByRole("status").textContent).toContain("REPLAY: historical model data");
    expect(screen.getByRole("status").textContent).toContain("No alerts are sent");
    fireEvent.change(screen.getByRole("slider"), { target: { value: "14" } });
    expect(screen.getByRole("status").textContent).toContain("2016-05-15");
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

describe("replay units", () => {
  it("shows flow, rain and flood levels in the chosen units", () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}")));
    localStorage.setItem("flood-units", JSON.stringify({ flow: "cfs", rain: "in" }));
    render(
      <UnitsProvider>
        <ReplayView replay={replay} />
      </UnitsProvider>,
    );
    fireEvent.change(screen.getByRole("slider"), { target: { value: "14" } });
    const panel = screen.getByRole("heading", { name: "On 2016-05-15" }).closest("section")!;
    expect(panel.textContent).toContain("ft³/s");
    expect(panel.textContent).not.toContain("m³/s");
    expect(panel.textContent).toMatch(/in\./);
    const levels = screen.getByRole("heading", { name: "Flood levels for this river" }).closest("section")!;
    expect(levels.textContent).toContain("ft³/s");
  });
});

describe("3D map labels", () => {
  it("names only rivers at Watch or above, plus the selected one", async () => {
    const { labelled } = await import("./mission");
    const cols = [
      { id: 1, level: "Low" },
      { id: 2, level: "Warning" },
      { id: 3, level: null },
      { id: 4, level: "Low" },
    ];
    expect(labelled(cols, 4).map((c) => c.id)).toEqual([2, 4]);
    expect(labelled(cols, null).map((c) => c.id)).toEqual([2]);
  });
});
