// Pure functions behind the hydrograph and the summary cards (tested in hydro.test.ts).
import type { FloodLevels, ForecastDay, Series } from "./api";
import { isRiskLevel, LEVELS, type RiskLevel, vsNormalFlood } from "./risk";

export interface HydroRow {
  date: string;
  forecast: boolean;
  /** Rain that day (mm): model estimate for past days, forecast after. */
  rain: number | null;
  /** Past river flow: GloFAS model estimate (m³/s). */
  flow: number | null;
  /** Forecast average flow; also set on the last past day so the two lines join. */
  forecastFlow: number | null;
  /** The middle half of the 50 forecasts. */
  band: [number, number] | null;
  level: RiskLevel | null;
  /** The shown flow as a share of the 2 year flood level, in %. */
  pct2: number | null;
}

const round1 = (n: number) => Math.round(n * 10) / 10;

/** One row per day from 30 days ago to the last forecast day, oldest first. */
export function buildHydroRows(series: Series | null, days: ForecastDay[], levels: FloodLevels | null): HydroRow[] {
  const rows = new Map<string, HydroRow>();
  const row = (date: string, forecast: boolean): HydroRow => {
    let r = rows.get(date);
    if (!r) {
      r = { date, forecast, rain: null, flow: null, forecastFlow: null, band: null, level: null, pct2: null };
      rows.set(date, r);
    }
    return r;
  };
  const firstForecast = days[0]?.date ?? series?.forecast_rain[0]?.date ?? null;
  const isForecast = (date: string) => firstForecast !== null && date >= firstForecast;

  for (const p of series?.past_discharge ?? []) if (!isForecast(p.date)) row(p.date, false).flow = p.m3s;
  for (const r of series?.past_rain ?? []) if (!isForecast(r.date)) row(r.date, false).rain = r.mm;
  for (const r of series?.forecast_rain ?? []) if (isForecast(r.date)) row(r.date, true).rain = r.mm;
  for (const d of days) {
    const r = row(d.date, true);
    r.forecastFlow = d.discharge?.mean ?? null;
    r.band = d.discharge ? [d.discharge.p25, d.discharge.p75] : null;
    r.level = isRiskLevel(d.level) ? d.level : null;
  }

  const sorted = [...rows.values()].sort((a, b) => a.date.localeCompare(b.date));
  // Join the past line to the dashed forecast line.
  const lastPast = [...sorted].reverse().find((r) => !r.forecast && r.flow !== null);
  if (lastPast && days.length) lastPast.forecastFlow = lastPast.flow;
  for (const r of sorted) {
    const shown = r.forecast ? r.forecastFlow : r.flow;
    r.pct2 = levels && shown !== null && levels.level_2y > 0 ? round1((shown / levels.level_2y) * 100) : null;
  }
  return sorted;
}

export type Trend = "up" | "down" | "steady";

export interface SummaryCard {
  key: "flow" | "rain-past" | "rain-next" | "risk";
  title: string;
  value: string;
  /** Plain words for the value. */
  words: string;
  trend: Trend;
  /** What the arrow compares, in words. */
  trendWords: string;
}

const sum = (xs: (number | null | undefined)[]) => {
  const known = xs.filter((x): x is number => typeof x === "number");
  return known.length ? known.reduce((a, b) => a + b, 0) : null;
};

function change(now: number | null, before: number | null, tolerance = 0.1): Trend {
  if (now === null || before === null) return "steady";
  if (before === 0) return now > 0 ? "up" : "steady";
  const ratio = now / before;
  return ratio > 1 + tolerance ? "up" : ratio < 1 - tolerance ? "down" : "steady";
}

const capitalise = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

/** How a flow compares with a normal flood (one seen about every 2 years), in words. */
export function flowWords(pct2: number | null): string {
  if (pct2 === null) return "No flood level to compare with";
  if (pct2 >= 100) return "Above a normal flood";
  if (pct2 >= 80) return "Close to a normal flood";
  if (pct2 >= 50) return "Below a normal flood";
  return "Well below a normal flood";
}

/** How much rain a total over `days` days is, in words. */
export function rainWords(totalMm: number | null, days: number): string {
  if (totalMm === null) return "No rain data";
  const perDay = totalMm / days;
  if (totalMm < 0.5) return "Dry";
  if (perDay < 2) return "Light rain";
  if (perDay < 10) return "Moderate rain";
  if (perDay < 30) return "Heavy rain";
  return "Very heavy rain";
}

export interface Formatters {
  flow: (m3s: number) => string;
  rain: (mm: number) => string;
  day: (isoDate: string) => string;
}

/** The four cards above the hydrograph. */
export function summaryCards(
  series: Series | null,
  days: ForecastDay[],
  levels: FloodLevels | null,
  fmt: Formatters,
): SummaryCard[] {
  const cards: SummaryCard[] = [];
  const past = series?.past_discharge ?? [];
  const pastFlow = (back: number) => past[past.length - back]?.m3s ?? null;
  const current = days[0]?.discharge?.mean ?? pastFlow(1);
  const pct2 = levels && current !== null && levels.level_2y > 0 ? round1((current / levels.level_2y) * 100) : null;
  cards.push({
    key: "flow",
    title: "River flow today",
    value: current === null ? "–" : fmt.flow(current),
    words: pct2 === null ? flowWords(null) : `${capitalise(vsNormalFlood(pct2) ?? "")}.`,
    trend: change(current, pastFlow(3)),
    trendWords: "Compared with 3 days ago",
  });

  const pastRain = series?.past_rain ?? [];
  const last7 = sum(pastRain.slice(-7).map((d) => d.mm));
  const prev7 = sum(pastRain.slice(-14, -7).map((d) => d.mm));
  const last24 = series?.rain_last_24h_mm ?? null;
  cards.push({
    key: "rain-past",
    title: "Rain so far",
    value: last24 === null ? "–" : fmt.rain(last24),
    words: `In the last 24 hours. ${last7 === null ? "–" : fmt.rain(last7)} in the last 7 days. ${rainWords(last7, 7)}.`,
    trend: change(last7, prev7, 0.25),
    trendWords: "Last 7 days compared with the 7 before",
  });

  const next3 = sum((series?.forecast_rain ?? []).slice(0, 3).map((d) => d.mm));
  const prev3 = sum(pastRain.slice(-3).map((d) => d.mm));
  cards.push({
    key: "rain-next",
    title: "Rain forecast, next 3 days",
    value: next3 === null ? "–" : fmt.rain(next3),
    words: `${rainWords(next3, 3)} expected.`,
    trend: change(next3, prev3, 0.25),
    trendWords: "Compared with the last 3 days",
  });

  const levelIndex = (l: string | undefined) => (isRiskLevel(l) ? LEVELS.indexOf(l) : -1);
  const highest = days.reduce<ForecastDay | null>(
    (best, d) => (best === null || levelIndex(d.level) > levelIndex(best.level) ? d : best),
    null,
  );
  const rising = highest !== null && levelIndex(highest.level) > levelIndex(days[0]?.level);
  cards.push({
    key: "risk",
    title: "Highest risk, next 7 days",
    value: highest && isRiskLevel(highest.level) ? highest.level : "Not checked yet",
    words: highest ? `On ${fmt.day(highest.date)}.` : "No forecast yet.",
    trend: rising ? "up" : "steady",
    trendWords: rising ? "Higher later in the week than today" : "No higher than today",
  });
  return cards;
}

/** Indexes of the heaviest hours (up to `n`, rain above zero only). */
export function heaviestHours(hours: { mm: number | null }[], n = 3): Set<number> {
  const ranked = hours
    .map((h, i) => ({ i, mm: h.mm ?? 0 }))
    .filter((h) => h.mm > 0)
    .sort((a, b) => b.mm - a.mm || a.i - b.i)
    .slice(0, n);
  return new Set(ranked.map((h) => h.i));
}

/** A place-local time "YYYY-MM-DDTHH:MM" with its UTC offset -> the real instant. */
export function placeTimeToDate(localTime: string, utcOffsetSeconds: number): Date {
  const [d, t = "00:00"] = localTime.split("T");
  const [y, m, day] = d.split("-").map(Number);
  const [hh, mm] = t.split(":").map(Number);
  return new Date(Date.UTC(y, m - 1, day, hh, mm) - utcOffsetSeconds * 1000);
}
