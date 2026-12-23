# Scout brand guide

## Idea

The mark is **Haz de luz** (beam of light): light enters a solid mass and reveals one point. Scout is about searching and discovering opportunities in Mercado Público, both tenders (Licitaciones) and Compra Ágil.

- Name of the product: Scout.
- Descriptor: **Licitaciones y Compra Ágil**.
- Tagline: **Di qué vendes. Scout encuentra dónde ofertar.** In English: "Say what you sell. Scout finds where to bid."

## Construction

512-unit master (`symbol.svg`):

| Part | Geometry |
| --- | --- |
| Mass | Soft square from 40 to 472 on both axes |
| Beam | A wedge with its rounded apex near (130, 130), opening to the bottom right and running off the mass |
| Point | Circle of radius 78 at (350, 350), inside the beam |

One flat path, one colour. The small drawings are separate, snapped to the pixel grid, not scaled copies:

- `symbol-32.svg` for 24 to 47 px.
- `symbol-16.svg` for 16 to 23 px.
- `symbol.svg` from 48 px up.

**Wordmark.** "Scout" is drawn as outlines inside the lockup files. Do not retype it in a font.

## Clear space and minimum sizes

- Clear space: a quarter of the symbol's width on every side.
- Lockup: at least 20 px tall on screen.
- Where only a square fits (icon, avatar, favicon, collapsed sidebar), use the symbol.

## Colour

| Name | Hex | Role |
| --- | --- | --- |
| Indigo | `#4338CA` | Mark on light; interface accent, light theme |
| Indigo night | `#14122E` | Wordmark on light |
| Indigo light | `#A5A8FF` | Mark on dark; interface accent, dark theme |
| Indigo paper | `#F3F3FF` | Wordmark on dark |
| Icon top, bottom | `#6366F1`, `#3730A3` | App icon tile gradient |
| Icon highlight | `#E0E3FF` | Far end of the beam on the app icon |

The mark is flat. Gradients and shadows belong to the app icon only.

### Contrast

WCAG AA asks 4.5:1 for normal text and 3:1 for large text and graphics.

| Pair | Foreground | Background | Ratio |
| --- | --- | --- | --- |
| Mark, light | `#4338CA` | `#FFFFFF` | 7.9:1 |
| Mark, dark | `#A5A8FF` | `#0B0B0E` | 9.0:1 |
| Wordmark, light | `#14122E` | `#FFFFFF` | 18.2:1 |
| Wordmark, dark | `#F3F3FF` | `#0B0B0E` | 17.9:1 |
| Accent text on soft fill, light | `#3730A3` | `#ECEBFB` | 8.4:1 |
| Accent text on soft fill, dark | `#B9BBFF` | `#1F1E35` | 9.0:1 |
| Muted text, light | `#5B5A68` | `#FFFFFF` | 6.8:1 |
| Muted text, dark | `#A09EAC` | `#0B0B0E` | 7.5:1 |
| Small symbol in `.ico` frames | `#6366F1` | white / `#202124` | 4.5:1 / 3.6:1 |

## Light and dark

- Light backgrounds: `lockup.svg`, `symbol.svg`.
- Dark backgrounds: `lockup-dark.svg`, `symbol-dark.svg`.
- Single-ink printing or coloured fields: `lockup-mono.svg`, `symbol-mono.svg`.

The mono files use `currentColor`, which takes the text colour only when the SVG is inlined. Loaded through `<img>` or CSS `url()` it renders black.

## Interface

- Surfaces stay neutral. **Primary buttons are ink** (near black on light, near white on dark), everywhere in the app.
- Indigo marks the logo and small details: links, selection, focus, progress and the search caret.
- People can choose another accent under Settings; the mark keeps its own colours in every theme.
- Red is for danger, green for success, amber for warning and sky blue for "sent". None of them is ever the accent, and status always carries a label too.

## Type

No web fonts.

```
font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
```

- Headings 650 to 700, labels and buttons 600, body 400. Sentence case.
- Amounts, dates and tender codes: `font-variant-numeric: tabular-nums`.
- Tone: plain and direct. Talk about searching, finding and opportunities.

## Do and don't

Do:

- Use the supplied files, with clear space and a plain background.
- Switch to the small drawings below 48 px.

Don't:

- Rotate, mirror or stretch the mark, or move the point.
- Recolour it outside the palette above, or add outlines, gradients or shadows to the flat mark.
- Set "Scout" in a font in place of the drawn wordmark.
- Use an app icon where a maskable one is asked for.

## Files

| File | Use |
| --- | --- |
| `symbol.svg`, `symbol-dark.svg`, `symbol-mono.svg` | Symbol, 48 px and up |
| `symbol-32.svg`, `symbol-16.svg` | Small sizes |
| `lockup.svg`, `lockup-dark.svg`, `lockup-mono.svg` | Symbol and wordmark, the main logo |
| `favicon.svg` | Browser tab; switches colour under `prefers-color-scheme: dark` |
| `icon-macos.svg` | macOS app icon: 824 px tile inside the 1024 canvas |
| `icon-windows.svg` | Windows and Linux app icon, tighter crop |
| `icon-maskable.svg` | 1024, full bleed, point inside the central 80% circle |
| `og-card.svg`, `og-card.png` | 1200 x 630 social card |
| `tokens.css` | Palette as CSS variables |
| `preview.html` | All assets on light and dark |

Export notes:

- `apps/engine/packaging/icons/` holds the packaged icons: `scout.icns` from `icon-macos.svg`, `scout.png` (512) from `icon-windows.svg`, and `scout.ico` with 48, 64, 128 and 256 px frames from `icon-windows.svg`. Its 16, 24 and 32 px frames draw the small symbols in `#6366F1` on transparency.
- Web manifest: list `icon-windows.svg` exports with purpose `any` and `icon-maskable.svg` exports (192 and 512 PNG) with purpose `maskable`, as separate entries.
- The text in `og-card.svg` is live text in the system font; publish the PNG.
