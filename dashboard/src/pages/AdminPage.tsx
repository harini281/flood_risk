import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  ApiError,
  fetchJobs,
  fetchSubscriberCounts,
  type JobsResponse,
  runAlertCheck,
  type SubscriberCount,
} from "../api";
import { ErrorMessage, Loading } from "../components/States";
import { localTime } from "../risk";

/**
 * The admin token is kept in this component's state only: never in localStorage,
 * sessionStorage, cookies or the URL. Reloading or closing the page forgets it.
 */
export function AdminPage() {
  const [token, setToken] = useState<string | null>(null);
  return (
    <div className="page page-admin">
      <h1>Admin</h1>
      {token ? (
        <AdminDashboard token={token} onSignOut={() => setToken(null)} />
      ) : (
        <TokenForm onSubmit={setToken} />
      )}
    </div>
  );
}

function TokenForm({ onSubmit }: { onSubmit: (token: string) => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const token = value.trim();
    if (!token) return;
    setChecking(true);
    setError(null);
    try {
      await fetchJobs(token); // checks the token before showing anything
      setValue("");
      onSubmit(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setChecking(false);
    }
  }

  return (
    <form className="card token-form" onSubmit={submit}>
      <label htmlFor="admin-token">Admin token</label>
      <input
        id="admin-token"
        type="password"
        autoComplete="off"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        required
      />
      <p className="muted small">Kept in this page's memory only, and forgotten when you reload or close it.</p>
      <button type="submit" className="button" disabled={checking}>
        {checking ? "Checking…" : "Open admin"}
      </button>
      {error && <ErrorMessage message={error} />}
    </form>
  );
}

type Data = { counts: SubscriberCount[]; jobs: JobsResponse };

function AdminDashboard({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<string | null>(null);

  const handle = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) onSignOut();
      setError(err instanceof Error ? err.message : String(err));
    },
    [onSignOut],
  );

  const load = useCallback(async () => {
    setError(null);
    try {
      const [counts, jobs] = await Promise.all([fetchSubscriberCounts(token), fetchJobs(token)]);
      setData({ counts, jobs });
    } catch (err) {
      handle(err);
    }
  }, [token, handle]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runNow() {
    setRunning(true);
    setRunResult(null);
    setError(null);
    try {
      const summary = await runAlertCheck(token);
      setRunResult(
        `Done: ${summary.locations_scored} places checked, ${summary.alerts_sent} alerts and ` +
          `${summary.all_clears_sent} all clears sent, ${summary.failed} failed.`,
      );
      await load();
    } catch (err) {
      handle(err);
    } finally {
      setRunning(false);
    }
  }

  return (
    <>
      <div className="admin-actions">
        <button type="button" className="button" onClick={runNow} disabled={running}>
          {running ? "Running the alert check…" : "Run the alert check now"}
        </button>
        <button type="button" className="button button-secondary" onClick={() => void load()}>
          Refresh
        </button>
        <button type="button" className="button button-secondary" onClick={onSignOut}>
          Sign out
        </button>
      </div>
      {runResult && (
        <p className="notice notice-ok" role="status">
          {runResult}
        </p>
      )}
      {error && <ErrorMessage message={error} onRetry={() => void load()} />}
      {!data && !error && <Loading what="admin data" />}
      {data && (
        <>
          <section className="card" aria-labelledby="counts-heading">
            <h2 id="counts-heading">Subscribers per place</h2>
            <p className="muted small">Counts only. Contact details are never shown here.</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Place</th>
                    <th scope="col">River confirmed</th>
                    <th scope="col">Telegram</th>
                    <th scope="col">Email</th>
                    <th scope="col">Stopped</th>
                  </tr>
                </thead>
                <tbody>
                  {data.counts.map((c) => (
                    <tr key={c.location_id}>
                      <th scope="row">
                        {c.name} <span className="muted">#{c.location_id}</span>
                      </th>
                      <td>{c.river_confirmed ? "Yes" : "No"}</td>
                      <td>{c.active_telegram}</td>
                      <td>{c.active_email}</td>
                      <td>{c.stopped}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card" aria-labelledby="jobs-heading">
            <h2 id="jobs-heading">Recent alert checks</h2>
            <p>
              {data.jobs.scheduler_enabled
                ? `Next scheduled check: ${data.jobs.next_run_at ? localTime(data.jobs.next_run_at) : "not scheduled"}.`
                : "The scheduler is turned off."}
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Started</th>
                    <th scope="col">Status</th>
                    <th scope="col">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {data.jobs.runs.map((r) => (
                    <tr key={r.id}>
                      <th scope="row">
                        #{r.id} <span className="muted">{r.job_name.replace(/_/g, " ")}</span>
                      </th>
                      <td>{localTime(r.started_at)}</td>
                      <td>
                        <span className={`status status-${r.status}`}>{r.status.replace(/_/g, " ")}</span>
                      </td>
                      <td>{r.error ?? summaryText(r.summary)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}

function summaryText(summary: Record<string, unknown> | null): string {
  if (!summary) return "–";
  const n = (key: string) => Number(summary[key] ?? 0);
  // Runs from before every place was scored only report locations_checked.
  const checked = "locations_scored" in summary ? n("locations_scored") : n("locations_checked");
  return `${checked} checked, ${n("alerts_sent")} alerts, ${n("all_clears_sent")} all clears, ${n("failed")} failed`;
}
