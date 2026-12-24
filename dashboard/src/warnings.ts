// The warning banner's logic, kept pure so it can be tested without a browser.
import type { WarningItem } from "./account";
import { dayLabel, isRiskLevel, LEVELS, type RiskLevel } from "./risk";

/** The banner shows Watch and above. */
export const BANNER_FROM: RiskLevel = "Watch";

const rank = (level: string) => (isRiskLevel(level) ? LEVELS.indexOf(level) : -1);

export function atOrAbove(level: string | null | undefined, floor: RiskLevel = BANNER_FROM): boolean {
  return !!level && rank(level) >= LEVELS.indexOf(floor);
}

/** Saved places, trip stops and the current location, at Watch or above: worst first, then soonest. */
export function bannerItems(items: WarningItem[], current: WarningItem | null): WarningItem[] {
  const all = current ? [...items, current] : [...items];
  return all
    .filter((i) => atOrAbove(i.level))
    .sort((a, b) => rank(b.level) - rank(a.level) || a.date.localeCompare(b.date) || a.name.localeCompare(b.name));
}

/** Warning and Severe get the bold treatment and a gentle pulse (unless reduced motion). */
export function isUrgent(level: string): boolean {
  return level === "Warning" || level === "Severe";
}

/** "Warning on Fri 25 Dec": the level and the day it is forecast for. */
export function statusTitle(level: string, date: string): string {
  return `${level} on ${dayLabel(date)}`;
}

/**
 * What the forecast says, in plain words, from the shares of the 50 forecasts above each
 * flood level. It says what the level rule found, never more.
 */
export function statusLine(level: string, day: { p2: number; p5: number; p20: number }): string {
  const pct = (p: number) => `${Math.round(p * 100)}%`;
  if (level === "Severe") return `${pct(day.p20)} of forecasts put the river above a flood seen about every 20 years.`;
  if (level === "Warning" && day.p5 >= 0.3) return `${pct(day.p5)} of forecasts put the river above a flood seen about every 5 years.`;
  if (level === "Warning" || level === "Watch") return `${pct(day.p2)} of forecasts put the river above a flood seen about every 2 years.`;
  return "No flood expected in the next 7 days.";
}

/** Browser alerts fire once per place, level and day. */
export function notificationKey(item: WarningItem): string {
  return `${item.source}:${item.name}:${item.level}:${item.date}`;
}

// --- the visitor's current location, for this browser tab only --------------------------

const CURRENT_KEY = "flood-current-location";

/** The last checked current location and its level. Session storage: gone when the tab closes. */
export function readCurrent(): WarningItem | null {
  try {
    const raw = sessionStorage.getItem(CURRENT_KEY);
    const item = raw ? (JSON.parse(raw) as WarningItem) : null;
    return item && typeof item.level === "string" && typeof item.date === "string" ? item : null;
  } catch {
    return null;
  }
}

export function writeCurrent(item: WarningItem | null): void {
  try {
    if (item) sessionStorage.setItem(CURRENT_KEY, JSON.stringify(item));
    else sessionStorage.removeItem(CURRENT_KEY);
  } catch {
    // Storage blocked: the banner just will not include the current location.
  }
  window.dispatchEvent(new Event("flood-current"));
}

// --- location permission -----------------------------------------------------------------

export type LocationProblem = "denied" | "unavailable" | "timeout" | "unsupported";

export function locationProblem(code: number | "unsupported"): LocationProblem {
  if (code === "unsupported") return "unsupported";
  return code === 1 ? "denied" : code === 3 ? "timeout" : "unavailable";
}

export const LOCATION_MESSAGES: Record<LocationProblem, string> = {
  denied: "No problem: location sharing is off. You can search for a place by name instead.",
  unavailable: "Your browser could not find your location just now. You can search for a place by name instead.",
  timeout: "Finding your location took too long. You can try again, or search for a place by name.",
  unsupported: "This browser cannot share a location. You can search for a place by name instead.",
};

/** Why we ask, shown before the browser's own prompt. */
export const LOCATION_WHY =
  "Your browser will ask to share your location. We use it only to find the river nearest to you; it is not stored unless you choose Save this place.";
