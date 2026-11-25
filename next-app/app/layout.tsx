import type { Metadata } from "next";
import { Inter, Manrope, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";

const bodyFont = Inter({ variable: "--font-body", subsets: ["latin"] });
const displayFont = Manrope({ variable: "--font-display", subsets: ["latin"], weight: ["500", "600", "700"] });
// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// sole typeface, "Plus Jakarta Sans" (loaded there via a render-blocking
// Google Fonts <link>, used for both body text and headings — the
// reference has no separate "display" font). self-hosted via next/font/
// google (same mechanism bodyFont/displayFont already use — no runtime
// Google Fonts request, no layout-shift risk) rather than the reference's
// own <link>, and scoped to ONLY .ai-workspace (app/globals.css) — every
// route outside that scope keeps Inter/Manrope exactly as before. This
// variable is defined here (on <html>, alongside the other two) but has
// NO effect outside .ai-workspace: nothing references --font-jakarta
// until .ai-workspace's own --font-sans/--font-display overrides do.
const jakartaFont = Plus_Jakarta_Sans({
  variable: "--font-jakarta",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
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
