// The 3D Map Explorer: every monitored river as a column, with level filters and search.
import { useMemo, useState } from "react";
import { fetchLocations } from "../api";
import { LevelBadge } from "../components/LevelBadge";
import { MapView } from "../components/MapView";
import { PlaceSearch } from "../components/PlaceSearch";
import { Skeleton } from "../components/Panels";
import { StaleNotice } from "../components/StaleNotice";
import { ErrorMessage } from "../components/States";
import { COLOURS, LEVELS, latest, SYMBOLS, TEXT_ON } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { toColumns } from "./CommandCentre";
import { PlacesMap } from "./MapPage";

const FILTERS = [...LEVELS, "No data"] as const;

export function Map3DPage() {
  const [state, reload] = useAsync(fetchLocations, []);
  const [shown, setShown] = useState<Set<string>>(new Set(FILTERS));
  const [selected, setSelected] = useState<number | null>(null);
  const all = state.status === "ready" ? state.data : [];
  const visible = useMemo(
    () => all.filter((p) => shown.has(!p.stale && p.highest_level ? p.highest_level : "No data")),
    [all, shown],
  );
  const columns = useMemo(() => toColumns(visible), [visible]);
  const pick = all.find((p) => p.id === selected);
  const toggle = (f: string) =>
    setShown((s) => {
      const next = new Set(s);
      if (next.has(f)) next.delete(f);
      else next.add(f);
      return next;
    });

  return (
    <div className="page page-wide">
      <div className="page-head">
        <h1>3D Map Explorer</h1>
        <p className="muted">
          Each column is a monitored river: its colour and label give the highest level in the next 7 days, its height the
          highest forecast mean flow as a share of the 2 year flood level. Terrain is for orientation only.
        </p>
      </div>
      {state.status === "loading" && <Skeleton what="the map" blocks={["map"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && (
        <>
          <StaleNotice computedAt={latest(all.map((p) => p.computed_at))} />
          <div className="explorer-tools">
            <fieldset className="level-filter">
              <legend>Show levels</legend>
              {FILTERS.map((f) => {
                const key = f === "No data" ? "unknown" : f;
                return (
                  <label key={f} className="chip-check">
                    <input type="checkbox" checked={shown.has(f)} onChange={() => toggle(f)} />
                    <span className="legend-swatch" style={{ background: COLOURS[key], color: TEXT_ON[key] }} aria-hidden="true">
                      {SYMBOLS[key]}
                    </span>
                    {f}
                  </label>
                );
              })}
            </fieldset>
            <PlaceSearch />
          </div>
          <div className="command-grid">
            <div className="command-map command-map-tall">
              <MapView
                columns={columns}
                selected={selected}
                onSelect={setSelected}
                label="3D map of monitored rivers"
                fallback={<PlacesMap places={visible} selected={selected} onSelect={setSelected} />}
              />
            </div>
            <aside className="command-side">
              <section className="panel" aria-live="polite">
                <h2>{pick ? pick.name : "Select a column"}</h2>
                {pick ? (
                  <>
                    <p>
                      <LevelBadge level={pick.stale ? null : pick.highest_level} size="large" />
                    </p>
                    <p>
                      {pick.river_name && <>{pick.river_name}. </>}
                      {pick.highest_level_date && <>Highest level on {pick.highest_level_date}. </>}
                      {pick.peak_pct_2y != null && <>Forecast mean flow reaches {Math.round(pick.peak_pct_2y)}% of the 2 year flood level.</>}
                    </p>
                    <p className="muted small">
                      River cell {pick.river_latitude.toFixed(3)}, {pick.river_longitude.toFixed(3)} (about 5 km).
                    </p>
                    <a className="button" href={href.location(pick.id)}>
                      Open the forecast
                    </a>
                  </>
                ) : (
                  <p>Click a column on the map, or use the list below, for that river's level and forecast.</p>
                )}
              </section>
              <section className="panel">
                <h2>Rivers shown ({visible.length})</h2>
                <ul className="high-list">
                  {visible.map((p) => (
                    <li key={p.id}>
                      <button type="button" className="link-button" onClick={() => setSelected(p.id)}>
                        {p.name}
                      </button>
                      <LevelBadge level={p.stale ? null : p.highest_level} />
                    </li>
                  ))}
                </ul>
              </section>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
