// A tiny hash router (#/, #/locations/1, #/trips/2, #/reset?token=...): no server setup needed.
import { useEffect, useState } from "react";

export type Route =
  | { page: "map" }
  | { page: "location"; id: number }
  | { page: "about" }
  | { page: "admin" }
  | { page: "signin" }
  | { page: "signup" }
  | { page: "forgot" }
  | { page: "reset"; token: string }
  | { page: "verify"; token: string }
  | { page: "account" }
  | { page: "trips" }
  | { page: "trip"; id: number }
  | { page: "not-found" };

export function parseRoute(hash: string): Route {
  const [rawPath, query = ""] = hash.replace(/^#/, "").split("?", 2);
  const path = rawPath.replace(/\/+$/, "") || "/";
  const params = new URLSearchParams(query);
  const simple: Record<string, Route> = {
    "/": { page: "map" },
    "/about": { page: "about" },
    "/admin": { page: "admin" },
    "/signin": { page: "signin" },
    "/signup": { page: "signup" },
    "/forgot": { page: "forgot" },
    "/account": { page: "account" },
    "/trips": { page: "trips" },
  };
  if (simple[path]) return simple[path];
  if (path === "/reset") return { page: "reset", token: params.get("token") ?? "" };
  if (path === "/verify") return { page: "verify", token: params.get("token") ?? "" };
  const location = /^\/locations\/(\d{1,9})$/.exec(path);
  if (location) return { page: "location", id: Number(location[1]) };
  const trip = /^\/trips\/(\d{1,9})$/.exec(path);
  if (trip) return { page: "trip", id: Number(trip[1]) };
  return { page: "not-found" };
}

export const href = {
  map: "#/",
  location: (id: number) => `#/locations/${id}`,
  about: "#/about",
  admin: "#/admin",
  signin: "#/signin",
  signup: "#/signup",
  forgot: "#/forgot",
  account: "#/account",
  trips: "#/trips",
  trip: (id: number) => `#/trips/${id}`,
};

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  useEffect(() => {
    const onChange = () => {
      setRoute(parseRoute(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

/** Replace the current page, e.g. after signing in, without a history entry for the form. */
export function goTo(target: string) {
  window.location.replace(target);
}
