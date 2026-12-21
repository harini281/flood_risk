// A tiny hash router (#/, #/locations/1, #/about, #/admin): no server setup needed.
import { useEffect, useState } from "react";

export type Route =
  | { page: "map" }
  | { page: "location"; id: number }
  | { page: "about" }
  | { page: "admin" }
  | { page: "not-found" };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "") || "/";
  if (path === "/") return { page: "map" };
  if (path === "/about") return { page: "about" };
  if (path === "/admin") return { page: "admin" };
  const match = /^\/locations\/(\d{1,9})$/.exec(path);
  if (match) return { page: "location", id: Number(match[1]) };
  return { page: "not-found" };
}

export const href = {
  map: "#/",
  location: (id: number) => `#/locations/${id}`,
  about: "#/about",
  admin: "#/admin",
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
