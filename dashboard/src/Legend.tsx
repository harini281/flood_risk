import { LevelBadge } from "./components/LevelBadge";
import { LEVELS, MEANINGS } from "./risk";

/** The level key: each badge carries its word, so it reads without colour. */
export function Legend({ compact = false }: { compact?: boolean }) {
  return (
    <section className={`legend ${compact ? "legend-compact" : ""}`} aria-label="Risk level key">
      <h2>Risk levels</h2>
      <ul>
        {LEVELS.map((level) => (
          <li key={level}>
            <LevelBadge level={level} />
            {!compact && <span className="legend-meaning">{MEANINGS[level]}</span>}
          </li>
        ))}
        <li>
          <LevelBadge level={null} />
          {!compact && <span className="legend-meaning">No forecast check yet.</span>}
        </li>
      </ul>
    </section>
  );
}
