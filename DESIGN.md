# LostPile — Archive Instrument

Archive Instrument treats the island as a physical index card pulled from a warm archive, not as a pane of glass floating above the desktop. The surface is card stock: a vertical stock gradient, an almost invisible paper grain, a crisp hairline trim, and a single inner rule under the top edge. Cream ink carries the wordmark and labels, while IBM Plex Mono carries every number, timestamp, and control so the instrument always reads as measured data rather than decoration. Accent is a rubber-stamp ink: it appears only in the accent bleed on the left edge, in meters, and in focus rings. Nothing glows, nothing blurs, nothing floats without a sheet beneath it.

## Stocks

Each stock is a complete paper/ink pairing. Keys are stable in `config.json`; the UI labels are display-only.

| Key | Label | Surface (top → bottom) | Ink | Rule | Paper | Shadow |
| --- | --- | --- | --- | --- | --- | --- |
| `liquid-glass` | Smoke | `#26221B` → `#14120E` | `#F1EBDD` | `ink @ 13%` | `#17150F` | `#000 @ 45%` |
| `obsidian` | Card Stock | `#151311` → `#0A0908` | `#F1EBDD` | `ink @ 13%` | `#0C0B0A` | `#000 @ 45%` |
| `frosted` | Vellum | `#F6F1E6` → `#E4DCCB` | `#1C1913` | `ink @ 14%` | `#EFE9DC` | `#000 @ 35%` |
| `midnight` | Blueprint | `#1D262D` → `#10161B` | `#E7EEF0` | `ink @ 13%` | `#121A20` | `#000 @ 45%` |

Strong rules use roughly twice the rule alpha. `card_bg` and `card_hi` are ink washes (or white washes on Vellum), never new hues. `slip_lo` is the lowest recessed slip color. `paper` is always opaque; `shadow` keeps a fixed alpha per stock.

## Typography

Two families, no substitutions. Instrument Serif is the voice; IBM Plex Mono is the instrument.

| Role | Family | Size | Weight | Tracking | Usage |
| --- | --- | --- | --- | --- | --- |
| Wordmark | Instrument Serif | 16 | Regular | 0 | Card header "LostPile" only |
| Section | Instrument Serif | 18–20 | Regular | 0 | Preferences header (20), section headings (18) |
| Clock | IBM Plex Mono | 32 | DemiBold | -0.5px | Idle clock |
| Pill data | IBM Plex Mono | 13–14 | Medium / DemiBold | 0.2px on the clock | Pill track title 13, pill clock 14 |
| Card data | IBM Plex Mono | 11–14 | DemiBold / Medium | 0 | Track title 14, subtitle 11, weekday 11 |
| Body | IBM Plex Mono | 10–12 | Regular | 0 | Peek body 10, notification title 12, notification body 10 |
| Data | IBM Plex Mono | 9–10 | Medium | 0 | Battery text 10, header date 10, scrubber times 9 |
| Label | IBM Plex Mono | 9 | Medium | 0.9px | Uppercase status labels, "ALL QUIET" |

Instrument Serif appears in exactly two places: the card wordmark at 16px and the Preferences header/section headings. Every other string — every number, timestamp, label, and control — is IBM Plex Mono. Numerals are tabular in Plex Mono, so no font-feature tricks are needed. Nothing is italic.

Type scales by context, not by viewport width: the pill tops out at 14px mono, the card at 14px mono plus the 32px clock, and only Preferences uses serif above the wordmark. Line height is 1.35 for body and 1.1 for display. Never center-align multi-line data; labels may be centered only when they are one line.

## Spacing and layout

All spacing is a multiple of 4px. Rules and hairlines occupy their own pixel and never consume a spacing step.

| Token | Value | Use |
| --- | --- | --- |
| `space-1` | 4px | Icon-to-label, rule offset from edge |
| `space-2` | 8px | Inner padding of compact controls |
| `space-3` | 12px | Pill horizontal padding |
| `space-4` | 16px | Card padding, section gaps |
| `space-5` | 24px | Between card groups |
| `space-6` | 32px | Page margins in Preferences |
| `rule` | 1px | Hairline, inner top rule, segment gaps |

The pill is 36px tall (34 for the notch, 29 for slim) with a 118px floor (210px for slim); the notch variant is flush to the top edge. Expanded cards grow downward only. Horizontal alignment uses a single left gutter; data columns are right-aligned against that gutter, never floated to arbitrary centers.

## Surface recipe

Every sheet is built in the same order: stock gradient, grain, hairline, inner rules, content. A sheet may have exactly one offset slip behind it. The slip is a flat `slip_lo` fill with the same 1px rule as the sheet; its edge is implied by the sheet shadow. Paper regions (settings pages, receipt bodies) use the opaque `paper` token so text contrast does not depend on wallpaper luminance.

## Components

- **Pill.** A single capsule of card stock with a 1px hairline. Height is fixed at 36px (34 notch, 29 slim), width springs from a 118px floor (210 slim). Content order: a 12px accent stamp, a 1×14 perforation rule, then either the artwork + mono title + `EqBars` (media) or 24×14 mascot eyes + 14px mono clock (idle), a spacer, a segmented battery gauge, and a 12px DND stamp. Side margins are 12px with 9px gaps. Hover draws a 1px accent underline at 42% width; the sheet never moves.
- **Peek.** The pill grows in place to at least 48px tall. A 3px accent tab sits against the left edge, then a 28px stamped icon square, a 1×24 rule, a two-line mono column, and a 16-segment meter instead of a continuous bar. Content enters with the window's own fade-and-lift; the peek does not animate itself.
- **Card stack.** Expanded mode is one 368px sheet on a 384px composition: a single slip 4px in and 5px down at `slip_lo`, with the sheet offset 8px from the left edge and a 1px rule on both. Never nest rounded cards inside rounded cards; sections are separated by full-width 1px rules.
- **Dog-ear.** One clipped corner per surface: 12px on the sheet, 10px on artwork. A flat filled triangle with a 1px diagonal, no shadow.
- **Square icon buttons.** 26×26px squares, 2px radius, transparent fill, 1px `rule` border, 13px icon. Hover fills `card_hi` and draws the accent border; press translates the content 1px. Active state is a 16% accent fill with an accent border. Focus draws the accent ring.
- **Segmented battery.** Four 3×7 segments with 1px gaps and 0.5px radius. Filled segments use the status color, empty segments use `rule`; charging adds a 1px accent underline beneath the gauge instead of a glyph.
- **Receipt notification.** A narrow receipt strip: 2px accent tab at the left edge, a 1px dashed rule above, a 24px stamped icon square, mono title and body, and a square dismiss control. No rounded toast chrome.

## Interaction states

- **Pill** is the resting state: no border pulse, no idle shimmer. Mascot eyes may move.
- **Peek** is transient and always returns to pill; it never becomes the expanded card.
- **Expanded** pauses peeks and shows the full card stack. Collapse is explicit or time-based, never accidental.
- **Hover** lifts `card_bg` by one step and never moves layout; the pill also fades in its 1px accent underline. **Pressed** drops it by one step and may translate content 1px.
- **Focus** is an accent ring plus paper gap. Keyboard focus follows visual order and is never hidden.
- **Disabled** keeps ink at `muted` and removes hover; it does not lower opacity below readable contrast.
- **DND** is a stamped label on the sheet, not a color wash over the whole island.

## Motion

- Springs drive size and position; durations stay in the 140–320ms band with no overshoot beyond 4%.
- Content enters with opacity plus a 4–8px translation along one axis. Never scale text.
- Peek dismissal reverses the entrance; card collapse is a single spring, not a sequence.
- Accent stamps fade in over 120ms and never pulse. No looping animation except the mascot eyes.
- Respect reduced motion: replace springs and translations with a 120ms fade.

## Accessibility

- Ink on paper must meet WCAG AA for the sizes in use; the Vellum stock is the contrast floor.
- Focus is always visible: 1px accent ring with a 1px paper gap, never a color-only state change.
- Never encode battery or media state by color alone; pair it with a text label or segment count.
- Icon-only controls are 26×26px squares inside the card and always carry an accessible name; the island shell itself is the tap target for expand/collapse.
- Text uses system font metrics from the bundled families, so no glyph fallback roulette.
- The UI must remain legible with compositor blur disabled and with opacity at its 0.3 floor.

## Shader notes

`glass_shell.frag` keeps its interface exactly: `#version 440`, inputs `vUv`, output `fragColor`, and the std140 block `buf` with `uDims`, `uRadii`, `uTopColor`, `uBottomColor`, `uBorderColor`, `uAccentColor` in that order. QML uniform names must not change.

The look is rebuilt from four cheap layers:

1. A vertical `mix(uTopColor, uBottomColor, vUv.y)` stock gradient.
2. Fine asymmetric grain (hash noise at 0.012) plus a low-frequency fiber (`sin(gl_FragCoord.y * 0.9) * 0.004`), both achromatic.
3. A crisp 1px hairline border from the existing SDF, plus an inner top rule at 4px (skipped on notch tops) and a darker 1px inner bottom edge for sheet thickness.
4. A left-edge accent stamp bleed: `smoothstep(0.18, 0.0, vUv.x)` scaled by accent alpha and `uDims.w`.

Output is premultiplied: `vec4(rgb * alpha, alpha) * qt_Opacity`. There are no additive highlights, no specular rim, and no bloom.

## File map

- `lostpile/ui/fonts.py` — registers bundled TTFs, returns display/mono families.
- `lostpile/ui/fonts/` — Instrument Serif Regular, IBM Plex Mono Regular/Medium/SemiBold, OFL licenses.
- `lostpile/ui/theme.py` — frozen `ThemeTokens` and the four stock palettes.
- `lostpile/ui/bridge.py` — island controller; theme, type, and battery color properties.
- `lostpile/ui/settings.py` — preferences controller; preset labels and token properties.
- `lostpile/ui/shaders/glass_shell.frag` — card-stock fragment shader and compiled `.qsb`.
- `lostpile/core/config.py` — defaults; the default shape is now `squircle` (Card).
- `tests/test_ui_helpers.py`, `tests/test_state.py` — font bundling, token, and battery color contracts.
- `DESIGN.md` — this document.

## Non-goals

- No glassmorphism: no frosted translucency, no specular rims, no ambient bloom.
- No emoji anywhere in the UI, labels, or notifications.
- No italic headers and no synthetic obliques.
- No nested rounded cards; one sheet, one slip, one card.
- No fake chrome: no bevels, no metal, no gradient buttons, no drop shadows on text.
- No new theme keys, no new shader uniforms, and no new font families without updating this document.
