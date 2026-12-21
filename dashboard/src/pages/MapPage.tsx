import { useEffect } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap } from "react-leaflet";
import { fetchLocations, type PublicLocation } from "../api";
import { LevelBadge } from "../components/LevelBadge";
import { StaleNotice } from "../components/StaleNotice";
import { ErrorMessage, Loading } from "../components/States";
import { Legend } from "../Legend";
import { COLOURS, dayLabel, isRiskLevel, latest, localTime } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";

const WORLD: [number, number] = [20, 30];

export function MapPage() {
  const [state, reload] = useAsync(fetchLocations, []);

  return (
    <div className="page page-map">
      <div className="page-intro">
        <h1>Flood risk map</h1>
        <p>
          The highest river flood risk in the next 7 days for each place we watch. Select a place for its
          forecast and to get Telegram alerts.
        </p>
        {state.status === "ready" && <UpdatedLine times={state.data.map((l) => l.computed_at)} />}
      </div>

      {state.status === "loading" && <Loading what="the map" />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}

      {state.status === "ready" && (
        <>
          <StaleNotice computedAt={latest(state.data.map((l) => l.computed_at))} />
          <div className="map-layout">
            <MapContainer center={WORLD} zoom={2} minZoom={1} worldCopyJump className="map" aria-label="World map of watched places">
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <FitToPlaces places={state.data} />
              {state.data.map((loc) => {
                const level = isRiskLevel(loc.highest_level) ? loc.highest_level : "unknown";
                return (
                  <CircleMarker
                    key={loc.id}
                    center={[loc.latitude, loc.longitude]}
                    radius={11}
                    pathOptions={{ color: "#1a1a1a", weight: 2, fillColor: COLOURS[level], fillOpacity: 0.95 }}
                    eventHandlers={{ click: () => (window.location.hash = href.location(loc.id)) }}
                  >
                    {/* Permanent labels: the level is readable as text, not only as colour. */}
                    <Tooltip permanent direction="right" offset={[12, 0]} className="marker-label">
                      {loc.name}: {loc.highest_level ?? "not checked yet"}
                    </Tooltip>
                  </CircleMarker>
                );
              })}
            </MapContainer>

            <aside className="map-side">
              <section aria-labelledby="places-heading">
                <h2 id="places-heading">Places</h2>
                {state.data.length === 0 ? (
                  <p>No places are being watched yet.</p>
                ) : (
                  <ul className="place-list">
                    {state.data.map((loc) => (
                      <li key={loc.id}>
                        <a href={href.location(loc.id)} className="place-link">
                          <span className="place-name">{loc.name}</span>
                          <LevelBadge level={loc.highest_level} />
                          {loc.highest_level_date && (
                            <span className="muted">highest on {dayLabel(loc.highest_level_date)}</span>
                          )}
                          {loc.stale && <span className="stale-tag">may be stale</span>}
                        </a>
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

/** Zoom so every place and its label is in view, with room for the labels on the right. */
function FitToPlaces({ places }: { places: PublicLocation[] }) {
  const map = useMap();
  useEffect(() => {
    if (!places.length) return;
    const points = places.map((p) => [p.latitude, p.longitude] as [number, number]);
    const fit = () => {
      const label = Math.min(150, Math.round(map.getSize().x * 0.3)); // room for the labels on the right
      map.fitBounds(points, { paddingTopLeft: [24, 40], paddingBottomRight: [label, 40], maxZoom: 6 });
    };
    fit();
    // Refit when the map changes size, such as when a phone is turned.
    map.on("resize", fit);
    return () => {
      map.off("resize", fit);
    };
  }, [map, places]);
  return null;
}

function UpdatedLine({ times }: { times: (string | null)[] }) {
  const newest = latest(times);
  return (
    <p className="updated">
      Last updated: {newest ? <time dateTime={newest}>{localTime(newest)}</time> : "not yet checked"}
    </p>
  );
}
