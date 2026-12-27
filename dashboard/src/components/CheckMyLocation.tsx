import { useEffect, useState } from "react";
import { useMyLocation } from "../useMyLocation";
import { LOCATION_MESSAGES, LOCATION_WHY } from "../warnings";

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
