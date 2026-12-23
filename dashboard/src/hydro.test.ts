import { describe, expect, it } from "vitest";
import type { FloodLevels, ForecastDay, Series } from "./api";
import { buildHydroRows, flowWords, heaviestHours, placeTimeToDate, rainWords, summaryCards } from "./hydro";
import { COLOURS, TEXT_ON } from "./risk";

const levels: FloodLevels = { level_2y: 100, level_5y: 150, level_20y: 200 };

function days(start = "2026-12-23", n = 7, level = "Low", mean = 40): ForecastDay[] {
  return Array.from({ length: n }, (_, i) => ({
    date: addDays(start, i),
    p2: 0,
    p5: 0,
    p20: 0,
    level,
    closest_approach_pct: 50,
    discharge: { mean, max: mean * 2, p25: mean - 5, p75: mean + 5 },
  }));
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function sampleSeries(): Series {
  return {
    timezone: "Asia/Colombo",
    utc_offset_seconds: 19800,
    past_discharge: Array.from({ length: 30 }, (_, i) => ({ date: addDays("2026-11-23", i), m3s: 20 + i })),
    past_rain: Array.from({ length: 30 }, (_, i) => ({ date: addDays("2026-11-23", i), mm: i >= 23 ? 10 : 1 })),
    forecast_rain: Array.from({ length: 7 }, (_, i) => ({ date: addDays("2026-12-23", i), mm: i < 3 ? 20 : 0 })),
    rain_last_24h_mm: 12.5,
    hourly_rain: Array.from({ length: 48 }, (_, i) => ({ time: `2026-12-23T${String(i % 24).padStart(2, "0")}:00`, mm: i === 5 ? 9 : i === 30 ? 4 : 0.2 })),
  };
}

describe("buildHydroRows", () => {
  it("puts 30 past days and 7 forecast days on one date axis", () => {
    const rows = buildHydroRows(sampleSeries(), days(), levels);
    expect(rows).toHaveLength(37);
    expect(rows[0].date).toBe("2026-11-23");
    expect(rows.at(-1)!.date).toBe("2026-12-29");
    expect(rows.filter((r) => r.forecast)).toHaveLength(7);
    expect(rows.find((r) => r.forecast)!.date).toBe("2026-12-23");
  });

  it("keeps past flow, forecast flow and the band apart, and joins the two lines", () => {
    const rows = buildHydroRows(sampleSeries(), days(), levels);
    const yesterday = rows.find((r) => r.date === "2026-12-22")!;
    expect(yesterday.flow).toBe(49);
    expect(yesterday.forecastFlow).toBe(49); // the dashed line starts where the solid one ends
    const today = rows.find((r) => r.date === "2026-12-23")!;
    expect(today.flow).toBeNull();
    expect(today.forecastFlow).toBe(40);
    expect(today.band).toEqual([35, 45]);
    expect(today.level).toBe("Low");
    expect(today.pct2).toBe(40);
    expect(today.rain).toBe(20);
  });

  it("works without series: only the forecast days", () => {
    const rows = buildHydroRows(null, days(), levels);
    expect(rows).toHaveLength(7);
    expect(rows.every((r) => r.forecast && r.rain === null)).toBe(true);
  });
});

describe("summaryCards", () => {
  const fmt = { flow: (n: number) => `${n} m³/s`, rain: (n: number) => `${n} mm`, day: (d: string) => d };

  it("describes flow, rain so far, rain to come and the highest risk in words", () => {
    const cards = summaryCards(sampleSeries(), days(), levels, fmt);
    expect(cards.map((c) => c.key)).toEqual(["flow", "rain-past", "rain-next", "risk"]);
    const [flow, past, next, risk] = cards;
    expect(flow.value).toBe("40 m³/s");
    expect(flow.words).toBe("40% of the 2 year flood level. Well below the 2 year flood level.");
    expect(flow.trend).toBe("down"); // 40 today against 48 three days ago
    expect(past.value).toBe("12.5 mm in 24 h");
    expect(past.words).toBe("70 mm in the last 7 days. Heavy rain.");
    expect(past.trend).toBe("up");
    expect(next.value).toBe("60 mm");
    expect(next.trend).toBe("up");
    expect(risk.value).toBe("Low");
    expect(risk.trend).toBe("steady");
  });

  it("says when the risk is higher later in the week", () => {
    const d = days();
    d[4] = { ...d[4], level: "Warning" };
    const risk = summaryCards(sampleSeries(), d, levels, fmt)[3];
    expect(risk.value).toBe("Warning");
    expect(risk.words).toBe(`On ${d[4].date}.`);
    expect(risk.trend).toBe("up");
  });
});

describe("words", () => {
  it.each([
    [null, "No flood level to compare with"],
    [30, "Well below the 2 year flood level"],
    [60, "Below the 2 year flood level"],
    [85, "Close to the 2 year flood level"],
    [120, "Above the 2 year flood level"],
  ])("flow at %s%%", (pct, words) => expect(flowWords(pct)).toBe(words));

  it.each([
    [0, 7, "Dry"],
    [7, 7, "Light rain"],
    [35, 7, "Moderate rain"],
    [140, 7, "Heavy rain"],
    [300, 7, "Very heavy rain"],
  ])("%s mm in %s days", (mm, n, words) => expect(rainWords(mm, n)).toBe(words));
});

describe("hours", () => {
  it("picks the heaviest hours, ignoring dry ones", () => {
    expect([...heaviestHours(sampleSeries().hourly_rain, 2)].sort((a, b) => a - b)).toEqual([5, 30]);
    expect(heaviestHours([{ mm: 0 }, { mm: null }]).size).toBe(0);
  });

  it("turns a place's local time into the real instant", () => {
    expect(placeTimeToDate("2026-12-23T05:30", 19800).toISOString()).toBe("2026-12-23T00:00:00.000Z");
  });
});

describe("level colours", () => {
  const luminance = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => {
      const c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a: string, b: string) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };

  it("keeps every badge's text readable (4.5:1 or more)", () => {
    for (const key of Object.keys(COLOURS) as (keyof typeof COLOURS)[]) {
      expect(contrast(COLOURS[key], TEXT_ON[key])).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("makes Watch, Warning and Severe darker in turn, so they differ without hue", () => {
    expect(luminance(COLOURS.Watch)).toBeGreaterThan(luminance(COLOURS.Warning));
    expect(luminance(COLOURS.Warning)).toBeGreaterThan(luminance(COLOURS.Severe));
  });
});
