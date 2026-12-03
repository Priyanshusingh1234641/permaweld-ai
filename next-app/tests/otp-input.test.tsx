import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as React from "react";
import { OtpInput } from "@/components/login/otp-input";

// The 6-box OTP input (owner request, 2026-11-30) — a presentation
// change over the single "Login code" field this always was. These
// tests exercise the box behavior directly (typing/auto-advance, paste,
// backspace); tests/login-page.test.tsx's own existing
// `screen.getByLabelText("Login code")` + `user.type(..., "123456")`
// flow already locks in that the FIRST box keeps that exact accessible
// name and that typing a full string into it still fills every box
// (relies on @testing-library/user-event v14 following focus).

function Controlled({ onValue }: { onValue?: (v: string) => void }) {
  const [value, setValue] = React.useState("");
  return (
    <OtpInput
      length={6}
      value={value}
      onChange={(v) => {
        setValue(v);
        onValue?.(v);
      }}
      label="Login code"
    />
  );
}

describe("OtpInput", () => {
  it("renders exactly 6 boxes, each individually labeled, the first exactly 'Login code'", () => {
    render(<Controlled />);
    expect(screen.getByLabelText("Login code")).toBeInTheDocument();
    for (let i = 2; i <= 6; i++) {
      expect(screen.getByLabelText(`Login code, digit ${i} of 6`)).toBeInTheDocument();
    }
  });

  it("typing a digit auto-advances focus to the next box", async () => {
    const user = userEvent.setup();
    render(<Controlled />);
    const box1 = screen.getByLabelText("Login code");
    const box2 = screen.getByLabelText("Login code, digit 2 of 6");

    await user.click(box1);
    await user.keyboard("5");

    expect(box2).toHaveFocus();
  });

  it("typing all 6 digits into the first box (via focus-follow) fills every box in order", async () => {
    const user = userEvent.setup();
    const onValue = vi.fn();
    render(<Controlled onValue={onValue} />);

    await user.type(screen.getByLabelText("Login code"), "123456");

    expect(onValue).toHaveBeenLastCalledWith("123456");
    expect(screen.getByLabelText("Login code")).toHaveValue("1");
    expect(screen.getByLabelText("Login code, digit 6 of 6")).toHaveValue("6");
  });

  it("rejects non-numeric characters", async () => {
    const user = userEvent.setup();
    const onValue = vi.fn();
    render(<Controlled onValue={onValue} />);

    await user.type(screen.getByLabelText("Login code"), "a1b2");

    // Only the digits land; letters are stripped before being committed.
    expect(onValue).toHaveBeenCalledWith("1");
    expect(onValue).toHaveBeenLastCalledWith("12");
  });

  it("Backspace on a filled box clears it and stays put", async () => {
    const user = userEvent.setup();
    render(<Controlled />);
    const box1 = screen.getByLabelText("Login code");

    await user.type(box1, "1");
    await user.click(box1);
    await user.keyboard("{Backspace}");

    expect(box1).toHaveValue("");
    expect(box1).toHaveFocus();
  });

  it("Backspace on an already-empty box moves focus back and clears the previous box", async () => {
    const user = userEvent.setup();
    render(<Controlled />);
    const box2 = screen.getByLabelText("Login code, digit 2 of 6");

    // Fill box 1 only, landing focus on box 2 via auto-advance.
    await user.type(screen.getByLabelText("Login code"), "7");
    expect(box2).toHaveFocus();

    // Box 2 is empty — Backspace here should jump back to box 1 and
    // clear it too, so repeated Backspace keeps working.
    await user.keyboard("{Backspace}");

    expect(screen.getByLabelText("Login code")).toHaveValue("");
    expect(screen.getByLabelText("Login code")).toHaveFocus();
  });

  it("pasting a full 6-digit code fills every box and focuses the last one", async () => {
    const onValue = vi.fn();
    render(<Controlled onValue={onValue} />);
    const box1 = screen.getByLabelText("Login code");
    box1.focus();

    const clipboardData = { getData: () => "987654" };
    const pasteEvent = Object.assign(new Event("paste", { bubbles: true, cancelable: true }), { clipboardData });
    box1.dispatchEvent(pasteEvent);

    expect(onValue).toHaveBeenLastCalledWith("987654");
    expect(screen.getByLabelText("Login code, digit 6 of 6")).toHaveFocus();
  });

  it("pasting a code with non-digit characters strips them before distributing", async () => {
    const onValue = vi.fn();
    render(<Controlled onValue={onValue} />);
    const box1 = screen.getByLabelText("Login code");
    box1.focus();

    const clipboardData = { getData: () => "12-34 56" };
    const pasteEvent = Object.assign(new Event("paste", { bubbles: true, cancelable: true }), { clipboardData });
    box1.dispatchEvent(pasteEvent);

    expect(onValue).toHaveBeenLastCalledWith("123456");
  });

  it("ArrowLeft/ArrowRight move focus between boxes without changing their values", async () => {
    const user = userEvent.setup();
    render(<Controlled />);
    const box1 = screen.getByLabelText("Login code");
    const box2 = screen.getByLabelText("Login code, digit 2 of 6");

    await user.click(box1);
    await user.keyboard("{ArrowRight}");
    expect(box2).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(box1).toHaveFocus();
  });

  it("disabled renders every box non-interactive", () => {
    render(
      <OtpInput length={6} value="" onChange={() => {}} label="Login code" disabled />
    );
    for (const el of screen.getAllByRole("textbox", { hidden: true })) {
      expect(el).toBeDisabled();
    }
  });
});
