// Civic light (the default) and Calm navy (the dark option). Every colour lives in theme.css;
// the few that JavaScript needs (chart and map SVG attributes cannot read CSS variables) are
// copied here, and theme.test.ts checks each copy matches theme.css.
import { useEffect, useState } from "react";

export type Scheme = "light" | "dark";

/** The names people see in Settings. */
export const THEME_NAMES: Record<Scheme, string> = { light: "Civic light", dark: "Calm navy" };

const STORAGE_KEY = "flood-theme";

/** The saved choice, or Civic light: the app's default look. */
export function savedScheme(): Scheme {
  try {
    return localStorage.getItem(STORAGE_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

/** Apply a scheme to the page (CSS reads data-theme on <html>) and remember it. */
export function applyScheme(scheme: Scheme, remember = true): void {
  document.documentElement.dataset.theme = scheme;
  if (remember) {
    try {
      localStorage.setItem(STORAGE_KEY, scheme);
    } catch {
      // Storage blocked: the choice lasts until the page is closed.
    }
  }
  window.dispatchEvent(new Event("flood-theme"));
}

function current(): Scheme {
  return typeof document !== "undefined" && document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/** The page's theme, updated when it changes. */
export function useColorScheme(): Scheme {
  const [scheme, setScheme] = useState<Scheme>(current);
  useEffect(() => {
    const update = () => setScheme(current());
    window.addEventListener("flood-theme", update);
    return () => window.removeEventListener("flood-theme", update);
  }, []);
  return scheme;
}

/** The theme choice in Settings. */
export function ThemeToggle() {
  const scheme = useColorScheme();
  return (
    <label className="tool-select theme-select">
      <span className="tool-label">Theme</span>
      <select value={scheme} onChange={(e) => applyScheme(e.target.value as Scheme)} aria-label="Theme">
        <option value="light">{THEME_NAMES.light}</option>
        <option value="dark">{THEME_NAMES.dark}</option>
      </select>
    </label>
  );
}

export interface ChartColours {
  text: string;
  muted: string;
  grid: string;
  /** River flow: model estimates for past days, forecast average after. */
  flow: string;
  /** The middle half of the 50 forecasts. */
  band: string;
  rain: string;
  /** The heaviest hours in the 48 hour rain chart. */
  rainHeavy: string;
  today: string;
  /** The 2, 5 and 20 year flood level lines. */
  levels: [string, string, string];
}

export const CHART: Record<Scheme, ChartColours> = {
  light: {
    text: "#0e1a2b",
    muted: "#5a6b82",
    grid: "#dde3ea",
    flow: "#12315c",
    band: "#6b9be0",
    rain: "#6fa8cf",
    rainHeavy: "#0b5d8f",
    today: "#0e1a2b",
    levels: ["#8a6500", "#b04a12", "#a1121e"],
  },
  dark: {
    text: "#e8edf4",
    muted: "#8da2c0",
    grid: "#243149",
    flow: "#a9c3f5",
    band: "#5b7fb8",
    rain: "#4f8fbf",
    rainHeavy: "#9fd4f5",
    today: "#e8edf4",
    levels: ["#f5c342", "#f0955a", "#ff6b81"],
  },
};

/** Lines and points drawn on the Leaflet maps (copies of the --map-* variables). */
export interface MapColours {
  route: string;
  cell: string;
  cellFaint: string;
  pointLine: string;
  pointFill: string;
  explorePoint: string;
  background3d: string;
}

export const MAP: Record<Scheme, MapColours> = {
  light: {
    route: "#12315c",
    cell: "#12315c",
    cellFaint: "#5a6b82",
    pointLine: "#0e1a2b",
    pointFill: "#ffffff",
    explorePoint: "#b45309",
    background3d: "#e9eef3",
  },
  dark: {
    route: "#a9c3f5",
    cell: "#a9c3f5",
    cellFaint: "#8da2c0",
    pointLine: "#101826",
    pointFill: "#e8edf4",
    explorePoint: "#ffd166",
    background3d: "#101826",
  },
};

export function useMapColours(): MapColours {
  return MAP[useColorScheme()];
}

/** The alert activity donut's non-risk slices (copies of the --donut-* variables). */
export const DONUT: Record<Scheme, { alert: string; all_clear: string; test: string; failed: string }> = {
  light: { alert: "#12315c", all_clear: "#2f8f6b", test: "#7a889b", failed: "#c2414b" },
  dark: { alert: "#a9c3f5", all_clear: "#6fcf97", test: "#8da2c0", failed: "#ff8a8a" },
};

export function useChartColours(): ChartColours {
  return CHART[useColorScheme()];
}
