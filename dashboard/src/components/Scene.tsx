// The 3D river as a backdrop: it looks after the canvas, slow devices and browsers without
// WebGL, so pages only say which level to show. Decoration: the words next to it carry the
// meaning, and it never shows real water depth or where a flood would reach.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { detectDevice } from "../mission";
import { LEVELS, type RiskLevel } from "../risk";
import type { FloodSceneHandle } from "../scene/floodScene";

/** Still picture instead of motion: asked for by the visitor, or kinder to a slow device. */
export function useSceneMode() {
  const [mode] = useState(() => {
    const d = detectDevice();
    return { webgl: d.webgl, still: d.reducedMotion || !!d.saveData || (d.cores !== undefined && d.cores <= 2) };
  });
  return mode;
}

export function SceneCanvas({ level, moving = true, onFail }: { level: RiskLevel; moving?: boolean; onFail?: () => void }) {
  const { webgl, still } = useSceneMode();
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<FloodSceneHandle | null>(null);
  const [failed, setFailed] = useState(false);
  const latest = useRef(level);
  latest.current = level;
  const fail = useRef(onFail);
  fail.current = onFail;

  useEffect(() => {
    if (!webgl) return;
    let live = true;
    import("../scene/floodScene")
      .then(({ createFloodScene }) => {
        if (!live || !canvas.current) return;
        scene.current = createFloodScene(canvas.current, { level: LEVELS.indexOf(latest.current), still });
      })
      .catch(() => {
        if (!live) return;
        setFailed(true);
        fail.current?.();
      });
    return () => {
      live = false;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [webgl, still]);

  useEffect(() => scene.current?.setLevel(LEVELS.indexOf(level)), [level]);
  useEffect(() => scene.current?.setPlaying(moving && !still), [moving, still]);

  if (!webgl || failed) return null;
  return <canvas ref={canvas} className="scene-canvas" aria-hidden="true" />;
}

/** The top of every inner page: the river at the page's level, with the title over it. */
export function SceneBand({ level = "Low", title, lead, children, back }: {
  level?: RiskLevel;
  title: ReactNode;
  lead?: ReactNode;
  children?: ReactNode;
  back?: ReactNode;
}) {
  const { webgl, still } = useSceneMode();
  const [moving, setMoving] = useState(true);
  return (
    <header className="scene-band">
      <SceneCanvas level={level} moving={moving} />
      <div className="scene-shade" aria-hidden="true" />
      <div className="scene-band-body">
        {back && <p className="scene-back">{back}</p>}
        <h1>{title}</h1>
        {lead && <p className="scene-lead">{lead}</p>}
        {children && <div className="scene-actions">{children}</div>}
      </div>
      {webgl && !still && (
        <button type="button" className="scene-pause" onClick={() => setMoving(!moving)}>
          {moving ? "Pause motion" : "Play motion"}
        </button>
      )}
    </header>
  );
}
