# Spec reference

`spec.json` is the single source of truth. Every drawn element is derived from
it, and `result.json` repeats it in resolved form. Unknown keys are ignored;
missing keys take the defaults below.

## Top level

| Field | Type | Default | Meaning |
|---|---|---|---|
| `case_id` | str | `""` | case identifier, echoed into `result.json` |
| `title` | str | `""` | figure title, drawn top-left |
| `subtitle` | str | `""` | second line under the title |
| `diagram_type` | `apparatus` \| `process` \| `route` \| `flow` | inferred | layout family |
| `canvas` | object | see below | page geometry and type sizes |
| `sources` | object | `{}` | evidence registry `S1..Sn` |
| `entities` | array | `[]` | units, devices, instruments, materials, sinks |
| `connections` | array | `[]` | pipes, flows, dependencies |
| `steps` | array | `[]` | numbered operations (process diagrams) |
| `stages` | array | `[]` | phases with goal/milestone (route diagrams) |
| `legend` | array | derived | explicit legend entries merged into the derived set |
| `insets` | array | `[]` | local zoom panels |
| `unknowns` | array | `[]` | what the material does not state |
| `style` | object | see below | typography, palette, arrow size |

`diagram_type` inference: `stages` present → `route`; else `steps` present →
`process`; else `apparatus`.

## canvas

| Key | Default | Meaning |
|---|---|---|
| `width_px` | 1800 | target width; content wider than this is scaled uniformly |
| `height_px` | null | minimum height (content may need more) |
| `dpi` | 300 | export resolution; PDF page = `width_px / dpi` inches |
| `page_mm` | null | explicit PDF page width in mm (overrides the dpi-derived size) |
| `margin` | 56 | canvas margin in px |
| `min_height_ratio` | 0.52 | canvas height ≥ width × ratio, so wide diagrams are not letterboxed |
| `label_size` | 13 | node label size |
| `param_size` | 11 | parameter and edge-label size |
| `legend_size` | 12 | legend text |
| `title_size` / `subtitle_size` | 26 / 15 | title block |
| `min_node_width` / `min_node_height` | 148 / 66 | smallest box |
| `max_node_width` | 280 | label wrap width |
| `col_gap` / `row_gap` | 118 / 46 | spacing between layers / boxes |
| `show_legend` / `show_title` | true | draw them or not |

## sources

```json
"S3": {"kind": "paper|case_text|table|figure|svg|case_task",
       "ref": "Fig. 2b / 装置清单 / procedure_note",
       "locator": "p.4 L12 / case.json: units[3] / rows 2-8"}
```

`locator` is what makes a check reproducible. A source without a locator raises
`source_without_locator` (warning).

## entities

| Field | Type | Meaning |
|---|---|---|
| `id` | str | stable id; used in SVG element ids (`ent-<id>`, `lbl-<id>`) |
| `label` | str | what is printed; wrap at `max_node_width` |
| `kind` | `unit` \| `device` \| `instrument` \| `material` \| `stream` \| `step` \| `decision` \| `terminal` \| `note` \| `sink` \| `protein` \| `gene` \| `complex` \| `cell` \| `organelle` \| `metabolite` \| `process` | selects fill/stroke/shape defaults and the legend category `kind:<kind>`; scientific kinds reuse an apparatus glyph family (see `KIND_ALIAS`) |
| `shape` | `box` `rounded` `tank` `pump` `column` `hx` `valve` `sensor` `cylinder` `flask` `furnace` `filter` `centrifuge` `diamond` `pill` `document` `none` | schematic glyph; `column` forces a tall box, `diamond` enlarges for text |
| `params` | array | `{name, value, unit, evidence}` or a plain string; drawn under the label |
| `ports` | array | `{id, side, medium, label, at}`; `side` ∈ left/right/top/bottom, `at` ∈ 0..1 along the side |
| `stage` | str | stage id, for stage-scoped layouts |
| `col` / `row` / `lane` | int | layout hints: column index, row order, lane offset |
| `evidence` | array | evidence ids |
| `code` | str | equipment tag (`R-101`), drawn as part of the label |

Without `ports`, an entity gets `in` (left) and `out` (right); a connection that
names a port id not declared earlier creates it on the side it needs.

## connections

| Field | Type | Meaning |
|---|---|---|
| `id` | str | element id `rel-<id>` |
| `source` / `target` | str | entity, step or stage ids; direction is upstream → downstream |
| `medium` | `liquid` `solution` `gas` `steam` `water` `energy` `signal` `solid` `waste` `vacuum` `sequence` `unknown` | colour + dash + legend category `medium:<medium>` |
| `effect` | `activate` \| `inhibit` \| `bind` \| `modify` \| `transport` \| `convert` \| `unknown` | mechanism-style semantics: arrow, T-bar, dot, dashed arrow; each gains a legend entry `effect:<effect>`. Use it for regulatory edges; leave empty for pure material flow |
| `verb` | str | the material's own verb (泵入, 通入, 采出…); kept in `result.json`, not drawn unless `label` is empty |
| `label` | str | drawn on the pipe with a white halo (values, set-points) |
| `condition` | str | branch condition (是/否, >10%); drawn when `label` is empty |
| `line` | `solid` \| `dashed` \| `dotted` | overrides the medium dash |
| `color` | hex | overrides the medium colour |
| `source_port` / `target_port` | str | port ids |
| `flow` | `forward` \| `backward` \| `bidirectional` | informational; geometry follows source/target |
| `via` | array of `{x,y}` | explicit waypoints (layout still routes orthogonally between them) |
| `evidence` | array | evidence ids |

Routing: orthogonal, 26 px stubs at both ports, rounded corners (9 px). A
backward edge or a direct route that would cross an unrelated box is re-routed
through the first free channel (left, right, top, bottom). Arrowheads are filled
polygons (never SVG markers) so every backend keeps them.

## steps

`{id, order, label, kind: process|decision|loop|terminal|start|end, entity,
condition, lane, params[], evidence[]}` — `order` must be contiguous from 1;
`decision` renders a diamond, `terminal/start/end` a pill. Chain arrows are
generated between consecutive orders and skipped where an explicit connection
already links the pair.

## stages (technical route)

`{id, order, label, goal, methods[], inputs[], outputs[], milestone,
depends_on[], entities[], evidence[]}` — rendered as stage cards left to right
with an order badge, goal, method bullets, inputs (blue, left) and outputs
(green, right), and a milestone chip. `depends_on` may only point to earlier
stages; a forward dependency is an error.

## legend

Derived from what is used: one entry per `medium:*` on a connection, one per
`kind:*` on an entity, plus `medium:sequence` for process/route chain arrows.
Entries declared in `legend` override the label or add a category; a declared
category with no matching element raises `legend_unused_entry`, a used encoding
missing from the legend raises `legend_missing_encoding`.

## insets

`{id, title, entities[], scale, evidence[]}` — a dashed panel that repeats the
named units at `scale`, for local detail (接口、局部放大). Coordinates come from
the main layout, so the inset cannot show a different arrangement.

## style

`{font_family, font_extra[], grid, frame, rounded, line_width, arrow_size,
palette, accent, labels_on_edges, step_badges, numbering, title_align}`.
`font_family` overrides discovery; `ROUTEFIG_FONT` overrides both.
