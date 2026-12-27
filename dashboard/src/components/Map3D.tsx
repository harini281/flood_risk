// The 3D map: MapLibre GL with OpenStreetMap tiles, AWS terrain tiles drawn as hillshade
// relief (shape only, never used for any flood calculation) and deck.gl columns per river.
// The relief is shading, not a 3D terrain mesh: deck.gl 9.4 cannot yet read MapLibre 6's
// terrain, and the columns would float above a raised surface anyway.
// Loaded on demand, so pages without it never download MapLibre or deck.gl.
import { MapboxOverlay } from "@deck.gl/mapbox";
import { ColumnLayer, TextLayer } from "@deck.gl/layers";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// MapLibre looks for its worker next to its own script; in a bundle it is not there,
// so hand it the worker file that Vite copies into the build.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useMemo, useRef } from "react";
import { columnHeight, labelled } from "../mission";
import { COLOURS, isRiskLevel } from "../risk";
import { MAP, type Scheme, useColorScheme } from "../theme";

export interface MapColumn {
  id: number;
  name: string;
  lat: number;
  lon: number;
  level: string | null;
  /** Height: % of the 2 year flood level. */
  pct: number | null;
}

interface Props {
  columns: MapColumn[];
  threeD: boolean;
  reducedMotion: boolean;
  selected?: number | null;
  onSelect?: (id: number) => void;
  /** Called if WebGL fails after all, so the page can switch to the Leaflet map. */
  onFail?: () => void;
  center?: [number, number];
  zoom?: number;
  label: string;
  /** Column size: 1 on the world view; smaller when zoomed in to one river. */
  scale?: number;
}

maplibregl.setWorkerUrl(workerUrl);

const TERRAIN_ATTRIBUTION =
  'Relief: <a href="https://registry.opendata.aws/terrain-tiles/">Terrain Tiles</a> (Mapzen, AWS Open Data), for shape only';

function rgb(hex: string, alpha = 230): [number, number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255, alpha];
}

const colourOf = (level: string | null) => rgb(COLOURS[isRiskLevel(level) ? level : "unknown"]);

/** Map tile looks per theme: a quiet light map for Civic light, a dim one for Calm navy. */
const RASTER_LOOK: Record<Scheme, { "raster-brightness-max": number; "raster-saturation": number; "raster-contrast": number }> = {
  light: { "raster-brightness-max": 1, "raster-saturation": -0.45, "raster-contrast": 0 },
  dark: { "raster-brightness-max": 0.42, "raster-saturation": -0.7, "raster-contrast": 0.25 },
};

function style(scheme: Scheme): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      },
      terrain: {
        type: "raster-dem",
        tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
        encoding: "terrarium",
        tileSize: 256,
        maxzoom: 14,
        attribution: TERRAIN_ATTRIBUTION,
      },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": MAP[scheme].background3d } },
      {
        id: "osm",
        type: "raster",
        source: "osm",
        paint: RASTER_LOOK[scheme],
      },
      { id: "hills", type: "hillshade", source: "terrain", paint: { "hillshade-exaggeration": 0.5 } },
    ],
  };
}

/** The lower 48 states: [longitude, latitude] and zoom. */
export const US_VIEW: { center: [number, number]; zoom: number } = { center: [-96, 38.6], zoom: 3.15 };
/** West, south, east, north of the lower 48 states. */
const US_BOUNDS: [number, number, number, number] = [-125.5, 24.5, -66, 49.5];

export default function Map3D({ columns, threeD, reducedMotion, selected, onSelect, onFail, center = US_VIEW.center, zoom = US_VIEW.zoom, label, scale = 1 }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const overlay = useRef<MapboxOverlay | null>(null);
  const scheme = useColorScheme();

  useEffect(() => {
    if (!box.current) return;
    let m: maplibregl.Map;
    try {
      m = new maplibregl.Map({
        container: box.current,
        style: style(scheme),
        center,
        zoom,
        pitch: threeD ? 50 : 0,
        maxPitch: 70,
        attributionControl: { compact: true },
        fadeDuration: reducedMotion ? 0 : 300,
      });
    } catch {
      onFail?.();
      return;
    }
    // Show the whole country whatever the width of the page.
    if (center === US_VIEW.center) m.fitBounds(US_BOUNDS, { padding: 16, animate: false, pitch: threeD ? 50 : 0 });
    m.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
    m.addControl(new maplibregl.FullscreenControl(), "top-right");
    m.on("error", (e: unknown) => {
      // Tile errors are normal at sea; only a lost WebGL context means the map cannot work.
      if (String((e as { error?: Error }).error?.message ?? "").toLowerCase().includes("webgl")) onFail?.();
    });
    const o = new MapboxOverlay({ interleaved: false, layers: [] });
    m.addControl(o);
    map.current = m;
    overlay.current = o;
    return () => {
      overlay.current = null;
      map.current = null;
      m.remove();
    };
    // The map is made once; later changes are applied by the effects below.
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 3D: a tilted camera with extruded columns. 2D: flat, straight down.
  // Follow the theme without rebuilding the map.
  useEffect(() => {
    const m = map.current;
    if (!m || !m.isStyleLoaded()) return;
    m.setPaintProperty("bg", "background-color", MAP[scheme].background3d);
    for (const [k, v] of Object.entries(RASTER_LOOK[scheme])) m.setPaintProperty("osm", k as keyof typeof RASTER_LOOK.light, v);
  }, [scheme]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const apply = () => {
      const camera = { pitch: threeD ? 50 : 0, bearing: threeD ? -12 : 0 };
      if (reducedMotion) m.jumpTo(camera);
      else m.easeTo({ ...camera, duration: 800 });
    };
    if (m.isStyleLoaded()) apply();
    else m.once("load", apply);
  }, [threeD, reducedMotion]);

  // Fly (or jump) to a new centre when it changes, e.g. the replay's river.
  useEffect(() => {
    const m = map.current;
    if (!m || center === US_VIEW.center) return;
    if (reducedMotion) m.jumpTo({ center, zoom });
    else m.flyTo({ center, zoom, duration: 1200 });
  }, [center[0], center[1], zoom]); // eslint-disable-line react-hooks/exhaustive-deps

  const named = useMemo(() => new Set(labelled(columns, selected).map((c) => c.id)), [columns, selected]);

  useEffect(() => {
    overlay.current?.setProps({
      layers: [
        new ColumnLayer<MapColumn>({
          id: "levels",
          data: columns,
          diskResolution: 24,
          radius: 140000 * scale,
          extruded: threeD,
          pickable: true,
          getPosition: (c) => [c.lon, c.lat],
          getElevation: (c) => columnHeight(c.pct, scale),
          getFillColor: (c) => colourOf(c.level),
          getLineColor: (c) => (c.id === selected ? [255, 255, 255, 255] : [10, 16, 32, 255]),
          lineWidthMinPixels: 1,
          stroked: !threeD,
          onClick: (info) => {
            if (info.object && onSelect) onSelect(info.object.id);
          },
          updateTriggers: { getLineColor: [selected] },
        }),
        // Every marker says its level in words; rivers at Elevated or above, and the selected
        // one, also show their name (naming every river would crowd the world view).
        new TextLayer<MapColumn>({
          id: "labels",
          data: columns,
          characterSet: "auto",
          getPosition: (c) => [c.lon, c.lat, threeD ? columnHeight(c.pct, scale) * 1.05 : 0],
          getText: (c) => {
            const word = isRiskLevel(c.level) ? c.level : "No data";
            return named.has(c.id) ? `${c.name}: ${word}` : word;
          },
          getSize: 12,
          getColor: [232, 240, 255, 255],
          getPixelOffset: [0, -14],
          background: true,
          getBackgroundColor: [7, 16, 31, 210],
          backgroundPadding: [4, 2],
          fontFamily: "system-ui, sans-serif",
          billboard: true,
          updateTriggers: { getText: [selected] },
        }),
      ],
    });
  }, [columns, threeD, selected, onSelect, scale, named]);

  return <div ref={box} className="map3d" role="region" aria-label={label} />;
}
