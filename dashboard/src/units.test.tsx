// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { memoryStorage } from "./testStorage";
import { CFS_PER_M3S, Flow, makeUnits, milesFromKm, Rain, UnitsProvider, UnitToggle } from "./units";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("unit conversion", () => {
  it("keeps m³/s and mm by default", () => {
    const u = makeUnits("m3s", "mm");
    expect(u.fmt.flow(250)).toBe("250 m³/s");
    expect(u.fmt.rain(12.5)).toBe("12.5 mm");
  });

  it("converts to cubic feet per second and inches", () => {
    const u = makeUnits("cfs", "in");
    expect(u.toFlow(100)).toBeCloseTo(100 * CFS_PER_M3S);
    expect(u.fmt.flow(100)).toBe("3,531 ft³/s");
    expect(u.toRain(25.4)).toBeCloseTo(1);
    expect(u.fmt.rain(25.4)).toBe("1.0 in");
    expect(u.fmt.rain(3.81)).toBe("0.15 in");
  });
});

describe("milesFromKm", () => {
  it("converts km from the API to miles, once, with one decimal", () => {
    expect(milesFromKm(0)).toBe("0.0 mi");
    expect(milesFromKm(1)).toBe("0.6 mi");
    expect(milesFromKm(1.609344)).toBe("1.0 mi");
    expect(milesFromKm(4.7)).toBe("2.9 mi");
    expect(milesFromKm(100)).toBe("62.1 mi");
  });
});

describe("unit toggle", () => {
  beforeEach(() => vi.stubGlobal("localStorage", memoryStorage()));

  it("switches every shown value and remembers the choice", () => {
    render(
      <UnitsProvider>
        <UnitToggle />
        <p data-testid="flow">
          <Flow m3s={100} />
        </p>
        <p data-testid="rain">
          <Rain mm={25.4} />
        </p>
      </UnitsProvider>,
    );
    // US units first.
    expect(screen.getByTestId("flow").textContent).toBe("3,531 ft³/s");
    expect(screen.getByTestId("rain").textContent).toBe("1.0 in");
    fireEvent.change(screen.getByLabelText("River flow unit"), { target: { value: "m3s" } });
    fireEvent.change(screen.getByLabelText("Rain unit"), { target: { value: "mm" } });
    expect(screen.getByTestId("flow").textContent).toBe("100 m³/s");
    expect(JSON.parse(localStorage.getItem("flood-units")!)).toEqual({ flow: "m3s", rain: "mm" });
  });

  it("starts from a saved choice and ignores junk", () => {
    localStorage.setItem("flood-units", JSON.stringify({ flow: "m3s", rain: "gallons" }));
    render(
      <UnitsProvider>
        <p data-testid="both">
          <Flow m3s={1} /> / <Rain mm={10} />
        </p>
      </UnitsProvider>,
    );
    expect(screen.getByTestId("both").textContent).toBe("1.0 m³/s / 0.39 in");
  });
});

describe("without usable storage", () => {
  it("still works, starting from US units", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    });
    render(
      <UnitsProvider>
        <UnitToggle />
        <p data-testid="flow">
          <Flow m3s={100} />
        </p>
      </UnitsProvider>,
    );
    fireEvent.change(screen.getByLabelText("River flow unit"), { target: { value: "cfs" } });
    expect(screen.getByTestId("flow").textContent).toBe("3,531 ft³/s");
  });
});
