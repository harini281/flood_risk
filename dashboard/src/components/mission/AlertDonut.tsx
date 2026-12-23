import { PanelSource } from "../Panels";
import { type Activity, donutSlices } from "../../mission";

const COLOURS: Record<keyof Activity, string> = {
  alert: "var(--accent)",
  all_clear: "#7fd1b9",
  test: "#9aa7c0",
  failed: "#ff8a8a",
};

/** Alert messages tried in the last days, from the alert logs: counts only. */
export function AlertDonut({ activity, days }: { activity: Activity; days: number }) {
  const { total, slices } = donutSlices(activity);
  const r = 42;
  const c = 2 * Math.PI * r;
  return (
    <section className="panel" aria-labelledby="donut-heading">
      <h2 id="donut-heading">Alert activity, last {days} days</h2>
      <div className="donut">
        <svg viewBox="0 0 120 120" width="120" height="120" role="img" aria-label={`${total} messages in the last ${days} days`}>
          <circle cx="60" cy="60" r={r} fill="none" stroke="var(--line)" strokeWidth="14" />
          {total > 0 &&
            slices
              .filter((s) => s.value > 0)
              .map((s) => (
                <circle
                  key={s.key}
                  cx="60"
                  cy="60"
                  r={r}
                  fill="none"
                  stroke={COLOURS[s.key]}
                  strokeWidth="14"
                  strokeDasharray={`${(s.to - s.from) * c} ${c}`}
                  strokeDashoffset={-s.from * c}
                  transform="rotate(-90 60 60)"
                />
              ))}
          <text x="60" y="58" textAnchor="middle" className="donut-total">
            {total}
          </text>
          <text x="60" y="74" textAnchor="middle" className="donut-caption">
            messages
          </text>
        </svg>
        <ul className="donut-legend">
          {slices.map((s) => (
            <li key={s.key}>
              <span className="donut-dot" style={{ background: COLOURS[s.key] }} aria-hidden="true" />
              {s.label}: <strong>{s.value}</strong>
            </li>
          ))}
        </ul>
      </div>
      {total === 0 && <p className="hint">No alert messages were needed or sent in this period.</p>}
      <PanelSource source="this service's alert log (Telegram messages tried)" />
    </section>
  );
}
