// "What if the water rose?": the real ground around the property in 3D, and a slider for the
// water. A simple picture, not a forecast: water is drawn flat and ignores levees, drains,
// walls and how a flood would get there.
import { useEffect, useRef, useState } from "react";
import { detectDevice } from "../mission";
import { loadTerrain, shareUnder, type Terrain } from "../scene/terrain";
import type { TerrainHandle } from "../scene/terrainScene";
import { KindTag } from "./KindTag";
import { Loading } from "./States";

const MAX_FT = 30;

export function FloodSim({ lat, lon, femaDepth, load = loadTerrain }: {
  lat: number; lon: number; femaDepth: number | null; load?: typeof loadTerrain;
}) {
  const [webgl] = useState(() => detectDevice().webgl);
  const [terrain, setTerrain] = useState<Terrain | null>(null);
  const [failed, setFailed] = useState(false);
  const [water, setWater] = useState(3);
  const [stretch, setStretch] = useState<number | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<TerrainHandle | null>(null);
  const latest = useRef(water);
  latest.current = water;

  useEffect(() => {
    let live = true;
    setTerrain(null);
    setFailed(false);
    load(lat, lon).then((t) => live && setTerrain(t)).catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [lat, lon, load]);

  useEffect(() => {
    if (!terrain || !webgl) return;
    let live = true;
    import("../scene/terrainScene")
      .then(({ createTerrainScene, stretchFor }) => {
        if (!live || !canvas.current) return;
        const s = stretchFor(terrain);
        scene.current = createTerrainScene(canvas.current, terrain, s);
        scene.current.setWater(latest.current);
        setStretch(s);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [terrain, webgl]);
  useEffect(() => scene.current?.setWater(water), [water]);

  if (failed) return <p className="notice notice-warning">The ground model did not load. Try again in a minute. Nothing else on this page depends on it.</p>;
  if (!terrain) return <Loading what="the ground around this property" />;
  const share = Math.round(shareUnder(terrain.heights, terrain.homeFt + water) * 100);
  const across = (terrain.widthFt / 5280).toFixed(1);
  return (
    <div className="sim">
      {webgl ? (
        <div className="sim-view">
          <canvas ref={canvas} role="img" aria-label={`3D model of the ground around the property with the water ${water} ft above the ground there`} />
          <span className="sim-hint">Drag to turn. The orange pin is the property.</span>
        </div>
      ) : (
        <p className="notice">This browser cannot draw 3D, so only the numbers are shown.</p>
      )}
      <div className="sim-side">
        <KindTag kind="simulated" />
        <label htmlFor="sim-water">Water above the ground at the property</label>
        <output className="sim-number" htmlFor="sim-water">{water === 0 ? "None" : `${water} ft`}</output>
        <input id="sim-water" type="range" min={0} max={MAX_FT} step={0.5} value={water} onChange={(e) => setWater(Number(e.target.value))} />
        {femaDepth !== null && femaDepth > 0 && femaDepth <= MAX_FT && (
          <button type="button" className="button button-secondary button-small" onClick={() => setWater(femaDepth)}>
            FEMA's 1% flood: {femaDepth} ft
          </button>
        )}
        <p role="status"><strong>{share}%</strong> of the ground shown is lower than this water level.</p>
        <p className="muted small">A what-if picture, not a forecast.</p>
        <details className="sim-more">
          <summary>What this leaves out</summary>
          <p className="muted small">
            The water is flat and ignores levees, walls, drains and how a flood would reach this spot. The model is {across} miles
            across{stretch && stretch > 1 ? `, with heights stretched ${stretch} times` : ""}. Ground: Terrain Tiles (Mapzen, AWS
            Open Data).
          </p>
        </details>
      </div>
    </div>
  );
}
