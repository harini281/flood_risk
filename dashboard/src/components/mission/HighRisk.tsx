import type { PublicLocation } from "../../api";
import { dayLabel, isRiskLevel, LEVELS, vsNormalFlood } from "../../risk";
import { PanelSource } from "../Panels";
import { href } from "../../router";
import { LevelBadge } from "../LevelBadge";

/** Places at Elevated or above in the next 7 days, worst first. */
export function HighRiskList({ places, time }: { places: PublicLocation[]; time?: string | null }) {
  const high = places
    .filter((p) => !p.stale && isRiskLevel(p.highest_level) && p.highest_level !== "Low")
    .sort(
      (a, b) =>
        LEVELS.indexOf(b.highest_level as never) - LEVELS.indexOf(a.highest_level as never) ||
        (b.peak_pct_2y ?? 0) - (a.peak_pct_2y ?? 0),
    );
  return (
    <section className="panel" aria-labelledby="high-heading">
      <h2 id="high-heading">Rivers at Elevated or above</h2>
      {high.length === 0 ? (
        <p>No monitored place is at Elevated or above in the next 7 days.</p>
      ) : (
        <ul className="high-list">
          {high.map((p) => (
            <li key={p.id}>
              <a href={href.location(p.id)}>{p.name}</a>
              <LevelBadge level={p.highest_level} />
              <span className="muted small">
                {p.highest_level_date ? dayLabel(p.highest_level_date) : ""}
                {p.peak_pct_2y != null && ` · up to ${vsNormalFlood(p.peak_pct_2y)}`}
              </span>
            </li>
          ))}
        </ul>
      )}
      <PanelSource source="GloFAS river forecasts (Open-Meteo), scored by this service" time={time} />
    </section>
  );
}
