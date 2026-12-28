// My dashboard: the signed-in user's own properties and reports, and their places and alerts.
import { useState } from "react";
import {
  checkPropertyAgain,
  getPropertyReport,
  listProperties,
  removeProperty,
  type ReportSummary,
  type SavedProperty,
} from "../account";
import { Skeleton } from "../components/Panels";
import { RequireSignIn } from "../components/RequireSignIn";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { YourOverview } from "../components/YourOverview";
import { when } from "../property";
import { href } from "../router";
import { useAsync, useKept } from "../useAsync";
import { ProfileBody } from "./PropertyPage";

const SIGNED_OUT = {
  title: "My dashboard",
  text: "Keep the properties you care about in one place, with a flood report for each. You can check any property without an account.",
};

export function DashboardPage() {
  return <RequireSignIn signedOut={SIGNED_OUT}>{() => <Dashboard />}</RequireSignIn>;
}

function Dashboard() {
  const [fresh, reload] = useAsync(listProperties, []);
  const state = useKept(fresh);
  return (
    <div className="page dashboard">
      <SceneBand title="My dashboard" lead="Your saved properties, their flood reports, and your alerts. Only you can see this page.">
        <a className="button" href={href.propertySearch}>Check a property</a>
        <a className="button button-secondary" href={href.places}>My alerts</a>
      </SceneBand>
      <div className="dashboard-grid">
        <section aria-labelledby="properties-h">
          <h2 id="properties-h">Saved properties</h2>
          {state.status === "loading" && <Skeleton what="your properties" blocks={["list"]} />}
          {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
          {state.status === "ready" && state.data.length === 0 && (
            <div className="empty-state">
              <h3>No saved properties yet</h3>
              <p>Check a US address, then choose <strong>Save this property</strong>. Its flood report is kept here.</p>
              <p><a className="button" href={href.propertySearch}>Check a property</a></p>
            </div>
          )}
          {state.status === "ready" && state.data.length > 0 && (
            <ul className="property-cards">
              {state.data.map((p) => <PropertyCard key={p.id} p={p} onChange={reload} />)}
            </ul>
          )}
        </section>
        <YourOverview />
      </div>
    </div>
  );
}

const scoreWords = (r: ReportSummary) => (r.score === null ? "Score not known" : `${r.band} exposure, ${r.score} out of 100`);

/** How the score moved since the report before, in words. Null when there is nothing to compare. */
export function changeWords(reports: ReportSummary[]): string | null {
  const [now, before] = reports;
  if (!before || now.score === null || before.score === null) return null;
  const by = now.score - before.score;
  return by === 0 ? "Same as the check before" : `${Math.abs(by)} ${by > 0 ? "higher" : "lower"} than the check before`;
}

function PropertyCard({ p, onChange }: { p: SavedProperty; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [latest, ...older] = p.reports;
  const act = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setProblem(null);
    try {
      await work();
      onChange();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "That did not work. Try again.");
    } finally {
      setBusy(false);
    }
  };
  const change = changeWords(p.reports);
  return (
    <li className="card property-card" aria-busy={busy}>
      <div className="property-score">
        <strong>{latest?.score ?? "?"}</strong>
        <span>out of 100</span>
      </div>
      <div className="property-main">
        <h3>{p.address}</h3>
        {latest && (
          <>
            <p>{latest.score === null ? "Score not known" : `${latest.band} exposure`}{latest.zone && `, FEMA zone ${latest.zone}`}</p>
            <p className="muted small">Checked {when(latest.created_at)}.{change && ` ${change}.`}</p>
          </>
        )}
        <div className="button-row">
          {latest && <a className="button button-small" href={href.propertyReport(p.id, latest.id)}>Open report</a>}
          <button type="button" className="button button-secondary button-small" disabled={busy} onClick={() => void act(() => checkPropertyAgain(p.id))}>
            {busy ? "Working…" : "Check again"}
          </button>
          <button type="button" className="button button-secondary button-small" disabled={busy} aria-label={`Remove ${p.address}`}
            onClick={() => { if (window.confirm(`Remove ${p.address} and its reports?`)) void act(() => removeProperty(p.id)); }}>
            Remove
          </button>
        </div>
        {busy && <p role="status" className="muted small">A new check can take half a minute.</p>}
        {problem && <p role="alert" className="notice notice-error">{problem}</p>}
        {older.length > 0 && (
          <details className="fold">
            <summary>Older reports ({older.length})</summary>
            <ul className="report-list">
              {older.map((r) => (
                <li key={r.id}><a href={href.propertyReport(p.id, r.id)}>{when(r.created_at)}</a> <span className="muted">{scoreWords(r)}</span></li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </li>
  );
}

export function SavedReportPage({ id, reportId }: { id: number; reportId: number }) {
  return <RequireSignIn signedOut={SIGNED_OUT}>{() => <SavedReport key={reportId} id={id} reportId={reportId} />}</RequireSignIn>;
}

function SavedReport({ id, reportId }: { id: number; reportId: number }) {
  const [state, reload] = useAsync(() => getPropertyReport(id, reportId), [id, reportId]);
  const data = state.status === "ready" ? state.data : null;
  return (
    <div className="page property">
      <SceneBand title={data?.address ?? "Flood report"} back={<a href={href.dashboard}>← My dashboard</a>}
        lead={data ? `Report from ${when(data.created_at)}` : undefined}>
        {data && (
          <>
            <a className="button" href={href.property(data.result.lat, data.result.lon, data.address)}>See it live now</a>
            <button type="button" className="button button-secondary" onClick={() => window.print()}>Print or save as PDF</button>
          </>
        )}
      </SceneBand>
      {state.status === "loading" && <Skeleton what="this report" blocks={["cards", "chart"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {data && (
        <>
          <p className="notice">This is how things stood on the day of the report. Alerts and river levels have changed since then.</p>
          <ProfileBody p={data.result} />
        </>
      )}
    </div>
  );
}
