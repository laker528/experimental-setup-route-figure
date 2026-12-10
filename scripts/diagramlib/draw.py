"""Drawing: turn layout geometry into a backend-neutral primitive list.

One primitive list feeds the SVG writer and the PDF/PNG backends, so the three
exports cannot disagree about geometry, arrow direction or text position.
Every primitive carries its layer, an element id and the evidence ids of the
spec element it belongs to; those become `data-src` attributes in the SVG.
"""

import math

from . import layout as laymod
from . import spec as specmod
from . import textmetrics as tm

MARK = {"arrow": "arrowhead"}


def _op(kind, layer, **kw):
    kw["op"] = kind
    kw["layer"] = layer
    return kw


def _data(evidence):
    return ",".join(evidence or [])


def _text(lines, x, y, size, fill="#1b1b1b", bold=False, anchor="middle",
          family=None, layer="labels", evidence=None, lh=None, eid=None, cls="text"):
    ops = []
    lh = lh or tm.line_height(size)
    total = (len(lines) - 1) * lh
    for i, line in enumerate(lines):
        ops.append(_op("text", layer, x=x, y=y - total / 2.0 + i * lh,
                       s=line, size=size, fill=fill, bold=bold, anchor=anchor,
                       family=family, id=(eid if i == 0 else None), cls=cls,
                       data=_data(evidence)))
    return ops


# ------------------------------------------------------------------ shapes

def _shape_ops(node, canvas, style, family):
    x, y, w, h = node["box"]
    shape = node["shape"]
    kind = node["kind"]
    ks = specmod.kind_style(kind)
    fill = ks["fill"]
    stroke = ks["stroke"]
    sw = 1.6
    eid = "ent-" + node["id"]
    data = _data(node.get("evidence"))
    ops = []

    if shape in ("box", "rounded", "pill", "document", "none"):
        rx = 0 if shape == "box" else (h / 2.0 if shape == "pill" else style.get("rounded", 8))
        if shape == "document":
            rx = 3
        if shape != "none":
            ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=rx, fill=fill,
                           stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        if shape == "document":
            ops.append(_op("path", "nodes", d="M %.2f %.2f Q %.2f %.2f %.2f %.2f Q %.2f %.2f %.2f %.2f"
                           % (x + 6, y + h - 8, x + 6 + w / 4.0, y + h + 2, x + 6 + w / 2.0, y + h - 8,
                              x + 6 + 3 * w / 4.0, y + h - 18, x + w - 6, y + h - 8),
                           fill="none", stroke=stroke, sw=1.2, id=eid + "-fold",
                           cls="node-detail", data=data))
    elif shape == "diamond":
        pts = [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
        ops.append(_op("poly", "nodes", pts=pts, fill=fill, stroke=stroke, sw=sw,
                       id=eid, cls="node", data=data, closed=True))
    elif shape == "tank":
        ry = min(16.0, h * 0.16)
        ops.append(_op("rect", "nodes", x=x, y=y + ry, w=w, h=h - 2 * ry, rx=2,
                       fill=fill, stroke="none", sw=0, id=None, cls="node-fill", data=data))
        ops.append(_op("rect", "nodes", x=x, y=y + ry, w=w, h=h - 2 * ry, rx=2,
                       fill="none", stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        for yy in (y + ry, y + h - ry):
            ops.append(_op("ellipse", "nodes", cx=x + w / 2.0, cy=yy, rx=w / 2.0, ry=ry,
                           fill="none", stroke=stroke, sw=sw, id=None, cls="node-detail",
                           data=data))
        # liquid level
        ly = y + ry + (h - 2 * ry) * 0.62
        ops.append(_op("ellipse", "nodes", cx=x + w / 2.0, cy=ly, rx=w / 2.0 - 2, ry=5,
                       fill="none", stroke=stroke, sw=0.9, id=None, cls="node-detail",
                       data=data))
    elif shape == "pump":
        r = min(w, h) / 2.0
        cx, cy = x + w / 2.0, y + h / 2.0
        ops.append(_op("circle", "nodes", cx=cx, cy=cy, r=r, fill=fill, stroke=stroke,
                       sw=sw, id=eid, cls="node", data=data))
        tri = [(cx - r * 0.45, cy + r * 0.5), (cx + r * 0.55, cy), (cx - r * 0.45, cy - r * 0.5)]
        ops.append(_op("poly", "nodes", pts=tri, fill="none", stroke=stroke, sw=1.2,
                       id=None, cls="node-detail", data=data, closed=True))
    elif shape == "column":
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=6, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        n = 5
        for i in range(1, n):
            yy = y + h * i / float(n)
            ops.append(_op("line", "nodes", x1=x + 5, y1=yy, x2=x + w - 5, y2=yy,
                           stroke=stroke, sw=0.6, id=None, cls="node-detail", data=data,
                           dash="2,3"))
    elif shape == "hx":
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=4, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        d = ["M %.2f %.2f" % (x + 8, y + h * 0.3)]
        cx = x + 8
        step = (w - 16) / 5.0
        up = True
        while cx < x + w - 8:
            cx2 = min(cx + step, x + w - 8)
            d.append("L %.2f %.2f" % (cx2, y + (h * 0.62 if up else h * 0.3)))
            cx = cx2
            up = not up
        ops.append(_op("path", "nodes", d=" ".join(d), fill="none", stroke=stroke,
                       sw=1.0, id=None, cls="node-detail", data=data))
    elif shape == "valve":
        cx, cy = x + w / 2.0, y + h / 2.0
        pts = [(x + 6, cy - h * 0.22), (x + 6, cy + h * 0.22), (cx, cy),
               (x + w - 6, cy - h * 0.22), (x + w - 6, cy + h * 0.22), (cx, cy)]
        ops.append(_op("poly", "nodes", pts=pts, fill=fill, stroke=stroke, sw=sw,
                       id=eid, cls="node", data=data, closed=True))
    elif shape == "sensor":
        r = min(w, h) / 2.0
        cx, cy = x + w / 2.0, y + h / 2.0
        ops.append(_op("circle", "nodes", cx=cx, cy=cy, r=r, fill=fill, stroke=stroke,
                       sw=sw, id=eid, cls="node", data=data))
    elif shape == "cylinder":
        ry = min(14.0, h * 0.14)
        ops.append(_op("rect", "nodes", x=x, y=y + ry, w=w, h=h - 2 * ry, rx=1,
                       fill=fill, stroke="none", sw=0, id=None, cls="node-fill", data=data))
        ops.append(_op("line", "nodes", x1=x, y1=y + ry, x2=x, y2=y + h - ry,
                       stroke=stroke, sw=sw, id=None, cls="node-detail", data=data))
        ops.append(_op("line", "nodes", x1=x + w, y1=y + ry, x2=x + w, y2=y + h - ry,
                       stroke=stroke, sw=sw, id=None, cls="node-detail", data=data))
        for yy in (y + ry, y + h - ry):
            ops.append(_op("ellipse", "nodes", cx=x + w / 2.0, cy=yy, rx=w / 2.0, ry=ry,
                           fill=(fill if yy < y + h / 2 else "none"), stroke=stroke,
                           sw=sw, id=None, cls="node-detail", data=data))
        ops.append(_op("ellipse", "nodes", cx=x + w / 2.0, cy=y + ry, rx=w / 2.0, ry=ry,
                       fill="none", stroke=stroke, sw=sw, id=eid, cls="node", data=data))
    elif shape == "flask":
        neck = w * 0.26
        pts = [(x + w / 2 - neck / 2, y), (x + w / 2 + neck / 2, y),
               (x + w - 6, y + h - 8), (x + w / 2 + 6, y + h),
               (x + w / 2 - 6, y + h), (x + 6, y + h - 8)]
        ops.append(_op("poly", "nodes", pts=pts, fill=fill, stroke=stroke, sw=sw,
                       id=eid, cls="node", data=data, closed=True))
    elif shape == "furnace":
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=6, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        for i in range(3):
            yy = y + h * (0.42 + i * 0.12)
            ops.append(_op("path", "nodes",
                           d="M %.2f %.2f q 8 -7 16 0 q 8 7 16 0" % (x + 10, yy),
                           fill="none", stroke="#c0392b", sw=1.2, id=None,
                           cls="node-detail", data=data))
    elif shape == "filter":
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=3, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        yy = y + h * 0.55
        ops.append(_op("line", "nodes", x1=x + 4, y1=yy, x2=x + w - 4, y2=yy,
                       stroke=stroke, sw=1.4, id=None, cls="node-detail", data=data))
        for i in range(5):
            xx = x + 8 + i * (w - 16) / 4.0
            ops.append(_op("line", "nodes", x1=xx, y1=yy, x2=xx - 4, y2=y + h - 5,
                           stroke=stroke, sw=0.5, id=None, cls="node-detail", data=data))
    elif shape == "centrifuge":
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=10, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
        cx, cy = x + w / 2.0, y + h * 0.62
        ops.append(_op("path", "nodes", d="M %.2f %.2f Q %.2f %.2f %.2f %.2f"
                       % (cx - 22, cy, cx, cy - 30, cx + 22, cy),
                       fill="none", stroke=stroke, sw=1.2,
                       id=None, cls="node-detail", data=data))
        ops.append(_op("line", "nodes", x1=cx, y1=cy, x2=cx + 12, y2=cy - 12,
                       stroke=stroke, sw=1.2, id=None, cls="node-detail", data=data))
    else:
        ops.append(_op("rect", "nodes", x=x, y=y, w=w, h=h, rx=4, fill=fill,
                       stroke=stroke, sw=sw, id=eid, cls="node", data=data))
    return ops


def _content_area(node):
    x, y, w, h = node["box"]
    shape = node["shape"]
    if shape == "diamond":
        return x + w * 0.2, y + h * 0.22, w * 0.6, h * 0.56
    if shape in ("pump", "valve", "sensor"):
        return x + 4, y + h * 0.66, w - 8, h * 0.3
    if shape == "column":
        return x + 6, y + 10, w - 12, h - 20
    if shape == "flask":
        return x + 8, y + h * 0.34, w - 16, h * 0.6
    return x + 8, y + 8, w - 16, h - 16


def draw_node(node, canvas, style, family, show_params=True):
    ops = _shape_ops(node, canvas, style, family)
    cx, cy, cw, ch = _content_area(node)
    size = float(canvas["label_size"])
    psize = float(canvas["param_size"])
    lines = node["label_lines"]
    params = node.get("param_lines") or []
    shape = node["shape"]
    if shape in ("pump", "valve", "sensor"):
        lines = [tm.ellipsize(node["label_lines"][0], cw, size - 3)] + node["label_lines"][1:]
        size = size - 3
    total_h = len(lines) * tm.line_height(size)
    if params and show_params:
        total_h += 4 + len(params) * tm.line_height(psize, tight=True)
    top = cy + max(0.0, (ch - total_h) / 2.0)
    ty = top + tm.line_height(size) / 2.0
    ops += _text(lines, cx + cw / 2.0, ty, size, bold=True, family=family,
                 evidence=node.get("evidence"), eid="lbl-" + node["id"], cls="node-label")
    if params and show_params:
        py = top + len(lines) * tm.line_height(size) + 6 + tm.line_height(psize, tight=True) / 2.0
        ops += _text(params, cx + cw / 2.0, py, psize, fill="#3d3d3d", family=family,
                     lh=tm.line_height(psize, tight=True), evidence=node.get("evidence"),
                     eid="prm-" + node["id"], cls="node-param")
    return ops


def draw_ports(node, spec, style, family):
    """Small port squares coloured by medium (visible connection points)."""
    ops = []
    ent = specmod.entity_index(spec).get(node["id"])
    if not ent:
        return ops
    for p in ent.get("ports") or []:
        pt = node["ports"].get(p["id"])
        if not pt:
            continue
        col = specmod.medium_style(p.get("medium"))["color"] if p.get("medium") else "#6b7785"
        ops.append(_op("rect", "nodes", x=pt[0] - laymod.PORT_R, y=pt[1] - laymod.PORT_R,
                       w=laymod.PORT_R * 2, h=laymod.PORT_R * 2, rx=1.5, fill="#ffffff",
                       stroke=col, sw=1.2, id="port-%s-%s" % (node["id"], p["id"]),
                       cls="port", data=_data(node.get("evidence"))))
    return ops


def draw_edge(edge, style, family, canvas):
    ops = []
    sw = float(style.get("line_width", 2.0) or 2.0)
    color = edge["color"]
    dash = edge.get("dash") or None
    effect = edge.get("effect") or ""
    eid = "rel-" + edge["id"]
    ops.append(_op("path", "pipes", d=edge["d"], fill="none", stroke=color, sw=sw,
                   dash=dash, id=eid, cls="pipe", data=_data(edge.get("evidence"))))
    tip = edge["head_tip"]
    hx, hy = edge["head_dir"]
    norm = math.hypot(hx, hy) or 1.0
    hx, hy = hx / norm, hy / norm
    if effect == "inhibit":
        # T-bar: a short segment perpendicular to the incoming direction
        half = 8.0
        px, py = -hy, hx
        ops.append(_op("line", "arrowheads", x1=tip[0] - px * half, y1=tip[1] - py * half,
                       x2=tip[0] + px * half, y2=tip[1] + py * half,
                       stroke=color, sw=sw + 1.2, id=eid + "-head", cls="arrowhead",
                       data=_data(edge.get("evidence"))))
    elif effect == "bind":
        ops.append(_op("circle", "arrowheads", cx=tip[0], cy=tip[1], r=3.2, fill=color,
                       stroke=color, sw=0.8, id=eid + "-head", cls="arrowhead",
                       data=_data(edge.get("evidence"))))
    else:
        ops.append(_op("poly", "arrowheads", pts=edge["head"], fill=color, stroke=color,
                       sw=0.6, closed=True, id=eid + "-head", cls="arrowhead",
                       data=_data(edge.get("evidence"))))
    label = edge.get("label") or ""
    if label:
        size = float(canvas["param_size"])
        lw = tm.text_width(label, size)
        lx, ly = edge["label_pos"]
        ops.append(_op("rect", "labels", x=lx - lw / 2 - 3, y=ly - size * 0.72,
                       w=lw + 6, h=size * 1.3, rx=2, fill="#ffffff",
                       stroke="none", sw=0, id=eid + "-halo", cls="halo",
                       data=_data(edge.get("evidence"))))
        ops.append(_op("text", "labels", x=lx, y=ly + size * 0.36, s=label, size=size,
                       fill="#2b2b2b", anchor="middle", family=family,
                       id=eid + "-label", cls="edge-label",
                       data=_data(edge.get("evidence"))))
    return ops


def draw_badge(node, canvas, family):
    if not node.get("badge"):
        return []
    x, y, w, h = node["box"]
    r = 15.0
    cx, cy = x - r * 0.2, y + r * 0.9
    ops = [_op("circle", "nodes", cx=cx, cy=cy, r=r, fill="#1f3b57", stroke="#ffffff",
               sw=1.6, id="badge-" + node["id"], cls="badge", data=_data(node.get("evidence"))),
           _op("text", "nodes", x=cx, y=cy + 5.2, s=str(node["badge"]), size=15,
               fill="#ffffff", bold=True, anchor="middle", family=family,
               id=None, cls="badge-text", data=_data(node.get("evidence")))]
    return ops


# ------------------------------------------------------------------ bands

def draw_band(band, canvas, style, family):
    x, y, w, h = band["x"], band["y"], band["w"], band["h"]
    ops = [_op("rect", "bands", x=x, y=y, w=w, h=h, rx=10, fill="#f7f9fc",
               stroke="#5b6b7c", sw=1.4, id="stage-" + band["id"], cls="stage",
               data=_data(band.get("evidence"))),
           _op("rect", "bands", x=x, y=y, w=w, h=46, rx=10, fill="#e8eef6",
               stroke="#5b6b7c", sw=1.4, id="stage-" + band["id"] + "-head",
               cls="stage-head", data=_data(band.get("evidence")))]
    # header text + stage order
    num = str(band.get("order") or "")
    ops.append(_op("circle", "bands", cx=x + 24, cy=y + 23, r=13,
                   fill="#1f3b57", stroke="#1f3b57", sw=1,
                   id="stage-" + band["id"] + "-badge", cls="stage-badge",
                   data=_data(band.get("evidence"))))
    ops.append(_op("text", "bands", x=x + 24, y=y + 28, s=num, size=13, fill="#ffffff",
                   bold=True, anchor="middle", family=family, id=None,
                   cls="stage-badge-text", data=_data(band.get("evidence"))))
    head = tm.ellipsize(band["label"], w - 60, float(canvas["label_size"]))
    ops.append(_op("text", "bands", x=x + 44, y=y + 29, s=head,
                   size=float(canvas["label_size"]), fill="#14263a", bold=True,
                   anchor="start", family=family, id="stage-" + band["id"] + "-label",
                   cls="stage-label", data=_data(band.get("evidence"))))

    size = float(canvas["param_size"])
    cy = y + 58
    if band.get("goal_lines"):
        ops += _text(band["goal_lines"], x + 16 + (w - 32) / 2.0, cy + tm.line_height(size) / 2,
                     size, fill="#2c3e50", anchor="middle", family=family,
                     evidence=band.get("evidence"), cls="stage-goal")
        cy += len(band["goal_lines"]) * tm.line_height(size) + 6
    if band.get("method_lines"):
        for line in band["method_lines"]:
            ops.append(_op("text", "bands", x=x + 16, y=cy + size * 0.8, s=line, size=size,
                           fill="#333333", anchor="start", family=family, id=None,
                           cls="stage-method", data=_data(band.get("evidence"))))
            cy += tm.line_height(size, tight=True)
        cy += 4
    body = max(len(band.get("in_lines") or []), len(band.get("out_lines") or []))
    if body:
        col_w = w / 2.0 - 14
        for i, line in enumerate(band.get("in_lines") or []):
            ops.append(_op("text", "bands", x=x + 14, y=cy + size * 0.8 + i * tm.line_height(size, tight=True),
                           s=tm.ellipsize(line, col_w, size), size=size, fill="#1f6fb4",
                           anchor="start", family=family, id=None, cls="stage-input",
                           data=_data(band.get("evidence"))))
        for i, line in enumerate(band.get("out_lines") or []):
            ops.append(_op("text", "bands", x=x + w - 14, y=cy + size * 0.8 + i * tm.line_height(size, tight=True),
                           s=tm.ellipsize(line, col_w, size), size=size, fill="#2e7d32",
                           anchor="end", family=family, id=None, cls="stage-output",
                           data=_data(band.get("evidence"))))
        cy += body * tm.line_height(size, tight=True) + 6
    if band.get("entities"):
        for e in band["entities"]:
            ops.append(_op("text", "bands", x=x + 16, y=cy + size * 0.8, s=e, size=size,
                           fill="#555555", anchor="start", family=family, id=None,
                           cls="stage-entity", data=_data(band.get("evidence"))))
            cy += tm.line_height(size, tight=True)
        cy += 4
    if band.get("milestone"):
        mw = min(w - 24, tm.text_width(band["milestone"], size) + 24)
        ops.append(_op("rect", "bands", x=x + 12, y=y + h - 30, w=mw, h=22, rx=11,
                       fill="#fff3cd", stroke="#b7791f", sw=1,
                       id="stage-" + band["id"] + "-milestone", cls="milestone",
                       data=_data(band.get("evidence"))))
        ops.append(_op("text", "bands", x=x + 12 + mw / 2, y=y + h - 15,
                       s=tm.ellipsize(band["milestone"], mw - 14, size), size=size,
                       fill="#7a4b00", anchor="middle", family=family, id=None,
                       cls="milestone-text", data=_data(band.get("evidence"))))
    return ops


# ------------------------------------------------------------------ legend

def draw_legend(spec, lay, canvas, style, family):
    block = lay.get("legend") or {}
    rows = block.get("rows") or []
    if not rows:
        return []
    size = float(block["size"])
    ops = []
    x0, y0 = block["x"], block["y"]
    ops.append(_op("text", "legend", x=x0, y=y0 + size * 0.9, s="图例 Legend",
                   size=size + 1, fill="#14263a", bold=True, anchor="start",
                   family=family, id="legend-title", cls="legend-title", data=None))
    y = y0 + size + 20
    gap_x = block["gap_x"]
    for row in rows:
        x = x0
        for entry, label, w in row:
            enc = entry.get("encoding") or {}
            typ = enc.get("type")
            if typ == "shape":
                shape = enc.get("shape", "box")
                fill = enc.get("fill", "#eef2f7")
                stroke = enc.get("stroke", "#34495e")
                if shape == "diamond":
                    pts = [(x + 20, y - 7), (x + 40, y), (x + 20, y + 7), (x, y)]
                    ops.append(_op("poly", "legend", pts=pts, fill=fill, stroke=stroke,
                                   sw=1.2, closed=True, id="lg-" + entry["category"],
                                   cls="legend-key", data=None))
                elif shape in ("pill", "rounded"):
                    ops.append(_op("rect", "legend", x=x, y=y - 7, w=40, h=14,
                                   rx=7, fill=fill, stroke=stroke, sw=1.2,
                                   id="lg-" + entry["category"], cls="legend-key", data=None))
                elif shape == "cylinder":
                    ops.append(_op("rect", "legend", x=x, y=y - 7, w=40, h=14, rx=4,
                                   fill=fill, stroke=stroke, sw=1.2,
                                   id="lg-" + entry["category"], cls="legend-key", data=None))
                else:
                    ops.append(_op("rect", "legend", x=x, y=y - 7, w=40, h=14, rx=2,
                                   fill=fill, stroke=stroke, sw=1.2,
                                   id="lg-" + entry["category"], cls="legend-key", data=None))
            else:
                color = enc.get("color", "#4a5b6b")
                dash = enc.get("dash")
                marker = enc.get("marker", "arrow")
                ops.append(_op("line", "legend", x1=x, y1=y, x2=x + 40, y2=y,
                               stroke=color, sw=2.2, dash=dash,
                               id="lg-" + entry["category"], cls="legend-key", data=None))
                if marker == "tbar":
                    ops.append(_op("line", "legend", x1=x + 40, y1=y - 7, x2=x + 40, y2=y + 7,
                                   stroke=color, sw=2.6,
                                   id="lg-" + entry["category"] + "-head", cls="legend-key",
                                   data=None))
                elif marker == "line":
                    ops.append(_op("circle", "legend", cx=x + 40, cy=y, r=3.2, fill=color,
                                   stroke=color, sw=0.8,
                                   id="lg-" + entry["category"] + "-head", cls="legend-key",
                                   data=None))
                else:
                    ops.append(_op("poly", "legend",
                                   pts=[(x + 40, y), (x + 33, y - 4), (x + 33, y + 4)],
                                   fill=color, stroke=color, sw=0.4, closed=True,
                                   id="lg-" + entry["category"] + "-head", cls="legend-key",
                                   data=None))
            ops.append(_op("text", "legend", x=x + 48, y=y + size * 0.36, s=label,
                           size=size, fill="#333333", anchor="start", family=family,
                           id="lg-" + entry["category"] + "-label", cls="legend-label",
                           data=None))
            x += w + gap_x
        y += size + block["gap_y"]
    return ops


# ------------------------------------------------------------------ title

def draw_title(lay, canvas, family, evidence=None):
    block = lay.get("title_block") or {}
    ops = []
    parts = [p for p in [lay.get("spec", {}).get("diagram_type")] if p]
    y = block.get("y", 20)
    if block.get("title"):
        ops.append(_op("text", "title", x=block["x"], y=y + float(canvas["title_size"]),
                       s=block["title"], size=float(canvas["title_size"]), fill="#10202f",
                       bold=True, anchor="start", family=family, id="fig-title",
                       cls="title", data=_data(evidence)))
        y += float(canvas["title_size"]) * 1.45
    if block.get("subtitle"):
        ops.append(_op("text", "title", x=block["x"], y=y + float(canvas["subtitle_size"]),
                       s=block["subtitle"], size=float(canvas["subtitle_size"]),
                       fill="#4a5b6b", anchor="start", family=family, id="fig-subtitle",
                       cls="subtitle", data=_data(evidence)))
    return ops


def draw_insets(lay, canvas, style, family):
    ops = []
    for ins in lay.get("insets") or []:
        x, y, w, h = ins["x"], ins["y"], ins["w"], ins["h"]
        ops.append(_op("rect", "insets", x=x, y=y, w=w, h=h, rx=8, fill="#fbfdff",
                       stroke="#8a99a8", sw=1.2, dash="6,4", id="inset-" + ins["id"],
                       cls="inset", data=_data(ins.get("evidence"))))
        ops.append(_op("text", "insets", x=x + 10, y=y + 18, s=ins["title"], size=12,
                       fill="#33475b", bold=True, anchor="start", family=family,
                       id="inset-%s-title" % ins["id"], cls="inset-title",
                       data=_data(ins.get("evidence"))))
    return ops


# ------------------------------------------------------------------ assemble

def build(spec, lay, family):
    canvas = spec["canvas"]
    style = spec.get("style") or {}
    ops = []
    W = lay["canvas"].get("natural_w") or lay["canvas"]["w"]
    H = lay["canvas"].get("natural_h") or lay["canvas"]["h"]
    ops.append(_op("rect", "background", x=0, y=0, w=W, h=H, rx=0,
                   fill=canvas.get("background", "#ffffff"), stroke="none", sw=0,
                   id="canvas-bg", cls="background", data=None))
    if style.get("grid"):
        step = 50
        for gx in range(0, int(W), step):
            ops.append(_op("line", "grid", x1=gx, y1=0, x2=gx, y2=H, stroke="#eef1f5",
                           sw=0.6, id=None, cls="grid", data=None))
        for gy in range(0, int(H), step):
            ops.append(_op("line", "grid", x1=0, y1=gy, x2=W, y2=gy, stroke="#eef1f5",
                           sw=0.6, id=None, cls="grid", data=None))

    for band in lay.get("bands") or []:
        ops += draw_band(band, canvas, style, family)
    for node in lay["nodes"]:
        if node.get("kind") == "stage" and lay.get("bands"):
            continue
        ops += draw_node(node, canvas, style, family)
    for node in lay["nodes"]:
        ops += draw_ports(node, spec, style, family)
    for node in lay["nodes"]:
        ops += draw_badge(node, canvas, family)
    for edge in lay.get("edges") or []:
        ops += draw_edge(edge, style, family, canvas)
    ops += draw_title(lay, canvas, family,
                      evidence=(spec.get("sources") or {}).get("S1") and ["S1"] or None)
    ops += draw_legend(spec, lay, canvas, style, family)
    return ops
