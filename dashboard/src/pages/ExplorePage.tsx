import { useEffect, useState } from "react";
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
import { savePlace } from "../account";
import { useAuth } from "../auth";
import { writeCurrent } from "../warnings";
import { useMapColours } from "../theme";

/** The name the "Check my location" button gives the explorer. */
export const YOUR_LOCATION = "Your location";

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
        <a href={href.home}>← Back to the map</a>
      </p>
      <header className="location-header">
        <div>
          <h1>{title}</h1>
          <p className="muted small">
            Worked out on demand for this point. Nothing is stored unless you choose Save this place.
          </p>
        </div>
        <ShareLink route={route} />
      </header>
      <p className="official-banner">
        <strong>{OFFICIAL_WARNINGS}.</strong>
        {state.status === "ready" && state.data.authority_line && <> {state.data.authority_line}</>} These are model estimates and forecasts, not measured river levels.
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
  const here = route.name === YOUR_LOCATION;
  // The banner includes the current location for this tab, once it has been checked.
  useEffect(() => {
    if (!here || !data.highest_level || !data.highest_level_date) return;
    writeCurrent({
      source: "location", id: null, name: YOUR_LOCATION, level: data.highest_level, date: data.highest_level_date,
      lat: route.lat, lon: route.lon, river_lat: data.river_latitude, river_lon: data.river_longitude,
    });
  }, [here, data, route.lat, route.lon]);
  return (
    <>
      <SavePlace route={route} data={data} />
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
  const mc = useMapColours();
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
                ? { color: mc.cell, weight: 3, fillOpacity: 0.18 }
                : { color: mc.cellFaint, weight: 1, dashArray: "4 4", fillOpacity: 0.05 }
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
        pathOptions={{ color: mc.pointLine, weight: 2, fillColor: mc.explorePoint, fillOpacity: 1 }}
      >
        <Tooltip permanent direction="top" offset={[0, -6]}>
          Your point
        </Tooltip>
      </CircleMarker>
    </MapContainer>
  );
}

const LABELS = ["Home", "Work", "Parents' house"];

/** Save this point as one of the user's places. The position is rounded to about 1 km. */
export function SavePlace({ route, data }: { route: ExploreRoute; data: ExploreResult }) {
  const { user } = useAuth();
  const [label, setLabel] = useState(route.name && route.name !== YOUR_LOCATION ? route.name.split(",")[0] : "Home");
  const [state, setState] = useState<{ status: "idle" | "saving" | "saved" | "error"; message?: string }>({ status: "idle" });
  if (user === undefined) return null;
  if (user === null) {
    return (
      <section className="card save-place" aria-labelledby="save-heading">
        <h2 id="save-heading">Save this place</h2>
        <p>
          <a href={href.signup}>Sign up free</a> or <a href={href.signin}>sign in</a> to save places such as Home or Work,
          see warnings for them on every page and get Telegram alerts.
        </p>
      </section>
    );
  }
  const save = async () => {
    setState({ status: "saving" });
    try {
      const saved = await savePlace({
        label, lat: route.lat, lon: route.lon, river_lat: data.river_latitude, river_lon: data.river_longitude,
      });
      window.dispatchEvent(new Event("flood-places-changed"));
      setState({ status: "saved", message: `Saved as ${saved.label}, rounded to about 1 km (${saved.lat.toFixed(2)}, ${saved.lon.toFixed(2)}).` });
    } catch (e) {
      setState({ status: "error", message: e instanceof Error ? e.message : "Could not save this place." });
    }
  };
  return (
    <section className="card save-place" aria-labelledby="save-heading">
      <h2 id="save-heading">Save this place</h2>
      {state.status === "saved" ? (
        <p role="status">
          {state.message} <a href={href.places}>See your places</a>.
        </p>
      ) : (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label>
            Name
            <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={60} required list="place-labels" />
            <datalist id="place-labels">
              {LABELS.map((l) => (
                <option key={l} value={l} />
              ))}
            </datalist>
          </label>
          <button type="submit" className="button" disabled={state.status === "saving"}>
            {state.status === "saving" ? "Saving…" : "Save this place"}
          </button>
        </form>
      )}
      {state.status === "error" && <p role="alert">{state.message}</p>}
      <p className="muted small">
        Only a position rounded to about 1 km is stored, with the river cell shown below. You can remove it at any time.
      </p>
    </section>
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

