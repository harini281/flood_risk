// @vitest-environment jsdom
// Client polish: branding comes only from the brand config, languages fall back to English
// until reviewed, and the situation report has what a duty officer needs.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { BrandProvider, cleanBrand, DEFAULT_BRAND } from "./brand";
import { LANGS, LOCALES, translate, underReview } from "./i18n";
import { Report, topRisks } from "./pages/ReportPage";
import type { PublicLocation } from "./api";

afterEach(cleanup);

describe("branding", () => {
  it("defaults to the neutral brand", () => {
    expect(DEFAULT_BRAND.name).toBe("Flood Intelligence");
    expect(cleanBrand(null)).toEqual(DEFAULT_BRAND);
  });

  it("refuses unsafe logos and bad colours", () => {
    const b = cleanBrand({ name: " River Agency ", logo_url: "javascript:alert(1)", primary_colour: "red", contact: "x", telegram_ready: true });
    expect(b).toEqual({ name: "River Agency", logo_url: "", primary_colour: DEFAULT_BRAND.primary_colour, contact: "x", telegram_ready: true });
    expect(cleanBrand({ logo_url: "https://example.org/l.svg", primary_colour: "#0a5c36" })).toMatchObject({
      logo_url: "https://example.org/l.svg",
      primary_colour: "#0a5c36",
    });
  });
});

describe("languages", () => {
  it("every language file has every English key", () => {
    const keys = Object.keys(LOCALES.en.strings).sort();
    for (const l of LANGS) expect(Object.keys(LOCALES[l].strings).sort()).toEqual(keys);
  });

  it("unreviewed Sinhala and Tamil fall back to English, with a note", () => {
    expect(LOCALES.si.reviewed).toBe(false);
    expect(LOCALES.ta.reviewed).toBe(false);
    expect(translate("si", "nav.command")).toBe("Command Centre");
    expect(translate("ta", "nav.command")).toBe("Command Centre");
    expect(underReview("si")).toBe(true);
    expect(underReview("en")).toBe(false);
  });

  it("a reviewed language is used, and a missing string still falls back", () => {
    const reviewed = { ...LOCALES, si: { ...LOCALES.si, reviewed: true, strings: { "nav.command": "විධාන මධ්‍යස්ථානය" } } };
    expect(translate("si", "nav.command", reviewed)).toBe("විධාන මධ්‍යස්ථානය");
    expect(translate("si", "nav.trips", reviewed)).toBe("Trips");
  });

  it("level words are never in the translation files", () => {
    for (const l of LANGS) {
      for (const level of ["Low", "Elevated", "High", "Severe"]) {
        expect(Object.values(LOCALES[l].strings)).not.toContain(level);
      }
    }
  });
});

const p = (id: number, level: string | null, pct: number | null, stale = false): PublicLocation =>
  ({ id, name: `River ${id}`, highest_level: level, highest_level_date: "2026-12-24", peak_pct_2y: pct, stale, computed_at: null, strip: [] }) as unknown as PublicLocation;

describe("situation report", () => {
  it("ranks the top risks by level, then by flow, and leaves out stale rivers", () => {
    const top = topRisks([p(1, "Low", 90), p(2, "High", 50), p(3, "Elevated", 120), p(4, "Severe", 10, true), p(5, "Low", 95)]);
    expect(top.map((x) => x.id)).toEqual([2, 3, 5, 1]);
  });

  it("carries the brand, both times, the counts, the sources and the official-warnings line", () => {
    render(
      <BrandProvider initial={{ name: "River Agency", logo_url: "", primary_colour: "#0a5c36", contact: "Duty desk 117", telegram_ready: true }}>
        <Report
          places={[p(1, "High", 104), p(2, "Low", 20)]}
          place={null}
          dataTime="2026-12-23T06:00:00Z"
          generated="2026-12-23T07:00:00Z"
          backTo="#/command"
        />
      </BrandProvider>,
    );
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Flood situation report");
    expect(screen.getAllByText(/River Agency/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Duty desk 117/).length).toBeGreaterThan(0);
    expect(screen.getByText("Generated")).toBeTruthy();
    expect(screen.getByText("Data time")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Top risks" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Data sources" })).toBeTruthy();
    expect(screen.getAllByText(/Follow official warnings from the National Weather Service/).length).toBeGreaterThan(0);
  });
});
