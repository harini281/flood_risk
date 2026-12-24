import {
  Area,
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { FloodLevels, ForecastDay, Series } from "../api";
import { axisTick, niceCeil, shortDay, tidy } from "../format";
import { buildHydroRows, type HydroRow } from "../hydro";
import { COLOURS, dayLabel, SYMBOLS } from "../risk";
import { useChartColours } from "../theme";
import { useUnits, type Units } from "../units";

interface Props {
  name: string;
  series: Series | null;
  days: ForecastDay[];
  levels: FloodLevels;
  /** Fixed size for tests; the page uses the container's width. */
  width?: number;
  height?: number;
}

/**
 * The hydrograph: 30 days of model estimates and 7 forecast days on one date axis.
 * Rain hangs down from the top as bars (right axis, mm); river flow is the line below
 * (left axis, m³/s), dashed where it is a forecast, with the middle half of the 50
 * forecasts as a band. Forecast days are shaded by their risk level, with the word too.
 */
export function Hydrograph({ name, series, days, levels: siLevels, width, height = 380 }: Props) {
  const c = useChartColours();
  const u = useUnits();
  // Data stays in m³/s and mm; the chart plots it in the chosen units.
  const rows = buildHydroRows(series, days, siLevels).map((r) => inUnits(r, u));
  const levels = { level_2y: u.toFlow(siLevels.level_2y), level_5y: u.toFlow(siLevels.level_5y), level_20y: u.toFlow(siLevels.level_20y) };
  const today = rows.find((r) => r.forecast)?.date;
  const flows = rows.flatMap((r) => [r.flow, r.forecastFlow, r.band?.[1] ?? null]).filter((v): v is number => v !== null);
  // Room above the 20 year line, and above the rain that hangs from the top.
  const flowTop = niceCeil(Math.max(levels.level_20y, ...flows) * 1.6);
  const maxRain = Math.max(0, ...rows.map((r) => r.rain ?? 0));
  const rainTop = niceCeil(Math.max(maxRain, u.toRain(10)) * 2.6);
  const levelLines: [number, string][] = [
    [levels.level_2y, "Flood seen about every 2 years"],
    [levels.level_5y, "Every 5 years"],
    [levels.level_20y, "Every 20 years"],
  ];

  const chart = (
    <ComposedChart data={rows} margin={{ top: 24, right: 8, bottom: 4, left: 4 }} width={width} height={width ? height : undefined}>
      <CartesianGrid stroke={c.grid} vertical={false} />
      {rows.filter((r) => r.forecast && r.level).map((r) => (
        <ReferenceArea
          key={`shade-${r.date}`}
          yAxisId="flow"
          x1={r.date}
          x2={r.date}
          fill={COLOURS[r.level!]}
          fillOpacity={0.16}
          ifOverflow="hidden"
          label={{ value: `${SYMBOLS[r.level!]} ${r.level}`, position: "center", angle: -90, fontSize: 11, fontWeight: 600, fill: c.text }}
          className="hydro-shade"
        />
      ))}
      <XAxis
        dataKey="date"
        tickFormatter={shortDay}
        interval={4}
        tick={{ fontSize: 11, fill: c.muted }}
        stroke={c.grid}
      />
      <YAxis
        yAxisId="flow"
        domain={[0, flowTop]}
        tickFormatter={axisTick}
        tick={{ fontSize: 11, fill: c.muted }}
        width={58}
        stroke={c.grid}
        label={{ value: `River flow (${u.flowLabel})`, angle: -90, position: "insideLeft", offset: 6, fontSize: 11, fill: c.text, style: { textAnchor: "middle" } }}
      />
      <YAxis
        yAxisId="rain"
        orientation="right"
        reversed
        domain={[0, rainTop]}
        tickFormatter={axisTick}
        tick={{ fontSize: 11, fill: c.muted }}
        width={50}
        stroke={c.grid}
        label={{ value: `Rain (${u.rainLabel} per day)`, angle: 90, position: "insideRight", offset: 6, fontSize: 11, fill: c.text, style: { textAnchor: "middle" } }}
      />
      <Bar yAxisId="rain" dataKey="rain" name="Rain" isAnimationActive={false} className="hydro-rain">
        {rows.map((r) => (
          <Cell key={r.date} fill={c.rain} fillOpacity={r.forecast ? 0.45 : 0.85} stroke={r.forecast ? c.rain : "none"} strokeDasharray={r.forecast ? "3 2" : undefined} />
        ))}
      </Bar>
      <Area yAxisId="flow" dataKey="band" name="Middle half of forecasts" stroke="none" fill={c.band} fillOpacity={0.22} isAnimationActive={false} connectNulls={false} />
      <Line yAxisId="flow" dataKey="flow" name="River flow (model estimate)" stroke={c.flow} strokeWidth={2.5} dot={false} isAnimationActive={false} connectNulls className="hydro-flow" />
      <Line yAxisId="flow" dataKey="forecastFlow" name="River flow forecast" stroke={c.flow} strokeWidth={2.5} strokeDasharray="7 5" dot={{ r: 2.5 }} isAnimationActive={false} connectNulls className="hydro-forecast" />
      {levelLines.map(([y, label], i) => (
        <ReferenceLine
          key={label}
          yAxisId="flow"
          y={y}
          stroke={c.levels[i]}
          strokeDasharray="5 4"
          strokeWidth={1.6}
          ifOverflow="extendDomain"
          label={{ value: `${label} ${tidy(y)}`, position: "insideTopLeft", fontSize: 10, fill: c.text }}
          className="hydro-level"
        />
      ))}
      {today && (
        <ReferenceLine
          yAxisId="flow"
          x={today}
          stroke={c.today}
          strokeWidth={1.5}
          label={{ value: "Today", position: "top", fontSize: 11, fontWeight: 700, fill: c.text }}
          className="hydro-today"
        />
      )}
      <Tooltip content={<HydroTooltip levels={levels} timezone={series?.timezone} units={u} />} />
    </ComposedChart>
  );

  return (
    <figure className="hydro" aria-label={`Hydrograph for ${name}: rain and river flow from 30 days ago to 7 days ahead`}>
      <div className="hydro-scroll">
        <div className="hydro-inner">
          {width ? chart : (
            <ResponsiveContainer width="100%" height={height}>
              {chart}
            </ResponsiveContainer>
          )}
        </div>
      </div>
      <ul className="hydro-key" aria-label="Chart key">
        <li><span className="key-line" style={{ borderColor: c.flow }} /> River flow, model estimate (GloFAS, not a gauge)</li>
        <li><span className="key-line key-dashed" style={{ borderColor: c.flow }} /> River flow forecast, average of 50 runs</li>
        <li><span className="key-band" style={{ background: c.band }} /> Middle half of the forecasts</li>
        <li><span className="key-bar" style={{ background: c.rain }} /> Rain per day, hanging from the top (forecast bars paler)</li>
        <li><span className="key-line key-dashed" style={{ borderColor: c.levels[2] }} /> Floods seen about every 2, 5 and 20 years</li>
      </ul>
      <figcaption className="muted small">
        How to read it: rain falls from the top, and the river line below shows how the flow responds, often a few
        days later. Left of <strong>Today</strong> are model estimates of the past; right of it are forecasts, with
        each day shaded by its risk level. When the line nears a dashed flood level, flooding becomes more likely.
      </figcaption>
    </figure>
  );
}

interface TooltipProps {
  active?: boolean;
  payload?: { payload: HydroRow }[];
  levels: FloodLevels;
  timezone?: string;
  units: Units;
}

/** A chart row with flow and rain in the chosen units; the percentage stays as it is. */
function inUnits(r: HydroRow, u: Units): HydroRow {
  const f = (v: number | null) => (v === null ? null : u.toFlow(v));
  return {
    ...r,
    rain: r.rain === null ? null : u.toRain(r.rain),
    flow: f(r.flow),
    forecastFlow: f(r.forecastFlow),
    band: r.band ? [u.toFlow(r.band[0]), u.toFlow(r.band[1])] : r.band,
  };
}

function HydroTooltip({ active, payload, timezone, units }: TooltipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  const flow = row.forecast ? row.forecastFlow : row.flow;
  return (
    <div className="chart-tooltip">
      <p className="tooltip-title">
        {dayLabel(row.date)} {row.forecast ? "(forecast)" : "(model estimate)"}
      </p>
      {timezone && <p className="muted small">A day in {timezone} time</p>}
      <dl>
        <dt>Rain</dt>
        <dd>{row.rain === null ? "no data" : units.showRain(row.rain)}</dd>
        <dt>River flow</dt>
        <dd>
          {flow === null ? "no data" : units.showFlow(flow)}
          {row.band && ` (middle half ${tidy(row.band[0])} to ${tidy(row.band[1])})`}
        </dd>
        <dt>Compared with a normal flood</dt>
        <dd>{row.pct2 === null ? "–" : `${row.pct2}%`}</dd>
        {row.level && (
          <>
            <dt>Risk</dt>
            <dd>
              {SYMBOLS[row.level]} {row.level}
            </dd>
          </>
        )}
      </dl>
    </div>
  );
}
