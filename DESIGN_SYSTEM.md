# DESIGN_SYSTEM.md — Phase 8 Part 2 / Part 3

## Direction

Premium, modern, industrial-finance SaaS — closer to Mercury/Ramp/Brex than
a typical dark "AI ops" dashboard (the existing Vite app's own dark-navy +
amber theme, `web/src/index.css`, was deliberately **not** reused — Phase 8
asked for a distinct new identity, not a re-skin). Warm, quiet, and
confident rather than flashy: real financial numbers are the hero, not
gradients or motion.

Brown is an **accent**, not a background. At most one large brown surface
per screen (typically the primary sidebar-active-state / primary button),
never a brown page background.

## Tokens (`next-app/app/globals.css`)

All colors are defined as semantic CSS custom properties on `:root`
(light) and re-declared under `.dark` (dark mode, see §Dark below) —
Tailwind v4's `@theme inline` maps each one to a `bg-*`/`text-*`/`border-*`
utility, so component code never hardcodes a hex value.

```css
:root {
  --background:        #FAF9F6;  /* premium off-white page background */
  --surface:            #FFFFFF; /* card / panel background */
  --surface-muted:      #F5F1EC; /* subtly warm, for nested/inset panels */
  --border:             #E7DFD3; /* warm beige-brown, very low contrast */
  --border-strong:      #D8CBB8;

  --primary:            #3B2A20; /* deep dark brown — primary buttons, active nav */
  --primary-foreground: #FAF9F6;
  --accent:             #A9754C; /* warm light brown — secondary highlights, badges */
  --accent-foreground:  #2A1D15;
  --accent-soft:        #F1E4D3; /* light brown tint, for subtle backgrounds */

  --foreground:         #211712; /* near-black warm text */
  --muted-foreground:   #7A6F63; /* warm gray */

  --success:            #1F7A4D;
  --success-soft:       #E4F3EA;
  --warning:            #B7791F;
  --warning-soft:       #FCF0DA;
  --danger:             #B3261E;
  --danger-soft:        #FBE7E5;
  --info:               #2F5D8A;
  --info-soft:          #E6EEF6;

  /* Risk scale — Approval/Insights center, distinct from status colors */
  --risk-low:      #3E7A4A;
  --risk-medium:   #B7791F;
  --risk-high:     #C1631B;
  --risk-critical: #A32A2A;

  /* Data-quality scale — deliberately NOT reusing status/risk colors, so a
     HIGH data-quality badge is never visually confusable with a LOW-risk
     badge (Part 12's core requirement) */
  --quality-high:   #2F5D8A;
  --quality-medium: #8A6A2F;
  --quality-low:    #8A4A2F;

  --radius: 0.625rem; /* one shared base radius — see §Aesthetic */
}
```

Typography: one grotesk/geometric display face for headings + numbers
(financial figures use tabular numerals, `font-variant-numeric:
tabular-nums`, matching the Vite app's own established convention), one
humanist sans for body text. Both loaded via `next/font` (no runtime
Google Fonts `<link>`, unlike the Vite app — a small, deliberate
improvement: no FOUC, no external request at all in dev).

Spacing/radius: a single `--radius` token (0.625rem) used at 1x for inputs/
buttons/badges and 1.5x (`calc(var(--radius) * 1.5)`) for cards — never more
than 2 radius values on screen at once, directly satisfying "avoid
excessive rounded cards."

Shadows: one subtle elevation token (`--shadow-card: 0 1px 2px
rgba(33,23,18,0.04), 0 1px 1px rgba(33,23,18,0.03)`), used for cards
resting on the page background; a second, slightly stronger token for
popovers/dialogs only. No glow, no colored shadows, no more than 2 shadow
values in the whole system.

## Status vs. Risk vs. Data-Quality — three distinct color scales, on purpose

These three concepts are semantically different and must never share a
color mapping (a common bug in dashboards: "green" meaning both "healthy
system" and "low risk" and "high-quality data" all at once, which erodes
meaning): `success/warning/danger/info` (HEALTHY/DEGRADED/FAILED/UNKNOWN
component health, approval `APPROVED`/`REJECTED`/etc. states), `risk-*`
(LOW/MEDIUM/HIGH/CRITICAL from `RiskCategory`), `quality-*`
(HIGH/MEDIUM/LOW from `DataQuality`). Every badge component takes an
explicit `variant` prop restricted to one of these three scales — there is
no generic "green/red" badge in this system.

## Aesthetic rules (enforced by what's available, not just convention)

- No glassmorphism, no backdrop-blur anywhere in `next-app/`.
- At most one gradient in the whole app (the sidebar's active-item
  indicator, a 2-stop brown gradient — everything else is flat).
- Tables are dense by default (compact row height, right-aligned numerals,
  tabular-nums) — this is a finance tool, not a marketing page.
- Every interactive element has a visible `:focus-visible` ring using
  `--accent` at 40% opacity, 2px offset — never suppressed.

## Dark mode

`next-themes` (`class` strategy — `.dark` on `<html>`), 3 states (light/
dark/system), toggled from the user menu. Dark mode is **not** an inverted
light palette — it keeps the same warm-brown identity on deep charcoal-
brown surfaces rather than going to blue-gray or pure black:

```css
.dark {
  --background:        #17120E;
  --surface:            #221B15;
  --surface-muted:      #2A2119;
  --border:             #3A2E24;
  --border-strong:      #4A3B2E;

  --primary:            #D9B48C;  /* light warm brown reads as the "accent"
                                      brown role on a dark ground — primary
                                      buttons stay legible without becoming
                                      a near-black-on-near-black button */
  --primary-foreground: #211712;
  --accent:             #C89B6E;
  --accent-foreground:  #17120E;
  --accent-soft:        #3A2C1E;

  --foreground:         #F3ECE3;
  --muted-foreground:   #A99C8C;

  /* success/warning/danger/info/risk-*/quality-* keep the same hues,
     lightened ~10-15% for contrast against the dark surface — never
     hue-shifted, so "danger" reads as the same red family in both modes */
}
```

## Component inventory (`next-app/components/ui/`)

Built by hand (shadcn/ui's own file shape and Radix-primitive convention,
not the CLI — the same pattern `web/`'s own `@radix-ui/react-slot` +
`class-variance-authority` dependencies already anticipated but never
finished adopting): `button`, `card`, `badge` (status/risk/quality
variants), `input`, `label`, `select`, `dialog`, `dropdown-menu`,
`tooltip`, `avatar`, `separator`, `switch`, `scroll-area`, `skeleton`,
`tabs`. Each is a thin, typed wrapper — no visual behavior beyond what the
tokens above already define.
