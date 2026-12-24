// @vitest-environment jsdom
// The two themes: every colour lives in theme.css, the JavaScript copies match it, all text
// passes WCAG AA contrast, and the Settings switch changes and remembers the theme.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { COLOURS } from "./risk";
import { applyScheme, CHART, DONUT, MAP, savedScheme, type Scheme, THEME_NAMES, ThemeToggle } from "./theme";

afterEach(cleanup);

const read = (name: string) => readFileSync(fileURLToPath(new URL(name, import.meta.url)), "utf8").replace(/\r\n/g, "\n");
const themeCss = read("./theme.css");
const indexCss = read("./index.css");

/** The variables of one theme block in theme.css. */
function vars(scheme: Scheme): Record<string, string> {
  const start = scheme === "light" ? themeCss.indexOf(':root[data-theme="light"]') : themeCss.indexOf(':root[data-theme="dark"]');
  const block = themeCss.slice(start, themeCss.indexOf("\n}", start));
  const out: Record<string, string> = {};
  for (const m of block.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}

function luminance(hex: string): number {
  const n = parseInt(hex.slice(1), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

const SCHEMES: Scheme[] = ["light", "dark"];

describe("theme file", () => {
  it("uses the exact Civic light and Calm navy colours", () => {
    const light = vars("light");
    expect(light.bg).toBe("#f6f8fb");
    expect(light.card).toBe("#ffffff");
    expect(light.line).toBe("#dde3ea");
    expect(light.text).toBe("#0e1a2b");
    expect(light.heading).toBe("#12315c");
    expect(light.muted).toBe("#5a6b82");
    expect(light.accent).toBe("#1f6feb");
    const dark = vars("dark");
    expect(dark.bg).toBe("#101826");
    expect(dark.card).toBe("#172133");
    expect(dark.line).toBe("#243149");
    expect(dark.text).toBe("#e8edf4");
    expect(dark.muted).toBe("#8da2c0");
    expect(dark.accent).toBe("#e8edf4");
  });

  it("uses the given light tag pairs, and a quiet Low tag", () => {
    const light = vars("light");
    expect([light["tag-low-bg"], light["tag-low-text"]]).toEqual(["#ddf5ea", "#0b6b47"]);
    expect([light["tag-watch-bg"], light["tag-watch-text"]]).toEqual(["#fff4c7", "#7a5b00"]);
    expect([light["tag-warning-bg"], light["tag-warning-text"]]).toEqual(["#ffe7d1", "#9a4300"]);
    expect([light["tag-severe-bg"], light["tag-severe-text"]]).toEqual(["#fde0e2", "#a1121e"]);
  });

  it("defines the same variables in both themes", () => {
    expect(Object.keys(vars("dark")).sort()).toEqual(Object.keys(vars("light")).filter((k) => k !== "brand").sort());
  });

  it("is the only place colours are defined (index.css keeps only print black and white)", () => {
    const outsidePrint = indexCss.replace(/@media print \{[\s\S]*?\n\}/g, "");
    expect(outsidePrint.match(/#[0-9a-fA-F]{3,8}\b|rgba?\(/g) ?? []).toEqual([]);
  });

  it("keeps the JavaScript copies identical to the theme file", () => {
    for (const scheme of SCHEMES) {
      const v = vars(scheme);
      const c = CHART[scheme];
      expect([c.text, c.muted, c.grid, c.flow, c.band, c.rain, c.rainHeavy, c.today]).toEqual([
        v["chart-text"], v["chart-muted"], v["chart-grid"], v["chart-flow"], v["chart-band"], v["chart-rain"], v["chart-rain-heavy"], v["chart-today"],
      ]);
      expect(c.levels).toEqual([v["chart-level-2"], v["chart-level-5"], v["chart-level-20"]]);
      const m = MAP[scheme];
      expect([m.route, m.cell, m.cellFaint, m.pointLine, m.pointFill, m.explorePoint, m.background3d]).toEqual([
        v["map-route"], v["map-cell"], v["map-cell-faint"], v["map-point-line"], v["map-point-fill"], v["map-explore-point"], v["map3d-bg"],
      ]);
      const d = DONUT[scheme];
      expect([d.alert, d.all_clear, d.test, d.failed]).toEqual([v["donut-alert"], v["donut-all-clear"], v["donut-test"], v["donut-failed"]]);
      expect([COLOURS.Low, COLOURS.Watch, COLOURS.Warning, COLOURS.Severe, COLOURS.unknown]).toEqual([
        v["risk-low"], v["risk-watch"], v["risk-warning"], v["risk-severe"], v["risk-unknown"],
      ]);
    }
  });
});

describe("contrast (WCAG 2.1 AA)", () => {
  const TEXT_PAIRS: [string, string][] = [
    ["text", "bg"], ["text", "card"], ["text", "subtle"],
    ["heading", "bg"], ["heading", "card"],
    ["muted", "bg"], ["muted", "card"],
    ["link", "bg"], ["link", "card"], ["link", "subtle"],
    ["on-accent", "accent"],
    ["header-text", "header-bg"], ["header-muted", "header-bg"], ["header-text", "header-hover"],
    ["stale-text", "header-bg"],
    ["text", "warn-bg"], ["text", "error-bg"], ["text", "ok-bg"],
    ["tag-low-text", "tag-low-bg"], ["tag-watch-text", "tag-watch-bg"], ["tag-warning-text", "tag-warning-bg"],
    ["tag-severe-text", "tag-severe-bg"], ["tag-unknown-text", "tag-unknown-bg"],
    ["trend-up-text", "trend-up-bg"], ["trend-down-text", "trend-down-bg"],
    ["replay-text", "replay-bg"], ["sample-text", "sample-bg"],
    ["chart-text", "card"], ["chart-muted", "card"],
  ];

  for (const scheme of SCHEMES) {
    it(`${THEME_NAMES[scheme]}: every text colour is at least 4.5:1 on its background`, () => {
      const v = vars(scheme);
      for (const [fg, bg] of TEXT_PAIRS) {
        expect(contrast(v[fg], v[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5);
      }
    });

    it(`${THEME_NAMES[scheme]}: form borders and focus rings are at least 3:1`, () => {
      const v = vars(scheme);
      expect(contrast(v["field-line"], v.card)).toBeGreaterThanOrEqual(3);
      expect(contrast(v.focus, v.card)).toBeGreaterThanOrEqual(3);
      expect(contrast(v.focus, v.bg)).toBeGreaterThanOrEqual(3);
    });
  }

  it("the accent #1f6feb passes on white cards but not on the page background, so links use a darker shade", () => {
    const v = vars("light");
    expect(contrast(v.accent, v.card)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(v.accent, v.bg)).toBeLessThan(4.5);
    expect(contrast(v.link, v.bg)).toBeGreaterThanOrEqual(4.5);
  });
});

describe("theme switch", () => {
  beforeEach(() => {
    localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it("defaults to Civic light", () => {
    expect(savedScheme()).toBe("light");
    render(<ThemeToggle />);
    expect((screen.getByLabelText("Theme") as HTMLSelectElement).value).toBe("light");
    expect(screen.getByRole("option", { name: "Civic light" })).toBeTruthy();
    expect(screen.getByRole("option", { name: "Calm navy" })).toBeTruthy();
  });

  it("switches to Calm navy and remembers it", () => {
    render(<ThemeToggle />);
    fireEvent.change(screen.getByLabelText("Theme"), { target: { value: "dark" } });
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("flood-theme")).toBe("dark");
    expect(savedScheme()).toBe("dark");
    expect((screen.getByLabelText("Theme") as HTMLSelectElement).value).toBe("dark");
  });

  it("switches back to Civic light", () => {
    applyScheme("dark");
    render(<ThemeToggle />);
    fireEvent.change(screen.getByLabelText("Theme"), { target: { value: "light" } });
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(savedScheme()).toBe("light");
  });
});
