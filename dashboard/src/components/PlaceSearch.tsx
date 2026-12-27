import { type FormEvent, useState } from "react";
import { type Place, placeLabel, searchPlacesPublic } from "../api";
import { href } from "../router";

/** Search any town or city by name, then explore its rivers. Shows region and country. */
export function PlaceSearch({ search = searchPlacesPublic, compact = false }: { search?: (q: string) => Promise<Place[]>; compact?: boolean }) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<
    { status: "idle" } | { status: "loading" } | { status: "done"; places: Place[] } | { status: "error"; message: string }
  >({ status: "idle" });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (q.length < 2) return;
    setState({ status: "loading" });
    try {
      setState({ status: "done", places: await search(q) });
    } catch (err) {
      setState({ status: "error", message: err instanceof Error ? err.message : String(err) });
    }
  };

  return (
    <section className={compact ? "place-search home-find" : "place-search"} aria-label="Find your town">
      {!compact && <h2>Explore any place</h2>}
      <form className="search-row" onSubmit={(e) => void submit(e)} role="search">
        <label htmlFor="place-query" className="visually-hidden">
          Town or city
        </label>
        <input
          id="place-query"
          type="search"
          placeholder={compact ? "Check your town, such as Memphis" : "Search a town or city"}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          minLength={2}
          maxLength={100}
          autoComplete="off"
        />
        <button type="submit" className="button" disabled={state.status === "loading"}>
          {state.status === "loading" ? "Searching…" : "Search"}
        </button>
      </form>
      {state.status === "error" && (
        <p className="notice notice-warning" role="status">
          {state.message}
        </p>
      )}
      {state.status === "done" &&
        (state.places.length === 0 ? (
          <p role="status">No places found. Try another spelling.</p>
        ) : (
          <ul className="search-results" aria-label="Places found">
            {state.places.map((p) => (
              <li key={`${p.lat},${p.lon}`}>
                <a href={href.explore(p.lat, p.lon, { name: p.name ?? undefined })}>{placeLabel(p)}</a>
              </li>
            ))}
          </ul>
        ))}
    </section>
  );
}
