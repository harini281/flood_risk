// A tiny hash router (#/, #/locations/1, #/trips/2, #/reset?token=...): no server setup needed.
import { useEffect, useState } from "react";

export type Route =
  | { page: "map" }
  | { page: "command" }
  | { page: "map3d" }
  | { page: "replay" }
  | { page: "monitor" }
  | { page: "property"; lat?: number; lon?: number; name?: string }
  | { page: "transparency" }
  | { page: "home" }
  | { page: "welcome" }
  | { page: "places" }
  | { page: "telegram" }
  | { page: "demo-warnings" }
  | { page: "location"; id: number }
  | { page: "about" }
  | { page: "privacy" }
  | { page: "admin" }
  | { page: "dashboard" }
  | { page: "property-report"; id: number; reportId: number }
  | { page: "signin" }
  | { page: "signup" }
  | { page: "forgot" }
  | { page: "reset"; token: string }
  | { page: "verify"; token: string }
  | { page: "account" }
  | { page: "trips" }
  | { page: "trip"; id: number }
  | { page: "trip-report"; id: number }
  | { page: "shared-trip"; token: string; report: boolean }
  | { page: "explore"; lat: number; lon: number; riverLat?: number; riverLon?: number; name?: string }
  | { page: "report"; id?: number; print: boolean }
  | { page: "not-found" };

const num = (value: string | null, min: number, max: number): number | undefined => {
  if (value === null || value.trim() === "") return undefined;
  const n = Number(value);
  return Number.isFinite(n) && n >= min && n <= max ? n : undefined;
};

export function parseRoute(hash: string): Route {
  const [rawPath, query = ""] = hash.replace(/^#/, "").split("?", 2);
  const path = rawPath.replace(/\/+$/, "") || "/";
  const params = new URLSearchParams(query);
  const simple: Record<string, Route> = {
    "/": { page: "home" },
    "/map": { page: "map" },
    "/command": { page: "command" },
    "/map3d": { page: "map3d" },
    "/replay": { page: "replay" },
    "/monitor": { page: "monitor" },
    "/transparency": { page: "transparency" },
    "/welcome": { page: "welcome" },
    "/places": { page: "places" },
    "/account/telegram": { page: "telegram" },
    "/demo/warnings": { page: "demo-warnings" },
    "/about": { page: "about" },
    "/privacy": { page: "privacy" },
    "/admin": { page: "admin" },
    "/dashboard": { page: "dashboard" },
    "/signin": { page: "signin" },
    "/signup": { page: "signup" },
    "/forgot": { page: "forgot" },
    "/account": { page: "account" },
    "/trips": { page: "trips" },
  };
  if (simple[path]) return simple[path];
  if (path === "/reset") return { page: "reset", token: params.get("token") ?? "" };
  if (path === "/verify") return { page: "verify", token: params.get("token") ?? "" };
  if (path === "/property") {
    const lat = num(params.get("lat"), -90, 90);
    const lon = num(params.get("lon"), -180, 180);
    const name = params.get("name")?.slice(0, 200) || undefined;
    return lat === undefined || lon === undefined ? { page: "property" } : { page: "property", lat, lon, ...(name ? { name } : {}) };
  }
  if (path === "/explore") {
    const lat = num(params.get("lat"), -90, 90);
    const lon = num(params.get("lon"), -180, 180);
    if (lat === undefined || lon === undefined) return { page: "not-found" };
    const riverLat = num(params.get("rlat"), -90, 90);
    const riverLon = num(params.get("rlon"), -180, 180);
    const name = params.get("name")?.slice(0, 100) || undefined;
    return {
      page: "explore",
      lat,
      lon,
      ...(riverLat !== undefined && riverLon !== undefined ? { riverLat, riverLon } : {}),
      ...(name ? { name } : {}),
    };
  }
  if (path === "/report") return { page: "report", print: params.get("print") === "1" };
  const report = /^\/report\/(\d{1,9})$/.exec(path);
  if (report) return { page: "report", id: Number(report[1]), print: params.get("print") === "1" };
  const location = /^\/locations\/(\d{1,9})$/.exec(path);
  if (location) return { page: "location", id: Number(location[1]) };
  const trip = /^\/trips\/(\d{1,9})$/.exec(path);
  if (trip) return { page: "trip", id: Number(trip[1]) };
  const tripReport = /^\/trips\/(\d{1,9})\/report$/.exec(path);
  if (tripReport) return { page: "trip-report", id: Number(tripReport[1]) };
  const saved = /^\/dashboard\/properties\/(\d{1,9})\/reports\/(\d{1,9})$/.exec(path);
  if (saved) return { page: "property-report", id: Number(saved[1]), reportId: Number(saved[2]) };
  const shared = /^\/shared\/([A-Za-z0-9_-]{10,100})(\/report)?$/.exec(path);
  if (shared) return { page: "shared-trip", token: shared[1], report: Boolean(shared[2]) };
  return { page: "not-found" };
}

export const href = {
  home: "#/",
  map: "#/map",
  command: "#/command",
  map3d: "#/map3d",
  replay: "#/replay",
  monitor: "#/monitor",
  propertySearch: "#/property",
  property: (lat: number, lon: number, name?: string) =>
    `#/property?${new URLSearchParams({ lat: lat.toFixed(5), lon: lon.toFixed(5), ...(name ? { name } : {}) }).toString()}`,
  transparency: "#/transparency",
  welcome: "#/welcome",
  places: "#/places",
  telegram: "#/account/telegram",
  demoWarnings: "#/demo/warnings",
  location: (id: number) => `#/locations/${id}`,
  /** The printable situation report, for every river or one; print opens the save-as-PDF dialog. */
  report: (id?: number, print = true) => `#/report${id === undefined ? "" : `/${id}`}${print ? "?print=1" : ""}`,
  about: "#/about",
  privacy: "#/privacy",
  admin: "#/admin",
  dashboard: "#/dashboard",
  propertyReport: (id: number, reportId: number) => `#/dashboard/properties/${id}/reports/${reportId}`,
  signin: "#/signin",
  signup: "#/signup",
  forgot: "#/forgot",
  account: "#/account",
  trips: "#/trips",
  trip: (id: number) => `#/trips/${id}`,
  tripReport: (id: number) => `#/trips/${id}/report`,
  shared: (token: string) => `#/shared/${token}`,
  sharedReport: (token: string) => `#/shared/${token}/report`,
  /** A shareable link to any explored point, optionally on a chosen river cell. */
  explore: (lat: number, lon: number, opts: { riverLat?: number; riverLon?: number; name?: string } = {}) => {
    const q = new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4) });
    if (opts.riverLat !== undefined && opts.riverLon !== undefined) {
      q.set("rlat", opts.riverLat.toFixed(3));
      q.set("rlon", opts.riverLon.toFixed(3));
    }
    if (opts.name) q.set("name", opts.name);
    return `#/explore?${q.toString()}`;
  },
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
