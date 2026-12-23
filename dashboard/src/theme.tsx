// Light and dark mode for the parts CSS cannot reach: chart colours are SVG attributes,
// so they come from here instead of CSS variables.
import { useEffect, useState } from "react";

export type Scheme = "light" | "dark";

const STORAGE_KEY = "flood-theme";

/** The saved choice, or dark: the app's default look. */
export function savedScheme(): Scheme {
  try {
    return localStorage.getItem(STORAGE_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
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
  return typeof document !== "undefined" && document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

/** The page's light or dark scheme, updated when it changes. */
export function useColorScheme(): Scheme {
  const [scheme, setScheme] = useState<Scheme>(current);
  useEffect(() => {
    const update = () => setScheme(current());
    window.addEventListener("flood-theme", update);
    return () => window.removeEventListener("flood-theme", update);
  }, []);
  return scheme;
}

/** A small switch for the header. */
export function ThemeToggle() {
  const scheme = useColorScheme();
  const next: Scheme = scheme === "dark" ? "light" : "dark";
  return (
    <button type="button" className="theme-toggle" onClick={() => applyScheme(next)} aria-label={`Switch to ${next} theme`}>
      <span aria-hidden="true">{scheme === "dark" ? "☀" : "☾"}</span> {scheme === "dark" ? "Light theme" : "Dark theme"}
    </button>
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
    text: "#1a1a1a",
    muted: "#5b6270",
    grid: "#e3e6eb",
    flow: "#16407f",
    band: "#3b7dd8",
    rain: "#5aa9d6",
    rainHeavy: "#0b5d8f",
    today: "#1a1a1a",
    levels: ["#b8860b", "#c4561a", "#a50f2d"],
  },
  dark: {
    text: "#e8eaef",
    muted: "#a5adbb",
    grid: "#2c3340",
    flow: "#8fb8ff",
    band: "#5b8fe0",
    rain: "#4f9fcf",
    rainHeavy: "#9fd4f5",
    today: "#e8eaef",
    levels: ["#f5c342", "#f0955a", "#ff6b81"],
  },
};

export function useChartColours(): ChartColours {
  return CHART[useColorScheme()];
}
