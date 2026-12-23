// Ask the browser for the visitor's position, only when they press a button.
import { useCallback, useState } from "react";
import { locationProblem, type LocationProblem } from "./warnings";

export type MyLocation =
  | { status: "idle" }
  | { status: "asking" }
  | { status: "found"; lat: number; lon: number }
  | { status: "problem"; problem: LocationProblem };

export function useMyLocation(geo: Geolocation | undefined = typeof navigator !== "undefined" ? navigator.geolocation : undefined) {
  const [state, setState] = useState<MyLocation>({ status: "idle" });
  const ask = useCallback(() => {
    if (!geo) {
      setState({ status: "problem", problem: locationProblem("unsupported") });
      return;
    }
    setState({ status: "asking" });
    geo.getCurrentPosition(
      (pos) => setState({ status: "found", lat: pos.coords.latitude, lon: pos.coords.longitude }),
      (err) => setState({ status: "problem", problem: locationProblem(err.code) }),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 10 * 60 * 1000 },
    );
  }, [geo]);
  return { state, ask };
}
