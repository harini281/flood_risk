// Chooses the map: 3D (MapLibre + deck.gl, with terrain), flat 2D on slow devices or when
// less motion is asked for, or the Leaflet map when the browser has no WebGL.
import { lazy, type ReactNode, Suspense, useMemo, useState } from "react";
import { detectDevice, type MapMode, startMode } from "../mission";
import { COLOURS, LEVELS, SYMBOLS, TEXT_ON } from "../risk";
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
}

export function MapView({ columns, selected, onSelect, center, zoom, label, fallback, heightNote, scale }: Props) {
  const device = useMemo(detectDevice, []);
  const [mode, setMode] = useState<MapMode>(() => startMode(device));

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
      <div className="mapview-tools" role="group" aria-label="Map view">
        <button type="button" className="chip" aria-pressed={mode === "3d"} onClick={() => setMode("3d")}>
          3D
        </button>
        <button type="button" className="chip" aria-pressed={mode === "2d"} onClick={() => setMode("2d")}>
          2D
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
            {l}
          </li>
        ))}
        <li>
          <span className="legend-swatch" style={{ background: COLOURS.unknown, color: TEXT_ON.unknown }} aria-hidden="true">
            {SYMBOLS.unknown}
          </span>
          No data
        </li>
      </ul>
      <p className="legend-height">
        {threeD
          ? (heightNote ?? "Column height: the highest forecast mean flow in the next 7 days, as % of the river's 2 year flood level.")
          : "Switch to 3D to see column heights."}{" "}
        Names are shown for rivers at Watch or above and the selected river; select a column to name it. Relief is for
        orientation only.
      </p>
    </div>
  );
}
