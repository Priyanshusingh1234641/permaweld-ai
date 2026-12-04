import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { Providers } from "./providers";

// Self-hosted, 2026-12-04 — next/font/google's Turbopack build needs live
// network access to Google Fonts, which this build environment doesn't
// have. Switched to next/font/local with the same OFL-licensed font files
// (via @fontsource/@fontsource-variable, see app/fonts/*/OFL-LICENSE.txt)
// committed under app/fonts/ — same families/weights/subset as before, so
// the rendered result is unchanged, but the build never touches the
// network.
const bodyFont = localFont({
  src: "./fonts/inter/inter-latin-wght-normal.woff2",
  variable: "--font-body",
  weight: "100 900",
});
const displayFont = localFont({
  src: [
    { path: "./fonts/manrope/manrope-latin-500-normal.woff2", weight: "500" },
    { path: "./fonts/manrope/manrope-latin-600-normal.woff2", weight: "600" },
    { path: "./fonts/manrope/manrope-latin-700-normal.woff2", weight: "700" },
  ],
  variable: "--font-display",
});
// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// sole typeface, "Plus Jakarta Sans" (loaded there via a render-blocking
// Google Fonts <link>, used for both body text and headings — the
// reference has no separate "display" font). self-hosted via next/font/
// local (same mechanism bodyFont/displayFont already use — no runtime
// Google Fonts request, no layout-shift risk) rather than the reference's
// own <link>, and scoped to ONLY .ai-workspace (app/globals.css) — every
// route outside that scope keeps Inter/Manrope exactly as before. This
// variable is defined here (on <html>, alongside the other two) but has
// NO effect outside .ai-workspace: nothing references --font-jakarta
// until .ai-workspace's own --font-sans/--font-display overrides do.
const jakartaFont = localFont({
  src: [
    { path: "./fonts/plus-jakarta-sans/plus-jakarta-sans-latin-400-normal.woff2", weight: "400" },
    { path: "./fonts/plus-jakarta-sans/plus-jakarta-sans-latin-500-normal.woff2", weight: "500" },
    { path: "./fonts/plus-jakarta-sans/plus-jakarta-sans-latin-600-normal.woff2", weight: "600" },
    { path: "./fonts/plus-jakarta-sans/plus-jakarta-sans-latin-700-normal.woff2", weight: "700" },
    { path: "./fonts/plus-jakarta-sans/plus-jakarta-sans-latin-800-normal.woff2", weight: "800" },
  ],
  variable: "--font-jakarta",
});

export const metadata: Metadata = {
  title: "Permaweld AI — Command Center",
  description: "Automation health, approvals, and AI agent oversight.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${bodyFont.variable} ${displayFont.variable} ${jakartaFont.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
