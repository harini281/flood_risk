import { ApiError, fetchLocation, type ForecastDay, type PublicLocationDetail, telegramSignUpUrl } from "../api";
import { Hydrograph } from "../components/Hydrograph";
import { LevelBadge } from "../components/LevelBadge";
import { HourlyRain, Skeleton, SummaryCards } from "../components/Panels";
import { StaleNotice } from "../components/StaleNotice";
import { ErrorMessage } from "../components/States";
import { dayLabel, isRiskLevel, localTime, MEANINGS, OFFICIAL_WARNINGS, percent, vsNormalFlood } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { StatusCard } from "../components/StatusCard";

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
        <a href={href.home}>← Back to the map</a>
      </p>
      {state.status === "loading" && <Skeleton what="this place" />}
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
            Following the flood model's river cell (a square about 5 km across) at {loc.river_latitude.toFixed(3)},{" "}
            {loc.river_longitude.toFixed(3)}.{" "}
            <span className="small">
              Last updated:{" "}
              {loc.computed_at ? <time dateTime={loc.computed_at}>{localTime(loc.computed_at)}</time> : "not yet checked"}
            </span>
          </p>
        </div>
        <div className="header-actions">
          <a className="button button-telegram" href={telegramSignUpUrl(loc.id)} target="_blank" rel="noopener noreferrer">
            Get Telegram alerts
          </a>
          <a className="button button-secondary" href={href.report(loc.id)}>
            Download situation report (PDF)
          </a>
        </div>
      </header>

      <p className="official-banner">
        <strong>{OFFICIAL_WARNINGS}.</strong>{loc.authority_line && <> {loc.authority_line}</>} These are model estimates and forecasts, not measured river levels.
      </p>
      <StaleNotice computedAt={loc.computed_at} />
      <p className="glossary">
        A <strong>normal flood</strong> is one the river reaches about every 2 years; above it, rivers often leave their
        banks. Floods seen about every 5 and 20 years are rarer and larger.
      </p>

      <LocationBody
        name={loc.name}
        days={loc.days}
        levels={loc.flood_levels}
        series={loc.series}
        highest={loc.highest_level}
        highestDate={loc.highest_level_date}
      />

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

interface BodyProps {
  name: string;
  days: ForecastDay[];
  levels: PublicLocationDetail["flood_levels"];
  series: PublicLocationDetail["series"];
  highest: string | null;
  highestDate: string | null;
}

/** Cards, hydrograph, 48 hour rain and the day table: shared by place and explore pages. */
export function LocationBody({ name, days, levels, series, highest, highestDate }: BodyProps) {
  if (!days.length || !levels) {
    return <p className="notice">There is no forecast for this place yet. It appears after the next check.</p>;
  }
  const worst = days.find((d) => d.date === highestDate && d.level === highest);
  return (
    <>
      {worst && isRiskLevel(highest) && highest !== "Low" && <StatusCard level={highest} day={worst} />}
      <SummaryCards series={series} days={days} levels={levels} />
      {isRiskLevel(highest) && (
        <p className="level-meaning">
          <LevelBadge level={highest} /> {highestDate && <>on {dayLabel(highestDate)}: </>}
          {MEANINGS[highest]}
        </p>
      )}

      <section className="card" aria-labelledby="hydro-heading">
        <h2 id="hydro-heading">Rain and river flow</h2>
        {!series && (
          <p className="notice small">
            Past rain and flow are not available for this check yet, so only the forecast days are shown.
          </p>
        )}
        <Hydrograph name={name} series={series} days={days} levels={levels} />
      </section>

      {series && (
        <section className="card" aria-labelledby="hourly-heading">
          <h2 id="hourly-heading">Rain in the next 48 hours</h2>
          <HourlyRain series={series} />
        </section>
      )}

      <section className="card" aria-labelledby="days-heading">
        <h2 id="days-heading">Day by day</h2>
        <DayTable days={days} />
      </section>
    </>
  );
}

function DayTable({ days }: { days: ForecastDay[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Level</th>
            <th scope="col">Forecasts above a normal flood</th>
            <th scope="col">Wettest forecast</th>
          </tr>
        </thead>
        <tbody>
          {days.map((d) => (
            <tr key={d.date}>
              <th scope="row">{dayLabel(d.date)}</th>
              <td><LevelBadge level={d.level} /></td>
              <td>{percent(d.p2)}</td>
              <td>{d.closest_approach_pct == null ? "–" : vsNormalFlood(d.closest_approach_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">
        Wettest forecast: the highest of the 50 forecast runs, compared with a normal flood (one seen about every 2 years). One wet run alone
        does not raise the level; the level counts how many runs pass it.
      </p>
    </div>
  );
}
