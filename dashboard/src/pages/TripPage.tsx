import { type FormEvent, useEffect, useState } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import {
  addStop,
  deleteStop,
  deleteTrip,
  getTrip,
  getTripOutlook,
  type Place,
  searchPlaces,
  type StopOutlook,
  type TripOutlook,
  updateStop,
  updateTrip,
} from "../account";
import { LevelBadge } from "../components/LevelBadge";
import { RequireSignIn } from "../components/RequireSignIn";
import { ErrorMessage, Loading } from "../components/States";
import { worstLevel, COLOURS, dayLabel, isRiskLevel, percent, vsNormalFlood } from "../risk";
import { SceneBand } from "../components/Scene";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { TripPlanPage } from "./TripPlanPage";
import { Flow, Rain } from "../units";
import { useMapColours } from "../theme";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

function isoDay(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function TripPage({ id }: { id: number }) {
  return <RequireSignIn>{() => <TripByVersion id={id} />}</RequireSignIn>;
}

/** Planner trips (version 2) get the route page; older stop-by-stop trips keep this page. */
function TripByVersion({ id }: { id: number }) {
  const [state, reload] = useAsync(() => getTrip(id), [id]);
  if (state.status === "loading") return <Loading what="your trip" />;
  if (state.status === "error")
    return (
      <div className="page">
        <ErrorMessage message={state.error} onRetry={reload} />
        <p>
          <a href={href.trips}>Back to my trips</a>
        </p>
      </div>
    );
  return state.data.version === 2 ? <TripPlanPage id={id} /> : <Trip id={id} />;
}

function Trip({ id }: { id: number }) {
  const [state, reload] = useAsync(() => getTripOutlook(id), [id]);
  const [picked, setPicked] = useState<{ lat: number; lon: number } | null>(null);

  if (state.status === "loading") return <Loading what="your trip" />;
  if (state.status === "error")
    return (
      <div className="page">
        <ErrorMessage message={state.error} onRetry={reload} />
        <p>
          <a href={href.trips}>Back to my trips</a>
        </p>
      </div>
    );
  const data = state.data;
  return (
    <div className="page page-trip">
      <SceneBand level={worstLevel([data.summary.highest?.level])} title={data.trip.name} back={<a href={href.trips}>← My trips</a>} />
      <div className="notice notice-important official">
        <strong>{data.official_line}</strong>
        {data.authority_line && <> {data.authority_line}</>} This planner is a research prototype and does not replace official
        warnings.
      </div>
      <Summary data={data} />
      <div className="trip-layout">
        <TripMap stops={data.stops} onPick={setPicked} picked={picked} />
        <AddStop tripId={id} picked={picked} lastLeave={data.trip.end} full={data.stops.length >= 10} onAdded={() => { setPicked(null); reload(); }} />
      </div>
      <h2>Stops</h2>
      {data.stops.length === 0 && <p>No stops yet. Search for a place or click the map to add one.</p>}
      <ol className="stop-list">
        {data.stops.map((stop) => (
          <StopCard key={stop.id} tripId={id} stop={stop} onChange={reload} />
        ))}
      </ol>
      <Prepare data={data} />
      <TripSettings data={data} onChange={reload} />
    </div>
  );
}

function Summary({ data }: { data: TripOutlook }) {
  const { highest, stops_beyond_forecast, stops_with_errors } = data.summary;
  return (
    <section className="card trip-summary" aria-labelledby="summary-heading">
      <h2 id="summary-heading">Trip summary</h2>
      {highest ? (
        <p className="current-level">
          Highest flood risk in the next 7 days: <LevelBadge level={highest.level} size="large" /> at{" "}
          <strong>{highest.stop_name}</strong> on <strong>{`${dayLabel(highest.date)}.`}</strong>
        </p>
      ) : (
        <p>None of your stops is in the next 7 days, so there is no forecast yet.</p>
      )}
      {stops_beyond_forecast > 0 && (
        <p className="muted">
          {stops_beyond_forecast} stop{stops_beyond_forecast === 1 ? " is" : "s are"} more than 7 days away: shown as
          history, not a forecast.
        </p>
      )}
      {stops_with_errors > 0 && <p className="muted">{stops_with_errors} stop(s) could not be checked just now.</p>}
    </section>
  );
}

function FitStops({ stops }: { stops: StopOutlook[] }) {
  const map = useMap();
  const key = stops.map((s) => `${s.lat},${s.lon}`).join(";");
  useEffect(() => {
    if (stops.length === 1) map.setView([stops[0].lat, stops[0].lon], 9);
    else if (stops.length > 1) map.fitBounds(stops.map((s) => [s.lat, s.lon] as [number, number]), { padding: [40, 40] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, map]);
  return null;
}

function ClickToPick({ onPick }: { onPick: (p: { lat: number; lon: number }) => void }) {
  useMapEvents({ click: (e) => onPick({ lat: Number(e.latlng.lat.toFixed(4)), lon: Number(e.latlng.lng.toFixed(4)) }) });
  return null;
}

function TripMap({
  stops,
  picked,
  onPick,
}: {
  stops: StopOutlook[];
  picked: { lat: number; lon: number } | null;
  onPick: (p: { lat: number; lon: number }) => void;
}) {
  const mc = useMapColours();
  return (
    <MapContainer center={[7.8, 80.7]} zoom={7} className="map map-trip" aria-label="Map of your stops; click to pick a place">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitStops stops={stops} />
      <ClickToPick onPick={onPick} />
      {stops.length > 1 && <Polyline positions={stops.map((s) => [s.lat, s.lon] as [number, number])} pathOptions={{ color: mc.route, weight: 2, dashArray: "6 6" }} />}
      {stops.map((s, i) => {
        const level = s.highest && isRiskLevel(s.highest.level) ? s.highest.level : "unknown";
        return (
          <CircleMarker key={s.id} center={[s.lat, s.lon]} radius={10} pathOptions={{ color: mc.pointLine, weight: 2, fillColor: COLOURS[level], fillOpacity: 0.95 }}>
            <Tooltip permanent direction="right" offset={[10, 0]} className="marker-label">
              {i + 1}. {s.name}
              {s.highest ? `: ${s.highest.level}` : s.mode === "history" ? ": history only" : ""}
            </Tooltip>
          </CircleMarker>
        );
      })}
      {picked && (
        <CircleMarker center={[picked.lat, picked.lon]} radius={8} pathOptions={{ color: mc.route, weight: 3, fillOpacity: 0 }}>
          <Tooltip permanent direction="top">New stop</Tooltip>
        </CircleMarker>
      )}
    </MapContainer>
  );
}

function placeLabel(p: Place): string {
  return [p.name, p.subregion, p.region, p.country].filter(Boolean).join(", ");
}

function AddStop({
  tripId,
  picked,
  lastLeave,
  full,
  onAdded,
}: {
  tripId: number;
  picked: { lat: number; lon: number } | null;
  lastLeave: string | null;
  full: boolean;
  onAdded: () => void;
}) {
  const today = isoDay(new Date());
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[] | null>(null);
  const [place, setPlace] = useState<Place | null>(null);
  const [arrive, setArrive] = useState(lastLeave && lastLeave > today ? lastLeave : today);
  const [leave, setLeave] = useState(lastLeave && lastLeave > today ? lastLeave : today);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (picked) {
      setPlace({ name: `Point ${picked.lat}, ${picked.lon}`, region: null, subregion: null, country: null, country_code: null, ...picked });
      setResults(null);
    }
  }, [picked]);

  async function search(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      setResults(await searchPlaces(query.trim()));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!place) return;
    setError(null);
    setBusy(true);
    try {
      await addStop(tripId, {
        name: place.name,
        region: place.region,
        country: place.country,
        country_code: place.country_code,
        lat: place.lat,
        lon: place.lon,
        arrive,
        leave,
      });
      setPlace(null);
      setQuery("");
      setResults(null);
      setArrive(leave);
      onAdded();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  if (full) return <section className="card add-stop"><h2>Add a stop</h2><p>This trip has the most stops allowed (10).</p></section>;

  return (
    <section className="card add-stop" aria-labelledby="add-heading">
      <h2 id="add-heading">Add a stop</h2>
      <form onSubmit={search} className="search-row">
        <label htmlFor="place-search" className="visually-hidden">
          Search for a place
        </label>
        <input id="place-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search a town or city" minLength={2} maxLength={100} />
        <button className="button button-secondary" type="submit" disabled={busy || query.trim().length < 2}>
          Search
        </button>
      </form>
      <p className="hint">Or click the map to pick a point.</p>
      {results && results.length === 0 && <p>No places found. Try another spelling.</p>}
      {results && results.length > 0 && (
        <ul className="place-results">
          {results.map((r) => (
            <li key={`${r.lat},${r.lon}`}>
              <button type="button" className={`result ${place === r ? "selected" : ""}`} onClick={() => setPlace(r)} aria-pressed={place === r}>
                {placeLabel(r)}
              </button>
            </li>
          ))}
        </ul>
      )}
      {place && (
        <form onSubmit={add} className="stop-form">
          {place.country === null ? (
            <div className="field">
              <label htmlFor="stop-name">Name this stop</label>
              <input id="stop-name" value={place.name} onChange={(e) => setPlace({ ...place, name: e.target.value })} maxLength={200} required />
            </div>
          ) : (
            <p>
              <strong>{placeLabel(place)}</strong>
            </p>
          )}
          <div className="date-row">
            <div className="field">
              <label htmlFor="arrive">Arrive</label>
              <input id="arrive" type="date" value={arrive} min={today} onChange={(e) => { setArrive(e.target.value); if (e.target.value > leave) setLeave(e.target.value); }} required />
            </div>
            <div className="field">
              <label htmlFor="leave">Leave</label>
              <input id="leave" type="date" value={leave} min={arrive} onChange={(e) => setLeave(e.target.value)} required />
            </div>
          </div>
          <button className="button" type="submit" disabled={busy}>
            {busy ? "Finding the river…" : "Add stop"}
          </button>
        </form>
      )}
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
    </section>
  );
}

function StopCard({ tripId, stop, onChange }: { tripId: number; stop: StopOutlook; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      onChange();
    } catch (err) {
      setError(message(err));
    }
  }

  const place = [stop.region, stop.country].filter(Boolean).join(", ");
  return (
    <li className="card stop-card">
      <div className="stop-head">
        <h3>
          {stop.position}. {stop.name}
        </h3>
        {stop.highest && <LevelBadge level={stop.highest.level} />}
      </div>
      <p className="muted">
        {place && `${place} · `}
        {dayLabel(stop.arrive)}
        {stop.leave !== stop.arrive && ` to ${dayLabel(stop.leave)}`}
      </p>
      <River stop={stop} onSwitch={(lat, lon) => run(() => updateStop(tripId, stop.id, { river_lat: lat, river_lon: lon }))} />
      {stop.error && (
        <div className="notice notice-error" role="alert">
          {stop.error}
        </div>
      )}
      {stop.mode === "past" && <p>This stop is over.</p>}
      {stop.mode === "forecast" && stop.days && <ForecastTable days={stop.days} />}
      {stop.mode === "history" && stop.history && <History history={stop.history} />}
      <p className="official small">{stop.official_line}</p>
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
      <button type="button" className="button button-secondary" onClick={() => run(() => deleteStop(tripId, stop.id))}>
        Remove stop
      </button>
    </li>
  );
}

function River({ stop, onSwitch }: { stop: StopOutlook; onSwitch: (lat: number, lon: number) => void }) {
  const key = (lat: number, lon: number) => `${lat},${lon}`;
  return (
    <div className="river">
      <p>
        <strong>River followed:</strong> the flood-model river cell at {stop.river.lat.toFixed(3)}, {stop.river.lon.toFixed(3)}
        {stop.river.mean_discharge_m3s !== null && (
          <>
            {" "}
            (recent mean flow <Flow m3s={stop.river.mean_discharge_m3s} />, {stop.river.distance_km} km away)
          </>
        )}
        .
      </p>
      <SmallStream stop={stop} onSwitch={onSwitch} />
      {stop.river_candidates.length > 1 && (
        <div className="field">
          <label htmlFor={`river-${stop.id}`}>Follow another river cell</label>
          <select
            id={`river-${stop.id}`}
            value={key(stop.river.lat, stop.river.lon)}
            onChange={(e) => {
              const [lat, lon] = e.target.value.split(",").map(Number);
              onSwitch(lat, lon);
            }}
          >
            {stop.river_candidates.map((c) => (
              <option key={key(c.river_lat, c.river_lon)} value={key(c.river_lat, c.river_lon)}>
                <Flow m3s={c.mean_discharge_m3s} />, {c.distance_km} km away{c.is_nearest ? " (nearest)" : ""}
              </option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
}

/** The small stream hint with a one-click switch; the older 10 times warning if only that applies. */
export function SmallStream({ stop, onSwitch }: { stop: Pick<StopOutlook, "small_stream" | "river_warning">; onSwitch: (lat: number, lon: number) => void }) {
  const hint = stop.small_stream;
  if (!hint) {
    return stop.river_warning ? (
      <div className="notice notice-warning">
        <strong>Larger river nearby.</strong> {stop.river_warning}
      </div>
    ) : null;
  }
  const larger = hint.larger;
  return (
    <div className="notice notice-warning" role="note">
      <p>{hint.message}</p>
      {larger && (
        <button type="button" className="button button-secondary" onClick={() => onSwitch(larger.river_lat, larger.river_lon)}>
          Follow the larger river (<Flow m3s={larger.mean_discharge_m3s} />, {larger.distance_km} km away)
        </button>
      )}
    </div>
  );
}

function ForecastTable({ days }: { days: NonNullable<StopOutlook["days"]> }) {
  return (
    <div className="table-wrap">
      <table>
        <caption className="visually-hidden">Daily forecast for this stop</caption>
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Risk</th>
            <th scope="col">Chance above a normal flood</th>
            <th scope="col">Rain</th>
            <th scope="col">Wettest forecast</th>
          </tr>
        </thead>
        <tbody>
          {days.map((d) =>
            d.level === null ? (
              <tr key={d.date}>
                <th scope="row">{dayLabel(d.date)}</th>
                <td colSpan={4} className="muted">
                  {d.note}
                </td>
              </tr>
            ) : (
              <tr key={d.date}>
                <th scope="row">{dayLabel(d.date)}</th>
                <td>
                  <LevelBadge level={d.level} />
                </td>
                <td>{d.p2 !== undefined ? percent(d.p2) : "–"}</td>
                <td>{d.rain_mm === null || d.rain_mm === undefined ? "–" : <Rain mm={d.rain_mm} />}</td>
                <td>{d.closest_approach_pct === null || d.closest_approach_pct === undefined ? "–" : vsNormalFlood(d.closest_approach_pct)}</td>
              </tr>
            ),
          )}
        </tbody>
      </table>
      <p className="hint">
        Wettest forecast: the highest of the 50 forecast runs, compared with a normal flood (one seen about every 2 years). One wet run alone
        does not raise the risk level; the level counts how many runs pass it.
      </p>
    </div>
  );
}

function History({ history }: { history: NonNullable<StopOutlook["history"]> }) {
  return (
    <div className="history">
      <p className="tag tag-history">{history.note}</p>
      <ul>
        {history.months.map((m) => (
          <li key={m.month}>
            {m.years_with_data === 0 ? (
              <>In {MONTHS[m.month - 1]}: no river history for this cell.</>
            ) : (
              <>
                In {MONTHS[m.month - 1]}, this river passed a normal flood (one seen about every 2 years) in{" "}
                <strong>
                  {m.years_above_2y} of {m.years_with_data} years
                </strong>{" "}
                ({m.first_year}–{m.last_year}, flood model reanalysis).
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Prepare({ data }: { data: TripOutlook }) {
  const { level, items, reviewed_by } = data.prepare;
  if (!level || items.length === 0) return null;
  return (
    <section className="card" aria-labelledby="prepare-heading">
      <h2 id="prepare-heading">
        What to prepare <LevelBadge level={level} />
      </h2>
      <ul className="checklist">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <p className="muted small">
        A fixed checklist for the trip's highest level{reviewed_by ? `, reviewed by ${reviewed_by}` : ""}. Local
        authorities' instructions always come first.
      </p>
    </section>
  );
}

function TripSettings({ data, onChange }: { data: TripOutlook; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const trip = data.trip;

  async function toggle(enabled: boolean) {
    setError(null);
    try {
      await updateTrip(trip.id, { alerts_enabled: enabled });
      onChange();
    } catch (err) {
      setError(message(err));
    }
  }

  async function remove() {
    if (!window.confirm(`Delete the trip "${trip.name}" and its stops?`)) return;
    try {
      await deleteTrip(trip.id);
      window.location.hash = href.trips;
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <section className="card" aria-labelledby="settings-heading">
      <h2 id="settings-heading">Alerts and settings</h2>
      <div className="field field-check">
        <input
          id="trip-alerts"
          type="checkbox"
          checked={trip.alerts_enabled}
          disabled={!data.telegram_linked && !trip.alerts_enabled}
          onChange={(e) => void toggle(e.target.checked)}
        />
        <label htmlFor="trip-alerts">Alert me on Telegram if risk rises for my stops during my trip</label>
      </div>
      {!data.telegram_linked && (
        <p className="hint">
          <a href={href.account}>Link Telegram on your account page</a> to turn this on.
        </p>
      )}
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
      <button type="button" className="button button-danger" onClick={remove}>
        Delete this trip
      </button>
    </section>
  );
}
