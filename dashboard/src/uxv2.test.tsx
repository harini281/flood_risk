// @vitest-environment jsdom
// UX v2: landing versus app home, the location permission path, banners, status lines,
// the globe's geometry and the Telegram connect status.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { WarningItem } from "./account";
import { homeFor } from "./App";
import { AuthProvider } from "./auth";
import { isVisible, rotationFor } from "./components/Globe";
import { WarningBannerView } from "./components/WarningBanner";
import { CheckMyLocation } from "./pages/LandingPage";
import { TelegramPage } from "./pages/TelegramPage";
import { memoryStorage } from "./testStorage";
import { bannerItems, isUrgent, LOCATION_MESSAGES, LOCATION_WHY, locationProblem, statusLine, statusTitle } from "./warnings";

beforeEach(() => {
  vi.stubGlobal("localStorage", memoryStorage());
  vi.stubGlobal("sessionStorage", memoryStorage());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const item = (over: Partial<WarningItem>): WarningItem => ({
  source: "place",
  id: 1,
  name: "Home",
  level: "Watch",
  date: "2026-12-24",
  lat: 6.9,
  lon: 79.9,
  ...over,
});

describe("home page by sign-in state", () => {
  it("shows the landing page to visitors and the app to signed-in users", () => {
    expect(homeFor(null)).toBe("landing");
    expect(homeFor({ id: 1, email: "a@example.com" })).toBe("app");
    expect(homeFor(undefined)).toBe("checking");
  });
});

describe("check my location", () => {
  function withGeolocation(geo: Partial<Geolocation> | undefined) {
    Object.defineProperty(navigator, "geolocation", { value: geo, configurable: true });
  }

  it("explains why before asking, and offers search politely when permission is denied", async () => {
    const getCurrentPosition = vi.fn((_ok: PositionCallback, fail?: PositionErrorCallback | null) =>
      fail?.({ code: 1, message: "denied" } as GeolocationPositionError),
    );
    withGeolocation({ getCurrentPosition } as Partial<Geolocation>);
    const onFound = vi.fn();
    const onSearch = vi.fn();
    render(<CheckMyLocation onFound={onFound} onSearchInstead={onSearch} />);

    fireEvent.click(screen.getByRole("button", { name: "Check my location" }));
    expect(getCurrentPosition).not.toHaveBeenCalled();
    expect(screen.getByText(LOCATION_WHY)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Share my location" }));
    await screen.findByText(LOCATION_MESSAGES.denied, { exact: false });
    expect(onFound).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Search for a place" }));
    expect(onSearch).toHaveBeenCalled();
  });

  it("passes the position on when the visitor allows it", async () => {
    withGeolocation({
      getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: 6.9, longitude: 79.86 } } as GeolocationPosition),
    } as Partial<Geolocation>);
    const onFound = vi.fn();
    render(<CheckMyLocation onFound={onFound} onSearchInstead={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Check my location" }));
    fireEvent.click(screen.getByRole("button", { name: "Share my location" }));
    await waitFor(() => expect(onFound).toHaveBeenCalledWith(6.9, 79.86));
  });

  it("maps browser error codes to plain problems", () => {
    expect(locationProblem(1)).toBe("denied");
    expect(locationProblem(2)).toBe("unavailable");
    expect(locationProblem(3)).toBe("timeout");
    expect(locationProblem("unsupported")).toBe("unsupported");
  });
});

describe("warning banner", () => {
  it("shows only Watch and above, worst first, including the current location", () => {
    const items = [
      item({ name: "Work", level: "Low" }),
      item({ name: "Home", level: "Watch" }),
      item({ source: "trip", name: "Galle stop", level: "Warning" }),
    ];
    const here = item({ source: "location", id: null, name: "Your location", level: "Severe" });
    expect(bannerItems(items, here).map((i) => i.name)).toEqual(["Your location", "Galle stop", "Home"]);
    expect(bannerItems(items, null).map((i) => i.name)).toEqual(["Galle stop", "Home"]);
    expect(bannerItems([item({ level: "Low" })], item({ source: "location", level: "Low" }))).toEqual([]);
  });

  it("names the level with text and an icon, and marks Warning and Severe as urgent", () => {
    render(<WarningBannerView items={[item({ name: "Galle stop", level: "Warning", source: "trip" })]} />);
    const banner = screen.getByRole("region");
    expect(banner.textContent).toContain("Warning");
    expect(banner.textContent).toContain("Galle stop");
    expect(banner.className).toContain("warning-urgent");
    expect(screen.getByRole("button", { name: /what to do/i })).toBeTruthy();
    expect(isUrgent("Watch")).toBe(false);
    expect(isUrgent("Severe")).toBe(true);
  });

  it("labels sample data clearly", () => {
    render(<WarningBannerView items={[item({ name: "Sample town" })]} sample />);
    expect(screen.getByText(/Sample data, not a real warning/)).toBeTruthy();
  });

  it("describes the status in plain words", () => {
    expect(statusTitle("Warning", "2026-12-25")).toMatch(/^Warning on /);
    expect(statusLine("Warning", { p2: 0.9, p5: 0.4, p20: 0 })).toContain("a flood seen about every 5 years");
    expect(statusLine("Watch", { p2: 0.35, p5: 0, p20: 0 })).toContain("a flood seen about every 2 years");
    expect(statusLine("Severe", { p2: 1, p5: 0.8, p20: 0.5 })).toContain("a flood seen about every 20 years");
  });
});

describe("globe geometry", () => {
  it("turns to face a place, and hides points on the far side", () => {
    const rot = rotationFor(6.9, 79.9);
    expect(isVisible(rot, 6.9, 79.9)).toBe(true);
    expect(isVisible(rot, -6.9, -100.1)).toBe(false);
  });
});

describe("Telegram alerts page", () => {
  function api(routes: Record<string, unknown>) {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const path = new URL(url).pathname;
        const body = routes[path];
        return new Response(JSON.stringify(body ?? { detail: "not found" }), { status: body === undefined ? 404 : 200 });
      }),
    );
  }
  const me = { id: 1, email: "a@example.com", email_verified: true, telegram_linked: false, csrf_token: "c" };

  it("shows Not connected with a Connect Telegram button", async () => {
    api({
      "/auth/me": { user: me },
      "/me/telegram": { connected: false, first_name: null, email_verified: true, places: [], trips: [] },
    });
    render(
      <AuthProvider>
        <TelegramPage />
      </AuthProvider>,
    );
    expect(await screen.findByText("Not connected")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Connect Telegram" })).toBeTruthy();
  });

  it("shows Connected, the places that send alerts and a test button", async () => {
    api({
      "/auth/me": { user: { ...me, telegram_linked: true } },
      "/me/telegram": {
        connected: true,
        first_name: "Ravi",
        email_verified: true,
        places: [{ id: 3, label: "Home", alerts_enabled: true }],
        trips: [],
      },
    });
    render(
      <AuthProvider>
        <TelegramPage />
      </AuthProvider>,
    );
    expect(await screen.findByText("Connected")).toBeTruthy();
    expect(screen.getByRole("checkbox", { name: /Home/ })).toHaveProperty("checked", true);
    expect(screen.getByRole("button", { name: "Send test message" })).toBeTruthy();
  });
});
