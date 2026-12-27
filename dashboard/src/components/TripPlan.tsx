// What a planner trip shows: the same for its owner, a share link and the PDF report.
import { useEffect } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { AlertLevel, Crossing, PlanView, TravelMode, Traveler } from "../account";
import { COLOURS, dayLabel, isRiskLevel, LEVELS, PLAIN, SYMBOLS } from "../risk";
import { LevelBadge } from "./LevelBadge";
import { useMapColours } from "../theme";

export const MODE_LABELS: Record<TravelMode, string> = {
  car: "Car",
  bus_train: "Bus or train",
  walking: "Walking or hiking",
  bike: "Bike",
};

export const TRAVELER_LABELS: Record<Traveler, string> = {
  adults: "Adults",
  children: "Children",
  older: "Older people",
  pets: "Pets",
};

export const ALERT_LEVEL_LABELS: Record<AlertLevel, string> = {
  Watch: "Watch or higher",
  Warning: "Warning or higher",
  Severe: "Severe only",
};

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const RANK: Record<string, number> = { Low: 0, Watch: 1, Warning: 2, Severe: 3 };

/** The highest level a crossing has over the trip's forecast days, or null. */
export function crossingWorst(c: Crossing): string | null {
  let worst: string | null = null;
  for (const level of Object.values(c.days)) {
    if (level && isRiskLevel(level) && (worst === null || RANK[level] > RANK[worst])) worst = level;
  }
  return worst;
}

function worstCrossingOn(view: PlanView, date: string, level: string): Crossing | undefined {
  return view.plan.crossings.find((c) => c.days[date] === level);
}

/** "2 rivers on your route were not checked and 1 failed to load", or null if none. */
export function missingRivers(view: PlanView): string | null {
  const unchecked = view.plan.unchecked_count ?? 0;
  const failed = view.plan.failed_count ?? 0;
  const parts: string[] = [];
  if (unchecked) parts.push(`${unchecked} more river${unchecked === 1 ? "" : "s"} on your route ${unchecked === 1 ? "was" : "were"} not checked (we check the ${view.plan.crossings.length} largest)`);
  if (failed) parts.push(`${failed} river${failed === 1 ? "" : "s"} failed to load`);
  return parts.length ? `${parts.join(", and ")}.` : null;
}

export function TripBanner({ view }: { view: PlanView }) {
  const { plan } = view;
  const threshold = view.alert_level;
  if (plan.error)
    return (
      <div className="notice notice-error trip-banner" role="alert">
        {plan.error}
      </div>
    );
  if (plan.crossings.length === 0)
    return (
      <div className="notice trip-banner" role="status">
        <strong>No river on this route carries enough water to check</strong> (we look for rivers with 5 m³/s or more
        near the line between your stops).
      </div>
    );
  const missing = missingRivers(view);
  if (missing && plan.forecast_days.length > 0 && !plan.worst)
    return (
      <div className="notice notice-important trip-banner trip-banner-incomplete" role="status">
        <LevelBadge level={null} size="large" />
        <div>
          <p className="trip-banner-title">We could not check every river on your route</p>
          <p>
            The rivers we checked look normal, but {missing.charAt(0).toLowerCase()}
            {missing.slice(1)} So we can't say your route is Low. {view.official_line.replace(/\.$/, "")}.
          </p>
        </div>
      </div>
    );
  if (!plan.worst)
    return (
      <div className="notice trip-banner" role="status">
        <strong>Your trip is more than 7 days away, so there is no forecast yet.</strong> Below is how often these rivers
        flooded in this month in past years. Check again within 7 days of your trip.
      </div>
    );
  const level = plan.worst.level;
  const where = worstCrossingOn(view, plan.worst.date, level);
  const loud = level === "Warning" || level === "Severe";
  return (
    <div className={`trip-banner trip-banner-${level.toLowerCase()} ${loud ? "trip-banner-loud" : ""}`} role="status">
      <LevelBadge level={level} size="large" />
      <div>
        <p className="trip-banner-title">
          {level === "Low" ? "Highest level on this trip: Low" : `Highest level on this trip: ${level}, on ${dayLabel(plan.worst.date)}`}
        </p>
        <p>
          {level === "Low" ? "All rivers on your route look normal for these days." : `${level}: ${PLAIN[level as keyof typeof PLAIN]}.`}
          {where && level !== "Low" && ` At ${where.name.charAt(0).toLowerCase()}${where.name.slice(1)}.`}
          {threshold && level !== "Low" && RANK[level] < RANK[threshold] && ` Below the level you asked to be warned at (${threshold}).`}
        </p>
        {missing && <p className="trip-banner-missing">At least {level}: {missing}</p>}
      </div>
    </div>
  );
}

export function BestDay({ view }: { view: PlanView }) {
  const best = view.plan.best_day;
  if (!best && view.plan.complete === false && view.plan.forecast_days.length > 1)
    return (
      <section className="card best-day" aria-labelledby="best-day-heading">
        <h2 id="best-day-heading">Best day to travel</h2>
        <p>We can't pick a best day, because not every river on your route could be checked.</p>
      </section>
    );
  if (!best) return null;
  const allSame = new Set(Object.values(view.plan.day_levels ?? {}).filter(Boolean)).size <= 1;
  return (
    <section className="card best-day" aria-labelledby="best-day-heading">
      <h2 id="best-day-heading">Best day to travel</h2>
      <p>
        <strong>{dayLabel(best.date)}</strong> <LevelBadge level={best.level} />
        {allSame ? " Every day in the forecast has the same level, so any day works as well as another." : " This day has the lowest flood risk on your route."}
      </p>
    </section>
  );
}

function FitRoute({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 0) map.fitBounds(points, { padding: [30, 30], maxZoom: 10 });
  }, [map, points]);
  return null;
}

export function RouteMap({ view }: { view: PlanView }) {
  const mc = useMapColours();
  const route = view.plan.route;
  if (!route) return null;
  return (
    <figure className="route-map">
      <MapContainer center={route.points[0]} zoom={8} className="map map-trip" aria-label="Map of your route with the rivers it crosses">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitRoute points={route.points} />
        <Polyline
          positions={route.points}
          pathOptions={{ color: mc.route, weight: 3, dashArray: route.source === "road" ? undefined : "8 6" }}
        />
        {view.places.map((p, i) => (
          <CircleMarker key={`p${i}`} center={[p.lat, p.lon]} radius={6} pathOptions={{ color: mc.pointLine, weight: 2, fillColor: mc.pointFill, fillOpacity: 1 }}>
            <Tooltip permanent direction="top" offset={[0, -6]} className="marker-label">
              {p.name}
            </Tooltip>
          </CircleMarker>
        ))}
        {view.plan.crossings.map((c) => {
          const worst = crossingWorst(c);
          const key = worst && isRiskLevel(worst) ? worst : "unknown";
          return (
            <CircleMarker
              key={`${c.river_lat},${c.river_lon}`}
              center={[c.river_lat, c.river_lon]}
              radius={10}
              pathOptions={{ color: mc.pointLine, weight: 2, fillColor: COLOURS[key], fillOpacity: 0.95 }}
            >
              {/* Labels stay on only for rivers above Low, so crowded routes stay readable; the rest show on hover. */}
              <Tooltip permanent={key !== "Low" && key !== "unknown"} direction="right" offset={[10, 0]} className="marker-label">
                {SYMBOLS[key]} km {c.km}: {worst ?? (c.history ? "history only" : "no forecast")}
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
      <figcaption className="hint">
        <strong>{route.label}</strong>
        {route.note && <> {route.note}</>} {Math.round(route.length_km)} km. Coloured circles are the rivers it crosses,
        each with its worst level (labels show for rivers above Low; tap or hover a circle for the others); white circles
        are your stops.
        {route.attribution && (
          <span className="route-attribution">
            {" "}
            Route ©{" "}
            <a href="https://openrouteservice.org/">openrouteservice.org</a> by HeiGIT. Map data ©{" "}
            <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors.
          </span>
        )}
      </figcaption>
    </figure>
  );
}

export function RiversTable({ view }: { view: PlanView }) {
  const { crossings, forecast_days: days } = view.plan;
  if (crossings.length === 0 || days.length === 0) return null;
  return (
    <section aria-labelledby="rivers-heading">
      <h2 id="rivers-heading">Rivers on your route</h2>
      <p className="hint">One cell per day of your trip within the 7 day forecast. Every level is shown as a word and a symbol.</p>
      <div className="table-scroll" role="region" aria-label="Rivers on your route, by day" tabIndex={0}>
        <table className="rivers-table">
          <thead>
            <tr>
              <th scope="col">River</th>
              {days.map((d) => (
                <th scope="col" key={d}>
                  {dayLabel(d)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {crossings.map((c) => (
              <tr key={`${c.river_lat},${c.river_lon}`}>
                <th scope="row">
                  {c.name}
                  <span className="muted"> · about {Math.round(c.mean_discharge_m3s)} m³/s lately</span>
                </th>
                {c.error ? (
                  <td colSpan={days.length}>{c.error}</td>
                ) : (
                  days.map((d) => (
                    <td key={d}>
                      <LevelBadge level={c.days[d] ?? null} />
                    </td>
                  ))
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {missingRivers(view) && (
        <p className="notice notice-important" role="note">
          {missingRivers(view)}
        </p>
      )}
    </section>
  );
}

export function RiverHistory({ view }: { view: PlanView }) {
  const { plan } = view;
  if (!plan.history_title) return null;
  const rows = plan.crossings.filter((c) => c.history && c.history.length > 0);
  return (
    <section aria-labelledby="history-heading" className="card history-card">
      <h2 id="history-heading">{plan.history_title}</h2>
      <p className="history-label">
        <strong>History, not a forecast.</strong> {plan.days_beyond_forecast} day{plan.days_beyond_forecast === 1 ? " is" : "s are"}{" "}
        more than 7 days away. {plan.history_note}
      </p>
      {rows.length === 0 ? (
        <p>No history is available for these rivers.</p>
      ) : (
        <ul className="history-list">
          {rows.flatMap((c) =>
            (c.history ?? []).map((h) => (
              <li key={`${c.km}-${h.month}`}>
                <strong>{c.name}</strong>, {MONTHS[h.month - 1]}:{" "}
                {h.years_with_data === 0
                  ? "no history for this month."
                  : `passed its normal flood level in ${h.years_above_2y} of ${h.years_with_data} years (${h.first_year} to ${h.last_year}).`}
              </li>
            )),
          )}
        </ul>
      )}
    </section>
  );
}

export function TripChecklist({ view }: { view: PlanView }) {
  const { checklist } = view;
  return (
    <section aria-labelledby="checklist-heading" className="card checklist-card">
      <h2 id="checklist-heading">What to prepare</h2>
      {checklist.label && <p className="draft-label">{checklist.label}</p>}
      <p className="hint">
        For {MODE_LABELS[view.travel_mode ?? "car"].toLowerCase()} travel
        {view.travelers.length > 0 && <>, with {view.travelers.map((t) => TRAVELER_LABELS[t].toLowerCase()).join(", ")}</>}, at{" "}
        {checklist.level} level.
      </p>
      {checklist.sections.map((s) => (
        <div key={s.title}>
          <h3>{s.title}</h3>
          <ul>
            {s.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

export function TripFacts({ view }: { view: PlanView }) {
  return (
    <dl className="trip-facts">
      <div>
        <dt>Route</dt>
        <dd>{view.places.map((p) => p.name).join(" → ")}</dd>
      </div>
      <div>
        <dt>Dates</dt>
        <dd>
          {view.regular
            ? "Regular trip: always the next 7 days"
            : view.start && view.end && `${dayLabel(view.start)} to ${dayLabel(view.end)}`}
        </dd>
      </div>
      {view.travel_mode && (
        <div>
          <dt>Travelling by</dt>
          <dd>{MODE_LABELS[view.travel_mode]}</dd>
        </div>
      )}
      {view.travelers.length > 0 && (
        <div>
          <dt>Who is going</dt>
          <dd>{view.travelers.map((t) => TRAVELER_LABELS[t]).join(", ")}</dd>
        </div>
      )}
      {view.alert_level && (
        <div>
          <dt>Warn me at</dt>
          <dd>{ALERT_LEVEL_LABELS[view.alert_level]}</dd>
        </div>
      )}
    </dl>
  );
}

export function OfficialLine({ view }: { view: PlanView }) {
  return (
    <div className="notice notice-important official">
      <strong>{view.official_line}</strong>
      {view.authority_line && <> {view.authority_line}</>} This is not an official warning. These are model forecasts and estimates.
    </div>
  );
}

/** Everything about the trip's rivers, in reading order. */
export function PlanResults({ view, map = true }: { view: PlanView; map?: boolean }) {
  return (
    <>
      <TripBanner view={view} />
      <BestDay view={view} />
      {map && <RouteMap view={view} />}
      <RiversTable view={view} />
      <RiverHistory view={view} />
      <TripChecklist view={view} />
    </>
  );
}

export const LEVEL_CHOICES = LEVELS.filter((l) => l !== "Low") as AlertLevel[];
