import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { FloodLevels, ForecastDay, Series } from "../api";
import { axisTick } from "../format";
import { heaviestHours, placeTimeToDate, summaryCards, type Trend } from "../hydro";
import { COLOURS, dayLabel, isRiskLevel, LEVELS, localTime, SYMBOLS, TEXT_ON, type WorldSummary } from "../risk";
import { useChartColours } from "../theme";
import { useUnits } from "../units";
import { LevelBadge } from "./LevelBadge";

const ARROWS: Record<Trend, { symbol: string; words: string }> = {
  up: { symbol: "↑", words: "rising" },
  down: { symbol: "↓", words: "falling" },
  steady: { symbol: "→", words: "steady" },
};

/** Four cards: flow today, rain so far, rain to come and the highest risk, each in words. */
export function SummaryCards({ series, days, levels }: { series: Series | null; days: ForecastDay[]; levels: FloodLevels | null }) {
  const cards = summaryCards(series, days, levels, useUnits().fmt);
  return (
    <ul className="summary-cards" aria-label="Summary">
      {cards.map((card) => {
        const arrow = ARROWS[card.trend];
        return (
          <li key={card.key} className={`summary-card summary-${card.key}`}>
            <h3>{card.title}</h3>
            <p className="summary-value">
              {card.key === "risk" ? <LevelBadge level={isRiskLevel(card.value) ? card.value : null} size="large" /> : card.value}
              <span className={`trend trend-${card.trend}`} title={card.trendWords}>
                <span aria-hidden="true">{arrow.symbol}</span>
                <span className="visually-hidden">
                  {arrow.words}: {card.trendWords.toLowerCase()}
                </span>
              </span>
            </p>
            <p className="summary-words">{card.words}</p>
            <p className="summary-trend muted small">
              {arrow.symbol} {card.trendWords}: {arrow.words}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

/** The next 48 hours of rain per hour, heaviest hours highlighted and named. */
export function HourlyRain({ series, width }: { series: Series; width?: number }) {
  const c = useChartColours();
  const u = useUnits();
  const heavy = heaviestHours(series.hourly_rain);
  const rows = series.hourly_rain.map((h, i) => {
    const when = placeTimeToDate(h.time, series.utc_offset_seconds);
    return {
      i,
      mm: u.toRain(h.mm ?? 0),
      label: when.toLocaleTimeString(undefined, { hour: "numeric" }),
      full: when.toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" }),
      place: h.time.replace("T", " "),
      heavy: heavy.has(i),
    };
  });
  const total = rows.reduce((a, r) => a + r.mm, 0);
  const top = [...heavy].map((i) => rows[i]);
  const chart = (
    <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} width={width} height={width ? 170 : undefined}>
      <CartesianGrid stroke={c.grid} vertical={false} />
      <XAxis dataKey="label" interval={5} tick={{ fontSize: 10, fill: c.muted }} stroke={c.grid} />
      <YAxis tickFormatter={axisTick} tick={{ fontSize: 10, fill: c.muted }} width={40} stroke={c.grid}
        label={{ value: `${u.rainLabel}/h`, angle: -90, position: "insideLeft", fontSize: 10, fill: c.text }} />
      <Tooltip
        content={({ active, payload }) => {
          const r = payload?.[0]?.payload as (typeof rows)[number] | undefined;
          if (!active || !r) return null;
          return (
            <div className="chart-tooltip">
              <p className="tooltip-title">{r.full} (your time)</p>
              <p className="muted small">
                {r.place} in {series.timezone}
              </p>
              <p>{u.showRain(r.mm)} in this hour{r.heavy ? ", one of the heaviest" : ""}</p>
            </div>
          );
        }}
      />
      <Bar dataKey="mm" isAnimationActive={false} name="Rain per hour">
        {rows.map((r) => (
          <Cell key={r.i} fill={r.heavy ? c.rainHeavy : c.rain} className={r.heavy ? "rain-heavy" : undefined} />
        ))}
      </Bar>
    </BarChart>
  );
  return (
    <figure className="hourly-rain" aria-label="Rain forecast for the next 48 hours, per hour">
      {width ? chart : <ResponsiveContainer width="100%" height={170}>{chart}</ResponsiveContainer>}
      <figcaption className="small">
        {total < u.toRain(0.1)
          ? "No rain expected in the next 48 hours."
          : `${u.showRain(total)} expected in total. Heaviest: ${top
              .map((r) => `${r.full} (${u.showRain(r.mm)})`)
              .join(", ")}.`}{" "}
        <span className="muted">Times are yours; the tooltip shows the time at the place. Forecast, not measured.</span>
      </figcaption>
    </figure>
  );
}

/** Seven small squares, one per forecast day, each with its level as colour, shape and word. */
export function RiskStrip({ name, strip }: { name: string; strip: { date: string; level: string }[] }) {
  if (!strip.length) return <p className="muted small">No forecast yet.</p>;
  return (
    <ol className="risk-strip" aria-label={`Risk for ${name} over the next ${strip.length} days`}>
      {strip.map((d) => {
        const key = isRiskLevel(d.level) ? d.level : "unknown";
        const word = isRiskLevel(d.level) ? d.level : "Not checked";
        return (
          <li
            key={d.date}
            className="strip-day"
            style={{ background: COLOURS[key], color: TEXT_ON[key] }}
            title={`${dayLabel(d.date)}: ${word}`}
          >
            <span className="strip-weekday">{weekdayLetter(d.date)}</span>
            <span className="strip-symbol" aria-hidden="true">{SYMBOLS[key]}</span>
            <span className="visually-hidden">
              {dayLabel(d.date)}: {word}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function weekdayLetter(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short" }).slice(0, 2);
}

/** Grey placeholder blocks while a page loads, so the layout does not jump. */
export function Skeleton({ what, blocks = ["title", "cards", "chart"] }: { what: string; blocks?: ("title" | "cards" | "chart" | "map" | "list")[] }) {
  return (
    <div className="skeleton" role="status" aria-live="polite">
      <span className="visually-hidden">Loading {what}…</span>
      {blocks.map((b, i) => (
        <div key={i} className={`skeleton-block skeleton-${b}`} aria-hidden="true">
          {b === "cards" && [0, 1, 2, 3].map((n) => <span key={n} />)}
        </div>
      ))}
    </div>
  );
}

/** Counts of places at each level today. Colour is always paired with the level's name and symbol. */
export function WorldSummaryBar({ summary, scope }: { summary: WorldSummary; scope: string }) {
  const parts = [...LEVELS, "unknown" as const];
  return (
    <section className="world-summary" aria-labelledby="world-heading">
      <h2 id="world-heading">Today, {scope}</h2>
      <ul className="world-counts">
        {parts.map((level) => (
          <li key={level} style={{ borderColor: COLOURS[level] }}>
            <span className="world-symbol" aria-hidden="true" style={{ background: COLOURS[level], color: TEXT_ON[level] }}>
              {SYMBOLS[level]}
            </span>
            <span className="world-count">{summary.counts[level]}</span>
            <span className="world-label">{level === "unknown" ? "No data" : level}</span>
          </li>
        ))}
      </ul>
      <p className="hint">
        {summary.total} {summary.total === 1 ? "place" : "places"}, by the level forecast for today. Model estimates, not
        measured river levels.
      </p>
    </section>
  );
}

/** One quiet line saying where a panel's numbers come from and how old they are. */
export function PanelSource({ source, time }: { source: string; time?: string | null }) {
  return (
    <p className="panel-source">
      Source: {source}
      {time ? (
        <>
          {" · "}Data time: <time dateTime={time}>{localTime(time)}</time>
        </>
      ) : null}
    </p>
  );
}
