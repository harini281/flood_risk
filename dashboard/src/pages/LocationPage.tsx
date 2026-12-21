import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend as ChartLegend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiError, fetchLocation, type PublicLocationDetail, telegramSignUpUrl } from "../api";
import { LevelBadge } from "../components/LevelBadge";
import { StaleNotice } from "../components/StaleNotice";
import { ErrorMessage, Loading } from "../components/States";
import { dayLabel, isRiskLevel, localTime, MEANINGS, OFFICIAL_WARNINGS, percent } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";

export function LocationPage({ id }: { id: number }) {
  const [state, reload] = useAsync(
    () =>
      fetchLocation(id).catch((err) => {
        if (err instanceof ApiError && err.status === 404) return null;
        throw err;
      }),
    [id],
  );

  return (
    <div className="page page-location">
      <p className="back">
        <a href={href.map}>← Back to the map</a>
      </p>
      {state.status === "loading" && <Loading what="this place" />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && state.data === null && (
        <div className="notice notice-error" role="alert">
          <strong>Place not found.</strong> It may have been removed. <a href={href.map}>See all places</a>.
        </div>
      )}
      {state.status === "ready" && state.data && <LocationDetail loc={state.data} />}
    </div>
  );
}

function LocationDetail({ loc }: { loc: PublicLocationDetail }) {
  return (
    <>
      <header className="location-header">
        <div>
          <h1>{loc.name}</h1>
          <p className="muted">
            River forecast point {loc.river_latitude.toFixed(3)}, {loc.river_longitude.toFixed(3)}
          </p>
        </div>
        <a className="button button-telegram" href={telegramSignUpUrl(loc.id)} target="_blank" rel="noopener noreferrer">
          Get Telegram alerts
        </a>
      </header>

      <StaleNotice computedAt={loc.computed_at} />

      <section className="card current" aria-labelledby="current-heading">
        <h2 id="current-heading">Highest risk in the next 7 days</h2>
        <div className="current-level">
          <LevelBadge level={loc.highest_level} size="large" />
          {loc.highest_level_date && <span>on {dayLabel(loc.highest_level_date)}</span>}
        </div>
        {isRiskLevel(loc.highest_level) && <p>{MEANINGS[loc.highest_level]}</p>}
        <p className="updated">
          Last updated: {loc.computed_at ? <time dateTime={loc.computed_at}>{localTime(loc.computed_at)}</time> : "not yet checked"}
        </p>
        <p className="official">{OFFICIAL_WARNINGS}.</p>
      </section>

      {loc.days.length > 0 && loc.flood_levels ? (
        <>
          <section className="card" aria-labelledby="chart-heading">
            <h2 id="chart-heading">Forecast river flow</h2>
            <p className="muted">
              The line is the average of the 50 forecasts; the shaded band holds the middle half of them. The
              dashed lines are this river point's 2, 5 and 20 year flood levels.
            </p>
            <ForecastChart loc={loc} />
          </section>
          <section className="card" aria-labelledby="days-heading">
            <h2 id="days-heading">Day by day</h2>
            <DayTable loc={loc} />
          </section>
        </>
      ) : (
        <p className="notice">There is no forecast for this place yet. It appears after the next check.</p>
      )}

      <section className="card signup" aria-labelledby="signup-heading">
        <h2 id="signup-heading">Get alerts for {loc.name}</h2>
        <p>
          Telegram opens a chat with our bot. Press <strong>Start</strong> and you are subscribed in English. You get
          a message when the risk rises, and an all clear when it is back to Low. Send <code>/stop</code> any time.
        </p>
        <a className="button button-telegram" href={telegramSignUpUrl(loc.id)} target="_blank" rel="noopener noreferrer">
          Get Telegram alerts
        </a>
      </section>
    </>
  );
}

const fmt = (n: number) => (n >= 100 || n === 0 ? Math.round(n).toLocaleString() : n.toFixed(1));

/** The next tidy axis top above `n`: 1, 2, 2.5 or 5 times a power of ten. */
export function niceCeil(n: number): number {
  if (n <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(n));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= n)!;
  return step * power;
}

function ForecastChart({ loc }: { loc: PublicLocationDetail }) {
  const levels = loc.flood_levels!;
  const data = loc.days
    .filter((d) => d.discharge)
    .map((d) => ({
      day: dayLabel(d.date),
      mean: d.discharge!.mean,
      band: [d.discharge!.p25, d.discharge!.p75] as [number, number],
    }));
  const top = niceCeil(Math.max(levels.level_20y, ...data.map((d) => d.band[1]), ...data.map((d) => d.mean)) * 1.05);
  const lines: [number, string, string][] = [
    [levels.level_2y, "2 year", "#f2c200"],
    [levels.level_5y, "5 year", "#f07c00"],
    [levels.level_20y, "20 year", "#d7191c"],
  ];

  return (
    <div className="chart" role="img" aria-label={`Forecast river flow for ${loc.name} over 7 days, against its flood levels`}>
      <ResponsiveContainer width="100%" height={320}>
        <ComposedChart data={data} margin={{ top: 10, right: 70, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e5e5e5" />
          <XAxis dataKey="day" tick={{ fontSize: 12 }} />
          <YAxis domain={[0, top]} tickCount={6} allowDecimals={false} tickFormatter={fmt} tick={{ fontSize: 12 }} width={56}
            label={{ value: "m³/s", angle: -90, position: "insideLeft", fontSize: 12 }} />
          <Tooltip
            formatter={(value, name) =>
              Array.isArray(value) ? [`${fmt(value[0])} to ${fmt(value[1])} m³/s`, name] : [`${fmt(Number(value))} m³/s`, name]
            }
          />
          <ChartLegend />
          <Area dataKey="band" name="Middle half of forecasts" stroke="none" fill="#3b7dd8" fillOpacity={0.25} isAnimationActive={false} />
          <Line dataKey="mean" name="Average forecast" stroke="#1f4e9c" strokeWidth={2.5} dot={{ r: 3 }} isAnimationActive={false} />
          {lines.map(([y, label, colour]) => (
            <ReferenceLine key={label} y={y} stroke={colour} strokeDasharray="6 4" strokeWidth={2}
              label={{ value: `${label} ${fmt(y)}`, position: "right", fontSize: 11, fill: "#333" }} />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function DayTable({ loc }: { loc: PublicLocationDetail }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Level</th>
            <th scope="col">Forecasts above the 2 year level</th>
            <th scope="col">Closest approach (% of 2 year level)</th>
          </tr>
        </thead>
        <tbody>
          {loc.days.map((d) => (
            <tr key={d.date}>
              <th scope="row">{dayLabel(d.date)}</th>
              <td><LevelBadge level={d.level} /></td>
              <td>{percent(d.p2)}</td>
              <td>{d.closest_approach_pct == null ? "–" : `${d.closest_approach_pct}%`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">
        Closest approach: the wettest of the 50 forecasts, as a share of the 2 year flood level. Information only; it
        does not set the level.
      </p>
    </div>
  );
}
