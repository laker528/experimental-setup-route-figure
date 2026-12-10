# Reading material into a spec

The draft from `init-spec` is a proposal. These rules decide what to keep.
They apply to every diagram type; the sections after them cover the three
layouts.

## Statement first, noun second

Work sentence by sentence. One sentence that asserts a connection yields one
connection; one noun that names a physical unit yields one entity. "A 与 B 相连"
gives an undirected fact: record it as `medium:"unknown"` with both endpoints
and put the missing direction in `unknowns[]`. "A 经泵送入 B" gives a directed
one: `source:A, target:B, verb:送入`.

Keep the material's own words in `verb`; the drawn encoding comes from
`medium`. A verb outside the vocabulary is not a reason to guess — leave
`medium:"unknown"` (dotted) and explain it.

## Entities

| Signal in the text | Entity |
|---|---|
| Equipment name (反应釜, 冷凝器, 泵, 吸收塔, 色谱柱) | `kind:"unit"`, shape from `references/SPEC.md` |
| Equipment tag (`R-101`, `P-02`, `E-3`) | keep the tag verbatim in `code` and include it in `label` |
| Instrument (热电偶, 压力表, 流量计) | `kind:"instrument"`, shape `sensor` |
| Feed/product tank, gas cylinder, collection flask | `kind:"material"` or `sink` |
| An arrow that leaves the system | an entity with `kind:"sink"` (排放, 尾气, 收集) — otherwise the arrow dangles |

A name that appears with two different tags is two units. A tag that appears
with two different names is one unit whose label should carry both.

## Connections

| Text | `medium` |
|---|---|
| 泵入/送入/进料/滴加/采出/冷凝后流入 | `liquid` |
| 通入/载气/吹扫/尾气（去处理前） | `gas` |
| 蒸汽/汽化 | `steam` |
| 冷却水/循环水 | `water` |
| 加热/冷却/换热/供热 | `energy` |
| 控制/信号/反馈/联锁 | `signal` |
| 固体/粉末/卸料 | `solid` |
| 排放/废液/放空 | `waste` |
| 抽真空 | `vacuum` |

Values belong in `label` (2.0 mL/min, 180 °C, 3.0 MPa) and must appear in the
material with the same number and unit. Do not convert units silently; if the
material mixes units, keep each as written and say so in `unknowns[]`.

Ports matter when the material fixes them (top inlet of a column, side outlet of
a separator). Otherwise let the layout choose the side — that is drawing, not
chemistry.

## Steps (process diagrams)

* Number from the material: `(1)`, `1.`, `步骤 1`, `Step 1`, `第一步`. If the
  text has no numbers but a clear sequence (先… 再… 最后…), number in that order
  and note the inference in `change_log`.
* A branch condition belongs to the edge (`condition:"是"`), not to the step.
* A loop is a connection whose target has a smaller order; route it as
  `kind:"loop"` and keep the return condition on the edge.
* Parallel work shares the same `lane`; the chain arrows then run per lane.
* Terminal steps (`开始`, `结束`, `取样`) use `kind:"terminal"`.

## Stages (technical route)

A stage is a phase with an objective, not a task list. For each:

* `goal` — what must be true at the end, with the material's numbers;
* `methods` — how, one bullet per method;
* `inputs` / `outputs` — what enters and what the stage delivers; without an
  output the next stage has nothing to consume;
* `milestone` — the measurable gate (`M1 容量 ≥ 2.0 mmol/g`), kept verbatim;
* `depends_on` — only earlier stages.

If the material lists four "研究内容" without ordering, say so: a route figure
that invents a sequence is worse than a four-column comparison, and
`unknowns[]` should record that the order is not stated.

## Apparatus (setup figures)

* Units first, then connections, then annotations.
* Each connection needs both endpoints as units or sinks — a line to nowhere is
  a `dangling` defect, not a stylistic choice.
* A unit mentioned only as a location ("在通风橱中") is not an entity.
* Local detail (a reactor's internals, a valve manifold) goes in `insets`,
  citing the same entities so the zoom cannot disagree with the overview.

## What never to do

* Do not add a unit because the diagram looks empty.
* Do not reverse an arrow to make the layout tidier.
* Do not merge two steps to reduce the box count.
* Do not copy numbers from a figure caption into `params` without the sentence
  that states them.
* Do not claim a material states something because a field name suggests it.
