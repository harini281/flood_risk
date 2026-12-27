// The top of the home page: a 3D river that rises to the highest level forecast right now.
// People can also try each level, or play the rise from Low to Severe. It illustrates the
// levels only; it never shows real water depth or where a flood would reach.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { detectDevice } from "../mission";
import { LEVELS, SYMBOLS, type RiskLevel } from "../risk";
import type { FloodSceneHandle } from "../scene/floodScene";

const STORY: Record<RiskLevel, { title: string; text: string }> = {
  Low: { title: "The river is in its channel", text: "Nothing to do." },
  Elevated: { title: "The river may fill to its banks", text: "Keep an eye on it. Some forecasts pass a flood seen about every 2 years." },
  High: { title: "The river may leave its banks", text: "Get ready. A flood seen about every 5 years is possible." },
  Severe: { title: "A rare, large flood is possible", text: "Act now. Stay away from the river and follow official warnings." },
};
const STEP_MS = 5200;

export function FloodHero({ current, ready, children }: { current: RiskLevel | null; ready: boolean; children: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<FloodSceneHandle | null>(null);
  const [facts] = useState(detectDevice);
  // Slow devices and data savers get the still picture too; it changes with each level.
  const still = facts.reducedMotion || !!facts.saveData || (facts.cores !== undefined && facts.cores <= 2);
  const [shown, setShown] = useState<RiskLevel>("Low");
  const [touring, setTouring] = useState(false);
  const [moving, setMoving] = useState(!still);
  const [has3d, setHas3d] = useState(facts.webgl);
  const touched = useRef(false);
  const latest = useRef<RiskLevel>("Low");
  latest.current = shown;

  useEffect(() => {
    if (!facts.webgl) return;
    let live = true;
    import("../scene/floodScene")
      .then(({ createFloodScene }) => {
        if (!live || !canvas.current) return;
        scene.current = createFloodScene(canvas.current, { level: LEVELS.indexOf(latest.current), still });
      })
      .catch(() => live && setHas3d(false));
    return () => {
      live = false;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [facts.webgl, still]);

  // Once the forecasts are in, the river rises from Low to the highest level forecast now.
  useEffect(() => {
    if (ready && current && !touched.current) setShown(current);
  }, [ready, current]);

  useEffect(() => scene.current?.setLevel(LEVELS.indexOf(shown)), [shown]);
  useEffect(() => scene.current?.setPlaying(moving), [moving]);

  useEffect(() => {
    if (!touring) return;
    const at = LEVELS.indexOf(shown);
    if (at === LEVELS.length - 1) {
      setTouring(false);
      return;
    }
    const timer = window.setTimeout(() => setShown(LEVELS[at + 1]), STEP_MS);
    return () => window.clearTimeout(timer);
  }, [touring, shown]);

  const choose = (level: RiskLevel) => {
    touched.current = true;
    setTouring(false);
    setShown(level);
  };
  const tour = () => {
    touched.current = true;
    setMoving(!still);
    setShown("Low");
    setTouring(true);
  };
  const isNow = ready && current === shown;

  return (
    <section className={`flood-hero flood-hero-${shown.toLowerCase()}`} aria-label="Flood risk now, with a river that shows each level">
      {has3d && <canvas ref={canvas} className="flood-hero-canvas" aria-hidden="true" />}
      <div className="flood-hero-shade" aria-hidden="true" />
      <div className="flood-hero-body">
        <div className="flood-hero-words">{children}</div>
        <div className="flood-hero-panel">
          <div className="flood-hero-story" aria-live={touring ? "off" : "polite"}>
            <p className="flood-hero-now">{isNow ? "Highest level forecast now" : "What this level means"}</p>
            <p className="flood-hero-title">
              <span aria-hidden="true">{SYMBOLS[shown]} </span>
              {shown}: {STORY[shown].title}
            </p>
            <p>{STORY[shown].text}</p>
          </div>
          <div className="flood-hero-levels" role="group" aria-label="Show the river at each level">
            {LEVELS.map((l) => (
              <button key={l} type="button" className={`flood-hero-level is-${l.toLowerCase()}`} aria-pressed={shown === l} onClick={() => choose(l)}>
                <span aria-hidden="true">{SYMBOLS[l]} </span>
                {l}
              </button>
            ))}
          </div>
          <div className="flood-hero-tools">
            <button type="button" onClick={tour}>
              Watch the river rise
            </button>
            {has3d && !still && (
              <button type="button" onClick={() => { setMoving(!moving); setTouring(false); }}>
                {moving ? "Pause motion" : "Play motion"}
              </button>
            )}
          </div>
          <p className="flood-hero-note">An illustration of the levels, not a map of real water.</p>
        </div>
      </div>
    </section>
  );
}
