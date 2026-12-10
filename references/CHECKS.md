# Checks

`figure_checks.json` lists every item as `{id, severity, message, detail}` with
severities `error`, `warn`, `pass`. `status` in `result.json` depends on the
tally: any `error` → `partial` (or `failed` when nothing was written).

## Semantic

| id | Severity | Meaning | Fix |
|---|---|---|---|
| `no_content` | error | spec has no entities, steps or stages | read the material |
| `duplicate_entity_id` | error | two entities share an id | rename one |
| `entity_missing_label` | error | entity prints nothing | give it the material's name |
| `duplicate_entity_label` | warn | two ids print the same text | distinguish them (code, position) |
| `unknown_endpoint` | error | connection points at an undeclared id | add the entity or fix the id |
| `self_loop` | warn | connection starts and ends at the same unit | a real recycle needs a loop node |
| `unknown_medium` | warn | medium not stated | keep it dotted and explain in `unknowns` |
| `entity_missing_evidence` | warn | entity has no evidence id | cite the sentence |
| `unknown_source_ref` | error | evidence id not in `sources` | add the source or fix the id |
| `source_without_locator` | warn | source has no `locator` | add page/line/row |
| `no_sources` | warn | no sources at all | provenance cannot be checked |
| `step_numbering_gap` | error | orders are not 1..n | renumber, keep text order |
| `step_order_vs_source` | warn | numbers run against their locators | check the sequence against the text |
| `unknown_stage_dependency` | error | `depends_on` names a missing stage | fix the id |
| `stage_dependency_forward` | error | dependency on a later stage | only earlier stages can feed |
| `stage_without_output` | warn | stage delivers nothing | state the output or the gap |
| `stage_without_method` | warn | stage has no method | state how it is done |
| `legend_missing_encoding` | error | a used medium/kind is not in the legend | it is derived — check `show_legend` and the spec |
| `legend_unused_entry` | warn | legend entry with no element | remove it or add the element |
| `port_overloaded` | warn | one port carries several connections | declare separate ports |
| `unknown_undocumented` | warn | dotted flows without an `unknowns` entry | explain each |

## Geometric

| id | Severity | Meaning | Fix |
|---|---|---|---|
| `text_overflow_width` | error | a label is wider than its box | shorter label, larger `max_node_width` |
| `text_overflow_height` | error | label+params taller than the box | fewer params, taller box |
| `node_overlap` | error | two boxes intersect | change `col`/`row` or reduce the canvas density |
| `out_of_canvas` | error | a box falls outside the page | usually a layout hint conflict |
| `degenerate_edge` | error | edge with fewer than two points | check ports |
| `edge_endpoint_off_box` | error | an arrow does not meet the box boundary | declare the port or remove `via` |
| `edge_crosses_node` | warn | a pipe crosses an unrelated unit | add `via` waypoints or reorder columns |
| `arrowhead_zero` | error | no arrow direction | check `source`/`target` |
| `label_collision` | warn | an edge label sits on a box | move the label or the box |
| `canvas_dense` | warn | more than 28 boxes | split panels |
| `auto_scaled_down` | warn | uniform scale < 0.82 to fit the width | widen the page or shorten labels |
| `band_out_of_canvas` | error | a stage card overflows | fewer/shorter methods |

## Artifact

| id | Severity | Meaning | Fix |
|---|---|---|---|
| `svg_no_text` | error | no text elements | check the spec |
| `svg_live_text` | pass | text is text, not outlines | — |
| `svg_layers` | pass/warn | named layers present | — |
| `svg_provenance` | pass | elements carry `data-src` | — |
| `svg_provenance_sparse` | warn | fewer than 3 tagged elements | check evidence ids |
| `cjk_font_missing` | error | CJK labels, font without CJK | install Noto CJK or set `ROUTEFIG_FONT` |
| `missing_glyphs` | error | characters absent from the font | same |
| `glyph_coverage` | pass | every character present | — |
| `pdf_missing` | error | no PDF | check the export backends |
| `pdf_page_size` | error/pass | page width vs requested (±1 mm) | set `canvas.page_mm` |
| `pdf_no_embedded_font` | error | no `FontFile` in the PDF | backend fell back to base-14 |
| `pdf_embedded_font` | pass | subset fonts embedded | — |
| `pdf_text_layer` | warn/pass | extractable text | keep the SVG as source of record if warn |
| `pdf_text_roundtrip` | warn | <60% of sampled labels found in the PDF text layer | usually a font/encoding issue |
| `png_missing` | warn | no rasterizer | install cairosvg or PyMuPDF |
| `png_size` | warn/pass | pixel size vs canvas (±2 px) | — |
| `png_dpi_tag` | warn | no `pHYs` chunk | the writer tags 300 dpi when it can |

## Reading a report

1. Errors first — they break the science (direction, endpoints, numbering) or
   the deliverable (font, page size, text fit).
2. Then warnings that change meaning: `unknown_medium`, `legend_unused_entry`,
   `step_order_vs_source`.
3. Leave cosmetic warnings (`canvas_dense`, `label_collision`) in `limits` if
   they cannot be fixed without changing the material's structure.
