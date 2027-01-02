// The admin dashboard, for signed-in administrators. Hiding it here is only a courtesy: the
// server refuses every admin request from anyone else (app/auth.py).
import { Children, cloneElement, type FormEvent, type ReactElement, type ReactNode, useState } from "react";
import { type Place, type RiverCandidate, searchPlaces } from "../account";
import {
  addWatched,
  changeRiver,
  fetchAlerts,
  fetchJobs,
  fetchOverview,
  fetchUsers,
  fetchWatchlist,
  type Overview,
  removeWatched,
  riverChoices,
  runAlertCheck,
  type Watched,
} from "../admin";
import { useAuth } from "../auth";
import { AlertDays } from "../components/AlertDays";
import { LevelBadge } from "../components/LevelBadge";
import { Skeleton } from "../components/Panels";
import { RequireSignIn } from "../components/RequireSignIn";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { Tabs } from "../components/Tabs";
import { dayLabel, isRiskLevel, localTime, worstLevel } from "../risk";
import { href } from "../router";
import { milesFromKm, useUnits } from "../units";
import { type AsyncState, useAsync, useKept } from "../useAsync";

const words = (err: unknown) => (err instanceof Error ? err.message : "That did not work. Try again.");

export function AdminPage() {
  return (
    <RequireSignIn signedOut={{ title: "Admin", text: "For administrators only. Sign in with an administrator account.", noSignUp: true }}>
      {(user) => (user.is_admin ? <AdminDashboard /> : <NotAdmin />)}
    </RequireSignIn>
  );
}

function NotAdmin() {
  return (
    <div className="page page-narrow">
      <h1>Admin</h1>
      <p className="notice">This page is for administrators only, and your account is not one.</p>
      <p><a className="button" href={href.dashboard}>Open my dashboard</a></p>
    </div>
  );
}

function AdminDashboard() {
  const [fresh, reload] = useAsync(fetchOverview, []);
  const state = useKept(fresh);
  const { refresh } = useAuth();
  const levels = state.status === "ready" ? state.data.locations.levels : {};
  const worst = worstLevel(Object.keys(levels).filter((l) => levels[l] > 0));
  return (
    <div className="page admin">
      <SceneBand level={worst} title="Admin" lead="Monitored places, alerts, users and system activity.">
        <RunCheck onDone={reload} />
        <button type="button" className="button button-secondary" onClick={() => { void refresh(); reload(); }}>Refresh</button>
      </SceneBand>
      {state.status === "loading" && <Skeleton what="the admin dashboard" blocks={["cards", "chart"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && (
        <>
          <Totals o={state.data} />
          <Tabs
            label="Admin sections"
            tabs={[
              { id: "overview", label: "Overview", content: <OverviewTab o={state.data} /> },
              { id: "places", label: "Monitored places", content: <PlacesTab onChange={reload} /> },
              { id: "alerts", label: "Alerts", content: <AlertsTab /> },
              { id: "users", label: "Users", content: <UsersTab /> },
              { id: "system", label: "System", content: <SystemTab o={state.data} /> },
            ]}
          />
        </>
      )}
    </div>
  );
}

function RunCheck({ onDone }: { onDone: () => void }) {
  const [state, setState] = useState<{ busy: boolean; note?: { ok: boolean; text: string } }>({ busy: false });
  const run = async () => {
    setState({ busy: true });
    try {
      const s = await runAlertCheck();
      const n = (key: string) => Number(s[key] ?? 0);
      setState({ busy: false, note: { ok: !n("score_errors"), text: `Done: ${n("locations_scored")} places checked, ${n("score_errors") ? `${n("score_errors")} could not be checked, ` : ""}${n("alerts_sent")} alerts sent, ${n("failed")} failed.` } });
      onDone();
    } catch (err) {
      setState({ busy: false, note: { ok: false, text: words(err) } });
    }
  };
  return (
    <>
      <button type="button" className="button" onClick={() => void run()} disabled={state.busy}>
        {state.busy ? "Checking every river…" : "Run the alert check now"}
      </button>
      {state.note && <p role={state.note.ok ? "status" : "alert"} className={`notice ${state.note.ok ? "notice-ok" : "notice-error"}`}>{state.note.text}</p>}
    </>
  );
}

function Totals({ o }: { o: Overview }) {
  const raised = ["Severe", "High", "Elevated"].reduce((n, l) => n + (o.locations.levels[l] ?? 0), 0);
  const sent = o.alerts.days.slice(-7).reduce((n, d) => n + d.sent, 0);
  const failed = o.alerts.days.slice(-7).reduce((n, d) => n + d.failed, 0);
  const cards: [string, number, string][] = [
    ["Monitored places", o.locations.total, raised ? `${raised} at Elevated or above` : "None at Elevated or above"],
    ["Alerts sent, 7 days", sent, failed ? `${failed} failed` : "None failed"],
    ["Users", o.users.total, `${o.users.new_7d} new in 7 days`],
    ["Checks, 7 days", o.system.checks_7d, o.system.failed_checks_7d ? `${o.system.failed_checks_7d} failed` : "None failed"],
  ];
  return (
    <ul className="kpis admin-kpis" aria-label="Totals">
      {cards.map(([label, value, note]) => (
        <li key={label} className="kpi">
          <p className="kpi-label">{label}</p>
          <p className="kpi-value">{value.toLocaleString()}</p>
          <p className="kpi-note">{note}</p>
        </li>
      ))}
    </ul>
  );
}

function Rows({ rows }: { rows: [string, ReactNode][] }) {
  return <dl className="admin-rows">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}

function OverviewTab({ o }: { o: Overview }) {
  return (
    <div className="admin-grid">
      <AlertDays days={o.alerts.days} />
      <section className="card admin-panel" aria-labelledby="levels-h">
        <h2 id="levels-h">River levels, next 7 days</h2>
        <Rows rows={Object.entries(o.locations.levels).map(([level, n]) => [level, n])} />
        <p className="muted small">The highest level forecast at each place, from its latest check.</p>
      </section>
      <section className="card admin-panel" aria-labelledby="people-h">
        <h2 id="people-h">People</h2>
        <Rows rows={[["Confirmed their email", o.users.verified], ["Connected Telegram", o.users.telegram_linked], ["Signed in on a device", o.users.signed_in], ["Administrators", o.users.admins]]} />
      </section>
      <section className="card admin-panel" aria-labelledby="saved-h">
        <h2 id="saved-h">What people saved</h2>
        <Rows rows={[["Properties", o.saved.properties], ["Property reports", o.saved.reports], ["Places with alerts", o.saved.places], ["Trips", o.saved.trips]]} />
        <p className="muted small">Counts only. What each person saved stays private.</p>
      </section>
    </div>
  );
}

/** A table that waits for its data, with one empty message and one error message. */
function DataTable<T>({ state, reload, what, empty, head, row }: {
  state: AsyncState<T[]>; reload: () => void; what: string; empty: string; head: string[]; row: (item: T) => ReactElement<{ children: ReactNode }>;
}) {
  if (state.status === "loading") return <Skeleton what={what} blocks={["list"]} />;
  if (state.status === "error") return <ErrorMessage message={state.error} onRetry={reload} />;
  // On phones each row becomes a card, and every cell shows its column's name.
  const labelled = (item: T) => {
    const tr = row(item);
    return cloneElement(tr, {}, Children.map(tr.props.children, (cell, i) =>
      cloneElement(cell as ReactElement<{ "data-label"?: string }>, { "data-label": head[i] })));
  };
  if (state.data.length === 0) return <p className="empty-state">{empty}</p>;
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={what}>
      <table className="admin-table">
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{state.data.map(labelled)}</tbody>
      </table>
    </div>
  );
}

function PlacesTab({ onChange }: { onChange: () => void }) {
  const [fresh, reload] = useAsync(fetchWatchlist, []);
  const state = useKept(fresh);
  const [editing, setEditing] = useState<Watched | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const changed = () => { setEditing(null); reload(); onChange(); };
  const remove = async (w: Watched) => {
    const people = w.subscribers ? ` ${w.subscribers} ${w.subscribers === 1 ? "person" : "people"} will stop getting its alerts.` : "";
    if (!window.confirm(`Remove ${w.name} from the map?${people}`)) return;
    setProblem(null);
    try {
      await removeWatched(w.id);
      changed();
    } catch (err) {
      setProblem(words(err));
    }
  };
  return (
    <>
      <AddPlace onAdded={changed} />
      {problem && <p role="alert" className="notice notice-error">{problem}</p>}
      {editing && (
        <section className="card admin-panel" aria-label={`River for ${editing.name}`}>
          <RiverPicker key={editing.id} name={editing.name} lat={editing.lat} lon={editing.lon} action="Use this river"
            onPick={(r) => changeRiver(editing.id, r).then(changed)} onCancel={() => setEditing(null)} />
        </section>
      )}
      <DataTable state={state} reload={reload} what="Monitored places" empty="No places are monitored yet. Add the first one above."
        head={["Place", "Highest level, 7 days", "Last checked", "Subscribers", "Actions"]}
        row={(w) => (
          <tr key={w.id}>
            <th scope="row">{w.on_map ? <a href={href.location(w.id)}>{w.name}</a> : <>{w.name} <span className="tag">{w.river_confirmed ? "Not on the public map" : "River not chosen, hidden from the map"}</span></>}</th>
            <td>{isRiskLevel(w.level) ? <LevelBadge level={w.level} /> : <span className="muted">Not checked</span>}{w.level !== "Low" && w.risk_date && <span className="small"> {dayLabel(w.risk_date)}</span>}</td>
            <td>{w.checked_at ? localTime(w.checked_at) : "Never"}</td>
            <td>{w.subscribers}</td>
            <td className="row-actions">
              <button type="button" className="button button-secondary button-small" aria-label={`Change river for ${w.name}`} onClick={() => setEditing(w)}>Change river</button>
              <button type="button" className="button button-secondary button-small" aria-label={`Remove ${w.name}`} onClick={() => void remove(w)}>Remove</button>
            </td>
          </tr>
        )} />
    </>
  );
}

function AddPlace({ onAdded }: { onAdded: () => void }) {
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Place[] | null>(null);
  const [chosen, setChosen] = useState<Place | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    setNote(null);
    setChosen(null);
    try {
      setFound(await searchPlaces(query.trim()));
    } catch (err) {
      setNote({ ok: false, text: words(err) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="card admin-panel add-place" aria-labelledby="add-h">
      <h2 id="add-h">Add a place</h2>
      <form className="search-row" role="search" onSubmit={(e) => void search(e)}>
        <label htmlFor="add-place" className="visually-hidden">Town or city to monitor</label>
        <input id="add-place" type="search" value={query} onChange={(e) => setQuery(e.target.value)} maxLength={100} autoComplete="off" placeholder="Town or city, such as Memphis" />
        <button type="submit" className="button" disabled={busy}>{busy ? "Searching…" : "Search"}</button>
      </form>
      {note && <p role={note.ok ? "status" : "alert"} className={`notice ${note.ok ? "notice-ok" : "notice-error"}`}>{note.text}</p>}
      {found?.length === 0 && <p role="status">No match. Try another spelling.</p>}
      {found && found.length > 0 && !chosen && (
        <ul className="pick-list" aria-label="Places found">
          {found.map((p) => (
            <li key={`${p.lat},${p.lon}`}>
              <button type="button" className="button button-secondary" onClick={() => setChosen(p)}>{[p.name, p.region, p.country].filter(Boolean).join(", ")}</button>
            </li>
          ))}
        </ul>
      )}
      {chosen && (
        <RiverPicker name={chosen.name} lat={chosen.lat} lon={chosen.lon} action="Add this place" onCancel={() => setChosen(null)}
          onPick={async (r) => {
            await addWatched({ name: chosen.name, lat: chosen.lat, lon: chosen.lon, ...r });
            setNote({ ok: true, text: `${chosen.name} was added. It is on the map now, and gets its level at the next alert check.` });
            setFound(null);
            setChosen(null);
            setQuery("");
            onAdded();
          }} />
      )}
    </section>
  );
}

/** Which river a place follows: the nearest one can be a small stream beside the river people mean. */
function RiverPicker({ name, lat, lon, action, onPick, onCancel }: {
  name: string; lat: number; lon: number; action: string;
  onPick: (r: { river_lat: number; river_lon: number }) => Promise<unknown>; onCancel: () => void;
}) {
  const [state, reload] = useAsync(() => riverChoices(lat, lon), [lat, lon]);
  const { fmt } = useUnits();
  const [picked, setPicked] = useState(0);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (state.status === "loading") return <Skeleton what="nearby rivers" blocks={["list"]} />;
  if (state.status === "error") return <ErrorMessage message={state.error} onRetry={reload} />;
  const list: RiverCandidate[] = [...state.data.candidates].sort((a, b) => b.mean_discharge_m3s - a.mean_discharge_m3s).slice(0, 5);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      await onPick({ river_lat: list[picked].river_lat, river_lon: list[picked].river_lon });
    } catch (err) {
      setProblem(words(err));
      setBusy(false);
    }
  };
  return (
    <form onSubmit={(e) => void save(e)} className="river-picker">
      <fieldset>
        <legend>Which river should {name} follow? Largest first.</legend>
        {list.map((c, i) => (
          <label key={`${c.river_lat},${c.river_lon}`} className="toggle">
            <input type="radio" name="river" checked={i === picked} onChange={() => setPicked(i)} />
            <span>{milesFromKm(c.distance_km)} away, average flow {fmt.flow(c.mean_discharge_m3s)}{c.is_nearest && " (nearest)"}</span>
          </label>
        ))}
      </fieldset>
      {problem && <p role="alert" className="notice notice-error">{problem}</p>}
      <div className="button-row">
        <button type="submit" className="button" disabled={busy}>{busy ? "Saving…" : action}</button>
        <button type="button" className="button button-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

const KINDS: Record<string, string> = { alert: "Alert", all_clear: "Back to normal", test: "Test message" };

function AlertsTab() {
  const [state, reload] = useAsync(fetchAlerts, []);
  return (
    <>
      <p className="muted">The last 50 messages. Names of people, and of the places they saved, are never shown.</p>
      <DataTable state={state} reload={reload} what="Recent alerts" empty="No alerts have been sent yet." head={["Sent", "For", "Message", "Level", "Result"]}
        row={(a) => (
          <tr key={`${a.source}${a.sent_at}${a.name}`}>
            <th scope="row">{localTime(a.sent_at)}</th>
            <td>{a.name ?? `A ${a.source.toLowerCase()}`}</td>
            <td>{KINDS[a.kind] ?? a.kind}</td>
            <td>{isRiskLevel(a.level) && a.kind !== "test" ? <LevelBadge level={a.level} /> : ""}</td>
            <td><span className={`status status-${a.status === "sent" ? "success" : "failed"}`}>{a.status === "sent" ? "Sent" : "Failed"}</span></td>
          </tr>
        )} />
    </>
  );
}

const count = (n: number, one: string, many = `${one}s`) => (n === 0 ? "" : `${n} ${n === 1 ? one : many}`);

function UsersTab() {
  const [page, setPage] = useState(1);
  const [state, reload] = useAsync(() => fetchUsers(page), [page]);
  const rows: AsyncState<Awaited<ReturnType<typeof fetchUsers>>["users"]> = state.status === "ready" ? { status: "ready", data: state.data.users } : state;
  const pages = state.status === "ready" ? Math.max(1, Math.ceil(state.data.total / state.data.page_size)) : null;
  return (
    <>
      <p className="muted">Emails are masked. What each person saved is counted, never shown.</p>
      <DataTable state={rows} reload={reload} what="Users" empty="No accounts yet." head={["Account", "Joined", "Last sign in", "Telegram", "Saved"]}
        row={(u) => (
          <tr key={u.id}>
            <th scope="row">{u.email} {u.is_admin && <span className="tag tag-ok">Admin</span>} {!u.verified && <span className="tag">Email not confirmed</span>}</th>
            <td>{localTime(u.created_at)}</td>
            <td>{u.last_sign_in ? localTime(u.last_sign_in) : "Not lately"}</td>
            <td>{u.telegram_linked ? "Connected" : "No"}</td>
            <td>{[count(u.properties, "property", "properties"), count(u.places, "place"), count(u.trips, "trip")].filter(Boolean).join(", ") || "Nothing"}</td>
          </tr>
        )} />
      {pages !== null && pages > 1 && (
        <nav className="button-row pager" aria-label="Pages of users">
          <button type="button" className="button button-secondary button-small" disabled={page === 1} onClick={() => setPage(page - 1)}>Newer</button>
          <span>Page {page} of {pages}</span>
          <button type="button" className="button button-secondary button-small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Older</button>
        </nav>
      )}
    </>
  );
}

function runWords(summary: Record<string, unknown> | null): string {
  if (!summary) return "";
  const n = (key: string) => Number(summary[key] ?? 0);
  // Runs from before every place was scored only report locations_checked.
  const checked = "locations_scored" in summary ? n("locations_scored") : n("locations_checked");
  const missed = n("score_errors") ? `${n("score_errors")} could not be checked, ` : "";
  return `${checked} checked, ${missed}${n("alerts_sent")} alerts, ${n("failed")} failed`;
}

function SystemTab({ o }: { o: Overview }) {
  const [jobs, reload] = useAsync(fetchJobs, []);
  const s = o.system;
  const ready = (ok: boolean) => <span className={ok ? "tag tag-ok" : "tag"}>{ok ? "Ready" : "Not set up"}</span>;
  const runs: AsyncState<import("../api").JobRun[]> = jobs.status === "ready" ? { status: "ready", data: jobs.data.runs } : jobs;
  return (
    <>
      <section className="card admin-panel" aria-labelledby="system-h">
        <h2 id="system-h">System</h2>
        <Rows rows={[
          ["Next automatic check", s.next_check_at ? localTime(s.next_check_at) : s.scheduler_enabled ? "Not planned yet" : "Turned off"],
          ["Last check", s.last_check ? localTime(s.last_check.started_at) : "None yet"],
          ["Telegram messages", ready(s.telegram_ready)],
          ["Email sending", ready(s.email_ready)],
        ]} />
      </section>
      <h2>Recent checks</h2>
      <DataTable state={runs} reload={reload} what="Recent checks" empty="No checks have run yet." head={["Started", "Kind", "Status", "Result"]}
        row={(r) => (
          <tr key={r.id}>
            <th scope="row">{localTime(r.started_at)}</th>
            <td>{r.job_name.startsWith("manual") ? "Started by an admin" : "Automatic"}</td>
            <td><span className={`status status-${r.status}`}>{r.status === "success" ? "Done" : r.status === "partial" ? "Partly failed" : r.status.replace(/_/g, " ")}</span></td>
            <td>{r.error ?? runWords(r.summary)}</td>
          </tr>
        )} />
    </>
  );
}
