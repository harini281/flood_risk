import { ApiError, fetchLocation, type ForecastDay, type PublicLocationDetail, telegramSignUpUrl } from "../api";
import { Hydrograph } from "../components/Hydrograph";
import { LevelBadge } from "../components/LevelBadge";
import { HourlyRain, Skeleton, SummaryCards } from "../components/Panels";
import { StaleNotice } from "../components/StaleNotice";
import { SceneBand } from "../components/Scene";
import { ErrorMessage } from "../components/States";
import { type Tab, Tabs } from "../components/Tabs";
import { WeekChart } from "../components/WeekChart";
import { useBrand } from "../brand";
import { dayLabel, extraLine, isRiskLevel, localTime, OFFICIAL_WARNINGS, percent, vsNormalFlood } from "../risk";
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
      {state.status === "loading" && <Skeleton what="this place" />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" && state.data === null && (
        <div className="notice notice-error" role="alert">
          <strong>Place not found.</strong> It may have been removed. <a href={href.home}>See all rivers</a>.
        </div>
      )}
      {state.status === "ready" && state.data && <LocationDetail loc={state.data} />}
    </div>
  );
}

function LocationDetail({ loc }: { loc: PublicLocationDetail }) {
  const { telegram_ready } = useBrand();
  const level = !loc.stale && isRiskLevel(loc.highest_level) ? loc.highest_level : null;
  return (
    <>
      <SceneBand
        level={level ?? "Low"}
        title={loc.name}
        back={<a href={href.home}>← All rivers</a>}
        lead={
          <>
            {level && <LevelBadge level={level} />} Last updated:{" "}
            {loc.computed_at ? <time dateTime={loc.computed_at}>{localTime(loc.computed_at)}</time> : "not yet checked"}
          </>
        }
      >
        {telegram_ready && (
          <a className="button button-telegram" href={telegramSignUpUrl(loc.id)} target="_blank" rel="noopener noreferrer">
            Get Telegram alerts
          </a>
        )}
        <a className="button button-secondary" href={href.report(loc.id)}>
          Download situation report (PDF)
        </a>
      </SceneBand>
      <StaleNotice computedAt={loc.computed_at} />
      <LocationBody
        name={loc.name}
        days={loc.days}
        levels={loc.flood_levels}
        series={loc.series}
        highest={loc.highest_level}
        highestDate={loc.highest_level_date}
      />
      <SafetyLine line={loc.authority_line} />
    </>
  );
}

/** The official services, and what our numbers are not. On every page that shows a forecast. */
export function SafetyLine({ line }: { line?: string | null }) {
  return (
    <p className="official-banner">
      <strong>{OFFICIAL_WARNINGS}.</strong> {extraLine(line)} These are model estimates and forecasts, not measured river levels.
    </p>
  );
}

interface BodyProps {
  name: string;
  days: ForecastDay[];
  levels: PublicLocationDetail["flood_levels"];
  series: PublicLocationDetail["series"];
  highest: string | null;
  highestDate: string | null;
  /** Extra tabs, such as the choice of river on the explore page. */
  more?: Tab[];
}

/** The week at a glance, today's numbers, then the details in tabs: shared by river and explore pages. */
export function LocationBody({ name, days, levels, series, highest, highestDate, more = [] }: BodyProps) {
  if (!days.length || !levels) {
    return <p className="notice">There is no forecast for this place yet. It appears after the next check.</p>;
  }
  const worst = days.find((d) => d.date === highestDate && d.level === highest);
  const tabs: Tab[] = [
    {
      id: "flow",
      label: "Rain and river flow",
      content: (
        <>
          {!series && <p className="notice small">Past rain and flow are not available for this check yet, so only the forecast days are shown.</p>}
          <Hydrograph name={name} series={series} days={days} levels={levels} height={320} />
        </>
      ),
    },
    ...(series ? [{ id: "hours", label: "Rain, next 48 hours", content: <HourlyRain series={series} /> }] : []),
    { id: "days", label: "Day by day", content: <DayTable days={days} /> },
    ...more,
  ];
  return (
    <>
      {worst && isRiskLevel(highest) && highest !== "Low" && <StatusCard level={highest} day={worst} />}
      <div className="river-top">
        <WeekChart days={days} levels={levels} />
        <SummaryCards series={series} days={days} levels={levels} />
      </div>
      <Tabs label={`More about ${name}`} tabs={tabs} />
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
