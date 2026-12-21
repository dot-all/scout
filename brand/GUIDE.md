# Scout brand guide

## Idea

The mark is called **Vigía** (lookout): an open eye that keeps watch for you. The one-second message is attention.

The o of Scout is an open eye whose pupil sits forward, looking ahead. The wordmark is the logo, and the symbol is simply its o, so the two can never drift apart.

## Construction

48-unit master (`symbol.svg`):

| Part | Geometry |
| --- | --- |
| Ring | Centre (24, 24), centreline radius 15.5, stroke 7 (outer 19, inner 12) |
| Pupil | Radius 6.5, centre (27.95, 22.56): 4.2 units from the ring centre at -20 degrees, forward and slightly up |
| Air | 1.3 units between pupil and ring at the closest point |

The offset is what makes it an eye that looks ahead and not a target: never centre the pupil. The o of the wordmark uses exactly these proportions at x-height.

The small drawings are separate, not scaled copies:

- `symbol-32.svg`: ring r 10.5 stroke 5, pupil r 4 at (18.5, 15).
- `symbol-16.svg`: ring r 6 stroke 2, pupil r 2 pushed to (10, 7) so the offset survives.

**Wordmark.** "Scout" is a drawn monoline with round caps, stroke 7.6 on a 40-unit x-height. Its pupil is the only accent. It is not a font: do not retype it and do not replace the o with a plain letter.

## Clear space and minimum sizes

- Clear space: half the cap height on every side.
- Lockup: at least 20 px tall on screen.
- Where only a square fits (icon, avatar, favicon, collapsed sidebar), use the symbol.

| Display size of the symbol | File |
| --- | --- |
| 16 to 23 px | `symbol-16.svg` |
| 24 to 47 px | `symbol-32.svg` |
| 48 px and up | `symbol.svg` |

## Colour

| Name | Hex | Role |
| --- | --- | --- |
| Ink | `#15181B` | Mark and text on light; dark background; icon tile |
| Paper | `#F3F2EE` | Light background; mark and text on dark |
| Pacífico | `#0B7372` | Pupil on light; interface accent, light theme |
| Pacífico light | `#4FC2BC` | Pupil on dark and on the icon tile; interface accent, dark theme |
| Muted | `#575A5E` / `#A3A6A9` | Secondary text, light / dark |

Flat colour only: no gradients, shadows or outlines on the mark.

### Contrast

WCAG AA asks 4.5:1 for normal text and 3:1 for large text and graphics.

| Pair | Foreground | Background | Ratio |
| --- | --- | --- | --- |
| Ink on paper, paper on ink | `#15181B` | `#F3F2EE` | 15.9:1 |
| Muted on page, light | `#575A5E` | `#F3F2EE` | 6.2:1 |
| Muted on page, dark | `#A3A6A9` | `#141719` | 7.4:1 |
| Pacífico on paper | `#0B7372` | `#F3F2EE` | 5.1:1 |
| Pacífico light on ink | `#4FC2BC` | `#15181B` | 8.3:1 |
| Label on button, light | `#FFFFFF` | `#0B7372` | 5.7:1 |
| Label on button, dark | `#141719` | `#4FC2BC` | 8.4:1 |
| Accent text on soft fill, light | `#0A6665` | `#DCEDEB` | 5.6:1 |
| Accent text on soft fill, dark | `#7AD3CE` | `#1D2E2E` | 8.1:1 |

## Light and dark

- Light backgrounds: `lockup.svg`, `symbol.svg`.
- Dark backgrounds: `lockup-dark.svg`, `symbol-dark.svg`.
- Photos, coloured fields or single-ink printing: `lockup-mono.svg`, `symbol-mono.svg`.

The mono files use `currentColor`, which takes the text colour only when the SVG is inlined. Loaded through `<img>` or CSS `url()` it renders black.

## Type

No web fonts.

```
font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
```

- Headings 700, labels and buttons 600, body 400. Sentence case.
- Amounts, dates and tender codes: `font-variant-numeric: tabular-nums`.
- Tone: alert but calm. Keep the accent for the one primary action of a view.

## Do and don't

Do:

- Use the supplied files, with clear space and a plain background.
- Switch to the small drawings below 48 px.

Don't:

- Centre the pupil, or rotate, mirror or stretch the mark.
- Recolour it, or add gradients, shadows or outlines.
- Set "Scout" in a font in place of the drawn wordmark, or put the symbol next to the wordmark: the wordmark already contains it.
- Use an app icon where a maskable one is asked for.

## Files

| File | Use |
| --- | --- |
| `symbol.svg`, `symbol-dark.svg`, `symbol-mono.svg` | Symbol, 48 px and up |
| `symbol-32.svg`, `symbol-16.svg` | Small sizes, for light backgrounds |
| `lockup.svg`, `lockup-dark.svg`, `lockup-mono.svg` | Wordmark, the main logo |
| `favicon.svg` | Browser tab; switches colours under `prefers-color-scheme: dark` |
| `icon-macos.svg` | macOS app icon: 824 px tile inside the 1024 canvas |
| `icon-windows.svg` | Windows and Linux app icon, 1024 master |
| `icon-maskable.svg` | 1024, full-bleed square, symbol inside the central 80% circle |
| `og-card.svg` | 1200 x 630 social card |
| `tokens.css` | Brand palette as CSS variables |
| `preview.html` | All assets on light and dark |

Export notes:

- `apps/engine/packaging/icons/` holds the packaged icons: `scout.icns` from `icon-macos.svg`, `scout.png` (512) from `icon-windows.svg` and `scout.ico` with 48, 64, 128 and 256 px frames from `icon-windows.svg`. Its 16, 24 and 32 px frames draw the small symbols on the same ink tile, because an ink ring without a tile would vanish on a dark taskbar.
- Web manifest: list `icon-windows.svg` exports with purpose `any` and `icon-maskable.svg` exports (192 and 512 PNG) with purpose `maskable`, as separate entries.
- Social networks generally do not accept SVG previews: export `og-card.svg` to PNG. Its tagline is live text in the system font.

## Interface

The app keeps neutral surfaces and takes its default accent from this palette ("Vigía" under Settings > Color theme). People can choose another accent; the mark keeps its own colours in every theme.

- Red is for danger, green for success and amber for warning. None of them is ever the accent, and the accent never means success: status always carries a label too.
- `--accent-text` is accent-coloured text; `--accent-ink` is the label on a solid accent button.
- `--line` is below 3:1. Do not use it as the only boundary of a control.
