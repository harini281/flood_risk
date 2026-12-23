// @vitest-environment jsdom
import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TelegramLogin } from "./TelegramLogin";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mockConfig(body: unknown) {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }));
}

describe("TelegramLogin", () => {
  it("is hidden when the server has it off", async () => {
    mockConfig({ telegram_login: false, telegram_bot: null });
    const { container } = render(<TelegramLogin label="Or" send={vi.fn()} onDone={vi.fn()} />);
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toBe("");
  });

  it("loads Telegram's widget for the configured bot when on", async () => {
    mockConfig({ telegram_login: true, telegram_bot: "nexor_flood_alert_bot" });
    const { container } = render(<TelegramLogin label="Or" send={vi.fn()} onDone={vi.fn()} />);
    await waitFor(() => expect(container.querySelector("script")).not.toBeNull());
    const script = container.querySelector("script")!;
    expect(script.getAttribute("src")).toMatch(/^https:\/\/telegram\.org\/js\/telegram-widget\.js/);
    expect(script.getAttribute("data-telegram-login")).toBe("nexor_flood_alert_bot");
    expect(typeof window.onFloodTelegramAuth).toBe("function");
  });
});
