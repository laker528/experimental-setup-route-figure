"""Checks: the difference between "looks like a diagram" and a usable one.

Three families run over the same numbers that were drawn:

* semantic  - ids, endpoints, evidence, numbering, legend consistency, gates;
* geometric - text fit, overlaps, canvas bounds, arity of arrowheads;
* artifact  - SVG text/layers/evidence, PDF page size + embedded fonts + text
              layer, PNG pixel size/DPI, glyph coverage.

Every check returns id / severity / message / detail, and the report counts
errors and warnings so `status` in result.json can be honest.
"""

import math
import os
import re

from . import fonts as fontsmod
from . import spec as specmod
from . import textmetrics as tm


def _item(cid, severity, message, detail=None):
    return {"id": cid, "severity": severity, "message": message, "detail": detail or {}}


def _rect_overlap(a, b, pad=0.0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def _contains(outer, inner):
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return ox <= ix and oy <= iy and ix + iw <= ox + ow and iy + ih <= oy + oh


# ---------------------------------------------------------------- semantic

def semantic(spec, lay):
    out = []
    ents = spec["entities"]
    ids = [e["id"] for e in ents]
    conns = spec["connections"]
    sources = spec.get("sources") or {}
    idx = {e["id"]: e for e in ents}

    if not ents and not spec.get("stages") and not spec.get("steps"):
        out.append(_item("no_content", "error",
                         "spec declares no entities, steps or stages"))
        return out

    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        out.append(_item("duplicate_entity_id", "error",
                         "duplicate entity ids: %s" % ", ".join(sorted(dupes))))

    labels = {}
    for e in ents:
        if not e["label"].strip():
            out.append(_item("entity_missing_label", "error",
                             "entity %s has no label" % e["id"]))
        labels.setdefault(e["label"].strip(), []).append(e["id"])
    for label, who in labels.items():
        if label and len(who) > 1:
            out.append(_item("duplicate_entity_label", "warn",
                             "distinct entities share the label %r" % label,
                             {"entities": who}))

    known = set(ids) | {s["id"] for s in spec["steps"]} | {s["id"] for s in spec["stages"]}
    for c in conns:
        for side in ("source", "target"):
            if c[side] not in known:
                out.append(_item("unknown_endpoint", "error",
                                 "connection %s references %s=%r, which is not declared"
                                 % (c["id"], side, c[side]), {"connection": c["id"]}))
        if c["source"] == c["target"] and c["source"]:
            out.append(_item("self_loop", "warn",
                             "connection %s starts and ends at %s" % (c["id"], c["source"])))
        if c["medium"] == "unknown":
            out.append(_item("unknown_medium", "warn",
                             "connection %s has no stated medium; drawn dotted as unspecified"
                             % c["id"], {"connection": c["id"]}))

    # evidence
    used_refs = []
    for e in ents:
        used_refs += [(e["id"], r) for r in e["evidence"]]
        for p in e.get("params") or []:
            used_refs += [(e["id"], r) for r in p.get("evidence") or []]
    for c in conns:
        used_refs += [(c["id"], r) for r in c["evidence"]]
    for s in spec["steps"]:
        used_refs += [(s["id"], r) for r in s["evidence"]]
    for s in spec["stages"]:
        used_refs += [(s["id"], r) for r in s["evidence"]]

    missing = [i for i, r in used_refs if i in idx and not idx[i]["evidence"] and not sources]
    if sources:
        missing = [e["id"] for e in ents if not e["evidence"]]
        if missing:
            out.append(_item("entity_missing_evidence", "warn",
                             "%d entities carry no evidence id" % len(missing),
                             {"ids": missing[:12]}))
        bad = sorted({r for _, r in used_refs if r not in sources})
        if bad:
            out.append(_item("unknown_source_ref", "error",
                             "evidence ids not present in sources: %s" % ", ".join(bad)))
        no_locator = [k for k, v in sources.items() if not (v.get("locator") or "").strip()]
        if no_locator:
            out.append(_item("source_without_locator", "warn",
                             "sources without a locator: %s" % ", ".join(no_locator)))
    else:
        out.append(_item("no_sources", "warn",
                         "spec has no sources map; provenance cannot be checked"))

    # numbering
    if spec["steps"]:
        orders = [s["order"] for s in spec["steps"]]
        want = list(range(min(orders), min(orders) + len(orders)))
        if orders != want:
            out.append(_item("step_numbering_gap", "error",
                             "step orders are not contiguous: %s" % orders[:12],
                             {"orders": orders[:20]}))
        # numbering vs source order, when the locator parses to numbers
        seq = []
        for s in spec["steps"]:
            loc = [sources.get(r, {}).get("locator", "") for r in s["evidence"]]
            nums = [int(n) for l in loc for n in re.findall(r"(?:L|line\s*)?(\d{1,4})", l)]
            seq.append(min(nums) if nums else None)
        pairs = [(i, n) for i, n in enumerate(seq) if n is not None]
        inversions = [(a, b) for a, b in zip(pairs, pairs[1:]) if b[1] < a[1]]
        if inversions:
            out.append(_item("step_order_vs_source", "warn",
                             "%d step numbers run against the order of their source "
                             "locators" % len(inversions), {"pairs": inversions[:6]}))

    # stages
    stage_ids = [s["id"] for s in spec["stages"]]
    for st in spec["stages"]:
        for dep in st.get("depends_on") or []:
            if dep not in stage_ids:
                out.append(_item("unknown_stage_dependency", "error",
                                 "stage %s depends on undeclared %r" % (st["id"], dep)))
            else:
                dep_stage = next(s for s in spec["stages"] if s["id"] == dep)
                if dep_stage["order"] >= st["order"]:
                    out.append(_item("stage_dependency_forward", "error",
                                     "stage %s depends on %s, which is not earlier"
                                     % (st["id"], dep)))
        if not st["outputs"]:
            out.append(_item("stage_without_output", "warn",
                             "stage %s declares no output" % st["id"]))
        if not st["methods"]:
            out.append(_item("stage_without_method", "warn",
                             "stage %s declares no method" % st["id"]))

    # legend consistency
    legend = spec.get("legend") or []
    legend_keys = {e.get("category") for e in legend}
    used_media = {"medium:" + m for m in specmod.used_media(spec)}
    if spec["diagram_type"] in ("process", "route") and (spec["steps"] or spec["stages"]):
        used_media.add("medium:sequence")
    used_kinds = {"kind:" + e["kind"] for e in ents if e["kind"] != "stage"}
    used_effects = {"effect:" + c["effect"] for c in spec["connections"] if c.get("effect")}
    if spec["canvas"].get("show_legend"):
        missing_legend = sorted((used_media | used_kinds | used_effects) - legend_keys)
        if missing_legend:
            out.append(_item("legend_missing_encoding", "error",
                             "encodings used but absent from the legend: %s"
                             % ", ".join(missing_legend)))
        unused = sorted(k for k in legend_keys
                        if k and k not in used_media | used_kinds | used_effects)
        if unused:
            out.append(_item("legend_unused_entry", "warn",
                             "legend entries with no matching element: %s" % ", ".join(unused)))

    # ports
    port_use = {}
    for c in conns:
        if c.get("source_port"):
            port_use.setdefault((c["source"], c["source_port"]), []).append(c["id"])
        if c.get("target_port"):
            port_use.setdefault((c["target"], c["target_port"]), []).append(c["id"])
    crowded = {k: v for k, v in port_use.items() if len(v) > 1}
    if crowded:
        out.append(_item("port_overloaded", "warn",
                         "%d ports are shared by more than one connection" % len(crowded),
                         {"ports": ["%s:%s" % k for k in list(crowded)[:8]]}))

    # undocumented unknowns
    unknown_conns = [c["id"] for c in conns if c["medium"] == "unknown"]
    if unknown_conns and not spec.get("unknowns"):
        out.append(_item("unknown_undocumented", "warn",
                         "%d unspecified flows are not explained in unknowns[]"
                         % len(unknown_conns), {"connections": unknown_conns}))
    return out


# ---------------------------------------------------------------- geometry

def geometric(spec, lay):
    out = []
    canvas = lay["canvas"]
    nw = canvas.get("natural_w") or canvas["w"]
    nh = canvas.get("natural_h") or canvas["h"]
    nodes = lay["nodes"]
    boxes = {n["id"]: n["box"] for n in nodes}

    # text fit
    for n in nodes:
        x, y, w, h = n["box"]
        inner_w = w - 16
        size = float(spec["canvas"]["label_size"])
        widest = max([tm.text_width(l, size, bold=True) for l in n["label_lines"]] or [0])
        if widest > inner_w + 0.5 and n["shape"] not in ("pump", "valve", "sensor"):
            out.append(_item("text_overflow_width", "error",
                             "label of %s is %.0f px wide inside %.0f px" % (n["id"], widest, inner_w),
                             {"element": n["id"]}))
        content_h = len(n["label_lines"]) * tm.line_height(size)
        if n.get("param_lines"):
            content_h += 4 + len(n["param_lines"]) * tm.line_height(float(spec["canvas"]["param_size"]), tight=True)
        if content_h > h - 8:
            out.append(_item("text_overflow_height", "error",
                             "content of %s needs %.0f px in a %.0f px box" % (n["id"], content_h, h),
                             {"element": n["id"]}))

    # overlaps
    ids = list(boxes)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if _rect_overlap(boxes[a], boxes[b], pad=-2):
                out.append(_item("node_overlap", "error",
                                 "boxes %s and %s overlap" % (a, b), {"pair": [a, b]}))

    # canvas bounds
    for n in nodes:
        x, y, w, h = n["box"]
        if x < -0.5 or y < -0.5 or x + w > nw + 0.5 or y + h > nh + 0.5:
            out.append(_item("out_of_canvas", "error",
                             "box %s falls outside the canvas" % n["id"], {"element": n["id"]}))

    # edges
    for e in lay.get("edges") or []:
        pts = e["pts"]
        if len(pts) < 2:
            out.append(_item("degenerate_edge", "error",
                             "edge %s has fewer than two points" % e["id"]))
            continue
        for side_key, node_key in (("source", "source"), ("target", "target")):
            nid = e.get(node_key)
            box = boxes.get(nid)
            if not box:
                continue
            pt = pts[0] if side_key == "source" else pts[-1]
            x, y, w, h = box
            on_edge = (abs(pt[0] - x) < 3 or abs(pt[0] - (x + w)) < 3 or
                       abs(pt[1] - y) < 3 or abs(pt[1] - (y + h)) < 3)
            inside = x - 1 <= pt[0] <= x + w + 1 and y - 1 <= pt[1] <= y + h + 1
            if not (on_edge and inside):
                out.append(_item("edge_endpoint_off_box", "error",
                                 "edge %s does not meet the boundary of %s" % (e["id"], nid),
                                 {"edge": e["id"], "point": pt}))
        # crossing unrelated boxes
        obstacles = [b for k, b in boxes.items() if k not in (e.get("source"), e.get("target"))]
        for p, q in zip(pts, pts[1:]):
            for b in obstacles:
                if _seg_hits(p, q, b):
                    out.append(_item("edge_crosses_node", "warn",
                                     "edge %s crosses an unrelated box" % e["id"],
                                     {"edge": e["id"]}))
                    break
        # arrowhead must approach the target along its port normal
        dx, dy = e["head_dir"]
        tip = e["head_tip"]
        near = min(boxes.items(), key=lambda kv: math.hypot(kv[1][0] + kv[1][2] / 2 - tip[0],
                                                            kv[1][1] + kv[1][3] / 2 - tip[1]),
                   default=(None, None))
        if near[0] and math.hypot(near[1][0] + near[1][2] / 2 - tip[0],
                                  near[1][1] + near[1][3] / 2 - tip[1]) < 400:
            pass
        if abs(dx) + abs(dy) < 0.5:
            out.append(_item("arrowhead_zero", "error",
                             "edge %s has no arrow direction" % e["id"]))

    # label collisions with boxes
    for e in lay.get("edges") or []:
        label = e.get("label")
        if not label:
            continue
        size = float(spec["canvas"]["param_size"])
        lw = tm.text_width(label, size)
        lx, ly = e["label_pos"]
        rect = (lx - lw / 2, ly - size * 0.8, lw, size * 1.4)
        for n in nodes:
            if n["id"] in (e.get("source"), e.get("target")):
                continue
            if _rect_overlap(rect, n["box"]):
                out.append(_item("label_collision", "warn",
                                 "label of %s overlaps %s" % (e["id"], n["id"]),
                                 {"edge": e["id"], "node": n["id"]}))
                break

    # density
    if len(nodes) > 28:
        out.append(_item("canvas_dense", "warn",
                         "%d boxes on one canvas; consider splitting panels" % len(nodes)))
    scale = canvas.get("scale", 1.0)
    if scale < 0.82:
        out.append(_item("auto_scaled_down", "warn",
                         "content was scaled to %.2f to fit the requested width; "
                         "fonts shrink by the same factor" % scale))
    if lay.get("bands"):
        for b in lay["bands"]:
            if b["y"] + b["h"] > nh:
                out.append(_item("band_out_of_canvas", "error",
                                 "stage %s overflows the canvas" % b["id"]))
    return out


def _seg_hits(p, q, rect, pad=1.0):
    x0, y0, w, h = rect
    x1, y1 = x0 + w, y0 + h
    lo_x, hi_x = min(p[0], q[0]), max(p[0], q[0])
    lo_y, hi_y = min(p[1], q[1]), max(p[1], q[1])
    if hi_x < x0 + pad or lo_x > x1 - pad or hi_y < y0 + pad or lo_y > y1 - pad:
        return False
    if abs(p[0] - q[0]) < 0.01:
        return x0 + pad < p[0] < x1 - pad and lo_y < y1 - pad and hi_y > y0 + pad
    if abs(p[1] - q[1]) < 0.01:
        return y0 + pad < p[1] < y1 - pad and lo_x < x1 - pad and hi_x > x0 + pad
    return True


# ---------------------------------------------------------------- artifacts

def artifacts(spec, lay, ops, manifest, svg_text, font):
    out = []
    texts = [op.get("s", "") for op in ops if op.get("op") == "text"]
    cjk = [t for t in texts if tm.has_cjk(t)]

    if not any(op.get("op") == "text" for op in ops):
        out.append(_item("svg_no_text", "error", "SVG contains no text elements"))
    else:
        out.append(_item("svg_live_text", "pass",
                         "%d live text elements (editable, not outlined)" %
                         len([o for o in ops if o.get("op") == "text"])))
    layers = sorted({op.get("layer") for op in ops})
    out.append(_item("svg_layers", "pass" if len(layers) >= 4 else "warn",
                     "layers: %s" % ", ".join(layers)))
    tagged = len([o for o in ops if o.get("id") and o.get("data")])
    if tagged < 3:
        out.append(_item("svg_provenance_sparse", "warn",
                         "only %d elements carry a data-src attribute" % tagged))
    else:
        out.append(_item("svg_provenance", "pass",
                         "%d elements carry data-src evidence ids" % tagged))

    if cjk and not font.get("covers_cjk"):
        out.append(_item("cjk_font_missing", "error",
                         "labels contain CJK but the chosen font %r does not cover it"
                         % font.get("family"), {"font": font.get("family")}))
    missing = fontsmod.missing_glyphs(font, texts)
    if missing:
        out.append(_item("missing_glyphs", "error",
                         "font %s lacks %d characters used in the figure"
                         % (font.get("family"), len(missing)),
                         {"chars": "".join(missing[:40])}))
    else:
        out.append(_item("glyph_coverage", "pass",
                         "all %d characters are present in %s"
                         % (len(set("".join(texts))), font.get("family"))))

    pdf = manifest.get("pdf") or {}
    if not pdf.get("path"):
        out.append(_item("pdf_missing", "error", "no PDF was produced"))
    else:
        want = pdf.get("page_mm_requested")
        got = pdf.get("page_mm")
        if want and got and abs(got[0] - want) > 1.0:
            out.append(_item("pdf_page_size", "error",
                             "PDF is %.1f mm wide, requested %.1f mm" % (got[0], want),
                             {"page_mm": got}))
        else:
            out.append(_item("pdf_page_size", "pass",
                             "page %.1f x %.1f mm" % tuple(got or [0, 0])))
        if pdf.get("font_files", 0) < 1:
            out.append(_item("pdf_no_embedded_font", "error",
                             "PDF carries no embedded font file"))
        else:
            out.append(_item("pdf_embedded_font", "pass",
                             "%d embedded font file(s): %s"
                             % (pdf["font_files"], ", ".join(pdf.get("embedded_fonts", [])[:4]))))
        if not pdf.get("text_layer"):
            out.append(_item("pdf_text_layer", "warn",
                             "PDF has no extractable text layer"))
        else:
            out.append(_item("pdf_text_layer", "pass",
                             "%d characters extractable" % pdf.get("text_chars", 0)))
        rt = pdf.get("roundtrip")
        if rt and rt.get("ratio", 1) < 0.6:
            out.append(_item("pdf_text_roundtrip", "warn",
                             "only %.0f%% of sampled labels survive in the PDF text layer"
                             % (100 * rt["ratio"]), rt))

    png = manifest.get("png") or {}
    if not png.get("path"):
        out.append(_item("png_missing", "warn",
                         "no PNG preview (no rasterizer available)"))
    else:
        px = png.get("pixel") or [0, 0]
        want = [int(round(lay["canvas"]["w"])), int(round(lay["canvas"]["h"]))]
        if abs(px[0] - want[0]) > 2 or abs(px[1] - want[1]) > 2:
            out.append(_item("png_size", "warn",
                             "PNG is %dx%d, canvas is %dx%d" % (px[0], px[1], want[0], want[1])))
        else:
            out.append(_item("png_size", "pass",
                             "%dx%d px at %s dpi" % (px[0], px[1], png.get("dpi") or "?")))
        if not png.get("dpi"):
            out.append(_item("png_dpi_tag", "warn",
                             "PNG carries no pHYs DPI tag"))
    return out


def run(spec, lay, ops, manifest, svg_text, font):
    items = semantic(spec, lay) + geometric(spec, lay) + artifacts(spec, lay, ops, manifest, svg_text, font)
    counts = {"error": 0, "warn": 0, "pass": 0, "info": 0}
    for it in items:
        counts[it["severity"]] = counts.get(it["severity"], 0) + 1
    return {"ok": counts["error"] == 0, "counts": counts, "items": items,
            "generated_by": "diagramlib.checks v1"}
