// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LevelBadge } from "./LevelBadge";
import { StaleNotice } from "./StaleNotice";

afterEach(cleanup);

const NOW = new Date("2026-12-21T12:00:00Z");
const hoursAgo = (h: number) => new Date(NOW.getTime() - h * 3_600_000).toISOString();

describe("LevelBadge", () => {
  it.each(["Low", "Watch", "Warning", "Severe"] as const)("shows %s as text, not only colour", (level) => {
    render(<LevelBadge level={level} />);
    const badge = screen.getByLabelText(`Risk level: ${level}`);
    expect(badge.textContent).toContain(level);
    expect(badge.className).toContain(`tag-level-${level}`);
  });

  it("uses the level's tag colour class from the theme", () => {
    render(<LevelBadge level="Severe" />);
    expect(screen.getByLabelText("Risk level: Severe").className).toContain("tag-level-Severe");
  });

  it("says when there is no level", () => {
    render(<LevelBadge level={null} />);
    expect(screen.getByLabelText("Risk level: Not checked yet").textContent).toContain("Not checked yet");
  });

  it("does not trust unknown values", () => {
    render(<LevelBadge level="Catastrophic" />);
    expect(screen.getByLabelText("Risk level: Not checked yet")).toBeTruthy();
  });
});

describe("StaleNotice", () => {
  it("shows nothing for fresh data", () => {
    const { container } = render(<StaleNotice computedAt={hoursAgo(2)} now={NOW} />);
    expect(container.textContent).toBe("");
  });

  it("warns when the data is over 12 hours old", () => {
    render(<StaleNotice computedAt={hoursAgo(13)} now={NOW} />);
    const notice = screen.getByRole("status");
    expect(notice.textContent).toContain("Data may be stale");
    expect(notice.textContent).toContain("13 hours ago");
  });

  it("warns when there has been no check", () => {
    render(<StaleNotice computedAt={null} now={NOW} />);
    expect(screen.getByRole("status").textContent).toContain("not been checked yet");
  });
});

describe("LevelBadge for an old forecast", () => {
  it("says Out of date instead of the level, so an old level is never trusted", () => {
    render(<LevelBadge level="Warning" stale />);
    expect(screen.getByLabelText("Risk level: Out of date")).toBeTruthy();
    expect(screen.queryByText(/Warning/)).toBeNull();
  });
});
