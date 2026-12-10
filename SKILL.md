---
name: setup-route-figure
description: Build an experimental setup (apparatus), numbered process flow, or staged technical-route figure from source material — case JSON, method paragraphs, equipment lists, PDFs, tables — and deliver a layered editable SVG with vector PDF and 300 dpi PNG, a per-element source map, a check report and result.json. Use when a task asks for 实验装置图, 工艺流程图, 物料流向图, 技术路线图, apparatus/PFD/flow-diagram redraw, or an editable figure that must stay traceable to the material. Refuses to invent units, connections, flow direction or step order that the material does not state.
---

# Experimental setup and technical route figures

A setup figure is a set of claims about physical connections. This skill turns
material into a **diagram spec** (units, ports, connections, numbered steps,
stages, evidence), lays it out deterministically, and renders one primitive list
into SVG + PDF + PNG. Legend, arrowheads, numbering and source tags all come
from the same spec, so the picture cannot contradict its legend or its text.

Per case the skill writes:

| File | What it is |
|---|---|
| `figure.svg` | editable master: named layers, live text, `data-src` on every element |
| `figure.pdf` | vector export, page size derived from the canvas, fonts embedded |
| `figure.png` | 300 dpi preview, pHYs tagged |
| `spec.json` | the machine-readable diagram behind the picture |
| `source_map.csv` / `.json` | element → evidence id → locator |
| `figure_checks.json` | semantic, geometric and artifact checks with severities |
| `figure_manifest.json` | primitives, layers, hashes, export backends, PDF font facts |
| `result.json` | case answer: output_contract, elements, encoding, checks, uncertainty |
| `README_FIGURE.md`, `caption.txt` | human-readable summary and caption |

## 0. Locate the skill and the inputs

```bash
SKILL=/skills/weekly-skill        # installed path; adjust if it lives elsewhere
ls "$SKILL/scripts/routefig.py" || SKILL="$(dirname "$(find / -name routefig.py -path '*scripts*' 2>/dev/null | head -1)")/.."
mkdir -p /app/work /app/output
```

Read the actual inputs first: `/input/case.json` and the case `task.md`.
Never infer material from a case id, a figure label or a file name.

```bash
python3 "$SKILL/scripts/routefig.py" doctor            # fonts + export backends
python3 "$SKILL/scripts/routefig.py" ingest --case /input/case.json --out /app/work
```

`ingest` writes `input_inventory.json` (files, PDF pages, tables, images,
existing SVGs, `output_contract`) and `evidence_sources.json` — the registry of
`S1..Sn` snippets with locators that every spec element cites. Use
`output_contract` to name outputs exactly as the case asks.

## 1. Draft the spec, then correct it

```bash
python3 "$SKILL/scripts/routefig.py" init-spec --case /input/case.json \
  --out /app/work/spec.json
```

The draft is heuristic and evidence-tagged: numbered steps, equipment names and
codes, sentences that name two units with a flow verb, phase headings, and
numbers with units near a mention. It is a starting point, not an answer —
`extract_report.json` lists `gaps` (no direction stated, medium undecidable,
missing phases). Read the material and fix the draft:

* **Units** — one entity per physical unit; `code` (R-101) and `label`
  (固定床反应器 R-101) both visible; a duplicate name for two different devices
  must become two ids with distinguishing labels.
* **Ports** — declare `ports` only where the material fixes the connection
  point (`{"id":"in1","side":"left","medium":"liquid"}`). Without ports the
  layout picks a side by flow direction; that is a layout decision, not a
  scientific one.
* **Connections** — `source` upstream, `target` downstream; `medium` from the
  material (liquid / gas / steam / water / energy / signal / solid / waste /
  vacuum); `verb` keeps the material's own word. Regulatory or mechanism-style
  edges add `effect` (`activate` arrow, `inhibit` T-bar, `bind` dot,
  `modify` dashed, `transport`, `convert`), which draws the agreed glyph and
  gains its own legend entry. If the material states no direction, do not
  invent one: leave the pair out, or draw it with `"medium":"unknown"` and
  explain it in `unknowns[]`.
* **Steps** — `order` must be 1..n and match the text, including parallel
  branches (`lane`) and loops (`kind:"loop"`, or a connection whose target has a
  smaller order). A condition on a branch goes in `condition`, never in the
  step label.
* **Stages** — for a technical route: `goal`, `methods`, `inputs`, `outputs`,
  `milestone`, `depends_on` (earlier stages only). A stage without a stated
  output or milestone is a gap to record, not to fill in.
* **Evidence** — every entity, connection, step and stage carries
  `evidence:["S3"]`, and `sources` maps `S3` to `{kind, ref, locator}`.

Minimum shape (full schema: `references/SPEC.md`):

```json
{
  "case_id": "case-0001",
  "title": "固定床加氢评价装置",
  "diagram_type": "apparatus",
  "sources": {"S1": {"kind": "case_text", "ref": "装置清单", "locator": "case.json: units"}},
  "entities": [
    {"id": "R101", "label": "固定床反应器 R-101", "kind": "unit", "shape": "column",
     "params": [{"name": "温度", "value": "320", "unit": "°C", "evidence": ["S1"]}],
     "ports": [{"id": "in", "side": "left", "medium": "liquid"},
               {"id": "out", "side": "right", "medium": "gas"}],
     "evidence": ["S1"]}
  ],
  "connections": [
    {"id": "c1", "source": "E101", "target": "R101", "medium": "liquid",
     "verb": "送入", "label": "180 °C", "evidence": ["S1"]}
  ],
  "legend": [], "unknowns": []
}
```

## 2. Plan before drawing

```bash
python3 "$SKILL/scripts/routefig.py" plan --spec /app/work/spec.json
```

`plan` prints the canvas (px, scale, natural size), every box coordinate, edge
count, unresolved media, errors and warnings. Fix error-level items now:
unknown endpoints, boxes that overlap, text that does not fit, steps whose
numbering skips. Exit code 2 means an error-level issue.

## 3. Render and check

```bash
python3 "$SKILL/scripts/routefig.py" all --case /input/case.json \
  --spec /app/work/spec.json --out /app/output
```

`all` lays out, draws, exports, runs every check and writes `result.json`.
The PDF/PNG come from a backend ladder (cairosvg → rsvg-convert → Inkscape →
matplotlib TrueType subset); the manifest records which one ran. Re-run the
checks alone after any spec change:

```bash
python3 "$SKILL/scripts/routefig.py" validate --spec /app/work/spec.json \
  --out /app/output --verbose
```

Treat every `error` as a defect: dangling arrow, arrowhead pointing away from
its port, box outside the canvas, text wider than its box, missing embedded
font, missing glyph, a legend entry with no matching element. Warnings are for
a reviewer to see, not to hide (`canvas_dense`, `auto_scaled_down`,
`edge_crosses_node`, `png_missing`).

## 4. Editing an existing figure

```bash
python3 "$SKILL/scripts/routefig.py" outline --svg /app/output/figure.svg
cat > /app/work/changes.json <<'EOF'
[{"target": "lbl-R101", "text": "固定床反应器 R-102", "note": "corrected per S2"}]
EOF
python3 "$SKILL/scripts/routefig.py" edit --svg /app/output/figure.svg \
  --changes /app/work/changes.json --out /app/output
```

`edit` changes only the targeted text/attributes and re-exports PDF/PNG; it
prints `geometry_preserved` (coordinate hash before/after). If that is `false`
or a target is unresolved, do not claim a source-preserving edit. For a figure
this skill did not produce, map its elements to ids first with `outline`.

## 5. Finish honestly

`result.json` carries `case_id`, every `output_contract` field (echoed; anything
unfillable is `null` and listed under `uncertainty.limits`), the element tables,
the encoding/legend, the evidence map with coverage ratio, the check tally, the
export facts and the change log. Set `status` to what actually exists:

* `success` — figure, exports and checks all present, no error-level check;
* `partial` — figure exists but an error-level check or a missing export is
  recorded in `limits`;
* `failed` — no figure could be produced (say why in `limits`).

## Failure handling

| Situation | Action |
|---|---|
| `case.json` missing or unreadable | Write nothing; `status: failed`, reason in `limits`. |
| Material is a PDF | `ingest` extracts page text via PyMuPDF or `pdftotext`; cite `p.N`. Scanned pages without a text layer need OCR — say so instead of guessing. |
| Equipment list has codes but no names | Use the code as label; do not invent a device type; `shape:"box"`. |
| Two units share a name | Two ids, distinguishing labels, and a `duplicate_entity_label` check will fire until fixed. |
| Flow direction not stated | Leave the connection out, or `medium:"unknown"` + `unknowns[]` entry. Never default to left→right. |
| Medium/phase ambiguous | `unknown` (dotted) + `unknowns[]`; a dotted line in the figure must be explained in the result. |
| Step numbering skips or repeats | `step_numbering_gap` error; renumber to 1..n and keep the text order. |
| No CJK font on the runtime | `doctor` reports `covers_cjk:false`; the check `cjk_font_missing` fires and `result.json` records the limit. Install a Noto CJK font or set `ROUTEFIG_FONT=/path/font.ttf`. |
| No SVG rasterizer/PDF converter | PNG is skipped and recorded (`png: null`); the internal matplotlib backend still writes the PDF with embedded TrueType. |
| Canvas too dense (>28 boxes) | Split into panels or raise `canvas.width_px`; `canvas_dense` warns. |
| Content wider than the page | The layout scales down uniformly and records `scale` + `auto_scaled_down`. |

## Limits

The skill draws what the material states. It does not decide whether a setup is
scientifically sound, does not compute statistics, and does not fit data. Photo-
realistic equipment rendering is out of scope: shapes are schematic glyphs
(tank, pump, column, heat exchanger, valve, sensor, cylinder, flask, filter,
centrifuge, furnace). Layout is deterministic for a given spec, so a reviewer
who re-runs the same spec gets the same SVG (SHA256 in the manifest).

## Files

```
SKILL.md                    this file
scripts/routefig.py         CLI: ingest, init-spec, plan, render, validate, all, outline, edit, doctor
scripts/diagramlib/         spec, layout, draw, svgio, export, checks, result, intake, extract, fonts, edit
references/SPEC.md          every spec field and its default
references/EXTRACTION.md    how to read material into entities, connections, steps, stages
references/CHECKS.md        every check id, severity and fix
references/EXPORT.md        fonts, page size, DPI, backends, what "embedded" means here
references/TROUBLESHOOTING.md  symptom → cause → action
assets/lexicon.json         medium and verb vocabulary used by the draft extractor
assets/style_presets.json   colour/typography presets
examples/example_case/      one EXAMPLE case (not an official case) + expected outputs
```
