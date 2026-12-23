// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { passwordHint } from "../account";
import { PasswordField } from "./PasswordField";

describe("passwordHint", () => {
  it("asks for at least 10 characters", () => {
    expect(passwordHint("").ok).toBe(false);
    expect(passwordHint("123456789")).toEqual({ ok: false, text: "1 more character needed." });
    expect(passwordHint("1234567890").ok).toBe(true);
  });
});

describe("PasswordField", () => {
  it("shows and hides the password", () => {
    render(<PasswordField label="Password" value="secret value" onChange={vi.fn()} autoComplete="new-password" showHint />);
    const input = screen.getByLabelText("Password");
    expect(input.getAttribute("type")).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(input.getAttribute("type")).toBe("text");
    fireEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(input.getAttribute("type")).toBe("password");
    expect(screen.getByText("Long enough. A few more words make it stronger.")).toBeTruthy();
  });
});
