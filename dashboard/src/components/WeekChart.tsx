// The week at a glance: one bar per day, as tall as the expected flow next to a normal flood
// (the dashed line), in the colour, symbol and word of that day's risk level.
import type { FloodLevels, ForecastDay } from "../api";
import { COLOURS, dayLabel, isRiskLevel, SYMBOLS, TEXT_ON, vsNormalFlood } from "../risk";

const ROOM = 1.12; // space above the tallest bar or the line

export function WeekChart({ days, levels }: { days: ForecastDay[]; levels: FloodLevels }) {
  const rows = days.map((d) => ({
    date: d.date,
    level: isRiskLevel(d.level) ? d.level : null,
    pct: d.discharge && levels.level_2y > 0 ? (d.discharge.mean / levels.level_2y) * 100 : null,
  }));
  const top = Math.max(100, ...rows.map((r) => r.pct ?? 0)) * ROOM;
  const peak = rows.reduce((a, b) => ((b.pct ?? 0) > (a.pct ?? 0) ? b : a), rows[0]);
  const calm = rows.every((r) => r.level === "Low");
  const says = vsNormalFlood(peak?.pct);
  return (
    <section className="card week" aria-labelledby="week-heading">
      <h2 id="week-heading">The next 7 days</h2>
      {says && (
        <p>
          {calm && <strong>Low all week. </strong>}
          The river is highest on <strong>{dayLabel(peak.date)}</strong>: {says}.
        </p>
      )}
      <div className="week-plot" style={{ position: "relative" }}>
        <ol className="week-chart" aria-label="Expected river flow and risk level for each day">
          {rows.map((r) => {
            const key = r.level ?? "unknown";
            return (
              <li key={r.date} className="week-day">
                <span className="week-bar" style={{ height: `${((r.pct ?? 0) / top) * 100}%`, background: COLOURS[key], color: TEXT_ON[key] }} aria-hidden="true">
                  {SYMBOLS[key]}
                </span>
                <span className="visually-hidden">
                  {dayLabel(r.date)}: {r.level ?? "no data"}, {vsNormalFlood(r.pct) ?? "no flow data"}
                </span>
              </li>
            );
          })}
        </ol>
        <div className="week-line" style={{ bottom: `${(100 / top) * 100}%` }} aria-hidden="true">
          <span>Normal flood</span>
        </div>
      </div>
      <div className="week-labels" aria-hidden="true">
        {rows.map((r) => (
          <span key={r.date}>
            <strong>{r.level ?? "No data"}</strong>
            {dayLabel(r.date).split(",")[0].slice(0, 3)}
          </span>
        ))}
      </div>
      <p className="muted small">
        Bar: expected flow. Colour and word: risk from 50 forecasts. A normal flood is one seen about every 2 years.
      </p>
    </section>
  );
}
