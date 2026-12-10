# Export: fonts, page size, DPI, backends

## What the three exports are for

| File | Role | What must hold |
|---|---|---|
| `figure.svg` | editable master | live `<text>`, named `<g id="layer-...">`, `data-src` per element, `viewBox` in natural units |
| `figure.pdf` | submission/preprint | vectors, page width = `canvas.width_px / dpi` inches (or `canvas.page_mm`), embedded font files, extractable text |
| `figure.png` | preview/review | canvas pixel size, requested DPI written as `pHYs` |

The SVG is the source of record. PDF and PNG are replayed from the same
primitive list, so an arrowhead cannot survive in one and vanish in the other.

## Page size

`page_mm = width_px / dpi × 25.4`. With the defaults (1800 px at 300 dpi) the
page is 152.4 mm wide — a single column at most journals. For a 170 mm double
column set `"canvas": {"width_px": 2008, "dpi": 300}` or `"page_mm": 170`.
Height follows the content plus the legend and title block, then a minimum
`min_height_ratio`; the SVG `viewBox` is stretched to that aspect so no blank
band appears in the raster.

## Fonts

1. `ROUTEFIG_FONT=/path/to/font.ttf` wins.
2. Otherwise the runtime is scanned (`fc-list :lang=zh`, common Windows/macOS/
   Linux paths), preferring Noto Sans CJK SC, Source Han Sans, Microsoft YaHei,
   WenQuanYi, PingFang, Droid Sans Fallback.
3. The chosen file is verified against the characters the spec actually uses
   (via `fontTools` cmap). `doctor` prints family, path and `covers_cjk`.
4. `missing_glyphs` fails the check when any character is absent, so a figure
   with boxes instead of Chinese cannot be reported as success.

`font_family` and `font_extra` in `style` add families to the SVG
`font-family` stack for viewers that do not honour the embedded font.

## Backends

| Backend | PDF | PNG | Notes |
|---|---|---|---|
| cairosvg | yes | yes | subset fonts, ToUnicode, keeps arrow polygons; first choice |
| rsvg-convert | yes | — | needs a `pdf` build; second choice |
| Inkscape | yes | — | slow, needs a display-less safe invocation |
| matplotlib | yes | yes | replays the same primitives; `pdf.fonttype=42` embeds TrueType |
| PyMuPDF | — | yes | rasterises the SVG; keeps CJK glyphs |
| pdftoppm | — | yes | last resort from the PDF |

The manifest records `backend` and every failed attempt with its error, so a
reviewer can see which path produced the file.

## DPI and pixels

`png_pixel = [round(canvas.w), round(canvas.h)]` at `dpi`. 1800×936 px at 300 dpi
is 152×79 mm; for a 600 dpi submission set `"dpi": 600` (pixels double, page
size unchanged).

## Colour

Fills and strokes are plain hex, no ICC profile. Medium colours are chosen for
distinguishability in greyscale as well as colour (blue solid / teal dashed /
grey dotted); if a journal requires CMYK, convert in the vector editor from the
SVG — the PDF is RGB by design so the SVG and PDF agree on colour values.
