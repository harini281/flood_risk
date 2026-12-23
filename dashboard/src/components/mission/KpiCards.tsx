import type { Kpi } from "../../mission";
import { COLOURS, LEVELS, SYMBOLS, TEXT_ON } from "../../risk";

/** Monitored places, then the count and share at each level. */
export function KpiCards({ kpi, caption }: { kpi: Kpi; caption: string }) {
  return (
    <section className="kpis" aria-label="Places by risk level">
      <div className="kpi kpi-total">
        <p className="kpi-label">Monitored places</p>
        <p className="kpi-value">{kpi.total}</p>
        <p className="kpi-note">{caption}</p>
      </div>
      {LEVELS.map((level) => (
        <div key={level} className="kpi" style={{ ["--kpi-colour" as string]: COLOURS[level] }}>
          <p className="kpi-label">
            <span className="kpi-symbol" style={{ background: COLOURS[level], color: TEXT_ON[level] }} aria-hidden="true">
              {SYMBOLS[level]}
            </span>
            {level}
          </p>
          <p className="kpi-value">{kpi.counts[level]}</p>
          <p className="kpi-note">{kpi.total ? `${Math.round(kpi.shares[level] * 100)}% of places` : "No places yet"}</p>
        </div>
      ))}
      {kpi.counts.unknown > 0 && (
        <div className="kpi kpi-unknown">
          <p className="kpi-label">No recent data</p>
          <p className="kpi-value">{kpi.counts.unknown}</p>
          <p className="kpi-note">Not checked yet, or over 12 hours old</p>
        </div>
      )}
    </section>
  );
}
