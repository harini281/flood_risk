// Home, for everyone: a 3D river that rises to the highest level forecast now, with one
// sentence on how the rivers are doing, then the map with every river
// coloured and labelled by level, a plain legend, and a short "What am I looking at?" box.
// 3D is a toggle on the same map. Every name, level and number comes from the API.
import { useMemo, useState } from "react";
import { fetchLocations, type PublicLocation } from "../api";
import { FloodHero } from "../components/FloodHero";
import { LevelBadge } from "../components/LevelBadge";
import { MapView } from "../components/MapView";
import { PlaceSearch } from "../components/PlaceSearch";
import { Skeleton } from "../components/Panels";
import { ErrorMessage } from "../components/States";
import { isRiskLevel, LEVELS, MEANINGS, PLAIN, type RiskLevel, statusSentence, vsNormalFlood } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { toColumns } from "./CommandCentre";
import { PlacesMap } from "./MapPage";

/** Highest level first, then the fullest river; rivers without a recent forecast last. */
export function byRisk(places: PublicLocation[]): PublicLocation[] {
  const rank = (p: PublicLocation) => (!p.stale && isRiskLevel(p.highest_level) ? LEVELS.indexOf(p.highest_level) : -1);
  return [...places].sort((a, b) => rank(b) - rank(a) || (b.peak_pct_2y ?? 0) - (a.peak_pct_2y ?? 0));
}

/** The highest level any river with a recent forecast has now, or null without one. */
export function highestNow(places: PublicLocation[]): RiskLevel | null {
  const top = byRisk(places)[0];
  return top && !top.stale && isRiskLevel(top.highest_level) ? top.highest_level : null;
}

export function HomePage() {
  const [state, reload] = useAsync(fetchLocations, []);
  const [selected, setSelected] = useState<number | null>(null);
  const places = state.status === "ready" ? state.data : [];
  const columns = useMemo(() => toColumns(places), [places]);
  const sorted = useMemo(() => byRisk(places), [places]);
  const pick = places.find((p) => p.id === selected);

  return (
    <div className="page page-wide home">
      <FloodHero current={highestNow(places)} ready={state.status === "ready"}>
        <h1>River flood risk for the next 7 days</h1>
        {state.status === "ready" && (
          <p className="home-status" role="status">
            {statusSentence(places)}
          </p>
        )}
        <PlaceSearch compact />
        <p className="home-address">
          Have an exact address? <a href={href.propertySearch}>Check a property</a>
        </p>
      </FloodHero>

      {state.status === "loading" && <Skeleton what="the map" blocks={["map", "list"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && (
        <>
          <div className="home-grid">
            <div>
          <MapView
            columns={columns}
            selected={selected}
            onSelect={setSelected}
            startFlat
            label="Map of the rivers we watch, each marked with its flood risk level"
            fallback={<PlacesMap places={places} selected={selected} onSelect={setSelected} />}
          />
          {pick && (
            <section className="panel home-pick" aria-labelledby="pick-heading">
              <div className="place-row">
                <h2 id="pick-heading">{pick.name}</h2>
                <LevelBadge level={pick.highest_level} stale={pick.stale} />
              </div>
              <p>
                {pick.stale || !isRiskLevel(pick.highest_level)
                  ? "No recent forecast for this river, so we can't say whether it is safe."
                  : MEANINGS[pick.highest_level]}
              </p>
              {!pick.stale && vsNormalFlood(pick.peak_pct_2y) && (
                <p className="muted">At its highest in the next 7 days: {vsNormalFlood(pick.peak_pct_2y)}.</p>
              )}
              <p className="button-row">
                <a className="button" href={href.location(pick.id)}>
                  See the forecast
                </a>
                <button type="button" className="button button-secondary" onClick={() => setSelected(null)}>
                  Close
                </button>
              </p>
            </section>
          )}
            </div>
          <section aria-labelledby="rivers-heading" className="home-rivers panel">
            <h2 id="rivers-heading">Rivers we watch</h2>
            <ul className="river-list">
              {sorted.map((p) => (
                <li key={p.id}>
                  <a href={href.location(p.id)}>{p.name}</a>
                  <LevelBadge level={p.highest_level} stale={p.stale} />
                  {!p.stale && p.highest_level !== "Low" && vsNormalFlood(p.peak_pct_2y) && (
                    <span className="muted small">{vsNormalFlood(p.peak_pct_2y)}</span>
                  )}
                </li>
              ))}
            </ul>
            <p className="button-row">
              <a className="button button-secondary" href={href.report()}>
                Download situation report (PDF)
              </a>
              <a className="button button-secondary" href={href.replay}>
                Replay a past flood
              </a>
            </p>
          </section>
          </div>
      <details className="help-box">
        <summary>What am I looking at?</summary>
        <p>
          Each marker is a river we watch. Its colour and word say how likely a flood is in the next 7 days:{" "}
          {LEVELS.map((l, i) => (
            <span key={l}>
              <strong>{l}</strong> means {PLAIN[l]}
              {i < LEVELS.length - 2 ? ", " : i === LEVELS.length - 2 ? " and " : "."}
            </span>
          ))}
        </p>
        <p>
          The levels come from computer forecasts of river flow, not from gauges on the river. Each river is compared with its
          own past: a <em>normal flood</em> is one the river reaches about every 2 years. Select a marker to see its river, or
          open a river's forecast for the details.
        </p>
        <p>
          This is a research prototype. Always follow the official warnings in your country.
        </p>
      </details>
        </>
      )}
    </div>
  );
}
