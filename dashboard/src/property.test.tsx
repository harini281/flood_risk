// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FloodSim } from "./components/FloodSim";
import { MonitorBody, sceneLevel } from "./pages/MonitorPage";
import { AddressSearch, mainReasons, ProfileBody } from "./pages/PropertyPage";
import { byUrgency, countEvents, day, type FloodAlert, type Monitor, type Property } from "./property";
import { href, parseRoute } from "./router";
import { decode, shareUnder, worldPixel } from "./scene/terrain";
import sample from "./testData/property.json";

afterEach(cleanup);
const p = sample as unknown as Property;
const loading = { status: "loading" } as const;
const alert = (event: string): FloodAlert => ({ event, headline: null, areaDesc: "Shelby", severity: null, sent: null, ends: null, expires: null, senderName: "NWS Memphis" });

describe("property profile", () => {
  it("shows the score with every reason, the zone, and what kind of information each is", () => {
    render(<ProfileBody p={p} week={loading} />);
    expect(screen.getByRole("img", { name: /out of 100, .* exposure/ })).toBeTruthy();
    expect(screen.getByText("Zone AE")).toBeTruthy();
    expect(screen.getByText(/not a chance of flooding/)).toBeTruthy();
    for (const f of p.exposure.factors) expect(screen.getAllByText(f.label).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Official").length).toBeGreaterThan(0);
  });

  it("says the main reasons in one sentence, and only ones that really add to the score", () => {
    expect(mainReasons(p.exposure.factors)).toBe("Mostly because of its FEMA flood zone and low ground.");
    expect(mainReasons(p.exposure.factors.map((f) => ({ ...f, points: 1 })))).toBe("Nothing we check stands out here.");
  });

  it("without a score says why and never shows a zero", () => {
    const none = { ...p, exposure: { ...p.exposure, value: null, band: null, confidence: null, why_not: "No score: the zone is not known." } } as Property;
    render(<ProfileBody p={none} week={loading} />);
    expect(screen.getByText("No score: the zone is not known.")).toBeTruthy();
    expect(screen.queryByRole("img", { name: /out of 100/ })).toBeNull();
  });

  it("an unanswered alert source is never shown as no alerts", () => {
    const layers = { ...p.layers, alerts: { ...p.layers.alerts, status: "unavailable", data: null } };
    render(<ProfileBody p={{ ...p, layers } as Property} week={loading} />);
    expect(screen.getByText("Alerts not known")).toBeTruthy();
    expect(screen.queryByText("No flood alerts")).toBeNull();
    expect(screen.getByText(/did not answer: active flood alerts/)).toBeTruthy();
  });

  it("lists every source with its kind", () => {
    render(<ProfileBody p={p} week={loading} />);
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    fireEvent.click(screen.getByText("Sources and how the score is made"));
    expect(screen.getAllByRole("row", { hidden: true })).toHaveLength(Object.keys(p.layers).length + 1);
  });
});

describe("address search", () => {
  it("opens a single match, keeping the address in the page link only", async () => {
    window.location.hash = "";
    render(<AddressSearch find={vi.fn().mockResolvedValue([{ address: "1 MAIN ST", lat: 35.1, lon: -90 }])} />);
    fireEvent.change(screen.getByLabelText("US street address"), { target: { value: "1 Main St, Memphis" } });
    fireEvent.click(screen.getByRole("button", { name: "Check" }));
    await waitFor(() => expect(parseRoute(window.location.hash)).toEqual({ page: "property", lat: 35.1, lon: -90, name: "1 MAIN ST" }));
  });
  it("says what to add when nothing matches", async () => {
    render(<AddressSearch find={vi.fn().mockResolvedValue([])} />);
    fireEvent.change(screen.getByLabelText("US street address"), { target: { value: "nowhere road" } });
    fireEvent.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText(/Include the street number/)).toBeTruthy();
  });
  it("a link without coordinates opens the search", () => {
    expect(parseRoute(href.propertySearch)).toEqual({ page: "property" });
    expect(parseRoute("#/property?lat=999&lon=1")).toEqual({ page: "property" });
  });
});

describe("simulation", () => {
  it("reads heights from the tile colours", () => {
    expect(decode(128, 0, 0)).toBe(0);
    expect(decode(128, 100, 0)).toBeCloseTo(328.084, 2);
  });
  it("finds the right tile", () => {
    // Null Island is the middle of the map.
    expect(worldPixel(0, 0, 0)).toEqual([128, 128]);
  });
  it("more water never covers less ground", () => {
    const h = Float32Array.from([0, 1, 2, 3]);
    expect([0, 1.5, 9].map((w) => shareUnder(h, w))).toEqual([0, 0.5, 1]);
  });
  it("works without 3D and says it is simulated", async () => {
    const load = vi.fn().mockResolvedValue({ heights: Float32Array.from([10, 11, 12, 40]), size: 2, widthFt: 5280, homeFt: 10 });
    render(<FloodSim lat={1} lon={1} femaDepth={5} load={load} />);
    expect(await screen.findByText("75%")).toBeTruthy();
    expect(screen.getByText("Simulated")).toBeTruthy();
    fireEvent.change(screen.getByRole("slider"), { target: { value: "0" } });
    expect(screen.getByText("0%")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /FEMA's 1% flood: 5 ft/ }));
    expect((screen.getByRole("slider") as HTMLInputElement).value).toBe("5");
  });
});

describe("live monitor", () => {
  const m: Monitor = { computed_at: "2026-12-27T08:00:00Z", alerts_at: "2026-12-27T08:00:00Z", alerts: [alert("Flood Advisory"), alert("Flash Flood Warning"), alert("Flood Advisory")], rivers: [] };
  it("puts the most urgent alerts first", () => {
    expect(countEvents(m.alerts!)).toEqual([["Flash Flood Warning", 1], ["Flood Advisory", 2]]);
    expect(byUrgency(m.alerts!)[0].event).toBe("Flash Flood Warning");
    render(<MonitorBody m={m} />);
    expect(screen.getByRole("list", { name: "Active alerts by type" }).textContent).toBe("1 Flash Flood Warning2 Flood Advisorys".replace("Advisorys", "Advisories"));
  });
  it("tells a failed source apart from a quiet day", () => {
    const { rerender } = render(<MonitorBody m={{ ...m, alerts: null }} />);
    expect(screen.getByText(/did not answer/)).toBeTruthy();
    rerender(<MonitorBody m={{ ...m, alerts: [] }} />);
    expect(screen.getByText(/No flood alerts in the United States/)).toBeTruthy();
  });
  it("shows only rivers near or above flood stage, and never counts a silent gauge as normal", () => {
    const g = p.layers.gauges.data!.gauges[0];
    const river = (name: string, stage: "minor" | "no_flooding") => ({ name, failed: false, gauge: { ...g, stage } });
    render(<MonitorBody m={{ ...m, rivers: [river("Calm", "no_flooding"), river("Fargo", "minor"), { name: "Silent", failed: true, gauge: null }] }} />);
    expect(screen.getByText("Minor flooding")).toBeTruthy();
    expect(screen.getByText("1 other river is below flood stage")).toBeTruthy();
    expect(screen.getByText("No reading: Silent.")).toBeTruthy();
  });
  it("sets the backdrop from measured stages", () => {
    const g = p.layers.gauges.data!.gauges[0];
    expect(sceneLevel(m)).toBe("Low");
    expect(sceneLevel({ ...m, rivers: [{ name: "a", failed: false, gauge: { ...g, stage: "major" } }] })).toBe("Severe");
  });
});

it("dates do not shift with the time zone", () => expect(day("2011-05-10")).toBe("May 10, 2011"));
