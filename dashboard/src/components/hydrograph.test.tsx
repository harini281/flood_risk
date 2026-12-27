// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ForecastDay } from "../api";
import { sampleSeries } from "../hydro.test";
import { memoryStorage } from "../testStorage";
import { Hydrograph } from "./Hydrograph";
import { HourlyRain, RiskStrip, SummaryCards } from "./Panels";

afterEach(cleanup);

const levels = { level_2y: 100, level_5y: 150, level_20y: 200 };
const days: ForecastDay[] = Array.from({ length: 7 }, (_, i) => ({
  date: `2026-12-${23 + i}`,
  p2: 0,
  p5: 0,
  p20: 0,
  level: i === 3 ? "Elevated" : "Low",
  closest_approach_pct: 50,
  discharge: { mean: 40, max: 80, p25: 35, p75: 45 },
}));

describe("Hydrograph", () => {
  it("draws rain bars, flow lines, the Today line and the three flood levels", () => {
    const { container } = render(<Hydrograph name="Hanwella" series={sampleSeries()} days={days} levels={levels} width={900} />);
    expect(container.querySelectorAll(".hydro-rain .recharts-bar-rectangle").length).toBeGreaterThanOrEqual(30);
    expect(container.querySelector(".hydro-flow path.recharts-line-curve")).not.toBeNull();
    expect(container.querySelector(".hydro-forecast path.recharts-line-curve")).not.toBeNull();
    const svgTexts = [...container.querySelectorAll("svg text")].map((t) => t.textContent);
    expect(svgTexts).toContain("Today"); // the line's label inside the chart
    expect(screen.getByText("Flood seen about every 2 years 100")).toBeTruthy();
    expect(screen.getByText("Every 5 years 150")).toBeTruthy();
    expect(screen.getByText("Every 20 years 200")).toBeTruthy();
  });

  it("labels the shaded forecast days with their level in words", () => {
    render(<Hydrograph name="Hanwella" series={sampleSeries()} days={days} levels={levels} width={900} />);
    expect(screen.getAllByText("● Low").length).toBe(6);
    expect(screen.getAllByText("▲ Elevated").length).toBe(1);
  });

  it("names its units and says the past is a model estimate, not a gauge", () => {
    render(<Hydrograph name="Hanwella" series={sampleSeries()} days={days} levels={levels} width={900} />);
    expect(screen.getByText("River flow (m³/s)")).toBeTruthy();
    expect(screen.getByText("Rain (mm per day)")).toBeTruthy();
    expect(screen.getByText(/model estimate \(GloFAS, not a gauge\)/)).toBeTruthy();
    expect(screen.getByText(/How to read it/)).toBeTruthy();
  });
});

describe("SummaryCards", () => {
  it("shows four cards with values, words and trend arrows", () => {
    render(<SummaryCards series={sampleSeries()} days={days} levels={levels} />);
    expect(screen.getByText("River flow today")).toBeTruthy();
    expect(screen.getByText("40.0 m³/s")).toBeTruthy();
    expect(screen.getByText("12.5 mm in 24 h")).toBeTruthy();
    expect(screen.getByText("60.0 mm")).toBeTruthy();
    expect(screen.getByLabelText("Risk level: Elevated")).toBeTruthy();
    expect(screen.getByText(/of a normal flood\./)).toBeTruthy();
    expect(screen.getAllByText(/↑|↓|→/).length).toBeGreaterThanOrEqual(4);
  });
});

describe("RiskStrip", () => {
  it("has one square per day, each with its level in words", () => {
    const strip = days.map((d) => ({ date: d.date, level: d.level }));
    render(<RiskStrip name="Hanwella" strip={strip} />);
    const list = screen.getByRole("list", { name: "Risk for Hanwella over the next 7 days" });
    expect(list.querySelectorAll("li")).toHaveLength(7);
    expect(screen.getAllByText(/: Low$/)).toHaveLength(6);
    expect(screen.getAllByText(/: Elevated$/)).toHaveLength(1);
  });

  it("says so when there is no forecast yet", () => {
    render(<RiskStrip name="Hanwella" strip={[]} />);
    expect(screen.getByText("No forecast yet.")).toBeTruthy();
  });
});

describe("HourlyRain", () => {
  it("highlights and names the heaviest hours", () => {
    const { container } = render(<HourlyRain series={sampleSeries()} width={600} />);
    expect(container.querySelectorAll(".rain-heavy").length).toBe(3);
    expect(screen.getByText(/expected in total\. Heaviest:/)).toBeTruthy();
  });
});

describe("hydrograph units", () => {
  it("labels the axes in the chosen units", async () => {
    const { UnitsProvider } = await import("../units");
    const storage = memoryStorage();
    storage.setItem("flood-units", JSON.stringify({ flow: "cfs", rain: "in" }));
    vi.stubGlobal("localStorage", storage);
    const { container } = render(
      <UnitsProvider>
        <Hydrograph name="Test" series={sampleSeries()} days={days} levels={levels} width={900} />
      </UnitsProvider>,
    );
    const text = container.textContent ?? "";
    expect(text).toContain("River flow (ft³/s)");
    expect(text).toContain("Rain (in per day)");
    vi.unstubAllGlobals();
  });
});
