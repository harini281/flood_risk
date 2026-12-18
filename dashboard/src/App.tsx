import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { fetchMapLocations } from "./api";
import { Legend } from "./Legend";
import {
  COLOURS,
  type MapLocation,
  OFFICIAL_WARNINGS,
  markerState,
  riskLabel,
  scoredAtLabel,
} from "./risk";

// Centre of Sri Lanka.
const SRI_LANKA: [number, number] = [7.87, 80.77];
const REFRESH_MS = 5 * 60 * 1000;

export default function App() {
  const [locations, setLocations] = useState<MapLocation[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      fetchMapLocations()
        .then((data) => {
          if (!cancelled) {
            setLocations(data);
            setError(null);
          }
        })
        .catch((err: Error) => !cancelled && setError(err.message));
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  return (
    <main>
      <header>
        <h1>Flood risk map</h1>
        {error && <p role="alert">Could not load locations: {error}</p>}
      </header>
      <MapContainer center={SRI_LANKA} zoom={8} className="map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {locations.map((loc) => {
          const colour = COLOURS[markerState(loc)];
          return (
            <CircleMarker
              key={loc.id}
              center={[loc.latitude, loc.longitude]}
              radius={10}
              pathOptions={{ color: "#333", weight: 2, fillColor: colour, fillOpacity: 0.9 }}
            >
              <Popup>
                <strong>{loc.name}</strong>
                <br />
                Risk level: {riskLabel(loc)}
                <br />
                Last scored: {scoredAtLabel(loc)}
                <br />
                <em>{OFFICIAL_WARNINGS}</em>
              </Popup>
            </CircleMarker>
          );
        })}
        <Legend />
      </MapContainer>
    </main>
  );
}
