import { describe, expect, it } from "vitest";
import { COLOURS, type MapLocation, markerState, riskLabel, scoredAtLabel } from "./risk";

const NOW = new Date("2026-12-18T12:00:00Z");

function location(overrides: Partial<MapLocation> = {}): MapLocation {
  return {
    id: 1,
    name: "Hanwella",
    latitude: 6.91,
    longitude: 80.08,
    risk_level: "Warning",
    risk_date: "2026-12-19",
    scored_at: "2026-12-18T06:00:00Z",
    ...overrides,
  };
}

describe("markerState", () => {
  it.each(["Low", "Watch", "Warning", "Severe"] as const)("shows a fresh %s score", (level) => {
    expect(markerState(location({ risk_level: level }), NOW)).toBe(level);
  });

  it("is stale when never scored", () => {
    expect(markerState(location({ risk_level: null, scored_at: null }), NOW)).toBe("stale");
  });

  it("is fresh at exactly 12 hours and stale just after", () => {
    expect(markerState(location({ scored_at: "2026-12-18T00:00:00Z" }), NOW)).toBe("Warning");
    expect(markerState(location({ scored_at: "2026-12-17T23:59:00Z" }), NOW)).toBe("stale");
  });
});

describe("colours", () => {
  it("uses green, yellow, orange, red and grey", () => {
    expect(COLOURS).toEqual({
      Low: "#2e9e44",
      Watch: "#f2c200",
      Warning: "#f07c00",
      Severe: "#d7191c",
      stale: "#9e9e9e",
    });
  });
});

describe("labels", () => {
  it("labels old and missing scores as stale", () => {
    expect(riskLabel(location(), NOW)).toBe("Warning");
    expect(riskLabel(location({ scored_at: "2026-12-17T00:00:00Z" }), NOW)).toBe(
      "stale (last score: Warning)",
    );
    expect(riskLabel(location({ risk_level: null, scored_at: null }), NOW)).toBe(
      "stale (not scored yet)",
    );
  });

  it("shows never for a location that was not scored", () => {
    expect(scoredAtLabel(location({ scored_at: null }))).toBe("never");
  });
});
