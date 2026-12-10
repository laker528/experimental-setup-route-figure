"""Deterministic layout: boxes, ports, orthogonal piping, bands and legend.

Layout runs in natural units (px at the requested DPI, before any whole-canvas
scaling).  It never clips: the canvas grows, then a single uniform scale maps
the result onto the requested page width.  Every coordinate the drawing step
uses is produced here, so the checks can verify the same numbers that the SVG
and the PDF receive.
"""

import math

from . import spec as specmod
from . import textmetrics as tm

PAD = 13
PORT_R = 4.0
STUB = 26.0
CORNER = 9.0


# ------------------------------------------------------------------ helpers

def _round_pts(pts, radius=CORNER):
    """Polyline -> path data with rounded corners (quadratic blends)."""
    if len(pts) < 3 or radius <= 0:
        d = ["M %.2f %.2f" % pts[0]]
        for p in pts[1:]:
            d.append("L %.2f %.2f" % p)
        return " ".join(d)
    out = ["M %.2f %.2f" % pts[0]]
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        v1 = (p1[0] - p0[0], p1[1] - p0[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1 = math.hypot(*v1) or 1.0
        l2 = math.hypot(*v2) or 1.0
        r = min(radius, l1 / 2.0, l2 / 2.0)
        a = (p1[0] - v1[0] / l1 * r, p1[1] - v1[1] / l1 * r)
        b = (p1[0] + v2[0] / l2 * r, p1[1] + v2[1] / l2 * r)
        out.append("L %.2f %.2f" % a)
        out.append("Q %.2f %.2f %.2f %.2f" % (p1[0], p1[1], b[0], b[1]))
    out.append("L %.2f %.2f" % pts[-1])
    return " ".join(out)


def _simplify(pts):
    out = []
    for p in pts:
        if out and abs(out[-1][0] - p[0]) < 0.01 and abs(out[-1][1] - p[1]) < 0.01:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (abs(a[0] - b[0]) < 0.01 and abs(b[0] - p[0]) < 0.01) or \
               (abs(a[1] - b[1]) < 0.01 and abs(b[1] - p[1]) < 0.01):
                out[-1] = p
                continue
        out.append(p)
    return out


def _segments(pts):
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def _seg_hits_rect(p, q, rect, pad=1.0):
    """True when segment p-q passes through the interior of rect."""
    x0, y0, w, h = rect
    x1, y1 = x0 + w, y0 + h
    x0, y0 = x0 + pad, y0 + pad
    x1, y1 = x1 - pad, y1 - pad
    if x1 <= x0 or y1 <= y0:
        return False
    lo_x, hi_x = min(p[0], q[0]), max(p[0], q[0])
    lo_y, hi_y = min(p[1], q[1]), max(p[1], q[1])
    if hi_x < x0 or lo_x > x1 or hi_y < y0 or lo_y > y1:
        return False
    if abs(p[0] - q[0]) < 0.01:            # vertical
        return x0 < p[0] < x1 and lo_y < y1 and hi_y > y0
    if abs(p[1] - q[1]) < 0.01:            # horizontal
        return y0 < p[1] < y1 and lo_x < x1 and hi_x > x0
    return True


# ------------------------------------------------------------------ boxes

def measure_node(ent, canvas):
    size = float(canvas["label_size"])
    psize = float(canvas["param_size"])
    maxw = float(canvas["max_node_width"]) - 2 * PAD
    label = ent.get("label") or ent["id"]
    lines = tm.wrap(label, maxw, size, bold=True)
    params = []
    for p in ent.get("params") or []:
        plines = tm.wrap(p["text"], maxw, psize)
        params.extend(plines)
    w = max(float(canvas["min_node_width"]),
            max(tm.text_width(l, size, bold=True) for l in lines) + 2 * PAD)
    h = PAD + len(lines) * tm.line_height(size)
    if params:
        h += 5 + len(params) * tm.line_height(psize, tight=True)
    h = max(float(canvas["min_node_height"]), h + PAD)

    shape = ent.get("shape")
    if shape == "diamond":
        w *= 1.45
        h *= 1.55
    elif shape in ("pump", "valve", "sensor"):
        side = max(w, h) * 0.92
        w, h = side, side
    elif shape == "column":
        h = max(h, w * 2.1)
    elif shape == "cylinder":
        h = max(h, 80.0)
    elif shape == "flask":
        h = max(h, w * 1.25)
    elif shape == "centrifuge":
        w = max(w, 116.0)
        h = max(h, 96.0)
    return w, h, lines, params


def _port_points(box, ent, medium_by_port=None):
    x, y, w, h = box
    pts = {}
    sides = {}
    for p in ent.get("ports") or []:
        sides.setdefault(p["side"], []).append(p)
    for side, plist in sides.items():
        n = len(plist)
        for i, p in enumerate(plist):
            frac = p.get("at")
            if frac is None:
                frac = (i + 1.0) / (n + 1.0)
            frac = min(max(float(frac), 0.08), 0.92)
            if side == "left":
                pts[p["id"]] = (x, y + h * frac)
            elif side == "right":
                pts[p["id"]] = (x + w, y + h * frac)
            elif side == "top":
                pts[p["id"]] = (x + w * frac, y)
            else:
                pts[p["id"]] = (x + w * frac, y + h)
    return pts


_NORMALS = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


# ------------------------------------------------------------------ routing

def route_edge(src_pt, src_side, dst_pt, dst_side, obstacles, channel="auto", offset=0.0):
    """Orthogonal path from a source port to a target port.

    The direct route is a Z between the two stub ends.  When that route is
    backward or runs through an unrelated box, a U-shaped detour is used
    through the first free channel (left, right, top, bottom).  Returns
    (points, head_dir) where head_dir is the direction of travel at the target.
    """
    ns = _NORMALS[src_side]
    nt = _NORMALS[dst_side]
    s1 = (src_pt[0] + ns[0] * STUB, src_pt[1] + ns[1] * STUB)
    t1 = (dst_pt[0] + nt[0] * STUB, dst_pt[1] + nt[1] * STUB)

    def blocked(pts):
        for p, q in _segments(pts):
            for rect in obstacles:
                if _seg_hits_rect(p, q, rect):
                    return True
        return False

    def direct():
        if abs(s1[1] - t1[1]) < 0.5:
            return [s1, t1]
        if abs(s1[0] - t1[0]) < 0.5:
            return [s1, t1]
        if ns[1] == 0 and nt[1] == 0:
            mid = (s1[0] + t1[0]) / 2.0
            return [s1, (mid, s1[1]), (mid, t1[1]), t1]
        if ns[0] == 0 and nt[0] == 0:
            mid = (s1[1] + t1[1]) / 2.0
            return [s1, (s1[0], mid), (t1[0], mid), t1]
        ax = [s1, (t1[0], s1[1]), t1]
        ay = [s1, (s1[0], t1[1]), t1]
        return ax if not blocked(ax) and blocked(ay) else ay

    backward = ((nt[0] < 0 and s1[0] > t1[0] + 1) or
                (nt[1] < 0 and s1[1] > t1[1] + 1) or
                (ns[0] > 0 and t1[0] < s1[0] - 1) or
                (ns[1] > 0 and t1[1] < s1[1] - 1))

    cand = direct()
    if not backward and not blocked(cand):
        pts = [src_pt] + cand + [dst_pt]
        return _simplify(pts), (-nt[0], -nt[1])

    # U-shaped detour through the nearest free channel
    xs = [p[0] for p in (src_pt, dst_pt)]
    ys = [p[1] for p in (src_pt, dst_pt)]
    probes = []
    if ns[1] != 0 or nt[1] != 0:
        left = min([r[0] for r in obstacles] + xs) - 34 - offset
        right = max([r[0] + r[2] for r in obstacles] + xs) + 34 + offset
        probes.extend([("L", [(s1[1]), (t1[1])], left), ("R", [s1[1], t1[1]], right)])
    if ns[0] != 0 or nt[0] != 0:
        top = min([r[1] for r in obstacles] + ys) - 34 - offset
        bottom = max([r[1] + r[3] for r in obstacles] + ys) + 34 + offset
        probes.extend([("B", [s1[0], t1[0]], bottom), ("T", [s1[0], t1[0]], top)])

    best, best_hits = None, None
    for kind, _, chan in probes:
        if kind in ("L", "R"):
            pts = [s1, (chan, s1[1]), (chan, t1[1]), t1]
        else:
            pts = [s1, (s1[0], chan), (t1[0], chan), t1]
        hits = 0
        for p, q in _segments(pts):
            for rect in obstacles:
                if _seg_hits_rect(p, q, rect):
                    hits += 1
        # the stub segments must leave the ports, never re-enter the boxes
        if hits == 0:
            best = pts
            break
        if best_hits is None or hits < best_hits:
            best, best_hits = pts, hits
    if best is None:
        best = direct()
    pts = [src_pt] + best + [dst_pt]
    return _simplify(pts), (-nt[0], -nt[1])


def _arrow_head(tip, direction, size):
    dx, dy = direction
    l = math.hypot(dx, dy) or 1.0
    dx, dy = dx / l, dy / l
    px, py = -dy, dx
    base = (tip[0] - dx * size, tip[1] - dy * size)
    w = size * 0.42
    return [tip, (base[0] + px * w, base[1] + py * w), (base[0] - px * w, base[1] - py * w)]


# ------------------------------------------------------------------ layout

def build(spec, font=None, width_limit=None):
    canvas = spec["canvas"]
    kind = spec["diagram_type"]
    if kind == "route" and spec["stages"]:
        lay = _layout_route(spec, canvas)
    elif kind == "process" and spec["steps"]:
        lay = _layout_process(spec, canvas)
    else:
        lay = _layout_graph(spec, canvas, kind)

    _place_edges(spec, canvas, lay)
    lay["canvas"] = _finish_canvas(spec, canvas, lay, width_limit)
    lay["spec"] = spec
    return lay


# ---- shared frame helpers ------------------------------------------------

def _legend_size(spec, canvas, width):
    entries = spec.get("legend") or []
    if not entries:
        return {"w": 0, "h": 0, "cols": [], "entries": []}
    size = float(canvas["legend_size"])
    sample_w = 46.0
    gap_x, gap_y = 26.0, 9.0
    items = []
    for e in entries:
        label = tm.ellipsize(e.get("label", ""), 210, size)
        w = sample_w + 8 + tm.text_width(label, size)
        items.append((e, label, w))
    avail = max(320.0, width)
    rows, cur, cur_w = [], [], 0.0
    for item in items:
        need = item[2] + (gap_x if cur else 0.0)
        if cur and cur_w + need > avail:
            rows.append(cur)
            cur, cur_w = [], 0.0
            need = item[2]
        cur.append(item)
        cur_w += need
    if cur:
        rows.append(cur)
    widths = [sum(i[2] for i in r) + gap_x * (len(r) - 1) for r in rows]
    height = len(rows) * (size + gap_y) + 14
    return {"w": max(widths) if widths else 0, "h": height, "rows": rows,
            "row_widths": widths, "entries": entries, "size": size,
            "sample_w": sample_w, "gap_x": gap_x, "gap_y": gap_y}


def _place_legend(spec, canvas, lay, x, y, width):
    block = _legend_size(spec, canvas, width)
    block["x"], block["y"] = x, y
    lay["legend"] = block
    return block


def _finish_canvas(spec, canvas, lay, width_limit):
    margin = float(canvas["margin"])
    nodes = lay["nodes"]
    max_x = max([n["box"][0] + n["box"][2] for n in nodes] + [0]) if nodes else 0
    max_y = max([n["box"][1] + n["box"][3] for n in nodes] + [0]) if nodes else 0
    if lay.get("bands"):
        max_x = max(max_x, max(b["x"] + b["w"] for b in lay["bands"]))
        max_y = max(max_y, max(b["y"] + b["h"] for b in lay["bands"]))
    for ins in lay.get("insets") or []:
        max_x = max(max_x, ins["x"] + ins["w"])
        max_y = max(max_y, ins["y"] + ins["h"])

    title_h = 0.0
    if canvas.get("show_title") and (spec.get("title") or spec.get("subtitle")):
        title_h = float(canvas["title_size"]) * 1.5
        if spec.get("subtitle"):
            title_h += float(canvas["subtitle_size"]) * 1.5
        title_h += 10
    lay["title_block"] = {"x": margin, "y": margin * 0.7,
                          "h": title_h, "title": spec.get("title", ""),
                          "subtitle": spec.get("subtitle", "")}

    requested_w = float(width_limit or canvas["width_px"])
    legend = _legend_size(spec, canvas, requested_w - 2 * margin)
    legend_y = max_y + 26
    if legend.get("entries"):
        legend["x"] = margin
        legend["y"] = legend_y
    lay["legend"] = legend

    natural_w = max(max_x + margin, (legend.get("w") or 0) + 2 * margin)
    natural_h = legend_y + (legend.get("h") or 0) + margin * 0.9 + title_h

    scale = 1.0
    if natural_w > requested_w:
        scale = requested_w / natural_w
    lay["scale"] = scale
    # widen the natural box to the viewport aspect and centre the content, so
    # the SVG never letterboxes (a letterboxed raster shows blank bands)
    want_w = requested_w / scale
    if want_w > natural_w + 1:
        _shift_all(lay, 0.0, (want_w - natural_w) / 2.0)
        natural_w = want_w
    h_target = natural_h * scale
    min_ratio = float(canvas.get("min_height_ratio") or 0.52)
    h_target = max(h_target, requested_w * min_ratio)
    if canvas.get("height_px"):
        h_target = max(h_target, float(canvas["height_px"]))
    want_h = h_target / scale
    if want_h > natural_h + 1:
        _shift_all(lay, (want_h - natural_h) / 2.0, 0.0)
        natural_h = want_h
    lay["natural"] = {"w": natural_w, "h": natural_h}
    return {"w": requested_w, "h": natural_h * scale, "scale": scale, "dpi": canvas["dpi"],
            "natural_w": natural_w, "natural_h": natural_h, "margin": margin}


def _shift_all(lay, dy, dx=0.0):
    """Move every element by (dx, dy) (used to centre content in the canvas)."""
    if not dy and not dx:
        return
    for node in lay["nodes"]:
        x, y, w, h = node["box"]
        node["box"] = (x + dx, y + dy, w, h)
        node["ports"] = {k: (p[0] + dx, p[1] + dy) for k, p in (node.get("ports") or {}).items()}
    for band in lay.get("bands") or []:
        band["y"] += dy
        band["x"] += dx
    for edge in lay.get("edges") or []:
        edge["pts"] = [(p[0] + dx, p[1] + dy) for p in edge["pts"]]
        edge["d"] = _round_pts(edge["pts"])
        edge["head"] = [(p[0] + dx, p[1] + dy) for p in edge["head"]]
        edge["head_tip"] = (edge["head_tip"][0] + dx, edge["head_tip"][1] + dy)
        edge["label_pos"] = (edge["label_pos"][0] + dx, edge["label_pos"][1] + dy)
    legend = lay.get("legend") or {}
    if legend.get("entries") and "y" in legend:
        legend["y"] += dy
        legend["x"] += dx
    for ins in lay.get("insets") or []:
        ins["y"] += dy
        ins["x"] += dx


# ---- graph layout (apparatus / flow) ------------------------------------

def _layout_graph(spec, canvas, kind):
    ents = spec["entities"]
    idx = {e["id"]: e for e in ents}
    all_edges = [c for c in spec["connections"] if c["source"] in idx and c["target"] in idx]
    material = [c for c in all_edges if c["medium"] != "signal"]
    if not material:
        # a pure control/mechanism graph: layering must follow the only edges it has
        material = list(all_edges)
    signal = [c for c in all_edges if c["medium"] == "signal" and c not in material]

    # longest-path layering over the acyclic part; edges that close a cycle are
    # feedback edges and are routed around instead of inflating the layers
    adj = {}
    for c in material:
        adj.setdefault(c["source"], []).append(c["target"])
    state, back = {}, set()

    def dfs(u):
        state[u] = 1
        for v in adj.get(u, []):
            if state.get(v) == 1:
                back.add((u, v))
            elif state.get(v, 0) == 0:
                dfs(v)
        state[u] = 2

    for node in list(adj):
        if state.get(node, 0) == 0:
            dfs(node)
    acyclic = [c for c in material if (c["source"], c["target"]) not in back]

    layer = {e["id"]: 0 for e in ents}
    order = {e["id"]: i for i, e in enumerate(ents)}
    for _ in range(len(ents) + 1):
        changed = False
        for c in acyclic:
            want = layer[c["source"]] + 1
            if want > layer[c["target"]] and want <= len(ents):
                layer[c["target"]] = want
                changed = True
        if not changed:
            break
    for e in ents:
        if e.get("col") is not None:
            try:
                layer[e["id"]] = int(e["col"])
            except (TypeError, ValueError):
                pass
    layers = {}
    for e in ents:
        layers.setdefault(layer[e["id"]], []).append(e)
    for key in layers:
        layers[key].sort(key=lambda x: (x.get("row") if x.get("row") is not None else order[x["id"]]))

    boxes, nodes = {}, []
    x_cursor = float(canvas["margin"]) + 40
    col_gap = float(canvas["col_gap"])
    row_gap = float(canvas["row_gap"])
    for col in sorted(layers):
        col_nodes = layers[col]
        widths, heights, meta = [], [], []
        for e in col_nodes:
            w, h, lines, params = measure_node(e, canvas)
            widths.append(w)
            heights.append(h)
            meta.append((lines, params))
        col_w = max(widths) if widths else 0
        total_h = sum(heights) + row_gap * (len(col_nodes) - 1)
        y = 190.0
        for e, w, h, (lines, params) in zip(col_nodes, widths, heights, meta):
            x = x_cursor + (col_w - w) / 2.0
            box = (x, y, w, h)
            boxes[e["id"]] = box
            node = {
                "id": e["id"], "box": box, "shape": e["shape"], "kind": e["kind"],
                "label_lines": lines, "param_lines": params,
                "evidence": e["evidence"], "params": e.get("params") or [],
                "code": e.get("code", ""), "stage": e.get("stage"),
                "medium_ports": {},
            }
            node["ports"] = _port_points(box, e)
            node["port_sides"] = {p["id"]: p["side"] for p in e.get("ports") or []}
            nodes.append(node)
            y += h + row_gap
        x_cursor += col_w + col_gap

    # centre each column vertically around the tallest column's midline
    if nodes:
        mid = max((n["box"][1] + n["box"][3] / 2.0) for n in nodes)
        for col in set(layer.values()):
            members = [n for n in nodes if layer[n["id"]] == col]
            if not members:
                continue
            top = min(n["box"][1] for n in members)
            bottom = max(n["box"][1] + n["box"][3] for n in members)
            shift = mid - (top + bottom) / 2.0
            for n in members:
                x, y, w, h = n["box"]
                n["box"] = (x, y + shift, w, h)
                ent = idx[n["id"]]
                n["ports"] = _port_points(n["box"], ent)

    return {"nodes": nodes, "boxes": boxes, "bands": [], "edges": [], "kind": kind,
            "feedback": back, "signal_edges": [c["id"] for c in signal]}


# ---- process layout (numbered steps) ------------------------------------

def _layout_process(spec, canvas):
    steps = spec["steps"]
    ents = {e["id"]: e for e in spec["entities"]}
    nodes, boxes = [], []
    lane_w = 250.0
    x0 = float(canvas["margin"]) + 60
    y = 200.0
    size = float(canvas["label_size"])
    for st in steps:
        lane = st.get("lane")
        try:
            lane_i = int(lane) if lane is not None else 0
        except (TypeError, ValueError):
            lane_i = 0
        label = st["label"]
        if st.get("entity") and st["entity"] in ents:
            label = "%s\n%s" % (label, ents[st["entity"]]["label"])
        maxw = 380.0
        lines = tm.wrap(label.replace("\n", " "), maxw, size, bold=False)
        w = max(320.0, max(tm.text_width(l, size) for l in lines) + 2 * PAD + 26)
        h = PAD * 2 + max(len(lines), 1) * tm.line_height(size)
        if st.get("params"):
            w = max(w, 360.0)
            h += len(st["params"]) * tm.line_height(float(canvas["param_size"]), tight=True)
        shape = {"decision": "diamond", "terminal": "pill", "start": "pill",
                 "end": "pill"}.get(st["kind"], "rounded")
        if shape == "diamond":
            w *= 1.3
            h = max(h * 1.6, 96)
        x = x0 + lane_i * lane_w
        box = (x, y, w, h)
        ent = {"id": st["id"], "ports": [
            {"id": "in", "side": "top"}, {"id": "out", "side": "bottom"}]}
        nodes.append({
            "id": st["id"], "box": box, "shape": shape, "kind": "step",
            "label_lines": lines, "param_lines": st.get("params") or [],
            "evidence": st["evidence"], "badge": st["order"],
            "step": st, "ports": _port_points(box, ent), "medium_ports": {},
            "port_sides": {"in": "top", "out": "bottom"},
        })
        boxes.append(box)
        y += h + 54.0

    # chain arrows between consecutive orders (same lane first), skipping pairs
    # that already carry an explicit connection
    explicit = {(c.get("source"), c.get("target")) for c in spec["connections"]}
    edges = []
    for a, b in zip(steps, steps[1:]):
        if (a["id"], b["id"]) in explicit:
            continue
        edges.append({"id": "seq-%s-%s" % (a["id"], b["id"]),
                      "source": a["id"], "target": b["id"], "medium": "sequence",
                      "verb": "", "label": b.get("condition", ""), "synthetic": True,
                      "evidence": b["evidence"], "source_port": "out", "target_port": "in"})
    return {"nodes": nodes, "boxes": {}, "bands": [], "edges": edges, "kind": "process",
            "steps": steps, "process_boxes": boxes}


# ---- route layout (stages / milestones) --------------------------------

def _layout_route(spec, canvas):
    stages = spec["stages"]
    margin = float(canvas["margin"])
    n = max(1, len(stages))
    avail = float(canvas["width_px"]) - 2 * margin
    gap = 64.0
    card_w = max(300.0, min(470.0, (avail - gap * (n - 1)) / n))
    y = 205.0
    size = float(canvas["label_size"])
    psize = float(canvas["param_size"])
    nodes, bands = [], []
    x = margin + 20
    for i, st in enumerate(stages):
        inner = card_w - 2 * PAD
        goal_lines = tm.wrap(st["goal"], inner, psize) if st["goal"] else []
        method_lines = []
        for m in st["methods"]:
            method_lines.extend(["- " + l for l in tm.wrap(m, inner - 10, psize)])
        in_lines = ["< " + l for m in st["inputs"] for l in tm.wrap(m, inner - 14, psize)]
        out_lines = ["> " + l for m in st["outputs"] for l in tm.wrap(m, inner - 14, psize)]
        h = 74.0 + 20
        h += len(goal_lines) * tm.line_height(psize)
        if method_lines:
            h += 8 + len(method_lines) * tm.line_height(psize, tight=True)
        body = max(len(in_lines), len(out_lines))
        if body:
            h += 10 + body * tm.line_height(psize, tight=True)
        if st["milestone"]:
            h += 34
        if st["entities"]:
            h += 10 + len(st["entities"]) * tm.line_height(psize, tight=True)
        h += 16
        box = (x, y, card_w, h)
        bands.append({"id": st["id"], "x": x, "y": y, "w": card_w, "h": h,
                      "label": st["label"], "goal": st["goal"], "order": st["order"],
                      "goal_lines": goal_lines, "method_lines": method_lines,
                      "in_lines": in_lines, "out_lines": out_lines,
                      "milestone": st["milestone"], "entities": st["entities"],
                      "evidence": st["evidence"]})
        ent = {"id": st["id"], "ports": [
            {"id": "in", "side": "left"}, {"id": "out", "side": "right"}]}
        nodes.append({"id": st["id"], "box": box, "shape": "box", "kind": "stage",
                      "label_lines": [st["label"]], "param_lines": [],
                      "evidence": st["evidence"], "ports": _port_points(box, ent),
                      "medium_ports": {}, "port_sides": {"in": "left", "out": "right"}})
        x += card_w + gap
    edges = []
    for a, b in zip(stages, stages[1:]):
        edges.append({"id": "dep-%s-%s" % (a["id"], b["id"]), "source": a["id"],
                      "target": b["id"], "medium": "sequence", "verb": "",
                      "label": "", "synthetic": True, "evidence": b["evidence"],
                      "source_port": "out", "target_port": "in"})
    for st in stages:
        prev = [s["id"] for s in stages if s["order"] < st["order"]]
        for dep in st.get("depends_on") or []:
            if dep not in [s["id"] for s in stages]:
                continue
            if dep == (prev[-1] if prev else None):
                continue          # already drawn as the chain arrow
            edges.append({"id": "dep-%s-%s" % (dep, st["id"]), "source": dep,
                          "target": st["id"], "medium": "signal", "verb": "",
                          "label": "", "synthetic": True, "evidence": st["evidence"],
                          "source_port": "out", "target_port": "in"})
    return {"nodes": nodes, "boxes": {}, "bands": bands, "edges": edges, "kind": "route",
            "stages": stages}


# ---- edges --------------------------------------------------------------

def _place_edges(spec, canvas, lay):
    nodes = {n["id"]: n for n in lay["nodes"]}
    obstacles = [n["box"] for n in lay["nodes"]]
    style = spec.get("style") or {}
    arrow = float(style.get("arrow_size", 11) or 11)
    edges = []
    feedback = lay.get("feedback") or set()
    fb_index = 0
    for c in spec["connections"] + lay.get("edges", []):
        src, dst = nodes.get(c.get("source")), nodes.get(c.get("target"))
        if not src or not dst:
            continue
        src_ent = specmod.entity_index(spec).get(c["source"])
        dst_ent = specmod.entity_index(spec).get(c["target"])
        s_side = (src.get("port_sides") or {}).get(c.get("source_port") or "out", "right")
        t_side = (dst.get("port_sides") or {}).get(c.get("target_port") or "in", "left")
        if src_ent:
            p = specmod.pick_port(src_ent, "right", c.get("medium"), c.get("source_port"))
            s_side = p["side"]
            s_pt = src["ports"].get(p["id"]) or (src["box"][0] + src["box"][2], src["box"][1] + src["box"][3] / 2)
        else:
            s_pt = src["ports"].get(c.get("source_port") or "out",
                                    (src["box"][0] + src["box"][2], src["box"][1] + src["box"][3] / 2))
        if dst_ent:
            p = specmod.pick_port(dst_ent, "left", c.get("medium"), c.get("target_port"))
            t_side = p["side"]
            t_pt = dst["ports"].get(p["id"]) or (dst["box"][0], dst["box"][1] + dst["box"][3] / 2)
        else:
            t_pt = dst["ports"].get(c.get("target_port") or "in",
                                    (dst["box"][0], dst["box"][1] + dst["box"][3] / 2))

        is_fb = (c.get("source"), c.get("target")) in feedback
        offset = 0.0
        if is_fb:
            offset = 14.0 * fb_index
            fb_index += 1
        pts, head_dir = route_edge(s_pt, s_side, t_pt, t_side, obstacles,
                                   channel="auto", offset=offset)
        head = _arrow_head(t_pt, head_dir, arrow)
        ms = specmod.medium_style(c.get("medium"))
        dash = c.get("line") if c.get("line") in ("solid", "dashed", "dotted") else None
        dash_attr = {"dashed": "8,4", "dotted": "2,4"}.get(dash or "", ms["dash"])
        color = c.get("color") or ms["color"]
        label = c.get("label") or ""
        if not label and c.get("condition") and not c.get("synthetic"):
            label = c["condition"]
        label_pos, label_anchor = _label_anchor(pts)
        edges.append({
            "id": c["id"], "pts": pts, "d": _round_pts(pts),
            "head": head, "head_tip": t_pt, "head_dir": head_dir,
            "medium": c.get("medium"), "color": color, "dash": dash_attr,
            "effect": c.get("effect") or "",
            "label": label, "label_pos": label_pos, "label_anchor": label_anchor,
            "evidence": c.get("evidence") or [], "condition": c.get("condition") or "",
            "source": c.get("source"), "target": c.get("target"),
            "kind": c.get("kind"), "verb": c.get("verb", ""),
        })
    lay["edges"] = edges


def _label_anchor(pts):
    best = None
    for p, q in _segments(pts):
        if abs(p[1] - q[1]) < 0.5 and abs(p[0] - q[0]) > 30:
            length = abs(p[0] - q[0])
            if best is None or length > best[0]:
                best = (length, ((p[0] + q[0]) / 2.0, p[1]))
    if best is None:
        mid = len(pts) // 2
        p, q = pts[max(0, mid - 1)], pts[min(len(pts) - 1, mid)]
        return ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0), "middle"
    return (best[1][0], best[1][1] - 7.0), "middle"


# ---- insets -------------------------------------------------------------

def place_insets(spec, lay, canvas):
    out = []
    for ins in spec.get("insets") or []:
        want = set(ins["entities"])
        members = [n for n in lay["nodes"] if n["id"] in want]
        if len(members) < 1:
            continue
        x0 = min(n["box"][0] for n in members)
        y0 = min(n["box"][1] for n in members)
        x1 = max(n["box"][0] + n["box"][2] for n in members)
        y1 = max(n["box"][1] + n["box"][3] for n in members)
        pad = 26
        w = (x1 - x0) + 2 * pad
        h = (y1 - y0) + 2 * pad + 26
        target_w = 380.0
        scale = min(ins["scale"], target_w / max(w, 1))
        out.append({
            "id": ins["id"], "title": ins["title"], "entities": [n["id"] for n in members],
            "src": (x0 - pad, y0 - pad, w, h), "scale": scale,
            "w": w * scale, "h": h * scale, "evidence": ins["evidence"],
        })
    return out
