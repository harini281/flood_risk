// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SmallStream } from "../pages/TripPage";

afterEach(cleanup);

const larger = { river_lat: 6.925, river_lon: 79.875, mean_discharge_m3s: 120, distance_km: 3.1, is_nearest: false };

describe("SmallStream", () => {
  it("offers a one-click switch to the larger river", () => {
    const onSwitch = vi.fn();
    const message = "This place may follow a small stream. A larger river is 3.1 km away; choose the river that could affect you.";
    render(<SmallStream stop={{ small_stream: { message, larger }, river_warning: null }} onSwitch={onSwitch} />);
    expect(screen.getByText(message)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Follow the larger river/ }));
    expect(onSwitch).toHaveBeenCalledWith(6.925, 79.875);
  });

  it("shows no button when there is no larger river", () => {
    render(<SmallStream stop={{ small_stream: { message: "This place may follow a small stream.", larger: null }, river_warning: null }} onSwitch={vi.fn()} />);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows nothing for a main river", () => {
    const { container } = render(<SmallStream stop={{ small_stream: null, river_warning: null }} onSwitch={vi.fn()} />);
    expect(container.textContent).toBe("");
  });
});
