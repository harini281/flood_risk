import { type FormEvent, useState } from "react";
import { createTrip, listTrips } from "../account";
import { RequireSignIn } from "../components/RequireSignIn";
import { ErrorMessage, Loading } from "../components/States";
import { dayLabel } from "../risk";
import { href } from "../router";
import { useAsync } from "../useAsync";

export function TripsPage() {
  return <RequireSignIn>{() => <Trips />}</RequireSignIn>;
}

function Trips() {
  const [state, reload] = useAsync(listTrips, []);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const trip = await createTrip(name.trim());
      window.location.hash = href.trip(trip.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="page">
      <h1>My trips</h1>
      <p className="page-intro">
        Plan a trip with up to 10 stops. For stops in the next 7 days you see the river flood forecast; for later stops,
        how often the river flooded in that month in past years.
      </p>
      <form className="card inline-form" onSubmit={submit}>
        <label htmlFor="trip-name">New trip</label>
        <input id="trip-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. South coast in January" maxLength={100} required />
        <button className="button" type="submit">
          Create trip
        </button>
        {error && (
          <div className="notice notice-error" role="alert">
            {error}
          </div>
        )}
      </form>
      {state.status === "loading" && <Loading what="your trips" />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" &&
        (state.data.length === 0 ? (
          <p>You have no trips yet.</p>
        ) : (
          <ul className="trip-list">
            {state.data.map((trip) => (
              <li key={trip.id} className="card">
                <a href={href.trip(trip.id)} className="trip-link">
                  {trip.name}
                </a>
                <span className="muted">
                  {trip.stops.length} stop{trip.stops.length === 1 ? "" : "s"}
                  {trip.start && trip.end && ` · ${dayLabel(trip.start)} to ${dayLabel(trip.end)}`}
                  {trip.alerts_enabled && " · Telegram alerts on"}
                </span>
              </li>
            ))}
          </ul>
        ))}
    </div>
  );
}
