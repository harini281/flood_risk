import { useEffect, useState } from "react";
import {
  type AlertLevel,
  deleteTrip,
  getSharedTrip,
  getTripPlan,
  type PlanView,
  shareTrip,
  unshareTrip,
  updateTrip,
} from "../account";
import { ErrorMessage, Loading } from "../components/States";
import {
  ALERT_LEVEL_LABELS,
  LEVEL_CHOICES,
  OfficialLine,
  PlanResults,
  RiversTable,
  RiverHistory,
  TripBanner,
  TripChecklist,
  TripFacts,
  BestDay,
  missingRivers,
} from "../components/TripPlan";
import { worstLevel, dayLabel } from "../risk";
import { SceneBand } from "../components/Scene";
import { href } from "../router";
import { useAsync } from "../useAsync";

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** A planner trip, for its owner. */
export function TripPlanPage({ id }: { id: number }) {
  const [state, reload] = useAsync(() => getTripPlan(id), [id]);
  if (state.status === "loading") return <Loading what="the rivers on your route" />;
  if (state.status === "error")
    return (
      <div className="page">
        <ErrorMessage message={state.error} onRetry={reload} />
        <p>
          <a href={href.trips}>Back to my trips</a>
        </p>
      </div>
    );
  const view = state.data;
  return (
    <div className="page page-trip page-trip-plan">
      <SceneBand level={worstLevel([view.plan.worst?.level])} title={view.name} back={<a href={href.trips}>← My trips</a>} />
      <TripFacts view={view} />
      <OfficialLine view={view} />
      <PlanResults view={view} />
      <PlanSettings id={id} view={view} onChange={reload} />
    </div>
  );
}

function PlanSettings({ id, view, onChange }: { id: number; view: PlanView; onChange: () => void }) {
  const trip = view.trip;
  const [error, setError] = useState<string | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>, after?: () => void) {
    setError(null);
    setBusy(true);
    try {
      await action();
      after?.();
      onChange();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function makeLink() {
    setError(null);
    setBusy(true);
    try {
      const share = await shareTrip(id);
      setLink(`${window.location.origin}${window.location.pathname}${href.shared(share.token)}`);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  if (!trip) return null;
  return (
    <section className="card trip-settings" aria-labelledby="settings-heading">
      <h2 id="settings-heading">Alerts, sharing and report</h2>

      <h3>Telegram alerts</h3>
      {view.telegram_linked ? (
        <label className="check">
          <input
            type="checkbox"
            checked={trip.alerts_enabled}
            disabled={busy}
            onChange={(e) => void run(() => updateTrip(id, { alerts_enabled: e.target.checked }))}
          />{" "}
          Alert me on Telegram if the risk rises on my route, until the trip ends
        </label>
      ) : (
        <p>
          <a href={href.telegram}>Connect Telegram</a> to get a message when the risk on your route rises.
        </p>
      )}
      <p className="hint">
        Messages start "Trip: {view.name}". You get one when the risk reaches your chosen level, never the same level
        twice within 12 hours, and an all clear when it drops again. Alerts stop by themselves after the trip ends.
      </p>
      <div className="field">
        <label htmlFor="alert-level">Warn me at</label>
        <select
          id="alert-level"
          value={trip.alert_level ?? "High"}
          disabled={busy}
          onChange={(e) => void run(() => updateTrip(id, { alert_level: e.target.value as AlertLevel }))}
        >
          {LEVEL_CHOICES.map((l) => (
            <option key={l} value={l}>
              {ALERT_LEVEL_LABELS[l]}
            </option>
          ))}
        </select>
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={Boolean(trip.regular)}
          disabled={busy}
          onChange={(e) => void run(() => updateTrip(id, { regular: e.target.checked }))}
        />{" "}
        Regular trip, for example a daily commute (always check the next 7 days)
      </label>

      <h3>Share</h3>
      <p className="hint">A read-only link that works for 7 days. It shows the trip, not your account.</p>
      {trip.share_expires_at && !link && <p>A share link is on until {dayLabel(trip.share_expires_at.slice(0, 10))}.</p>}
      {link && (
        <p className="share-link">
          <label htmlFor="share-url">Share link</label>
          <input id="share-url" readOnly value={link} onFocus={(e) => e.target.select()} />
        </p>
      )}
      <div className="button-row">
        <button type="button" className="button button-secondary" disabled={busy} onClick={() => void makeLink()}>
          {trip.share_expires_at ? "Make a new share link" : "Make a share link"}
        </button>
        {trip.share_expires_at && (
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => void run(() => unshareTrip(id), () => setLink(null))}>
            Turn off the share link
          </button>
        )}
        <a className="button button-secondary" href={href.tripReport(id)}>
          Download trip report (PDF)
        </a>
      </div>

      <h3>Delete</h3>
      <button
        type="button"
        className="button button-danger"
        disabled={busy}
        onClick={() => {
          if (window.confirm(`Delete "${view.name}"?`)) void run(() => deleteTrip(id), () => (window.location.hash = href.trips));
        }}
      >
        Delete this trip
      </button>
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
    </section>
  );
}

/** A trip someone shared: read-only, no account details. */
export function SharedTripPage({ token, report }: { token: string; report: boolean }) {
  const [state, reload] = useAsync(() => getSharedTrip(token), [token]);
  if (state.status === "loading") return <Loading what="the shared trip" />;
  if (state.status === "error")
    return (
      <div className="page">
        <h1>Shared trip</h1>
        <ErrorMessage message={state.error} onRetry={reload} />
      </div>
    );
  if (report) return <TripReport view={state.data} back={href.shared(token)} />;
  const view = state.data;
  return (
    <div className="page page-trip page-trip-plan">
      <SceneBand level={worstLevel([view.plan.worst?.level])} title={view.name} />
      <p className="notice" role="note">
        Someone shared this trip with you. It is read-only
        {view.expires_at && <>, and the link stops working on {dayLabel(view.expires_at.slice(0, 10))}</>}.
      </p>
      <TripFacts view={view} />
      <OfficialLine view={view} />
      <PlanResults view={view} />
      <p>
        <a className="button button-secondary" href={href.sharedReport(token)}>
          Download trip report (PDF)
        </a>
      </p>
    </div>
  );
}

/** The trip report for its owner. */
export function TripReportPage({ id }: { id: number }) {
  const [state, reload] = useAsync(() => getTripPlan(id), [id]);
  if (state.status === "loading") return <Loading what="your trip report" />;
  if (state.status === "error") return <ErrorMessage message={state.error} onRetry={reload} />;
  return <TripReport view={state.data} back={href.trip(id)} />;
}

function TripReport({ view, back }: { view: PlanView; back: string }) {
  const made = new Date(view.generated_at);
  useEffect(() => {
    document.title = `Trip report: ${view.name}`;
  }, [view.name]);
  return (
    <div className="page report trip-report">
      <p className="back no-print">
        <a href={back}>← Back to the trip</a>
      </p>
      <h1>Trip report: {view.name}</h1>
      <p>
        Made on {made.toLocaleDateString(undefined, { dateStyle: "long" })} at{" "}
        {made.toLocaleTimeString(undefined, { timeStyle: "short" })}.
      </p>
      <p className="no-print">
        <button type="button" className="button" onClick={() => window.print()}>
          Print or save as PDF
        </button>
      </p>
      <OfficialLine view={view} />
      <TripFacts view={view} />
      <TripBanner view={view} />
      <BestDay view={view} />
      {view.plan.route && (
        <p>
          {view.plan.route.label}
          {view.plan.route.note && <> {view.plan.route.note}</>} {Math.round(view.plan.route.length_km)} km,{" "}
          {view.plan.crossings.length} river{view.plan.crossings.length === 1 ? "" : "s"} checked.
          {missingRivers(view) && <> {missingRivers(view)}</>}
          {view.plan.route.attribution && <> {view.plan.route.attribution}.</>}
        </p>
      )}
      <RiversTable view={view} />
      <RiverHistory view={view} />
      <TripChecklist view={view} />
      <section aria-labelledby="sources-heading">
        <h2 id="sources-heading">Data sources</h2>
        <ul>
          {view.sources.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </section>
      <p className="official">
        <strong>{view.official_line}</strong> This report is not an official warning.
      </p>
    </div>
  );
}
