import L from "leaflet";
import { useEffect, useState } from "react";
import { MapContainer, Marker, Rectangle, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { fetchLocation, fetchLocations, type PublicLocation, type PublicLocationDetail } from "../api";
import { LevelBadge } from "../components/LevelBadge";
import { RiskStrip, Skeleton, WorldSummaryBar } from "../components/Panels";
import { PlaceSearch } from "../components/PlaceSearch";
import { StaleNotice } from "../components/StaleNotice";
import { YourOverview } from "../components/YourOverview";
import { ErrorMessage } from "../components/States";
import { Legend } from "../Legend";
import { COLOURS, continentsOf, dayLabel, isRiskLevel, latest, localTime, SYMBOLS, TEXT_ON, worldSummary } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { Flow } from "../units";
import { useMapColours } from "../theme";

/** The middle of the lower 48 states: [latitude, longitude]. */
const US_CENTER: [number, number] = [38.5, -96];
/** Half of a 0.05 degree (about 5 km) flood-model cell. */
export const HALF_CELL = 0.025;

export function cellBounds(lat: number, lon: number): [[number, number], [number, number]] {
  return [
    [lat - HALF_CELL, lon - HALF_CELL],
    [lat + HALF_CELL, lon + HALF_CELL],
  ];
}

const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]!);

/** A map pin with the level's shape and word, so it reads without colour. */
export function pinIcon(loc: Pick<PublicLocation, "name" | "highest_level">, selected = false): L.DivIcon {
  const key = isRiskLevel(loc.highest_level) ? loc.highest_level : "unknown";
  const word = isRiskLevel(loc.highest_level) ? loc.highest_level : "Not checked";
  return L.divIcon({
    className: "pin-wrap",
    html:
      `<span class="pin${selected ? " pin-selected" : ""}" style="background:${COLOURS[key]};color:${TEXT_ON[key]}">` +
      `<span aria-hidden="true">${SYMBOLS[key]}</span> ${escapeHtml(loc.name)}: ${word}</span>`,
    iconSize: undefined,
    iconAnchor: [12, 14],
  });
}

export function MapPage() {
  const [state, reload] = useAsync(fetchLocations, []);
  const [selected, setSelected] = useState<number | null>(null);
  const [continent, setContinent] = useState("all");
  const all = state.status === "ready" ? state.data : [];
  const shown = continent === "all" ? all : all.filter((p) => p.continent === continent);

  return (
    <div className="page page-map">
      <div className="page-intro">
        <h1>All rivers and their forecasts</h1>
        <p>
          The highest river flood risk in the next 7 days for each place we watch. Select a place to see the river it
          follows, then open its forecast. Click anywhere else on the map, or search, to explore any point on Earth.
        </p>
        {state.status === "ready" && <UpdatedLine times={state.data.map((l) => l.computed_at)} />}
      </div>

      {state.status === "loading" && <Skeleton what="the map" blocks={["map", "list"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}

      {state.status === "ready" && (
        <>
          <StaleNotice computedAt={latest(state.data.map((l) => l.computed_at))} />
          <div className="map-layout">
            <PlacesMap places={shown} selected={selected} onSelect={setSelected} />
            <aside className="map-side">
              <YourOverview />
              <PlaceSearch />
              {selected !== null && <SelectedPlace id={selected} onClose={() => setSelected(null)} />}
              <WorldSummaryBar summary={worldSummary(shown)} scope={continent === "all" ? "worldwide" : `in ${continent}`} />
              <section aria-labelledby="places-heading">
                <div className="places-head">
                  <h2 id="places-heading">Next 7 days</h2>
                  {all.length > 0 && (
                    <label className="continent-filter">
                      Continent{" "}
                      <select
                        value={continent}
                        onChange={(e) => {
                          setContinent(e.target.value);
                          setSelected(null);
                        }}
                      >
                        <option value="all">All continents</option>
                        {continentsOf(all).map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                </div>
                {shown.length === 0 ? (
                  <p>No places are being watched {continent === "all" ? "yet" : `in ${continent}`}.</p>
                ) : (
                  <ul className="place-list">
                    {shown.map((loc) => (
                      <li key={loc.id} className={loc.id === selected ? "place-selected" : undefined}>
                        <div className="place-row">
                          <button type="button" className="place-name link-button" onClick={() => setSelected(loc.id)}>
                            {loc.name}
                          </button>
                          <LevelBadge level={loc.highest_level} />
                          {loc.river_name && !loc.name.includes(loc.river_name) && <span className="river-tag">{loc.river_name}</span>}
                          {loc.stale && <span className="stale-tag">may be stale</span>}
                        </div>
                        <RiskStrip name={loc.name} strip={loc.strip} />
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <Legend compact />
            </aside>
          </div>
        </>
      )}
    </div>
  );
}

export function PlacesMap({ places, selected, onSelect }: { places: PublicLocation[]; selected: number | null; onSelect: (id: number) => void }) {
  const mc = useMapColours();
  return (
    <MapContainer center={US_CENTER} zoom={4} minZoom={3} className="map" aria-label="Map of the rivers we watch">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <KeepSizeInSync />
      <ExploreOnClick />
      <FitToPlaces places={places} selected={selected} />
      {places.map((loc) => (
        <Rectangle
          key={`cell-${loc.id}`}
          bounds={cellBounds(loc.river_latitude, loc.river_longitude)}
          pathOptions={{ color: mc.cell, weight: 2, fillOpacity: 0.12 }}
          bubblingMouseEvents={false}
          eventHandlers={{ click: () => onSelect(loc.id) }}
        >
          <Tooltip>{loc.name}: the 5 km river cell it follows</Tooltip>
        </Rectangle>
      ))}
      {selected !== null && <NearbyCells id={selected} />}
      {places.map((loc) => (
        <Marker
          key={`${loc.id}-${loc.highest_level}-${loc.id === selected}`}
          position={[loc.latitude, loc.longitude]}
          icon={pinIcon(loc, loc.id === selected)}
          title={`${loc.name}: ${loc.highest_level ?? "not checked yet"}`}
          eventHandlers={{ click: () => onSelect(loc.id) }}
        />
      ))}
    </MapContainer>
  );
}

/** Clicking empty map opens the explorer for that point. */
function ExploreOnClick() {
  useMapEvents({
    click(e) {
      const lon = ((((e.latlng.lng + 180) % 360) + 360) % 360) - 180; // the map repeats sideways
      window.location.hash = href.explore(e.latlng.lat, lon);
    },
  });
  return null;
}

/** Leaflet only notices window resizes; tell it when its own box changes size. */
export function KeepSizeInSync() {
  const map = useMap();
  useEffect(() => {
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);
  return null;
}

/** All places in view; or, when one is selected, zoom in on it and its river cells. */
function FitToPlaces({ places, selected }: { places: PublicLocation[]; selected: number | null }) {
  const map = useMap();
  useEffect(() => {
    const fit = () => {
      const chosen = places.find((p) => p.id === selected);
      if (chosen) {
        map.fitBounds(
          [
            [chosen.river_latitude - 0.1, chosen.river_longitude - 0.1],
            [chosen.river_latitude + 0.1, chosen.river_longitude + 0.1],
            [chosen.latitude, chosen.longitude],
          ],
          { padding: [30, 30], maxZoom: 12 },
        );
        return;
      }
      if (!places.length) return;
      const points = places.map((p) => [p.latitude, p.longitude] as [number, number]);
      const label = Math.min(150, Math.round(map.getSize().x * 0.3)); // room for the labels on the right
      map.fitBounds(points, { paddingTopLeft: [24, 40], paddingBottomRight: [label, 40], maxZoom: 6 });
    };
    fit();
    map.on("resize", fit);
    return () => {
      map.off("resize", fit);
    };
  }, [map, places, selected]);
  return null;
}

const sameCell = (aLat: number, aLon: number, bLat: number, bLon: number) =>
  Math.abs(aLat - bLat) < 0.01 && Math.abs(aLon - bLon) < 0.01;

/** The selected place's nearby river cells, drawn faintly, with their flow. */
function NearbyCells({ id }: { id: number }) {
  const mc = useMapColours();
  const [state] = useAsync(() => fetchLocation(id), [id]);
  if (state.status !== "ready") return null;
  const loc = state.data;
  return (
    <>
      {loc.candidates
        .filter((c) => !sameCell(c.river_lat, c.river_lon, loc.river_latitude, loc.river_longitude))
        .map((c) => (
          <Rectangle
            key={`${c.river_lat},${c.river_lon}`}
            bounds={cellBounds(c.river_lat, c.river_lon)}
            pathOptions={{ color: mc.cellFaint, weight: 1, dashArray: "4 4", fillOpacity: 0.04 }}
            bubblingMouseEvents={false}
            eventHandlers={{
              click: () =>
                (window.location.hash = href.explore(loc.latitude, loc.longitude, {
                  riverLat: c.river_lat,
                  riverLon: c.river_lon,
                  name: loc.name,
                })),
            }}
          >
            <Tooltip>
              Nearby cell: <Flow m3s={c.mean_discharge_m3s} /> recent mean, {c.distance_km} km away. Select to explore{" "}
              {loc.name} on this cell.
            </Tooltip>
          </Rectangle>
        ))}
    </>
  );
}

function SelectedPlace({ id, onClose }: { id: number; onClose: () => void }) {
  const [state] = useAsync(() => fetchLocation(id), [id]);
  if (state.status === "loading") return <Skeleton what="this place" blocks={["list"]} />;
  if (state.status === "error") return <ErrorMessage message={state.error} />;
  const loc: PublicLocationDetail = state.data;
  const followed = loc.candidates.find((c) => sameCell(c.river_lat, c.river_lon, loc.river_latitude, loc.river_longitude));
  return (
    <section className="card selected-place" aria-labelledby="selected-heading">
      <div className="selected-head">
        <h2 id="selected-heading">{loc.name}</h2>
        <button type="button" className="button button-secondary button-small" onClick={onClose}>
          Show all places
        </button>
      </div>
      <p>
        <LevelBadge level={loc.highest_level} /> {loc.highest_level_date && <>highest on {dayLabel(loc.highest_level_date)}</>}
      </p>
      <p className="small">
        Follows the river cell outlined in blue
        {followed && <> (recent mean flow <Flow m3s={followed.mean_discharge_m3s} />)</>}. Dashed squares are nearby cells
        on the same 5 km grid.
      </p>
      <a className="button" href={href.location(loc.id)}>
        Open the forecast
      </a>
    </section>
  );
}

function UpdatedLine({ times }: { times: (string | null)[] }) {
  const newest = latest(times);
  return (
    <p className="updated">
      Last updated: {newest ? <time dateTime={newest}>{localTime(newest)}</time> : "not yet checked"}
    </p>
  );
}
