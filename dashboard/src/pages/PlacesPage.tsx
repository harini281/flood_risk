// My alerts: the user's saved places, each with its highest level in the next 7 days and
// whether it sends Telegram alerts.
import { useState } from "react";
import { deleteSavedPlace, savedPlacesOutlook, type SavedPlaceOutlook, updateSavedPlace } from "../account";
import { LevelBadge } from "../components/LevelBadge";
import { RequireSignIn } from "../components/RequireSignIn";
import { Skeleton } from "../components/Panels";
import { ErrorMessage } from "../components/States";
import { CheckMyLocation } from "../components/CheckMyLocation";
import { SceneBand } from "../components/Scene";
import { dayLabel, OFFICIAL_WARNINGS, worstLevel } from "../risk";
import { goTo, href } from "../router";
import { YOUR_LOCATION } from "./ExplorePage";
import { useAsync } from "../useAsync";

export function PlacesPage() {
  return (
    <RequireSignIn
      signedOut={{
        title: "My alerts",
        text: "Save the places you care about, such as home, work or family, and get a Telegram message when a river near them may flood. You get another message when it is back to normal.",
        example: (
          <>
            <pre className="message-sample">{`\u25c6 Flood alert for Home (your saved place)
Level: High, get ready
Date: Friday

A flood is likely: most forecasts put the river above a flood seen about every 2 years.
What to do: pack essentials, move valuables up and be ready to leave.

${OFFICIAL_WARNINGS}.`}</pre>
            <p>
              Going somewhere? <a href={href.trips}>Check a trip</a>
            </p>
          </>
        ),
      }}
    >
      {() => <Places />}
    </RequireSignIn>
  );
}

function openLink(p: SavedPlaceOutlook): string {
  return href.explore(p.lat, p.lon, {
    riverLat: p.river_lat ?? p.followed_lat ?? undefined,
    riverLon: p.river_lon ?? p.followed_lon ?? undefined,
    name: p.label,
  });
}

function Places() {
  const [state, reload] = useAsync(savedPlacesOutlook, []);
  const [problem, setProblem] = useState<string | null>(null);
  const changed = () => {
    window.dispatchEvent(new Event("flood-places-changed"));
    reload();
  };
  const act = async (work: () => Promise<unknown>) => {
    setProblem(null);
    try {
      await work();
      changed();
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "That did not work. Please try again.");
    }
  };
  const worst = state.status === "ready" ? worstLevel(state.data.map((p) => p.level)) : "Low";
  return (
    <div className="page">
      <SceneBand level={worst} title="My alerts" lead="Your saved places and the highest flood risk forecast for each in the next 7 days.">
        <a className="button button-secondary" href={href.telegram}>
          Telegram settings
        </a>
        <a className="button button-secondary" href={href.trips}>
          Check a trip
        </a>
      </SceneBand>
      {problem && <p role="alert" className="notice notice-error">{problem}</p>}
      {state.status === "loading" && <Skeleton what="your places" blocks={["list"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && state.data.length === 0 && (
        <div className="empty-state">
          <h2>No saved places yet</h2>
          <p>
            Check your location or search for a place, then choose <strong>Save this place</strong>. Saved places show warnings
            on every page and can send Telegram alerts.
          </p>
          <p className="button-row">
            <a className="button button-secondary" href={href.home}>
              Search for a place
            </a>
          </p>
          <CheckMyLocation
            onFound={(lat, lon) => goTo(href.explore(lat, lon, { name: YOUR_LOCATION }))}
            onSearchInstead={() => goTo(href.home)}
          />
        </div>
      )}
      {state.status === "ready" && state.data.length > 0 && (
        <ul className="saved-places">
          {state.data.map((p) => (
            <li key={p.id} className="card">
              <div className="place-row">
                <a href={openLink(p)} className="place-name">
                  {p.label}
                </a>
                {p.level ? <LevelBadge level={p.level} /> : <span className="muted small">forecast unavailable right now</span>}
                {p.date && p.level !== "Low" && <span className="small">on {dayLabel(p.date)}</span>}
              </div>
              <p className="muted small">
                Around {p.lat.toFixed(2)}, {p.lon.toFixed(2)} (rounded to about 1 km)
              </p>
              <div className="button-row">
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={p.alerts_enabled}
                    onChange={(e) => void act(() => updateSavedPlace(p.id, { alerts_enabled: e.target.checked }))}
                  />
                  Telegram alerts
                </label>
                <button
                  type="button"
                  className="button button-secondary button-small"
                  onClick={() => {
                    if (window.confirm(`Remove ${p.label} from your places?`)) void act(() => deleteSavedPlace(p.id));
                  }}
                >
                  Remove
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="muted small">
        Telegram alerts need a connected chat: see <a href={href.telegram}>Telegram alerts</a>.
      </p>
    </div>
  );
}
