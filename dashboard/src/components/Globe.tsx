// A 3D globe: an orthographic view of the Earth drawn in SVG, with one marker per place.
// Drag or use the arrow keys to turn it; flyTo() turns it to a point. Every marker shows
// its level's symbol and name, never colour alone. Motion stops for reduced motion.
import { geoDistance, geoGraticule10, geoOrthographic, geoPath, type GeoPermissibleObjects } from "d3-geo";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import land110 from "world-atlas/land-110m.json";
import { COLOURS, isRiskLevel, SYMBOLS, TEXT_ON } from "../risk";

export interface GlobePlace {
  id: number | string;
  name: string;
  lat: number;
  lon: number;
  level: string | null;
  href?: string;
}

interface Props {
  places: GlobePlace[];
  /** A point to turn to; changing it starts a smooth turn. */
  focus?: { lat: number; lon: number } | null;
  /** A pin for the visitor's own position, if they shared it. */
  you?: { lat: number; lon: number } | null;
  size?: number;
  label: string;
  onSelect?: (place: GlobePlace) => void;
  /** Turn slowly while nobody is using it (off for reduced motion). */
  spin?: boolean;
}

const LAND = feature(
  land110 as unknown as Topology,
  (land110 as unknown as Topology<{ land: GeometryCollection }>).objects.land,
) as GeoPermissibleObjects;
const GRATICULE = geoGraticule10();

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/** The rotation that puts a point in the middle of the globe. */
export function rotationFor(lat: number, lon: number): [number, number] {
  return [-lon, -lat];
}

/** Whether a point is on the side of the globe facing us. */
export function isVisible(rotation: [number, number], lat: number, lon: number): boolean {
  const centre: [number, number] = [-rotation[0], -rotation[1]];
  return geoDistance(centre, [lon, lat]) < Math.PI / 2 - 0.02;
}

/** Shortest way round from one longitude rotation to another. */
function unwrap(from: number, to: number): number {
  let d = (to - from) % 360;
  if (d > 180) d -= 360;
  if (d < -180) d += 360;
  return from + d;
}

export function Globe({ places, focus, you, size = 520, label, onSelect, spin = true }: Props) {
  const [rotation, setRotation] = useState<[number, number]>(() => (focus ? rotationFor(focus.lat, focus.lon) : [-80, -15]));
  const drag = useRef<{ x: number; y: number; r: [number, number] } | null>(null);
  const touched = useRef(false);
  const frame = useRef<number | null>(null);
  const reduced = prefersReducedMotion();
  const current = useRef(rotation);
  current.current = rotation;

  const projection = useMemo(
    () => geoOrthographic().scale(size / 2 - 4).translate([size / 2, size / 2]).rotate(rotation).clipAngle(90),
    [rotation, size],
  );
  const path = useMemo(() => geoPath(projection), [projection]);

  const stop = () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
  };

  // Turn to the focus point: smoothly, or at once for reduced motion.
  useEffect(() => {
    if (!focus) return;
    touched.current = true;
    stop();
    const start = current.current;
    const target = rotationFor(focus.lat, focus.lon);
    if (reduced) {
      setRotation(target);
      return;
    }
    const end: [number, number] = [unwrap(start[0], target[0]), target[1]];
    const t0 = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - t0) / 1200);
      const e = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      setRotation([start[0] + (end[0] - start[0]) * e, start[1] + (end[1] - start[1]) * e]);
      frame.current = t < 1 ? requestAnimationFrame(step) : null;
    };
    frame.current = requestAnimationFrame(step);
    return stop;
  }, [focus?.lat, focus?.lon]); // eslint-disable-line react-hooks/exhaustive-deps

  // A slow idle turn until someone drags, uses the keys or asks for a place.
  useEffect(() => {
    if (!spin || reduced) return;
    let last = performance.now();
    let id = 0;
    const tick = (now: number) => {
      if (!touched.current && !drag.current) setRotation(([l, p]) => [l + (now - last) * 0.006, p]);
      last = now;
      id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [spin, reduced]);

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    if ((e.target as Element).closest("a, button")) return;
    touched.current = true;
    stop();
    drag.current = { x: e.clientX, y: e.clientY, r: rotation };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const d = drag.current;
    if (!d) return;
    const k = 180 / size;
    setRotation([d.r[0] + (e.clientX - d.x) * k, Math.max(-85, Math.min(85, d.r[1] - (e.clientY - d.y) * k))]);
  };
  const onPointerUp = () => {
    drag.current = null;
  };
  const onKeyDown = useCallback((e: KeyboardEvent<SVGSVGElement>) => {
    const moves: Record<string, [number, number]> = { ArrowLeft: [10, 0], ArrowRight: [-10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] };
    const m = moves[e.key];
    if (!m) return;
    e.preventDefault();
    touched.current = true;
    stop();
    setRotation(([l, p]) => [l + m[0], Math.max(-85, Math.min(85, p + m[1]))]);
  }, []);

  const shown = places.filter((p) => isVisible(rotation, p.lat, p.lon));
  const youPoint = you && isVisible(rotation, you.lat, you.lon) ? projection([you.lon, you.lat]) : null;

  return (
    <svg
      className="globe"
      viewBox={`0 0 ${size} ${size}`}
      role="group"
      aria-label={`${label}. Drag or use the arrow keys to turn the globe.`}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onKeyDown={onKeyDown}
    >
      <defs>
        <radialGradient id="globe-sea" cx="38%" cy="32%" r="75%">
          <stop offset="0%" className="globe-sea-light" />
          <stop offset="100%" className="globe-sea-dark" />
        </radialGradient>
      </defs>
      <circle cx={size / 2} cy={size / 2} r={size / 2 - 4} fill="url(#globe-sea)" className="globe-sphere" />
      <path d={path(GRATICULE) ?? undefined} className="globe-graticule" />
      <path d={path(LAND) ?? undefined} className="globe-land" />
      <circle cx={size / 2} cy={size / 2} r={size / 2 - 4} className="globe-rim" />
      {shown.map((p) => {
        const xy = projection([p.lon, p.lat]);
        if (!xy) return null;
        const level = isRiskLevel(p.level) ? p.level : "unknown";
        const text = level === "unknown" ? "no data yet" : level;
        const mark = (
          <g transform={`translate(${xy[0]},${xy[1]})`} className={`globe-pin globe-pin-${level.toLowerCase()}`}>
            <circle r={9} fill={COLOURS[level]} />
            <text textAnchor="middle" dy="0.35em" fill={TEXT_ON[level]} fontSize={10} aria-hidden="true">
              {SYMBOLS[level]}
            </text>
            <title>{`${p.name}: ${text}`}</title>
          </g>
        );
        return p.href ? (
          <a key={p.id} href={p.href} aria-label={`${p.name}: ${text}`} onClick={() => onSelect?.(p)}>
            {mark}
          </a>
        ) : (
          <g key={p.id} role="img" aria-label={`${p.name}: ${text}`}>
            {mark}
          </g>
        );
      })}
      {youPoint && (
        <g transform={`translate(${youPoint[0]},${youPoint[1]})`} className="globe-you" role="img" aria-label="You are here">
          <circle r={7} />
          <circle r={14} className="globe-you-ring" />
        </g>
      )}
    </svg>
  );
}
