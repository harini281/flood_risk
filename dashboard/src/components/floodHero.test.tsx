// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PublicLocation } from "../api";
import { highestNow } from "../pages/HomePage";
import { groundHeight } from "../scene/floodScene";
import { FloodHero } from "./FloodHero";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const pressed = () => screen.getAllByRole("button", { pressed: true }).map((b) => b.textContent);
const river = (highest_level: string | null, stale = false) => ({ highest_level, stale, peak_pct_2y: 1 }) as PublicLocation;

describe("the 3D river on the home page", () => {
  it("rises to the real level once forecasts are in, and says so", () => {
    const { rerender } = render(<FloodHero current={null} ready={false}>x</FloodHero>);
    expect(pressed()).toEqual(["● Low"]);
    expect(screen.queryByText("Highest level forecast now")).toBeNull();
    rerender(<FloodHero current="High" ready>x</FloodHero>);
    expect(pressed()).toEqual(["◆ High"]);
    expect(screen.getByText("Highest level forecast now")).toBeTruthy();
  });

  it("never calls a level that someone only tries out the forecast", () => {
    render(<FloodHero current="Low" ready>x</FloodHero>);
    fireEvent.click(screen.getByRole("button", { name: "Severe" }));
    expect(screen.queryByText("Highest level forecast now")).toBeNull();
    expect(screen.getByText("What this level means")).toBeTruthy();
    expect(screen.getByText(/An illustration of the levels, not a map of real water/)).toBeTruthy();
  });

  it("plays the rise from Low to Severe and stops there", () => {
    vi.useFakeTimers();
    render(<FloodHero current="High" ready>x</FloodHero>);
    fireEvent.click(screen.getByRole("button", { name: "Watch the river rise" }));
    expect(pressed()).toEqual(["● Low"]);
    for (const want of ["▲ Elevated", "◆ High", "■ Severe", "■ Severe"]) {
      act(() => void vi.advanceTimersByTime(5300));
      expect(pressed()).toEqual([want]);
    }
  });

  it("uses only recent forecasts for the level now", () => {
    expect(highestNow([river("Low"), river("High"), river("Severe", true)])).toBe("High");
    expect(highestNow([river("Severe", true)])).toBeNull();
    expect(highestNow([])).toBeNull();
  });

  it("keeps the river bed below its banks along the whole valley", () => {
    for (let z = -80; z <= 40; z += 10) {
      const across = Array.from({ length: 81 }, (_, i) => groundHeight(i - 40, z));
      expect(Math.min(...across)).toBeLessThan(-2);
      expect(Math.max(...across)).toBeGreaterThan(1.5);
    }
  });
});
