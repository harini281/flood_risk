// Past US floods, day by day, from the river model's own record. Separate from the live
// forecast: it never sends alerts, and the page always says it is a replay.
import { type ReactNode, useEffect, useState } from "react";
import { CartesianGrid, ComposedChart, Bar, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fetchReplay, fetchReplays } from "../api";
import { LevelBadge } from "../components/LevelBadge";
import { ReplayLabel } from "../components/mission/ReplayLabel";
import { SceneBand } from "../components/Scene";
import { Skeleton } from "../components/Panels";
import { ErrorMessage } from "../components/States";
import { axisTick, shortDay } from "../format";
import { type Replay, replayFrame } from "../mission";
import { useChartColours } from "../theme";
import { useAsync } from "../useAsync";
import { useUnits } from "../units";
import { isRiskLevel, vsNormalFlood } from "../risk";

const STEP_MS = 450;

const longDay = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
};

export function ReplayPage() {
  const [choices, reloadChoices] = useAsync(fetchReplays, []);
  const [id, setId] = useState<string | null>(null);
  const picked = id ?? (choices.status === "ready" ? (choices.data[0]?.id ?? null) : null);
  if (choices.status === "loading") return <div className="page page-wide"><h1>Historical replay</h1><Skeleton what="the replays" blocks={["cards", "chart"]} /></div>;
  if (choices.status === "error") return <div className="page page-wide"><h1>Historical replay</h1><ErrorMessage message={choices.error} onRetry={reloadChoices} /></div>;
  const picker = (
    <div className="replay-choices" role="group" aria-label="Choose a flood">
      {choices.data.map((c) => (
        <button key={c.id} type="button" className="chip" aria-pressed={c.id === picked} onClick={() => setId(c.id)}>
          {c.place.split(",")[0]}, {c.id.slice(-4)}
        </button>
      ))}
    </div>
  );
  return <div className="page page-wide replay-mode">{picked && <OneReplay key={picked} id={picked} picker={picker} />}</div>;
}

function OneReplay({ id, picker }: { id: string; picker: ReactNode }) {
  const [state, reload] = useAsync(() => fetchReplay(id), [id]);
  if (state.status === "ready") return <ReplayView replay={state.data} picker={picker} />;
  return (
    <>
      <SceneBand title="Historical replay" lead="A past US flood, day by day. The first visit takes a little longer while the past data loads.">{picker}</SceneBand>
      {state.status === "loading" && <Skeleton what="the replay" blocks={["cards", "chart"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
    </>
  );
}

export function ReplayView({ replay, picker }: { replay: Replay; picker?: ReactNode }) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const frame = replayFrame(replay, index);
  const u = useUnits();
  const last = replay.days.length - 1;

  useEffect(() => {
    if (!playing) return;
    if (index >= last) {
      setPlaying(false);
      return;
    }
    const t = window.setTimeout(() => setIndex((i) => i + 1), STEP_MS);
    return () => window.clearTimeout(t);
  }, [playing, index, last]);

  const day = frame.day;
  return (
    <>
      <SceneBand
        level={isRiskLevel(day.level) ? day.level : "Low"}
        title={`Historical replay: ${replay.river} at ${replay.place.split(",")[0]}`}
        lead={
          <>
            {replay.name}.
            {replay.crest && (
              <>
                {" "}
                The real river crested at <a href={replay.crest.source}>{replay.crest.feet} feet on {longDay(replay.crest.date)}</a>, says the
                National Weather Service.
              </>
            )}
          </>
        }
      >
        {picker}
      </SceneBand>
      <ReplayLabel label={replay.label} date={day.date} />

      <div className="replay-controls" role="group" aria-label="Replay timeline">
        <button type="button" className="button" onClick={() => (index >= last ? (setIndex(0), setPlaying(true)) : setPlaying((p) => !p))}>
          {playing ? "Pause" : index >= last ? "Play again" : "Play"}
        </button>
        <label className="replay-slider">
          <span className="visually-hidden">Day</span>
          <input
            type="range"
            min={0}
            max={last}
            value={index}
            onChange={(e) => {
              setPlaying(false);
              setIndex(Number(e.target.value));
            }}
            aria-valuetext={day.date}
          />
        </label>
        <span className="replay-date">{day.date}</span>
        {frame.inKnownFlood && <span className="tag">{replay.crest ? "Day of the real crest" : "Known flood days"}</span>}
      </div>

      <div className="command-grid">
        <ReplayChart replay={replay} upTo={index} />
        <aside className="command-side">
          <section className="panel" aria-live="polite">
            <h2>On {day.date}</h2>
            <p>
              <LevelBadge level={day.level} size="large" />
            </p>
            <p>
              Reconstructed flow{" "}
              <strong>{day.discharge == null ? "no data" : u.fmt.flow(day.discharge)}</strong>
              {day.pct_2y != null && <>, {vsNormalFlood(day.pct_2y)}</>}. Rain that day:{" "}
              {day.rain_mm == null ? "no data" : u.fmt.rain(day.rain_mm)}.
            </p>
            <p className="muted small">Highest level so far in the replay: {frame.highestSoFar ?? "none"}.</p>
          </section>
          <section className="panel">
            <h2>Flood levels for this river</h2>
            <p className="small">
              seen about every 2 years {u.fmt.flow(replay.flood_levels.level_2y)}, every 5 years {u.fmt.flow(replay.flood_levels.level_5y)}, every 20 years{" "}
              {u.fmt.flow(replay.flood_levels.level_20y)}, from {replay.years_used} years of the same model's history.
            </p>
          </section>
        </aside>
      </div>
      <p className="muted small">{replay.source} Each day shows what the rule would have said from that day's flow.</p>
    </>
  );
}

function ReplayChart({ replay, upTo }: { replay: Replay; upTo: number }) {
  const c = useChartColours();
  const u = useUnits();
  const rows = replay.days.map((d, i) => ({
    day: shortDay(d.date),
    flow: i <= upTo && d.discharge != null ? Math.round(u.toFlow(d.discharge)) : null,
    rain: i <= upTo && d.rain_mm != null ? Math.round(u.toRain(d.rain_mm) * 100) / 100 : null,
  }));
  const L = replay.flood_levels;
  return (
    <section className="panel" aria-label="Replay chart: reconstructed river flow and daily rain">
      <h2>River flow and rain, day by day</h2>
      <p className="muted small">
        Flow: GloFAS reanalysis (one model reconstruction, so there is no forecast spread). Rain: Open-Meteo historical
        weather. The chart fills in as the replay plays.
      </p>
      <div style={{ width: "100%", height: 320 }}>
        <ResponsiveContainer>
          <ComposedChart data={rows} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="day" stroke={c.muted} tick={{ fontSize: 11 }} interval="preserveStartEnd" minTickGap={28} />
            <YAxis yAxisId="flow" stroke={c.muted} tickFormatter={axisTick} tick={{ fontSize: 11 }} width={62} label={{ value: u.flowLabel, angle: -90, position: "insideLeft", fill: c.muted, fontSize: 11 }} />
            <YAxis yAxisId="rain" orientation="right" stroke={c.muted} tick={{ fontSize: 11 }} width={40} label={{ value: u.rainLabel, angle: 90, position: "insideRight", fill: c.muted, fontSize: 11 }} />
            <Tooltip contentStyle={{ background: "var(--card)", border: "1px solid var(--line)", color: "var(--text)" }} />
            <Bar yAxisId="rain" dataKey="rain" name={`Rain (${u.rainLabel})`} fill={c.rain} opacity={0.6} />
            <Line yAxisId="flow" dataKey="flow" name={`Flow (${u.flowLabel})`} stroke={c.flow} strokeWidth={2.5} dot={false} isAnimationActive={false} connectNulls={false} />
            {(
              [
                [L.level_2y, "Every 2 years", c.levels[0]],
                [L.level_5y, "Every 5 years", c.levels[1]],
                [L.level_20y, "Every 20 years", c.levels[2]],
              ] as const
            ).map(([v, name, colour]) => (
              <ReferenceLine key={name} yAxisId="flow" y={u.toFlow(v)} stroke={colour} strokeDasharray="6 4" label={{ value: `${name} flood level`, fill: colour, fontSize: 11, position: "insideTopLeft" }} />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
