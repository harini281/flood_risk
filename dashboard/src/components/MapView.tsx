// Chooses the map: 3D (MapLibre + deck.gl, with terrain), flat 2D on slow devices or when
// less motion is asked for, or the Leaflet map when the browser has no WebGL.
import { lazy, type ReactNode, Suspense, useMemo, useState } from "react";
import { detectDevice, type MapMode, startMode } from "../mission";
import { COLOURS, LEVELS, PLAIN, SYMBOLS, TEXT_ON } from "../risk";
import type { MapColumn } from "./Map3D";

const Map3D = lazy(() => import("./Map3D"));

interface Props {
  columns: MapColumn[];
  selected?: number | null;
  onSelect?: (id: number) => void;
  center?: [number, number];
  zoom?: number;
  label: string;
  /** What to show without WebGL. */
  fallback: ReactNode;
  /** Wording for the column height in the legend. */
  heightNote?: string;
  scale?: number;
  /** Start on the flat map; 3D is one press of the "3D view" toggle away. */
  startFlat?: boolean;
}

export function MapView({ columns, selected, onSelect, center, zoom, label, fallback, heightNote, scale, startFlat }: Props) {
  const device = useMemo(detectDevice, []);
  const [mode, setMode] = useState<MapMode>(() => {
    const m = startMode(device);
    return startFlat && m === "3d" ? "2d" : m;
  });

  if (mode === "leaflet") {
    return (
      <div className="mapview">
        {!device.webgl && <p className="hint">This browser cannot draw the 3D map (no WebGL), so here is the flat map.</p>}
        {fallback}
      </div>
    );
  }
  return (
    <div className="mapview">
      <div className="mapview-tools">
        <button type="button" className="chip" aria-pressed={mode === "3d"} onClick={() => setMode(mode === "3d" ? "2d" : "3d")}>
          3D view
        </button>
      </div>
      <Suspense fallback={<div className="map3d map3d-loading">Loading the map…</div>}>
        <Map3D
          columns={columns}
          threeD={mode === "3d"}
          reducedMotion={device.reducedMotion}
          selected={selected}
          onSelect={onSelect}
          onFail={() => setMode("leaflet")}
          center={center}
          zoom={zoom}
          label={label}
          scale={scale}
        />
      </Suspense>
      <MapLegend heightNote={heightNote} threeD={mode === "3d"} />
    </div>
  );
}

export function MapLegend({ heightNote, threeD }: { heightNote?: string; threeD: boolean }) {
  return (
    <div className="map-legend-row" aria-label="Map legend">
      <ul className="legend-levels">
        {LEVELS.map((l) => (
          <li key={l}>
            <span className="legend-swatch" style={{ background: COLOURS[l], color: TEXT_ON[l] }} aria-hidden="true">
              {SYMBOLS[l]}
            </span>
            <span>
              <strong>{l}</strong>: {PLAIN[l]}
            </span>
          </li>
        ))}
        <li>
          <span className="legend-swatch" style={{ background: COLOURS.unknown, color: TEXT_ON.unknown }} aria-hidden="true">
            {SYMBOLS.unknown}
          </span>
          <span>
            <strong>No data</strong>: no recent forecast
          </span>
        </li>
      </ul>
      <p className="legend-height">
        {threeD
          ? (heightNote ?? "Column height: how high the river may get in the next 7 days, compared with a normal flood (one seen about every 2 years).")
          : "Turn on 3D view to see how high each river may get."}{" "}
        Every marker shows its level; rivers at Elevated or above also show their name. Select a marker to see its river.
      </p>
    </div>
  );
}
