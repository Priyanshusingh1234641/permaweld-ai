"use client";
import * as React from "react";

export interface OtpInputProps {
  length?: number;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  autoFocus?: boolean;
  /** Accessible name for the FIRST box; every other box gets
   * "{label}, digit N of {length}" so each is individually labeled. */
  label: string;
}

// 6 separate digit boxes (owner request, 2026-11-30) — a presentation
// change over the single "Login code" field this always was; still one
// logical string value bound to the exact same place app/login/page.tsx
// already held it (no auth logic, no API shape, changed). The FIRST box
// keeps the exact accessible name `label` ("Login code") so an existing
// `screen.getByLabelText("Login code")` still resolves to one typeable
// element — auto-advance on digit entry means typing a full string into
// that box (what userEvent.type already does) still fills every box in
// sequence, since @testing-library/user-event v14's type() follows
// focus as it moves, not a fixed target element.
export function OtpInput({ length = 6, value, onChange, disabled, autoFocus, label }: OtpInputProps) {
  const digits = React.useMemo(() => {
    const arr = value.replace(/[^0-9]/g, "").split("").slice(0, length);
    while (arr.length < length) arr.push("");
    return arr;
  }, [value, length]);

  const refs = React.useRef<Array<HTMLInputElement | null>>([]);

  function setDigits(next: string[]) {
    onChange(next.join(""));
  }

  function handleChange(index: number, raw: string) {
    const char = raw.replace(/[^0-9]/g, "").slice(-1);
    const next = [...digits];
    next[index] = char;
    setDigits(next);
    if (char && index < length - 1) {
      refs.current[index + 1]?.focus();
    }
  }

  function handleKeyDown(index: number, e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace") {
      if (digits[index]) return; // default input handling clears this box
      if (index > 0) {
        e.preventDefault();
        const next = [...digits];
        next[index - 1] = "";
        setDigits(next);
        refs.current[index - 1]?.focus();
      }
    } else if (e.key === "ArrowLeft" && index > 0) {
      e.preventDefault();
      refs.current[index - 1]?.focus();
    } else if (e.key === "ArrowRight" && index < length - 1) {
      e.preventDefault();
      refs.current[index + 1]?.focus();
    }
  }

  function handlePaste(e: React.ClipboardEvent<HTMLInputElement>) {
    const text = e.clipboardData.getData("text").replace(/[^0-9]/g, "");
    if (!text) return;
    e.preventDefault();
    const next = Array.from({ length }, (_, i) => text[i] ?? "");
    setDigits(next);
    const focusIndex = Math.min(text.length, length - 1);
    refs.current[focusIndex]?.focus();
  }

  return (
    <div className="flex justify-center gap-2" role="group" aria-label={`${label} — ${length}-digit entry`}>
      {digits.map((digit, index) => (
        <input
          key={index}
          ref={(el) => {
            refs.current[index] = el;
          }}
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          autoComplete={index === 0 ? "one-time-code" : "off"}
          maxLength={1}
          disabled={disabled}
          autoFocus={autoFocus && index === 0}
          value={digit}
          aria-label={index === 0 ? label : `${label}, digit ${index + 1} of ${length}`}
          onChange={(e) => handleChange(index, e.target.value)}
          onKeyDown={(e) => handleKeyDown(index, e)}
          onPaste={handlePaste}
          className="h-12 w-10 rounded-[var(--radius-control)] border border-border bg-surface text-center text-lg font-semibold text-foreground shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/60 disabled:cursor-not-allowed disabled:opacity-50 sm:h-14 sm:w-12"
        />
      ))}
    </div>
  );
}
