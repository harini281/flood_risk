import { COLOURS, type MarkerState, STALE_AFTER_HOURS } from "./risk";

const ENTRIES: [MarkerState, string][] = [
  ["Low", "Low"],
  ["Watch", "Watch"],
  ["Warning", "Warning"],
  ["Severe", "Severe"],
  ["stale", `Stale: not scored or over ${STALE_AFTER_HOURS} hours old`],
];

export function Legend() {
  return (
    <div className="legend leaflet-bottom leaflet-left">
      <div className="leaflet-control">
        <strong>Risk level</strong>
        <ul>
          {ENTRIES.map(([state, label]) => (
            <li key={state}>
              <span className="swatch" style={{ background: COLOURS[state] }} />
              {label}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
