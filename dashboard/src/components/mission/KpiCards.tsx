import type { Kpi } from "../../mission";
import { useI18n } from "../../i18n";
import { COLOURS, LEVELS, SYMBOLS, TEXT_ON } from "../../risk";

/** Monitored places, then the count and share at each level. */
export function KpiCards({ kpi, caption }: { kpi: Kpi; caption?: string }) {
  const { t } = useI18n();
  return (
    <>
    <section className="kpis" aria-label="Rivers by risk level">
      <div className="kpi kpi-total">
        <p className="kpi-label">{t("kpi.monitored")}</p>
        <p className="kpi-value">{kpi.total}</p>
        <p className="kpi-note">{caption ?? t("kpi.monitored_note")}</p>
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
          <p className="kpi-note">{kpi.total ? `${Math.round(kpi.shares[level] * 100)}% ${t("kpi.of_rivers")}` : "No rivers yet"}</p>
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
    <p className="glossary">
      Each river gets the highest level forecast in the next 7 days. <strong>Watch</strong>: some forecasts put the river
      above its 2 year flood level. <strong>Warning</strong>: most do, or some reach the 5 year level.{" "}
      <strong>Severe</strong>: some reach the 20 year level.
    </p>
    </>
  );
}
