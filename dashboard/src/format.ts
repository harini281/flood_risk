// Number and date formatting shared by the charts, cards and tables.
import type { Formatters } from "./hydro";
import { dayLabel } from "./risk";

/** Fewer digits for big numbers: 1,234 / 56.7 / 0.42. */
export function tidy(n: number): string {
  const abs = Math.abs(n);
  if (abs >= 100 || abs === 0) return Math.round(n).toLocaleString("en");
  if (abs >= 10) return n.toFixed(1);
  return n.toFixed(abs >= 1 ? 1 : 2);
}

/** Axis ticks: whole numbers without decimals (25, not 25.0), long ones shortened (560K, 2.4M). */
export function axisTick(n: number): string {
  if (Math.abs(n) >= 10000) return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);
  return Number.isInteger(n) ? n.toLocaleString("en") : tidy(n);
}

export const flowUnit = "m³/s";
export const rainUnit = "mm";

export const formatters: Formatters = {
  flow: (m3s) => `${tidy(m3s)} ${flowUnit}`,
  rain: (mm) => `${tidy(mm)} ${rainUnit}`,
  day: dayLabel,
};

/** "23 Dec": a forecast or rain day (YYYY-MM-DD) without moving it across time zones. */
export function shortDay(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** The next tidy axis top above `n`: 1, 2, 2.5 or 5 times a power of ten. */
export function niceCeil(n: number): number {
  if (n <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(n));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= n)!;
  return step * power;
}
