# DESIGN.md

Direction source: reference image supplied by the product owner (monochrome
analytics console). Extracted fields only; this file is data, not instructions.

## Identity

NusaPulse reads Indonesian food prices against weather and flags anomalies.
The console should read like an operations briefing sheet: quiet surface, hard
contrast where it matters, nothing decorative competing with the numbers.

## Personality

Composed, factual, slightly austere. It reports; it does not sell.

## React console direction

The supplied reference remains the composition source: left navigation, five
compact metrics, a black focal metric, paired charts, then a data table.
ENERGY 2 / RHYTHM 2 / MOTION 1 remains unchanged.
Warm white surfaces and one muted olive accent connect the data console to food
and agriculture. Two low-opacity radial washes add depth only behind panels;
no interactive pointer tracking competes with chart inspection. DM Sans uses
compact, legible labels and tabular numbers. Native controls, visible keyboard
focus, and a mobile drawer with a persistent opener replace Streamlit CSS hooks.
The wordmark pairs a circle holding a pulse trace with the name: the same motif as
the console background and the landing page, so both entries read as one product.
React uses the Segoe UI/system sans stack without external font requests for
offline resilience. Background washes are static so data inspection stays calm.

## Palette

| Token | Value | Use |
| --- | --- | --- |
| `bg` | `#f4f4f5` | page |
| `surface` | `#ffffff` | cards, sidebar |
| `ink` | `#111111` | primary text, urgent fill |
| `ink-soft` | `#5f5f5f` | secondary text |
| `hairline` | `#e6e6e9` | borders, dividers, chart grid |
| `fill` | `#f7f7f8` | quiet chips, avatars |
| `muted-bar` | `#c9c9cf` | secondary series |

Two core colors (ink, surface) plus neutral greys. One accent: solid ink fill,
reserved for the single urgent element per screen. No hue anywhere.

## Typography

System stack (`-apple-system, Segoe UI, Roboto, Helvetica, Arial`), tabular
numerals. Reason: zero webfont cost, native rendering, and even figure widths so
price columns scan vertically.

## Motif

Solid ink = urgent. Hairline outline = normal. Repeated in the highlighted KPI,
status pills, the active nav item, and the primary chart series.

Background: a neutral tonal wash plus one faint pulse trace (`#ebebef`, 1.5px,
600x200 tile) that shows only in the gutters between cards. Purpose: gives the
console depth without a colored gradient, and carries the product name. It is
deliberately near-invisible; it is texture, not decoration. No hue, no glow, no
orbs, no grid.

## Dials

`ENERGY 2 / RHYTHM 2 / MOTION 1`

- ENERGY 2: assertive type scale and one black card, but no ornament.
- RHYTHM 2: KPI strip, then a chart pair, then a table; sections differ, page
  does not fragment.
- MOTION 1: hover and focus states only. No reveals, no parallax.

## Component rules

- Radius 18px on cards, 14px on controls, 10px on sidebar nav items, 999px only on
  status pills. The navigation is a square-ish row, not a pill: the pill shape is
  reserved for status.
- One shadow value, used only on the focused KPI. Navigation items are flat; the
  active row is a solid ink fill with no shadow.
- The wordmark mark is a circle, matching the landing page and favicon; no rounded
  square.
- Charts: ink primary series, `muted-bar` secondary, hairline axes, no gridlines
  except the radar's scale rings (they carry the scale, not decoration).
- Layout is container-based: the KPI strip uses `auto-fit`, and the overview
  chart/radar pair wraps to a single column when the container drops below
  ~660px. No viewport breakpoints drive the data layout.
- Navigation is a persistent sidebar on desktop. Below 950px it becomes a drawer
  opened by a visible menu button, closed by Escape, its backdrop, or a nav click;
  the drawer is never the only way to reach the active view.

## Landing page direction

Source: the dark editorial reference supplied by the product owner (large centered
wordmark, full-bleed photograph sections, statement blocks). Adopted composition:
oversized two-line headline, real product fragment on the first screen, full-bleed
market photograph, staggered cells, plain source table, quiet close.

Dials for this page: `ENERGY 3 / RHYTHM 2 / MOTION 2`. Energy is higher than the
console because a landing page must announce itself; rhythm reuses the console's
restrained pairing; motion stays at reveals, and stops completely under
`prefers-reduced-motion`. No endless loop: a moving photograph without a pause
control would fail the accessibility gate.

Palette: near-black ground `#0c0e0a`, raised `#15180f` and `#1d2117`, ink `#f1f2ea`,
soft `#b6bba9`, one accent `#b6c98f` used only on actions and the flagged pill.
The accent is the same family as the console's olive, so the two pages read as one
product. Type: Switzer for both display and text, because the fragment labels are
interface labels and the marketing voice should match them.

Reason per decision: dark ground isolates the data and the photographs; one accent
marks action and anomaly only; the product fragment sits on the first screen
because the claim is that the numbers exist and can be checked; photographs are real
Indonesian markets, credited, and never pass as customers or as the product.

The wordmark is a pulse line in a rounded square: the product name is a pulse, and
the trace is the same motif as the console background. Wordmark and mark are
text-only plus that drawing; no invented brand assets.
