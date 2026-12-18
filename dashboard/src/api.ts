import type { MapLocation } from "./risk";

const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export async function fetchMapLocations(): Promise<MapLocation[]> {
  const response = await fetch(`${API_URL}/map/locations`);
  if (!response.ok) {
    throw new Error(`the API returned ${response.status}`);
  }
  return response.json();
}
