import { describe, expect, it } from "vitest";
import { telegramSignUpUrl } from "./api";
import { niceCeil } from "./format";
import { ageLabel, COLOURS, isRiskLevel, isStale, latest, LEVELS, SYMBOLS, TEXT_ON, continentsOf, worldSummary } from "./risk";
import { parseRoute } from "./router";

const NOW = new Date("2026-12-21T12:00:00Z");
const hoursAgo = (h: number) => new Date(NOW.getTime() - h * 3_600_000).toISOString();

describe("isStale", () => {
  it("is stale with no time", () => {
    expect(isStale(null, NOW)).toBe(true);
    expect(isStale(undefined, NOW)).toBe(true);
  });
  it("is fresh up to 12 hours and stale after", () => {
    expect(isStale(hoursAgo(1), NOW)).toBe(false);
    expect(isStale(hoursAgo(12), NOW)).toBe(false);
    expect(isStale(hoursAgo(12.1), NOW)).toBe(true);
    expect(isStale(hoursAgo(48), NOW)).toBe(true);
  });
  it("treats an unreadable time as stale", () => {
    expect(isStale("not a date", NOW)).toBe(true);
  });
});

describe("levels", () => {
  it("gives every level and the unknown state a colour, readable text colour and a shape", () => {
    for (const key of [...LEVELS, "unknown" as const]) {
      expect(COLOURS[key]).toMatch(/^#[0-9a-f]{6}$/);
      expect(TEXT_ON[key]).toBeTruthy();
      expect(SYMBOLS[key]).toBeTruthy();
    }
    expect(new Set(LEVELS.map((l) => SYMBOLS[l])).size).toBe(LEVELS.length);
  });
  it("recognises only the four levels", () => {
    expect(LEVELS.every(isRiskLevel)).toBe(true);
    expect(isRiskLevel("low")).toBe(false);
    expect(isRiskLevel(null)).toBe(false);
  });
});

describe("helpers", () => {
  it("labels ages", () => {
    expect(ageLabel(hoursAgo(0), NOW)).toBe("just now");
    expect(ageLabel(hoursAgo(0.5), NOW)).toBe("30 minutes ago");
    expect(ageLabel(hoursAgo(1), NOW)).toBe("1 hour ago");
    expect(ageLabel(hoursAgo(13), NOW)).toBe("13 hours ago");
    expect(ageLabel(hoursAgo(72), NOW)).toBe("3 days ago");
  });
  it("finds the newest time", () => {
    expect(latest([null, hoursAgo(5), hoursAgo(1), null])).toBe(hoursAgo(1));
    expect(latest([null])).toBeNull();
  });
  it("builds the Telegram sign-up link for a place", () => {
    expect(telegramSignUpUrl(7)).toBe("https://t.me/nexor_flood_alert_bot?start=sub_7");
  });
});

describe("parseRoute", () => {
  it.each([
    ["", { page: "home" }],
    ["#/", { page: "home" }],
    ["#/map", { page: "map" }],
    ["#/welcome", { page: "welcome" }],
    ["#/places", { page: "places" }],
    ["#/account/telegram", { page: "telegram" }],
    ["#/demo/warnings", { page: "demo-warnings" }],
    ["#/about", { page: "about" }],
    ["#/admin/", { page: "admin" }],
    ["#/locations/12", { page: "location", id: 12 }],
    ["#/locations/abc", { page: "not-found" }],
    ["#/nope", { page: "not-found" }],
    ["#/signin", { page: "signin" }],
    ["#/trips", { page: "trips" }],
    ["#/trips/3", { page: "trip", id: 3 }],
    ["#/reset?token=abc-123", { page: "reset", token: "abc-123" }],
    ["#/verify?token=x_y", { page: "verify", token: "x_y" }],
    ["#/verify", { page: "verify", token: "" }],
  ])("%s", (hash, route) => {
    expect(parseRoute(hash)).toEqual(route);
  });
});

describe("niceCeil", () => {
  it.each([[816, 1000], [777, 1000], [450, 500], [1200, 2000], [2100, 2500], [7.3, 10], [0, 1]])("%s -> %s", (n, top) => {
    expect(niceCeil(n)).toBe(top);
  });
});

describe("world summary and continents", () => {
  const place = (level: string | null, stale = false, continent = "Asia") => ({
    strip: level ? [{ date: "2026-12-23", level }, { date: "2026-12-24", level: "Severe" }] : [],
    stale,
    continent,
  });

  it("counts today's level, not the week's highest", () => {
    const s = worldSummary([place("Low"), place("Low"), place("Watch"), place("Warning")]);
    expect(s.total).toBe(4);
    expect(s.counts).toEqual({ Low: 2, Watch: 1, Warning: 1, Severe: 0, unknown: 0 });
  });

  it("counts stale or unscored places as no data", () => {
    const s = worldSummary([place("Severe", true), place(null)]);
    expect(s.counts.unknown).toBe(2);
    expect(s.counts.Severe).toBe(0);
  });

  it("lists continents present, in a fixed order", () => {
    expect(continentsOf([place("Low", false, "Oceania"), place("Low", false, "Africa"), place("Low", false, "Africa")])).toEqual([
      "Africa",
      "Oceania",
    ]);
  });
});
