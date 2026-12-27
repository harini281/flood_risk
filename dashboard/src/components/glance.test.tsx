// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { FloodLevels, ForecastDay } from "../api";
import { extraLine, NOT_NWS, NWS_LINE, worstLevel } from "../risk";
import { Tabs } from "./Tabs";
import { WeekChart } from "./WeekChart";

afterEach(cleanup);

const levels: FloodLevels = { level_2y: 100, level_5y: 150, level_20y: 220 };
const day = (n: number, level: string, mean: number) =>
  ({ date: `2026-12-${20 + n}`, level, p2: 0, p5: 0, p20: 0, closest_approach_pct: null, discharge: { mean, max: mean, p25: mean, p75: mean } }) as ForecastDay;
const week = [day(1, "Low", 40), day(2, "Low", 60), day(3, "Elevated", 95), day(4, "High", 140), day(5, "High", 120), day(6, "Low", 80), day(7, "Low", 50)];

describe("the week at a glance", () => {
  it("names the day the river is highest, and how high", () => {
    render(<WeekChart days={week} levels={levels} />);
    const line = screen.getByText(/The river is highest on/);
    expect(line.textContent).toMatch(/Dec.*: 1\.4× higher than a normal flood/);
  });

  it("gives every day a word, not only a colour and a height", () => {
    render(<WeekChart days={week} levels={levels} />);
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toHaveLength(7);
    expect(items[3]).toMatch(/High, 1\.4× higher/);
    expect(items[0]).toMatch(/Low, 40% of a normal flood/);
  });

  it("says so when the whole week is low", () => {
    render(<WeekChart days={[day(1, "Low", 10), day(2, "Low", 20)]} levels={levels} />);
    expect(screen.getByText("Low all week.")).toBeTruthy();
  });
});

describe("tabs", () => {
  const tabs = [
    { id: "a", label: "One", content: <p>First</p> },
    { id: "b", label: "Two", content: <p>Second</p> },
  ];

  it("shows one panel at a time, by click or arrow key", () => {
    render(<Tabs label="Test" tabs={tabs} />);
    expect(screen.getByText("First")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Two" }));
    expect(screen.queryByText("First")).toBeNull();
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "One", selected: true })).toBeTruthy();
  });
});

describe("the safety line", () => {
  it("does not repeat the National Weather Service line for US places", () => {
    expect(extraLine(NWS_LINE)).toBe(NOT_NWS);
    expect(extraLine(null)).toBe(NOT_NWS);
    expect(extraLine("Another service.")).toBe("Another service.");
  });

  it("finds the worst level, and Low when nothing is known", () => {
    expect(worstLevel(["Low", "Severe", null, "High"])).toBe("Severe");
    expect(worstLevel([null, undefined])).toBe("Low");
  });
});
