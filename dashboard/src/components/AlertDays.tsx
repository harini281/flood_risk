// Alerts per day for the admin dashboard: sent and failed, stacked, with a table of the same numbers.
import type { AlertDay } from "../admin";
import { dayLabel } from "../risk";

const H = 120;

export function AlertDays({ days }: { days: AlertDay[] }) {
  const total = days.reduce((n, d) => n + d.sent + d.failed, 0);
  const failed = days.reduce((n, d) => n + d.failed, 0);
  const top = Math.max(1, ...days.map((d) => d.sent + d.failed));
  const slot = 100 / days.length;
  return (
    <section className="card admin-panel" aria-labelledby="alert-days-h">
      <h2 id="alert-days-h">Alerts in the last {days.length} days</h2>
      <p className="admin-lead">
        {total === 0 ? "No alerts were needed." : `${total - failed} sent, ${failed === 0 ? "none failed" : `${failed} failed`}.`}
      </p>
      {total > 0 && (
        <>
          <ul className="chart-key" aria-hidden="true">
            <li><i className="key-sent" /> Sent</li>
            <li><i className="key-failed" /> Failed</li>
          </ul>
          <div className="alert-days" aria-hidden="true">
            <span className="alert-days-top">{top}</span>
            <div className="alert-days-plot" style={{ height: H }}>
              {days.map((d) => (
                <div key={d.date} className="alert-day" style={{ width: `${slot}%` }}>
                  {d.failed > 0 && <i className="key-failed" style={{ height: `${(d.failed / top) * 100}%` }} />}
                  {d.sent > 0 && <i className="key-sent" style={{ height: `${(d.sent / top) * 100}%` }} />}
                  <span className="alert-day-tip">{dayLabel(d.date)}<br /><strong>{d.sent}</strong> sent, <strong>{d.failed}</strong> failed</span>
                </div>
              ))}
            </div>
            <div className="alert-days-axis"><span>{dayLabel(days[0].date)}</span><span>{dayLabel(days[days.length - 1].date)}</span></div>
          </div>
          <details className="fold">
            <summary>See the numbers</summary>
            <table>
              <thead><tr><th scope="col">Day</th><th scope="col">Sent</th><th scope="col">Failed</th></tr></thead>
              <tbody>{days.map((d) => <tr key={d.date}><th scope="row">{dayLabel(d.date)}</th><td>{d.sent}</td><td>{d.failed}</td></tr>)}</tbody>
            </table>
          </details>
        </>
      )}
      <p className="muted small">River, saved place and trip alerts, by UTC day. Test messages are not counted.</p>
    </section>
  );
}
