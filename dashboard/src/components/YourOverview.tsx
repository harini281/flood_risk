// The signed-in home panel: the user's saved places, trips and Telegram alerts at a glance.
import { getTelegramStatus, listTrips, savedPlacesOutlook } from "../account";
import { useAuth } from "../auth";
import { href } from "../router";
import { useAsync } from "../useAsync";
import { LevelBadge } from "./LevelBadge";

export function YourOverview() {
  const { user } = useAuth();
  if (!user) return null;
  return <Overview />;
}

function Overview() {
  const [places] = useAsync(savedPlacesOutlook, []);
  const [trips] = useAsync(listTrips, []);
  const [telegram] = useAsync(getTelegramStatus, []);

  return (
    <section className="card your-overview" aria-labelledby="your-heading">
      <h2 id="your-heading">Your places, trips and alerts</h2>

      {places.status === "loading" && <p className="hint">Loading your places…</p>}
      {places.status === "error" && <p className="hint">Your places could not be loaded right now.</p>}
      {places.status === "ready" &&
        (places.data.length === 0 ? (
          <p>
            No saved places yet. <a href={href.welcome}>Check your location</a> and choose <em>Save this place</em>.
          </p>
        ) : (
          <ul className="overview-list">
            {places.data.slice(0, 5).map((p) => (
              <li key={p.id}>
                <a href={href.explore(p.lat, p.lon, { name: p.label })}>{p.label}</a>
                <LevelBadge level={p.level} />
              </li>
            ))}
            {places.data.length > 5 && (
              <li>
                <a href={href.places}>All {places.data.length} places</a>
              </li>
            )}
          </ul>
        ))}

      <p>
        {trips.status === "ready" ? (
          trips.data.length === 0 ? (
            <>
              No trips yet. <a href={href.trips}>Plan a trip</a>.
            </>
          ) : (
            <>
              <a href={href.trips}>
                {trips.data.length} {trips.data.length === 1 ? "trip" : "trips"}
              </a>{" "}
              planned.
            </>
          )
        ) : (
          <a href={href.trips}>My trips</a>
        )}
      </p>

      <p>
        Telegram alerts:{" "}
        {telegram.status === "ready" ? (
          telegram.data.connected ? (
            <>
              <span className="tag tag-ok">Connected</span> <a href={href.telegram}>Manage</a>
            </>
          ) : (
            <>
              <span className="tag">Not connected</span> <a href={href.telegram}>Connect Telegram</a>
            </>
          )
        ) : (
          <a href={href.telegram}>Telegram alerts</a>
        )}
      </p>
    </section>
  );
}
