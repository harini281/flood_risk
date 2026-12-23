// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ExploreProblem } from "../pages/ExplorePage";
import { href, parseRoute } from "../router";
import { PlaceSearch } from "./PlaceSearch";

afterEach(cleanup);

describe("explore links", () => {
  it("round-trips a point, a chosen river cell and a name", () => {
    const link = href.explore(6.91, 80.08, { riverLat: 6.925, riverLon: 80.025, name: "Hanwella" });
    expect(link).toBe("#/explore?lat=6.9100&lon=80.0800&rlat=6.925&rlon=80.025&name=Hanwella");
    expect(parseRoute(link)).toEqual({ page: "explore", lat: 6.91, lon: 80.08, riverLat: 6.925, riverLon: 80.025, name: "Hanwella" });
  });

  it("works with just a point", () => {
    expect(parseRoute("#/explore?lat=-3.1&lon=-60.02")).toEqual({ page: "explore", lat: -3.1, lon: -60.02 });
  });

  it.each(["#/explore", "#/explore?lat=95&lon=10", "#/explore?lat=abc&lon=10", "#/explore?lat=10"])(
    "refuses a broken link %s",
    (link) => expect(parseRoute(link)).toEqual({ page: "not-found" }),
  );

  it("ignores a river cell given only half", () => {
    expect(parseRoute("#/explore?lat=1&lon=2&rlat=1.025")).toEqual({ page: "explore", lat: 1, lon: 2 });
  });
});

describe("PlaceSearch", () => {
  it("lists places with region and country, each linking to the explorer", async () => {
    const search = vi.fn().mockResolvedValue([
      { name: "Hanwella", region: "Western", subregion: null, country: "Sri Lanka", country_code: "LK", lat: 6.9, lon: 80.08 },
    ]);
    render(<PlaceSearch search={search} />);
    fireEvent.change(screen.getByLabelText("Town or city"), { target: { value: "Hanwella" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    const link = await screen.findByRole("link", { name: "Hanwella, Western, Sri Lanka" });
    expect(link.getAttribute("href")).toBe("#/explore?lat=6.9000&lon=80.0800&name=Hanwella");
    expect(search).toHaveBeenCalledWith("Hanwella");
  });

  it("shows a busy service as a calm message", async () => {
    const search = vi.fn().mockRejectedValue(new Error("The forecast service is busy right now. Please try again in a minute."));
    render(<PlaceSearch search={search} />);
    fireEvent.change(screen.getByLabelText("Town or city"), { target: { value: "Kandy" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("try again in a minute"));
  });
});

describe("ExploreProblem", () => {
  it("turns busy and rate-limit answers into 'try again in a minute', not an error", () => {
    const retry = vi.fn();
    render(<ExploreProblem error="The forecast service is busy right now. Please try again in a minute." onRetry={retry} />);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status").textContent).toContain("Try again in a minute.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalled();
  });

  it("still shows other problems as errors", () => {
    render(<ExploreProblem error="There is no river data near this point." onRetry={() => {}} />);
    expect(screen.getByRole("alert").textContent).toContain("no river data");
  });
});
