import { type FormEvent, useState } from "react";
import {
  type AlertLevel,
  createPlan,
  createTrip,
  listTrips,
  type Place,
  searchPlaces,
  type TravelMode,
  type Traveler,
} from "../account";
import { LevelBadge } from "../components/LevelBadge";
import { SceneBand } from "../components/Scene";
import { RequireSignIn } from "../components/RequireSignIn";
import { ErrorMessage, Loading } from "../components/States";
import { ALERT_LEVEL_LABELS, LEVEL_CHOICES, MODE_LABELS, TRAVELER_LABELS } from "../components/TripPlan";
import { dayLabel } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";

const MAX_EXTRA_STOPS = 3;

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

function isoDay(d: Date): string {
  return d.toISOString().slice(0, 10);
}

function addDays(d: Date, n: number): Date {
  const out = new Date(d);
  out.setDate(out.getDate() + n);
  return out;
}

/** What signed-out visitors see: one example trip, clearly labelled. */
export function ExampleTrip() {
  const days = ["Day 1", "Day 2", "Day 3"];
  const rows: { river: string; levels: ("Low" | "Elevated")[] }[] = [
    { river: "River at km 20 from Nashville", levels: ["Low", "Low", "Low"] },
    { river: "River at km 65 from Nashville", levels: ["Low", "Elevated", "Low"] },
  ];
  return (
    <figure className="example-trip">
      <figcaption>
        <span className="example-tag">Example</span> Nashville to Memphis by car, 3 days. Made-up levels, to show what you
        get.
      </figcaption>
      <p className="trip-banner trip-banner-example">
        Highest on this trip: <LevelBadge level="Elevated" /> on Day 2, at the river at km 65.
      </p>
      <p>
        <strong>Best day to travel:</strong> Day 1 (Low).
      </p>
      <div className="table-scroll" role="region" aria-label="Example rivers on the route" tabIndex={0}>
        <table className="example-table">
          <caption className="visually-hidden">Example rivers on the route, one level per day</caption>
          <thead>
            <tr>
              <th scope="col">River</th>
              {days.map((d) => (
                <th scope="col" key={d}>
                  {d}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.river}>
                <th scope="row">{r.river}</th>
                {r.levels.map((l, i) => (
                  <td key={i}>
                    <LevelBadge level={l} size="small" />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}

export function TripsPage() {
  return (
    <RequireSignIn
      signedOut={{
        title: "Trips",
        text: "Planning a journey? Enter where you start and where you are going, and see the flood risk at every river on the way, day by day. You can also get a Telegram message if the risk rises before or during your trip.",
        example: <ExampleTrip />,
      }}
    >
      {() => <Trips />}
    </RequireSignIn>
  );
}

function placeLabel(p: Place): string {
  return [p.name, p.region, p.country].filter(Boolean).join(", ");
}

/** One place on the route: type a name, search, pick a result. */
export function PlaceField({
  id,
  label,
  value,
  onChange,
  onRemove,
  search = searchPlaces,
}: {
  id: string;
  label: string;
  value: Place | null;
  onChange: (p: Place | null) => void;
  onRemove?: () => void;
  search?: (q: string) => Promise<Place[]>;
}) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<
    { status: "idle" } | { status: "loading" } | { status: "done"; places: Place[] } | { status: "error"; message: string }
  >({ status: "idle" });

  async function find() {
    const q = query.trim();
    if (q.length < 2) return;
    setState({ status: "loading" });
    try {
      setState({ status: "done", places: await search(q) });
    } catch (err) {
      setState({ status: "error", message: message(err) });
    }
  }

  if (value)
    return (
      <div className="place-field place-field-chosen">
        <span className="place-field-label">{label}</span>
        <strong>{placeLabel(value)}</strong>
        <button type="button" className="button button-small button-secondary" aria-label={`Change ${label}`} onClick={() => onChange(null)}>
          Change
        </button>
        {onRemove && (
          <button type="button" className="button button-small button-secondary" aria-label={`Remove ${label}`} onClick={onRemove}>
            Remove
          </button>
        )}
      </div>
    );

  return (
    <div className="place-field">
      <label htmlFor={id}>{label}</label>
      <div className="place-field-row">
        <input
          id={id}
          value={query}
          placeholder="Type a town or city"
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void find();
            }
          }}
        />
        <button type="button" className="button button-secondary" aria-label={`Search for ${label}`} onClick={() => void find()}>
          Search
        </button>
        {onRemove && (
          <button type="button" className="button button-secondary" aria-label={`Remove ${label}`} onClick={onRemove}>
            Remove
          </button>
        )}
      </div>
      {state.status === "loading" && <p className="muted">Searching…</p>}
      {state.status === "error" && (
        <p className="notice notice-error" role="alert">
          {state.message}
        </p>
      )}
      {state.status === "done" &&
        (state.places.length === 0 ? (
          <p className="muted">No places found. Try another spelling.</p>
        ) : (
          <ul className="place-results" aria-label={`Places matching ${query}`}>
            {state.places.slice(0, 6).map((p) => (
              <li key={`${p.lat},${p.lon}`}>
                <button type="button" className="link-button" onClick={() => onChange(p)}>
                  {placeLabel(p)}
                </button>
              </li>
            ))}
          </ul>
        ))}
    </div>
  );
}

export function PlannerForm({ search = searchPlaces }: { search?: (q: string) => Promise<Place[]> }) {
  const today = new Date();
  const [name, setName] = useState("");
  const [from, setFrom] = useState<Place | null>(null);
  const [to, setTo] = useState<Place | null>(null);
  const [extras, setExtras] = useState<(Place | null)[]>([]);
  const [start, setStart] = useState(isoDay(today));
  const [end, setEnd] = useState(isoDay(addDays(today, 2)));
  const [mode, setMode] = useState<TravelMode>("car");
  const [travelers, setTravelers] = useState<Traveler[]>(["adults"]);
  const [level, setLevel] = useState<AlertLevel>("High");
  const [regular, setRegular] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function toggleTraveler(t: Traveler, on: boolean) {
    setTravelers((cur) => (on ? [...cur.filter((x) => x !== t), t] : cur.filter((x) => x !== t)));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const middle = extras.filter((p): p is Place => p !== null);
    if (!from || !to) {
      setError("Choose where you start (From) and where you are going (To).");
      return;
    }
    if (extras.some((p) => p === null)) {
      setError("Choose a place for every extra stop, or remove the empty ones.");
      return;
    }
    if (end < start) {
      setError("The last day can't be before the first day.");
      return;
    }
    if (travelers.length === 0) {
      setError("Tick at least one box under 'Who is going'.");
      return;
    }
    setBusy(true);
    try {
      const pick = (p: Place) => ({
        name: p.name,
        region: p.region,
        country: p.country,
        country_code: p.country_code,
        lat: p.lat,
        lon: p.lon,
      });
      const trip = await createPlan({
        name: name.trim() || `${from.name} to ${to.name}`,
        places: [from, ...middle, to].map(pick),
        start_date: start,
        end_date: end,
        travel_mode: mode,
        travelers,
        alert_level: level,
        regular,
      });
      window.location.hash = href.trip(trip.id);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <form className="card planner-form" onSubmit={submit} aria-labelledby="planner-heading" noValidate>
      <h2 id="planner-heading">Plan a trip</h2>
      <div className="field">
        <label htmlFor="trip-name">Trip name (optional)</label>
        <input id="trip-name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} placeholder="e.g. Nashville to Memphis" />
      </div>

      <fieldset>
        <legend>Route</legend>
        <PlaceField id="place-from" label="From" value={from} onChange={setFrom} search={search} />
        {extras.map((p, i) => (
          <PlaceField
            key={i}
            id={`place-extra-${i}`}
            label={`Stop ${i + 1} on the way`}
            value={p}
            search={search}
            onChange={(v) => setExtras((cur) => cur.map((x, j) => (j === i ? v : x)))}
            onRemove={() => setExtras((cur) => cur.filter((_, j) => j !== i))}
          />
        ))}
        {extras.length < MAX_EXTRA_STOPS && (
          <button type="button" className="button button-small button-secondary" onClick={() => setExtras((cur) => [...cur, null])}>
            Add a stop on the way
          </button>
        )}
        <PlaceField id="place-to" label="To" value={to} onChange={setTo} search={search} />
      </fieldset>

      <fieldset className="planner-dates">
        <legend>Dates</legend>
        <div className="field">
          <label htmlFor="trip-start">First day</label>
          <input id="trip-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="trip-end">Last day</label>
          <input id="trip-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} required />
        </div>
        <label className="check">
          <input type="checkbox" checked={regular} onChange={(e) => setRegular(e.target.checked)} /> Regular trip, for example a
          daily commute (always check the next 7 days)
        </label>
      </fieldset>

      <div className="field">
        <label htmlFor="trip-mode">How are you travelling?</label>
        <select id="trip-mode" value={mode} onChange={(e) => setMode(e.target.value as TravelMode)}>
          {(Object.keys(MODE_LABELS) as TravelMode[]).map((m) => (
            <option key={m} value={m}>
              {MODE_LABELS[m]}
            </option>
          ))}
        </select>
      </div>

      <fieldset>
        <legend>Who is going?</legend>
        {(Object.keys(TRAVELER_LABELS) as Traveler[]).map((t) => (
          <label className="check" key={t}>
            <input type="checkbox" checked={travelers.includes(t)} onChange={(e) => toggleTraveler(t, e.target.checked)} />{" "}
            {TRAVELER_LABELS[t]}
          </label>
        ))}
      </fieldset>

      <div className="field">
        <label htmlFor="trip-level">Warn me at</label>
        <select id="trip-level" value={level} onChange={(e) => setLevel(e.target.value as AlertLevel)}>
          {LEVEL_CHOICES.map((l) => (
            <option key={l} value={l}>
              {ALERT_LEVEL_LABELS[l]}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
      <button className="button" type="submit" disabled={busy}>
        {busy ? "Checking the rivers on your route…" : "Check my route"}
      </button>
    </form>
  );
}

function Trips() {
  const [state, reload] = useAsync(listTrips, []);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submitSimple(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const trip = await createTrip(name.trim());
      window.location.hash = href.trip(trip.id);
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <div className="page page-trips">
      <SceneBand level="Elevated" title="Trips" lead={<>Enter your route and dates. For the next 7 days you see the flood forecast for every river on the way; for later
        days, how often those rivers flooded in that month in past years.</>} />
      <PlannerForm />

      <h2>My trips</h2>
      {state.status === "loading" && <Loading what="your trips" />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" &&
        (state.data.length === 0 ? (
          <p>You have no trips yet. Plan one above.</p>
        ) : (
          <ul className="trip-list">
            {state.data.map((trip) => (
              <li key={trip.id} className="card">
                <a href={href.trip(trip.id)} className="trip-link">
                  {trip.name}
                </a>
                {trip.regular && <span className="tag">Regular</span>}
                <span className="muted">
                  {trip.version === 2
                    ? `${trip.stops.length} places on the route`
                    : `${trip.stops.length} stop${trip.stops.length === 1 ? "" : "s"}`}
                  {trip.start && trip.end && ` · ${dayLabel(trip.start)} to ${dayLabel(trip.end)}`}
                  {trip.alerts_enabled && " · Telegram alerts on"}
                </span>
              </li>
            ))}
          </ul>
        ))}

      <details className="card simple-trip">
        <summary>Or make a stop-by-stop trip (the older planner)</summary>
        <form className="inline-form" onSubmit={submitSimple}>
          <label htmlFor="simple-trip-name">Trip name</label>
          <input id="simple-trip-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. South coast in January" maxLength={100} required />
          <button className="button" type="submit">
            Create trip
          </button>
          {error && (
            <div className="notice notice-error" role="alert">
              {error}
            </div>
          )}
        </form>
      </details>
    </div>
  );
}
