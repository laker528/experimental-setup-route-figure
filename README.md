# setup-route-figure

A reproducible figure builder for experimental setups, numbered process flows
and staged technical routes. Material in → a layered editable SVG, a vector PDF
with embedded fonts, a 300 dpi PNG, a per-element source map, a check report
and `result.json` out.

## Why it exists

Drawn-by-hand setup figures fail in ways that are hard to see: a unit named in
the text but missing from the picture, a pipe that runs the wrong way, a step
number that no longer matches the method paragraph, a legend colour that does
not match the stream it labels, or an export where the Chinese labels became
boxes. The skill makes those failures checkable: the picture is generated from
a spec that cites the material, and every claim in the spec has an evidence id
that ends up as `data-src` on the SVG element and a row in `source_map.csv`.

## Quick start

```bash
python3 scripts/routefig.py doctor
python3 scripts/routefig.py ingest  --case examples/example_case/case.json --out /app/work
python3 scripts/routefig.py init-spec --case examples/example_case/case.json --out /app/work/spec.json
# review /app/work/spec.json against the material, then:
python3 scripts/routefig.py all --case examples/example_case/case.json \
  --spec /app/work/spec.json --out /app/output
```

`examples/example_case/` is an EXAMPLE case shipped with the skill, not an
official case. `examples/EXAMPLE_OUT/` holds its output, labelled as an example.

## What is checked

Semantic: endpoints, duplicate ids/labels, evidence ids and locators, contiguous
step numbering, stage dependency direction, legend consistency, overloaded
ports, undocumented unknowns. Geometric: text fit, box overlap, canvas bounds,
arrow-to-port contact, pipes crossing unrelated boxes, label collisions,
density, auto-scale. Artifact: live text, layers, `data-src` coverage, CJK glyph
coverage, PDF page size, embedded font files, PDF text layer and round-trip,
PNG pixel size and DPI. See `references/CHECKS.md`.

## Determinism

Same spec + same skill version → same SVG (`sha256` in
`figure_manifest.json`). Layout uses fixed spacing, no random placement and no
learning; text measurement is a fixed Helvetica/CJK advance table, so box sizes
do not drift between runs or machines.

## Runtime

Python ≥ 3.8, standard library only for the core. Optional: `fontTools` (glyph
coverage), `cairosvg` or PyMuPDF (PDF/PNG), `matplotlib` (PDF/PNG fallback),
`openpyxl` (xlsx intake), `pdftotext` (PDF text fallback). `doctor` prints what
is present.

## Layout of the repository

```
SKILL.md                     agent-facing instructions
scripts/routefig.py          CLI
scripts/diagramlib/          implementation (spec, layout, draw, svgio, export, checks, result, intake, extract, fonts, edit)
references/                  schema, extraction protocol, checks, export, troubleshooting
assets/                      lexicon and style presets
examples/                    one example case and its example output
```
