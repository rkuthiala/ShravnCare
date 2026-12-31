---
version: 1.0.0-locked
name: aarogyavahan-console-design
locked_direction: "Direction C — Warm Clinical Command"
description: >
  Mission-critical ambulance dispatch and medical-fleet operations console for the Tricity Pilot
  (Chandigarh, Mohali, Panchkula) with modular multi-vertical navigation (ADR-006) and bilingual
  English/Hindi (Devanagari) layout safety. LOCKED THEME: Direction C — Warm Clinical Command
  (#FBF8F3 warm ivory canvas, pure white #FFFFFF hairline surfaces, #0F5132 deep forest-emerald
  primary, #C2410C terracotta-amber warnings, #B42318 ALS crimson, tabular numerals for all
  telemetry and INR figures, and zero card-in-card nesting).

colors:
  # LOCKED — Direction C: Warm Clinical Command
  primary: "#0F5132"
  on-primary: "#FFFFFF"
  primary-hover: "#0B3D26"
  ink: "#1A1917"
  ink-muted: "#5C5549"
  ink-subtle: "#78716C"
  canvas: "#FBF8F3"
  surface-1: "#FFFFFF"
  surface-2: "#F4EFE6"
  hairline: "#DFD7C8"
  semantic-critical-als: "#B42318"
  semantic-bls-amber: "#B54708"
  semantic-ptv-cobalt: "#175CD3"
  semantic-hearse-slate: "#57534E"
  semantic-success: "#067647"
  semantic-warning: "#C2410C"
  semantic-danger: "#B42318"
  semantic-ais140-offline: "#C2410C"
  semantic-surge-active: "#991B1B"

typography:
  display-lg: { fontFamily: "IBM Plex Sans, Noto Sans Devanagari, system-ui, sans-serif", fontSize: 28px, fontWeight: 600, lineHeight: 1.2, letterSpacing: -0.5px }
  heading:    { fontFamily: "IBM Plex Sans, Noto Sans Devanagari, system-ui, sans-serif", fontSize: 18px, fontWeight: 600, lineHeight: 1.3, letterSpacing: -0.2px }
  body:       { fontFamily: "IBM Plex Sans, Noto Sans Devanagari, system-ui, sans-serif", fontSize: 14px, fontWeight: 400, lineHeight: 1.5, letterSpacing: 0 }
  body-hi:    { fontFamily: "Noto Sans Devanagari, IBM Plex Sans, system-ui, sans-serif", fontSize: 15px, fontWeight: 400, lineHeight: 1.65, letterSpacing: 0 }
  mono:       { fontFamily: "JetBrains Mono, IBM Plex Mono, ui-monospace, monospace", fontSize: 13px, fontWeight: 500, lineHeight: 1.4, letterSpacing: 0 }
---

## Overview

AarogyaVahan web consoles serve four operational roles: **Dispatcher**, **Fleet Manager**, **Institution Admin**, and **Master Admin**. Unlike marketing pages, dispatch operators work under acute time pressure; every screen is structured as a calm, hairline-delimited command deck designed for 5-second comprehension, zero layout jitter on live telemetry updates, and WCAG AA contrast (`>= 4.5:1` for text, `>= 3:1` for status badges).

Three distinct visual directions are presented in [mockups-preview.html](mockups-preview.html) for founder selection before Phase 4B React implementation begins:
- **Direction A — Triage Slate (Dark Command Room):** Low-glare `#0E141B` slate canvas, `#151D27` panels, clinical teal `#0D9488` primary action. Built for 24/7 dimly lit dispatch rooms.
- **Direction B — Civic Daylight (Swiss Precision Light):** Crisp `#F7F7F5` paper canvas, `#FFFFFF` panels, 1px `#D4D8DF` hairlines, deep clinical navy `#0F2D4A` primary. Built for sunlit hospital desks and institutional offices.
- **Direction C — Warm Clinical Command (High-Trust Daylight):** Warm ivory `#FBF8F3` canvas, `#FFFFFF` panels, deep forest-emerald `#0F5132` primary, terracotta-amber warnings. Built for high-trust hospital/NGO and founder governance.

---

## Colors & Semantic Status Tokens

Color is strictly semantic — never decorative gradients or purple-to-blue washes. Every critical operational state pairs color with an explicit text label and crisp inline SVG icon (never color alone, never emojis).

| Operational State | Token | Contrast / Usage Rule |
| --- | --- | --- |
| **Critical / ALS** | `--status-als` | High-contrast crimson border + tinted badge; reserved for ALS emergencies and unacknowledged critical trips |
| **BLS (Basic Life Support)** | `--status-bls` | Deep amber/ochre; distinguishes BLS units and requests |
| **PTV (Patient Transport)** | `--status-ptv` | Clinical cobalt; scheduled transfers and PTV fleet |
| **Hearse / Body (`body_basic`, `body_ac`, `body_deep_freeze`)** | `--status-hearse` | Respectful muted slate; UI groups the 3 `body_*` types under one Hearse/Body tab while preserving exact 6-value backend enum |
| **AIS-140 Offline / Grace Blocked** | `--status-ais140` | Burnt orange warning badge; flags 15s phone fallback or 45-day compliance dispatch block |
| **Surge Active** | `--status-surge` | Solid crimson banner at top of dispatch deck when surge mode is toggled on |
| **Trial / Dunning Alert** | `--status-warning` | Amber inline callout for active trial expiry, NPCI dunning retries, or 3-grace/year freeze |
| **Nominal / Ready / Settled** | `--status-ok` | Emerald/teal; active shift ready, PIN verified, ledger `SUM == 0` |

---

## Typography & Bilingual (`en` / `hi`) Rules

1. **Tabular Numerals Mandatory (`font-variant-numeric: tabular-nums`):** Every ETA countdown, GPS coordinate, vehicle plate, INR fare (`₹1,560`), and ledger paise figure uses tabular figures so live WebSocket ticks never jitter column widths.
2. **No Tracked All-Caps Eyebrows:** Labels, table headers, navigation links, and tags use clean sentence case in the body face (`font-weight: 500`, `letter-spacing: 0`) so Hindi Devanagari matras and English labels share identical visual rhythm.
3. **Devanagari Expansion & Line-Height Safety (`[lang="hi"]`):**
   - Increase `line-height` from `1.5` to `1.65` whenever `lang="hi"` is active so upper/lower matras (`ि`, `ी`, `ु`, `ू`) never clip inside buttons, badges, or table rows.
   - Reserve `+25%` horizontal flex breathing room on navigation labels, tabs, and action buttons; never fix pixel widths on text-bearing buttons.

---

## Modular Multi-Vertical Navigation (`ADR-006`)

The top application shell includes a compact **Vertical Switcher** driven by `/v1/health` → `enabled_modules`:
- **Active in Tricity Pilot:** `AarogyaVahan` (`vahan` — Ambulance & Patient Transport).
- **Future Plug-in Slots (Visible to Master Admin as inactive/entitlement-gated):** `AarogyaSeva` (`seva`), `AarogyaDoot` (`doot`), `HomeCare` (`homecare`).
- Switching verticals changes only Layer 2 domain views while preserving Layer 1 shared Auth, Billing, Audit, and Reporting chrome.

---

## Layout, Elevation & Motion Rules

- **Command Deck Architecture:** Top bar (56px: vertical switcher, `as_of` WebSocket staleness badge per PM-8, role & EN/HI toggle) + 3-column desktop grid (`320px` live queue rail · `minmax(0, 1fr)` map/workspace stage · `360px` contextual inspector) capped at `1440px` max-width (`overflow-x: clip` on `html` and `body`).
- **Elevation:** Flat `1px solid var(--hairline)` borders only; zero heavy drop shadows; **never nest cards inside cards**.
- **Motion:** Fast tactile control transitions (`120ms ease-out` on `transform` and `opacity` only — never `transition: all`, never animating `width`/`height`/`top`/`left`), with full `@media (prefers-reduced-motion: reduce)` fallback.
- **Accessibility:** Instant `2px solid var(--focus-ring)` `:focus-visible` ring on every interactive control; minimum `40px` height on primary controls (`44px` on touch).

---

## Do's and Don'ts

### Do
- Always display raw `as_of` timestamp / WebSocket connection status in the top bar (`PM-8`).
- Always show Indian Rupee formatting (`₹1,24,000`) alongside raw integer paise audit tooltips in finance views (`ADR-002`).
- Keep manual dispatch override inside the right-hand contextual inspector (never blocking modals over the live map).

### Don't
- Never use `localStorage` for auth tokens (strictly `httpOnly` cookies).
- Never use purple-to-blue gradients, emojis as icons, decorative status dots, or ungrounded vanity metrics.
- Never allow hand-written `fetch`/`axios` calls in `apps/web/src/features/**` (generated OpenAPI client only).
