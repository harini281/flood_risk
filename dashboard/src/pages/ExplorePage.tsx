import { useState } from "react";
import { CircleMarker, MapContainer, Rectangle, TileLayer, Tooltip } from "react-leaflet";
import { type Cell, exploreAt, type ExploreResult } from "../api";
import { Skeleton } from "../components/Panels";
import { ErrorMessage } from "../components/States";
import { OFFICIAL_WARNINGS } from "../risk";
import { href, type Route } from "../router";
import { useAsync } from "../useAsync";
import { LocationBody } from "./LocationPage";
import { cellBounds, KeepSizeInSync } from "./MapPage";
import { Flow } from "../units";

type ExploreRoute = Extract<Route, { page: "explore" }>;

const sameCell = (c: Cell, lat: number, lon: number) => Math.abs(c.river_lat - lat) < 0.01 && Math.abs(c.river_lon - lon) < 0.01;

/** Any point on Earth, computed on demand and never saved as a location. */
export function ExplorePage({ route }: { route: ExploreRoute }) {
  const river = route.riverLat !== undefined && route.riverLon !== undefined ? { lat: route.riverLat, lon: route.riverLon } : undefined;
  const [state, reload] = useAsync(() => exploreAt(route.lat, route.lon, river), [route.lat, route.lon, route.riverLat, route.riverLon]);
  const title = route.name ?? `${route.lat.toFixed(3)}, ${route.lon.toFixed(3)}`;

  return (
    <div className="page page-location page-explore">
      <p className="back">
        <a href={href.map}>← Back to the map</a>
      </p>
      <header className="location-header">
        <div>
          <p className="eyebrow">Explore</p>
          <h1>{title}</h1>
          <p className="muted small">
            Worked out on demand for this point and not saved as a watched place. Alerts are only for the places on the
            map.
          </p>
        </div>
        <ShareLink route={route} />
      </header>
      <p className="official-banner">
        <strong>{OFFICIAL_WARNINGS}.</strong> These are model estimates and forecasts, not measured river levels.
      </p>

      {state.status === "loading" && <Skeleton what="this point" blocks={["cards", "chart"]} />}
      {state.status === "error" && <ExploreProblem error={state.error} onRetry={reload} />}
      {state.status === "ready" && <ExploreBody route={route} data={state.data} />}
    </div>
  );
}

/** Busy and rate-limit answers are a calm "try again in a minute", never an error page. */
export function ExploreProblem({ error, onRetry }: { error: string; onRetry: () => void }) {
  const busy = /busy|wait a minute/i.test(error);
  if (!busy) return <ErrorMessage message={error} onRetry={onRetry} />;
  return (
    <div className="notice notice-warning" role="status">
      <strong>Try again in a minute.</strong> {error} The free forecast service limits how often it can be asked.
      <button type="button" className="button button-secondary" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

function ExploreBody({ route, data }: { route: ExploreRoute; data: ExploreResult }) {
  const goToCell = (c: Cell) =>
    (window.location.hash = href.explore(route.lat, route.lon, { riverLat: c.river_lat, riverLon: c.river_lon, name: route.name }));
  const followed = data.candidates.find((c) => sameCell(c, data.river_latitude, data.river_longitude));
  return (
    <>
      <section className="card explore-river" aria-labelledby="river-heading">
        <h2 id="river-heading">Which river this follows</h2>
        <div className="explore-river-layout">
          <ExploreMap data={data} onPick={goToCell} />
          <div>
            <p>
              Following the 5 km river cell at {data.river_latitude.toFixed(3)}, {data.river_longitude.toFixed(3)}
              {followed && <> (recent mean flow <Flow m3s={followed.mean_discharge_m3s} />, {followed.distance_km} km away)</>}.
              Select a dashed square on the map to follow a nearby cell instead.
            </p>
            {data.small_stream && (
              <div className="notice notice-warning small-stream" role="status">
                <p>{data.small_stream.message}</p>
                {data.small_stream.larger && (
                  <button type="button" className="button" onClick={() => goToCell(data.small_stream!.larger!)}>
                    Follow the larger river (<Flow m3s={data.small_stream.larger.mean_discharge_m3s} />,{" "}
                    {data.small_stream.larger.distance_km} km away)
                  </button>
                )}
              </div>
            )}
            {data.warning && !data.small_stream && <p className="notice notice-warning">{data.warning}</p>}
          </div>
        </div>
      </section>

      <LocationBody
        name={route.name ?? "this point"}
        days={data.days}
        levels={data.flood_levels}
        series={data.series}
        highest={data.highest_level}
        highestDate={data.highest_level_date}
      />
    </>
  );
}

function ExploreMap({ data, onPick }: { data: ExploreResult; onPick: (c: Cell) => void }) {
  const center: [number, number] = [data.river_latitude, data.river_longitude];
  return (
    <MapContainer center={center} zoom={12} className="map map-small" aria-label="Map of the river cells near this point">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <KeepSizeInSync />
      {data.candidates.map((c) => {
        const isFollowed = sameCell(c, data.river_latitude, data.river_longitude);
        return (
          <Rectangle
            key={`${c.river_lat},${c.river_lon}`}
            bounds={cellBounds(c.river_lat, c.river_lon)}
            pathOptions={
              isFollowed
                ? { color: "#16407f", weight: 3, fillOpacity: 0.18 }
                : { color: "#5b6270", weight: 1, dashArray: "4 4", fillOpacity: 0.05 }
            }
            eventHandlers={isFollowed ? undefined : { click: () => onPick(c) }}
          >
            <Tooltip>
              {isFollowed ? "Followed cell" : "Nearby cell, select to follow"}: <Flow m3s={c.mean_discharge_m3s} /> recent mean,{" "}
              {c.distance_km} km away
            </Tooltip>
          </Rectangle>
        );
      })}
      <CircleMarker
        center={[data.requested_latitude, data.requested_longitude]}
        radius={6}
        pathOptions={{ color: "#1a1a1a", weight: 2, fillColor: "#f2a900", fillOpacity: 1 }}
      >
        <Tooltip permanent direction="top" offset={[0, -6]}>
          Your point
        </Tooltip>
      </CircleMarker>
    </MapContainer>
  );
}

function ShareLink({ route }: { route: ExploreRoute }) {
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}${window.location.pathname}${href.explore(route.lat, route.lon, {
    riverLat: route.riverLat,
    riverLon: route.riverLon,
    name: route.name,
  })}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="share">
      <label htmlFor="share-link" className="small">
        Link to this point
      </label>
      <div className="share-row">
        <input id="share-link" readOnly value={link} onFocus={(e) => e.currentTarget.select()} />
        <button type="button" className="button button-secondary button-small" onClick={() => void copy()}>
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
    </div>
  );
}

