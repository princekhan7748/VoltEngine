# VoltEngine Logo Library

The VoltEngine identity, separated from the master brand board into individual
logo types and ready-to-use images.

Source artwork: `source/VoltEngine-brand-board.png` (1536 × 1024).
Every file here is a raster extraction of that board — no vector (SVG) master
exists in the source, so do not treat the 512 px icons as vector-quality art.

![Logo overview](overview.png)

## Structure

```
logo/
├── overview.png                      contact sheet of every asset
├── source/
│   └── VoltEngine-brand-board.png    original brand board
├── primary-lockup/                   mark + wordmark, for light backgrounds
├── compact-lockup/                   tighter horizontal lockup, for light backgrounds
├── reversed-lockup/                  mark + wordmark, for dark/navy backgrounds
├── mark/                             symbol only (tower + swoosh)
├── wordmark/                         "VoltEngine" type only
├── badge/                            rounded outline badge / sticker
├── app-icon/                         app icon tiles and square sizes
└── colors/                           brand color reference strip
```

## Types and files

| Type | Files | Background | Typical use |
| --- | --- | --- | --- |
| Primary lockup | `primary-lockup/voltengine-lockup-primary.png`<br>`...-transparent.png` | White / transparent | Default logo on light surfaces |
| Compact lockup | `compact-lockup/voltengine-lockup-compact.png`<br>`...-transparent.png` | White / transparent | Tight headers, nav bars, footers |
| Reversed lockup | `reversed-lockup/voltengine-lockup-reversed.png`<br>`...-transparent.png` | Navy `#10243A` / transparent | Logo on dark or navy surfaces |
| Mark | `mark/voltengine-mark-primary.png`<br>`...-primary-transparent.png`<br>`...-reversed.png`<br>`...-reversed-transparent.png` | White, navy, transparent | Avatars, watermarks, small spaces |
| Wordmark | `wordmark/voltengine-wordmark-primary.png`<br>`...-primary-transparent.png`<br>`...-reversed.png`<br>`...-reversed-transparent.png` | White, navy, transparent | When the name alone is needed |
| Badge | `badge/voltengine-badge-outline.png`<br>`...-outline-transparent.png` | White / transparent | Stickers, favicons, stamps |
| App icon | `app-icon/voltengine-app-icon-dark-tile.png`<br>`...-dark-tile-transparent.png`<br>`...-dark-{512,256,128,64,32}.png`<br>`...-light-tile.png`<br>`...-light-{512,256,128,64,32}.png` | Navy tile / white tile | Desktop & web app icons |
| Colors | `colors/voltengine-brand-colors.png` | Navy | Palette reference |

## Brand palette

| Color | Hex | RGB |
| --- | --- | --- |
| Navy (primary) | `#10243A` | 16, 36, 58 |
| Blue (secondary) | `#2878B9` | 40, 120, 185 |
| Gold (accent) | `#F2C94C` | 242, 201, 76 |
| White | `#FFFFFF` | 255, 255, 255 |

The navy and gold values are used as the exact background colors of the
`*-reversed*`, icon, and color-strip files.

## Choosing an asset

- **Light surfaces:** primary lockup, compact lockup, primary mark / wordmark,
  outline badge.
- **Dark or navy surfaces:** reversed lockup, reversed mark / wordmark. The
  reversed files are white + blue on navy, matching the brand board's bottom band.
- **Icons:** `app-icon/*-dark-*` is the navy icon (white tower); `app-icon/*-light-*`
  is the white icon (navy tower). Use the 512/256/128/64/32 sizes for platform
  packs. The native tile is 214 × 202 px; the 512 px versions are upscaled from
  that tile.
- **Monochrome / one-color contexts:** the outline badge is navy line art with
  transparent interior; it works on white and light tints.

## Usage notes (recommendations)

- Keep the aspect ratio; never stretch or squash.
- Leave clear space around the lockup at least equal to the height of the tower
  mark's base bar.
- Prefer the transparent files for layout; the opaque files already include the
  correct white or navy background.
- The transparent PNGs intentionally have transparent counters (inside of `o`,
  `e`, `g`, and the open triangles of the tower). This is standard logo behavior
  and looks correct on any solid light surface; use the reversed files for dark
  surfaces rather than recoloring.
- Minimum sizes for legibility: primary lockup ≈ 240 px wide, compact lockup
  ≈ 160 px wide, wordmark ≈ 120 px wide, mark ≈ 32 px.

## Technical notes

- All crops were taken from the 1536 × 1024 board at 1:1; opaque variants have a
  24 px background margin, transparent variants an 8 px transparent margin.
- Transparent edges were extracted with color-to-alpha keying against the board
  background, with solid artwork interiors restored to exact brand colors.
- The app icon squares composite the keyed mark on a uniform brand-colored
  canvas, so there is no tile seam or corner halo.
- Report any logo that looks wrong at large size — the source is raster, and
  only the board itself is authoritative.
