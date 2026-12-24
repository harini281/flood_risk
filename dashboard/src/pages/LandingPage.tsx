// The first screen for signed-out visitors: the globe, the promise, and three ways in.
// Every figure shown here is live data from the service or a real screenshot.
import { useEffect, useRef, useState } from "react";
import { fetchLocation, fetchLocations, type PublicLocation } from "../api";
import { Globe, type GlobePlace } from "../components/Globe";
import { Hydrograph } from "../components/Hydrograph";
import { WorldSummaryBar } from "../components/Panels";
import { PlaceSearch } from "../components/PlaceSearch";
import { OFFICIAL_WARNINGS, worldSummary } from "../risk";
import { goTo, href } from "../router";
import { useAsync } from "../useAsync";
import { useMyLocation } from "../useMyLocation";
import { LOCATION_MESSAGES, LOCATION_WHY } from "../warnings";
import { YOUR_LOCATION } from "./ExplorePage";

export function toGlobePlaces(places: PublicLocation[]): GlobePlace[] {
  return places.map((p) => ({
    id: p.id,
    name: p.name,
    lat: p.latitude,
    lon: p.longitude,
    level: p.stale ? null : p.strip[0]?.level ?? p.highest_level,
    href: href.location(p.id),
  }));
}

/** "Check my location": explain, ask the browser, turn the globe, then open the explorer. */
export function CheckMyLocation({ onFound, onSearchInstead }: { onFound: (lat: number, lon: number) => void; onSearchInstead: () => void }) {
  const { state, ask } = useMyLocation();
  const [explained, setExplained] = useState(false);
  useEffect(() => {
    if (state.status === "found") onFound(state.lat, state.lon);
  }, [state]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="my-location">
      {!explained ? (
        <button type="button" className="button button-large" onClick={() => setExplained(true)}>
          Check my location
        </button>
      ) : (
        <div className="location-ask" role="group" aria-labelledby="why-location">
          <p id="why-location">{LOCATION_WHY}</p>
          <div className="button-row">
            <button type="button" className="button" onClick={ask} disabled={state.status === "asking"}>
              {state.status === "asking" ? "Finding you…" : "Share my location"}
            </button>
            <button type="button" className="button button-secondary" onClick={onSearchInstead}>
              Search instead
            </button>
          </div>
        </div>
      )}
      {state.status === "problem" && (
        <p className="notice" role="status">
          {LOCATION_MESSAGES[state.problem]}{" "}
          <button type="button" className="link-button" onClick={onSearchInstead}>
            Search for a place
          </button>
        </p>
      )}
    </div>
  );
}

export function LandingPage() {
  const [state] = useAsync(fetchLocations, []);
  const places = state.status === "ready" ? state.data : [];
  const [focus, setFocus] = useState<{ lat: number; lon: number } | null>(null);
  const [you, setYou] = useState<{ lat: number; lon: number } | null>(null);
  const searchRef = useRef<HTMLDivElement>(null);

  const searchInstead = () => {
    searchRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    searchRef.current?.querySelector("input")?.focus();
  };
  const found = (lat: number, lon: number) => {
    setYou({ lat, lon });
    setFocus({ lat, lon });
    // Let the globe turn to the visitor, then open the explorer for that point.
    window.setTimeout(() => goTo(href.explore(lat, lon, { name: YOUR_LOCATION })), 1400);
  };

  return (
    <div className="landing">
      <section className="hero" aria-labelledby="hero-title">
        <div className="hero-text">
          <h1 id="hero-title">Know when the river near you may flood, anywhere on Earth</h1>
          <p className="hero-lead">
            Seven day river flood forecasts for any point on the map, with the rain and river flow behind them, checks for
            your trips and alerts on Telegram.
          </p>
          <div className="hero-actions">
            <CheckMyLocation onFound={found} onSearchInstead={searchInstead} />
            <button type="button" className="button button-secondary button-large" onClick={searchInstead}>
              Search a place
            </button>
            <a className="button button-secondary button-large" href={href.signup}>
              Sign up free
            </a>
          </div>
          <div className="hero-search" ref={searchRef}>
            <PlaceSearch />
          </div>
        </div>
        <div className="hero-globe">
          <Globe
            places={toGlobePlaces(places)}
            focus={focus}
            you={you}
            label={`Globe with ${places.length} rivers coloured by today's flood risk`}
          />
          <p className="muted small">
            {state.status === "ready"
              ? "Each marker is a river, with today's level as a symbol and in its label. Select one for its forecast."
              : state.status === "error"
                ? "The rivers could not be loaded just now; the globe still turns."
                : "Loading the rivers…"}
          </p>
        </div>
      </section>

      <section className="feature" aria-labelledby="f-globe">
        <div>
          <h2 id="f-globe">World risk at a glance</h2>
          <p>
            Rivers on every inhabited continent, from the Amazon to the Thames, are checked several times a day. Open the map
            to see them all, or click anywhere on it to check any other point.
          </p>
          <a href={href.home}>Open the world map</a>
        </div>
        {state.status === "ready" && <WorldSummaryBar summary={worldSummary(places)} scope="on the map" />}
      </section>

      <HydroPreview places={places} />

      <section className="feature" aria-labelledby="f-trips">
        <div>
          <h2 id="f-trips">Plan trips around the river</h2>
          <p>
            Add the places you will visit and the dates. Stops in the next 7 days get a daily risk level and rain forecast;
            later stops show how often that river flooded in the same month in past years, clearly marked as history.
          </p>
          <a href={href.signup}>Sign up free to plan a trip</a>
        </div>
        <figure className="screenshot">
          <img src={`${import.meta.env.BASE_URL}landing/trip.png`} alt="The trip planner: four stops in Sri Lanka with daily risk levels" loading="lazy" width={1280} height={900} />
          <figcaption className="muted small">A real trip page.</figcaption>
        </figure>
      </section>

      <section className="feature" aria-labelledby="f-telegram">
        <div>
          <h2 id="f-telegram">Alerts on Telegram</h2>
          <p>
            Connect Telegram once and get a message when the risk rises for your saved places or trip stops, and again when it
            is back to Low. Each message has the level, the place, the date, what it means, and buttons for what to do and to
            stop alerts.
          </p>
        </div>
        <figure className="message-sample">
          <pre>{`\u25c6 Flood alert for Home (your saved place)
Level: Warning
Date: 2026-12-27

What this means: 64% of forecasts show the river above its 2 year flood level, and 30% above its 5 year flood level.
What to do: pack essentials, move valuables up and be ready to leave.

${OFFICIAL_WARNINGS}.
Send /stop to stop these alerts.`}</pre>
          <figcaption className="muted small">An example message, made up for this page.</figcaption>
        </figure>
      </section>

      <section className="feature feature-how" aria-labelledby="f-how">
        <h2 id="f-how">How it works, and its limits</h2>
        <ul>
          <li>
            <strong>Data:</strong> river flow from the GloFAS model through{" "}
            <a href="https://open-meteo.com/en/docs/flood-api">Open-Meteo's Flood API</a>, 50 forecasts for the next 7 days,
            and rain from <a href="https://open-meteo.com/">Open-Meteo</a>. No sensors and no measured river levels.
          </li>
          <li>
            <strong>Flood levels:</strong> each river's 2, 5 and 20 year levels come from 26 years of the same model's history.
          </li>
          <li>
            <strong>Limits:</strong> small, steep rivers are hard for a 5 km model. Replaying Sri Lanka's May 2017 floods, the
            model's rivers barely rose and nothing was flagged. <a href={href.about}>Read the full results</a>.
          </li>
        </ul>
      </section>

      <p className="official-line landing-official">
        <strong>{OFFICIAL_WARNINGS}.</strong> This service does not replace them.
      </p>
    </div>
  );
}

/** A live hydrograph for the river with the highest level today. */
function HydroPreview({ places }: { places: PublicLocation[] }) {
  const order = ["Severe", "Warning", "Watch", "Low"];
  const pick = [...places]
    .filter((p) => !p.stale && p.highest_level)
    .sort((a, b) => order.indexOf(a.highest_level!) - order.indexOf(b.highest_level!))[0];
  const [detail] = useAsync(() => (pick ? fetchLocation(pick.id) : Promise.resolve(null)), [pick?.id]);
  return (
    <section className="feature feature-wide" aria-labelledby="f-hydro">
      <div>
        <h2 id="f-hydro">See the rain arrive and the river respond</h2>
        <p>
          Every place has one chart: 30 days of estimated rain and river flow, then 7 days of forecasts, against the river's own
          flood levels.
        </p>
        {pick && <a href={href.location(pick.id)}>Open {pick.name}</a>}
      </div>
      {detail.status === "ready" && detail.data?.flood_levels && (
        <Hydrograph
          name={detail.data.name}
          series={detail.data.series}
          days={detail.data.days}
          levels={detail.data.flood_levels}
          height={300}
        />
      )}
    </section>
  );
}
