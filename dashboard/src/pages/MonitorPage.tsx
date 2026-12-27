// What is happening now across the country: official flood alerts, and the measured level at
// the gauge nearest each river we watch. Refreshes itself while open.
import { useEffect, useState } from "react";
import { KindTag } from "../components/KindTag";
import { Skeleton } from "../components/Panels";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { byUrgency, countEvents, fetchMonitor, type Monitor, STAGES, when } from "../property";
import type { RiskLevel } from "../risk";
import { useAsync } from "../useAsync";
import { GaugeRow } from "./PropertyPage";

const SHOWN = 8;
const plural = (event: string) => (event.endsWith("y") ? `${event.slice(0, -1)}ies` : event.endsWith("ch") ? `${event}es` : `${event}s`);

export function MonitorPage() {
  const [state, reload] = useAsync(fetchMonitor, []);
  useEffect(() => {
    const timer = window.setInterval(reload, 3 * 60 * 1000);
    return () => window.clearInterval(timer);
  }, [reload]);
  // Keep the last answer on screen while the next one loads.
  const [last, setLast] = useState<Monitor | null>(null);
  useEffect(() => {
    if (state.status === "ready") setLast(state.data);
  }, [state]);
  const m = state.status === "ready" ? state.data : last;
  return (
    <div className="page page-wide monitor">
      <SceneBand level={m ? sceneLevel(m) : "Low"} title="Live monitor" lead="Official flood alerts and measured river levels across the United States." />
      {!m && state.status === "loading" && <Skeleton what="live conditions" blocks={["cards", "list"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {m && <MonitorBody m={m} />}
    </div>
  );
}

/** The backdrop follows the worst measured river stage, never a forecast. */
export function sceneLevel(m: Monitor): RiskLevel {
  const worst = Math.max(0, ...m.rivers.map((r) => (r.gauge?.stage ? STAGES.indexOf(r.gauge.stage) : 0)));
  return (["Low", "Elevated", "High", "High", "Severe"] as const)[worst];
}

export function MonitorBody({ m }: { m: Monitor }) {
  const [all, setAll] = useState(false);
  const alerts = m.alerts ? byUrgency(m.alerts) : null;
  const rivers = [...m.rivers].sort((a, b) => STAGES.indexOf(b.gauge?.stage ?? "no_flooding") - STAGES.indexOf(a.gauge?.stage ?? "no_flooding"));
  return (
    <>
      {alerts && alerts.length > 0 && (
        <ul className="event-counts" aria-label="Active alerts by type">
          {countEvents(alerts).map(([event, n]) => <li key={event}><strong>{n}</strong> {n === 1 ? event : plural(event)}</li>)}
        </ul>
      )}
      <div className="monitor-grid">
        <section className="card" aria-labelledby="alerts-h">
          <h2 id="alerts-h">Flood alerts <KindTag kind="official" /></h2>
          {!alerts ? <p className="notice notice-warning">The National Weather Service did not answer. Check <a href="https://www.weather.gov">weather.gov</a>.</p>
            : alerts.length === 0 ? <p>No flood alerts in the United States right now.</p> : (
              <>
                <ul className="alert-list">
                  {(all ? alerts : alerts.slice(0, SHOWN)).map((a, i) => (
                    <li key={i}><strong>{a.event}</strong> <span className="clamp">{a.areaDesc}</span><span className="muted small">{a.senderName}{(a.ends ?? a.expires) && `, until ${when(a.ends ?? a.expires)}`}</span></li>
                  ))}
                </ul>
                {alerts.length > SHOWN && <button type="button" className="button button-secondary button-small" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${alerts.length}`}</button>}
              </>
            )}
          <p className="muted small">National Weather Service{m.alerts_at && `, checked ${when(m.alerts_at)}`}</p>
        </section>
        <section className="card" aria-labelledby="gauges-h">
          <h2 id="gauges-h">Measured river levels <KindTag kind="observed" /></h2>
          {rivers.length === 0 ? <p>The rivers are still being set up. Check back in about 10 minutes.</p> : (
            <dl className="facts-list">
              {rivers.map((r) => (
                <div key={r.name}>
                  <dt>{r.name}{r.gauge && <><br /><span className="muted small">{r.gauge.name}</span></>}</dt>
                  <dd>{r.gauge ? <GaugeRow g={r.gauge} /> : r.failed ? "Did not answer" : "No working gauge nearby"}</dd>
                </div>
              ))}
            </dl>
          )}
          <p className="muted small">NOAA National Water Prediction Service. The gauge nearest each river point we watch.</p>
        </section>
      </div>
    </>
  );
}
