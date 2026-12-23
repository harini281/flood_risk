// Light and dark mode for the parts CSS cannot reach: chart colours are SVG attributes,
// so they come from here instead of CSS variables.
import { useEffect, useState } from "react";

export type Scheme = "light" | "dark";

const QUERY = "(prefers-color-scheme: dark)";

/** The visitor's light or dark setting, updated when it changes. */
export function useColorScheme(): Scheme {
  const read = (): Scheme =>
    typeof window !== "undefined" && window.matchMedia?.(QUERY).matches ? "dark" : "light";
  const [scheme, setScheme] = useState<Scheme>(read);
  useEffect(() => {
    const media = window.matchMedia?.(QUERY);
    if (!media) return;
    const update = () => setScheme(media.matches ? "dark" : "light");
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return scheme;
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
