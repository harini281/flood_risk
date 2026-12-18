// Colours and labels for the map (pure functions, tested in risk.test.ts).

export type RiskLevel = "Low" | "Watch" | "Warning" | "Severe";

export interface MapLocation {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  risk_level: RiskLevel | null;
  risk_date: string | null;
  scored_at: string | null;
}

export const STALE_AFTER_HOURS = 12;

export const OFFICIAL_WARNINGS = "Follow official warnings from your national disaster authority";

export const COLOURS: Record<RiskLevel | "stale", string> = {
  Low: "#2e9e44",
  Watch: "#f2c200",
  Warning: "#f07c00",
  Severe: "#d7191c",
  stale: "#9e9e9e",
};

export type MarkerState = RiskLevel | "stale";

/** "stale" when the location was never scored or its score is over 12 hours old. */
export function markerState(location: MapLocation, now: Date = new Date()): MarkerState {
  if (!location.risk_level || !location.scored_at) return "stale";
  const ageHours = (now.getTime() - new Date(location.scored_at).getTime()) / 3_600_000;
  return ageHours > STALE_AFTER_HOURS ? "stale" : location.risk_level;
}

/** The risk line for the popup. */
export function riskLabel(location: MapLocation, now: Date = new Date()): string {
  if (!location.risk_level || !location.scored_at) return "stale (not scored yet)";
  if (markerState(location, now) === "stale") {
    return `stale (last score: ${location.risk_level})`;
  }
  return location.risk_level;
}

/** The last scored time in the viewer's local time zone. */
export function scoredAtLabel(location: MapLocation): string {
  return location.scored_at ? new Date(location.scored_at).toLocaleString() : "never";
}
