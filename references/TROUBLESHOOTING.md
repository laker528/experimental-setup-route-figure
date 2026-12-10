# Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `plan` exits 2 with `unknown_endpoint` | a connection names an id that is not an entity/step/stage | fix the id, or add the entity the material names |
| Figure shows an arrow into empty space | endpoint id typo, or a unit that was never extracted | add the entity; a sink (尾气/收集) is an entity too |
| Arrow points the wrong way | `source`/`target` swapped | swap them; do not fix it by moving the boxes |
| Two boxes overlap | `col`/`row` hints collide, or 10+ units on one layer | remove the hints, raise `canvas.width_px`, or split into `insets` |
| Text spills out of a box | label longer than `max_node_width`, or too many `params` | shorten the label, move values to edge labels, or raise `max_node_width` |
| Chinese becomes boxes in the PDF | no CJK font on the runtime | `doctor` → install Noto Sans CJK or `ROUTEFIG_FONT=/path/font.ttc`, then re-run `all` |
| `pdf_no_embedded_font` | a backend fell back to base-14 Helvetica | install cairosvg or matplotlib; the manifest lists attempts |
| PDF page far wider than 152 mm | `width_px` large and `dpi` low | set `page_mm` explicitly |
| PNG missing, PDF fine | no rasterizer | `pip install cairosvg` or `pymupdf`; the PDF still stands |
| Legend lists an element that is not drawn | entry declared but the element was removed | delete the entry or re-add the element |
| Legend misses a medium | `show_legend:false`, or the medium is only used by a synthetic chain arrow | process/route chains need `medium:sequence` in the legend |
| Backward edge runs through boxes | both ports on the same side and the channel is occupied | declare a port on the top/bottom, or add `via` waypoints |
| `step_numbering_gap` after editing | an order was removed | renumber 1..n, keep the text order |
| `stage_dependency_forward` | `depends_on` points to a later stage | only earlier stages can feed; a cycle is not a route |
| Content looks tiny | `auto_scaled_down` (scale < 0.82) | widen the page or shorten labels; the scale is in `figure_checks.json` |
| `edit` reports `geometry_preserved:false` | the edit changed an attribute that moves geometry | restrict changes to `text` or cosmetic attributes |
| `edit` cannot find a target | element id from a previous render | re-run `outline --svg` and use the current ids |
| `ingest` finds no text in a PDF | scanned pages, no text layer | OCR separately and write the spec from the OCR text; say so in `limits` |
| `init-spec` proposes dozens of connections | long sentences naming many units | keep only the pairs the verbs actually connect; delete the rest |

## Diagnosing a bad figure in three commands

```bash
python3 scripts/routefig.py doctor                    # fonts, backends
python3 scripts/routefig.py plan --spec spec.json     # boxes, scale, errors
python3 scripts/routefig.py validate --spec spec.json --out out --verbose
```

`plan` shows the geometry before anything is written; if the boxes are already
wrong there, no export setting will fix the picture.
