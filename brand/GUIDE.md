# Scout brand guide

## Idea

Scout is a radar of Chilean public tenders for small businesses. The mark is the queltehue (southern lapwing), the bird that calls out before anyone else has noticed: the lookout that warns first.

It is drawn as a radar. The head is a circle, the eye sits at its centre, a half ring on the right is the sweep, a long crest leaves the top and a red-banded beak closes the two tangents. The one-second message: something is watching for you.

## Construction

Units are those of `symbol.svg` (the glyph spans x 6 to 204, y 30 to 168).

| Part | Geometry |
| --- | --- |
| Head | Circle, centre (112, 112), radius 56 |
| Eye opening | Radius 23, same centre |
| Iris | Radius 14, red |
| Radar sweep | Right half ring between radius 30 and 38, cut out of the head |
| Crest | Two curves from the top of the head to a point at (6, 30) |
| Beak | Straight tangent edges to a tip at (204, 118); red band, ink point |

The sweep and the eye are real holes, so the background shows through them.

The small drawings are separate, not scaled copies:

- `symbol-32.svg`: centre (15, 19), radii 3, 5, 7, 9 and 11, so eye, rings and sweep fall on whole pixels.
- `symbol-16.svg`: radii 2, 4 and 6. The sweep and the ink beak point are dropped.

**Fidelity to the bird.** A real queltehue has a grey crown and a black forehead. The mark does not show them. A second tone on the head would disappear at small sizes, would not survive one-colour printing and would compete with the eye and the sweep. The head stays one solid colour on purpose.

**Wordmark.** "Scout" is drawn as filled paths built from circles and straight stems, 11 units thick. It is not a font and needs none. Do not retype it.

## Clear space and minimum sizes

- Clear space: keep a margin of one quarter of the head diameter (about one fifth of the glyph height) free on all sides of the symbol or lockup.
- Lockup: at least 24 px tall (about 90 px wide). In print, 8 mm tall.

| Display size of the symbol | File |
| --- | --- |
| 16 to 23 px | `symbol-16.svg` |
| 24 to 47 px | `symbol-32.svg` |
| 48 px and up | `symbol.svg` |

Use the small drawings at exactly 16 or 32 px (or whole multiples) where you can; other sizes soften the edges.

## Colour

| Name | Hex | Role |
| --- | --- | --- |
| Ink | `#17191B` | Mark and text on light; dark background; icon tile |
| Bone | `#F5F2EA` | Light background; mark and text on dark |
| Eye red | `#C4212B` | The only accent in the mark: iris and beak band |
| Wing grey | `#55524D` | Secondary text on light, such as the social card tagline |

### Contrast

WCAG AA asks 4.5:1 for normal text and 3:1 for large text and graphics.

| Foreground | Background | Ratio | Use |
| --- | --- | --- | --- |
| Ink `#17191B` | Bone `#F5F2EA` | 15.8:1 | Any text |
| Bone `#F5F2EA` | Ink `#17191B` | 15.8:1 | Any text |
| Wing grey `#55524D` | Bone `#F5F2EA` | 7.0:1 | Any text |
| Eye red `#C4212B` | Bone `#F5F2EA` | 5.2:1 | Any text |
| White `#FFFFFF` | Eye red `#C4212B` | 5.8:1 | Buttons on light |
| Eye red `#C4212B` | Ink `#17191B` | 3.0:1 | Graphics only, as in the mark. Never text |

## Light and dark

- Light backgrounds: `lockup.svg`, ink mark with red accents.
- Dark backgrounds: `lockup-dark.svg`, bone mark with the same red.
- Photos, coloured fields or single-ink printing: `lockup-mono.svg` or `symbol-mono.svg` in ink or bone, whichever contrasts more. In one colour the beak becomes a single shape held off the head by a wider gap.

Files that use `currentColor` take the text colour only when the SVG is inlined in the page. Loaded through `<img>` or CSS `url()`, `currentColor` renders black, so on dark backgrounds use `lockup-dark.svg` or inline the SVG.

## Type

No web fonts.

```
font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
```

- Headings: 700.
- Body and labels: 400. Use 600 for emphasis and buttons.
- Amounts, dates and tender codes: `font-variant-numeric: tabular-nums`.
- Interface copy is Spanish; sentence case.

## Do and don't

Do:

- Use the supplied files.
- Give the mark its clear space and a plain background.
- Switch to the small drawings below 48 px.
- Keep the bird facing right.

Don't:

- Recolour the red, or add gradients, shadows or outlines.
- Rotate, mirror or stretch the mark.
- Fill in the eye opening or the sweep.
- Set "Scout" in a font next to the symbol in place of the drawn wordmark.
- Use the standard icon where a maskable one is asked for.

## Files

| File | Use |
| --- | --- |
| `symbol.svg` | Glyph at 48 px and up; inline it to inherit the text colour |
| `symbol-mono.svg` | One-colour glyph |
| `symbol-32.svg`, `symbol-16.svg` | Small sizes |
| `favicon.svg` | Browser tab; switches ink to bone in a dark colour scheme |
| `icon.svg` | Standard app icon, 1024, rounded corners, edge to edge |
| `icon-maskable.svg` | 1024, square, mark inside the central 80% circle |
| `lockup.svg`, `lockup-dark.svg`, `lockup-mono.svg` | Symbol with wordmark |
| `og-card.svg` | 1200 x 630 social card |
| `tokens.css` | Proposed interface variables |
| `preview.html` | All assets on light and dark, with mask shapes |

Export notes:

- Web manifest: list `icon.svg` exports with purpose `any` and `icon-maskable.svg` exports (192 and 512 PNG) with purpose `maskable`, as separate entries.
- Stores and touch icons that apply their own mask and reject transparency (iOS 1024, apple-touch-icon): export `icon.svg` with the `rx` attribute removed.
- Native Android adaptive icons crop harder than web maskable icons: the foreground must fit a 66 dp circle within 108 dp. For that layer, take the group from `icon-maskable.svg`, set `transform="translate(228 270) scale(2.68)"`, and supply ink as the background layer.
- Social networks generally do not accept SVG previews: export `og-card.svg` to PNG. Its tagline is live text in the system font, so export once on one machine and ship the PNG.

## UI tokens

Proposed values for the app's existing variables, identical to `tokens.css`. The app has not been edited.

| Variable | Light | Dark | Role |
| --- | --- | --- | --- |
| `--bg` | `#F5F2EA` | `#17191B` | Page |
| `--surface` | `#FFFFFF` | `#1F2225` | Cards, inputs |
| `--side` | `#ECE8DD` | `#121415` | Sidebar |
| `--line` | `#D9D4C7` | `#33373C` | Decorative dividers |
| `--ink` | `#17191B` | `#F5F2EA` | Text |
| `--accent` | `#17191B` | `#ECECF1` | Primary actions, focus |
| `--accent-soft` | `#ECECEF` | `#26282B` | Selected and highlighted fills |
| `--accent-text` | `#17191B` | `#F5F2EA` | Accent-coloured text on page, surface, side or soft fill |
| `--ok` | `#1E6B45` | `#6CC795` | Success, open |
| `--warn` | `#8A5300` | `#E3B25C` | Closing soon |
| `--danger` | `#A8114A` | `#FF86B0` | Errors, destructive actions |

Rules:

- `--accent-text` is accent-coloured text, not the label on a solid accent button. Button labels on `--accent` are `#FFFFFF` in light (5.8:1) and `#17191B` in dark (5.7:1). Check how the app uses the variable before applying.
- Colours carry meaning: red is for danger, green for success and amber for warning. The brand red stays in the mark and never becomes the interface accent, so a download or save button is never red. The accent is ink by default and users can pick indigo, ocean, violet or teal; none of the choices may be red, green or amber.
- `--line` is below 3:1. Do not use it as the only boundary of an input or control.

| Pair | Light | Dark |
| --- | --- | --- |
| `--ink` on `--bg` | 15.8 | 15.8 |
| `--ink` on `--surface` | 17.6 | 14.3 |
| `--ink` on `--side` | 14.4 | 16.5 |
| `--accent-text` on `--bg` | 15.8 | 15.8 |
| `--accent-text` on `--accent-soft` | 15.0 | 13.2 |
| `--accent` on `--bg` | 15.8 | 15.0 |
| `--ok` on `--bg` | 5.8 | 8.6 |
| `--warn` on `--bg` | 5.7 | 9.1 |
| `--danger` on `--bg` | 6.6 | 7.8 |
