"""SVG writer: layered, id-addressable, live-text vector source of record.

The SVG is the editable master.  It keeps text as text (not outlines), groups
primitives into named layers, tags every element with `data-src` evidence ids
and leaves the geometry in natural units with a viewBox, so a reviewer can open
it in Illustrator/Inkscape, change one label and re-export without redrawing.
"""

import html
import json

LAYER_ORDER = ("background", "grid", "bands", "nodes", "pipes", "arrowheads",
               "labels", "insets", "legend", "title", "frame")

_ATTRS = {
    "rect": ("x", "y", "w", "h", "rx"),
    "circle": ("cx", "cy", "r"),
}


def _esc(s):
    return html.escape(str(s), quote=True)


def _num(v):
    if isinstance(v, float):
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return str(v)


def _common(op):
    parts = []
    fill = op.get("fill")
    stroke = op.get("stroke")
    parts.append('fill="%s"' % (fill if fill else "none"))
    if stroke and stroke != "none" and (op.get("sw") or 0) > 0:
        parts.append('stroke="%s"' % stroke)
        parts.append('stroke-width="%s"' % _num(op.get("sw", 1)))
        parts.append('stroke-linejoin="round" stroke-linecap="round"')
        if op.get("dash"):
            parts.append('stroke-dasharray="%s"' % op["dash"])
    if op.get("opacity") not in (None, 1):
        parts.append('opacity="%s"' % _num(op["opacity"]))
    if op.get("id"):
        parts.append('id="%s"' % _esc(op["id"]))
    if op.get("cls"):
        parts.append('class="%s"' % _esc(op["cls"]))
    if op.get("data"):
        parts.append('data-src="%s"' % _esc(op["data"]))
    return " ".join(parts)


def _points(pts):
    return " ".join("%s,%s" % (_num(p[0]), _num(p[1])) for p in pts)


def op_to_svg(op, family):
    kind = op["op"]
    if kind == "rect":
        attrs = 'x="%s" y="%s" width="%s" height="%s"' % (
            _num(op["x"]), _num(op["y"]), _num(op["w"]), _num(op["h"]))
        if op.get("rx"):
            attrs += ' rx="%s" ry="%s"' % (_num(op["rx"]), _num(op["rx"]))
        return "<rect %s %s/>" % (attrs, _common(op))
    if kind == "circle":
        return '<circle cx="%s" cy="%s" r="%s" %s/>' % (
            _num(op["cx"]), _num(op["cy"]), _num(op["r"]), _common(op))
    if kind == "ellipse":
        return '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" %s/>' % (
            _num(op["cx"]), _num(op["cy"]), _num(op["rx"]), _num(op["ry"]), _common(op))
    if kind == "line":
        return '<line x1="%s" y1="%s" x2="%s" y2="%s" %s/>' % (
            _num(op["x1"]), _num(op["y1"]), _num(op["x2"]), _num(op["y2"]), _common(op))
    if kind in ("poly", "polyline"):
        return '<%s points="%s" %s%s/>' % (
            "polygon" if op.get("closed") else "polyline", _points(op["pts"]),
            _common(op), "")
    if kind == "path":
        return '<path d="%s" %s/>' % (_esc(op["d"]), _common(op))
    if kind == "text":
        weight = ' font-weight="bold"' if op.get("bold") else ""
        style = ' font-style="italic"' if op.get("italic") else ""
        fam = op.get("family") or family
        attrs = ('x="%s" y="%s" font-family="%s" font-size="%s"%s%s '
                 'text-anchor="%s" fill="%s" xml:space="preserve"'
                 % (_num(op["x"]), _num(op["y"]), _esc(fam), _num(op.get("size", 12)),
                    weight, style, op.get("anchor", "start"), op.get("fill", "#111")))
        if op.get("id"):
            attrs += ' id="%s"' % _esc(op["id"])
        if op.get("cls"):
            attrs += ' class="%s"' % _esc(op["cls"])
        if op.get("data"):
            attrs += ' data-src="%s"' % _esc(op["data"])
        return "<text %s>%s</text>" % (attrs, _esc(op.get("s", "")))
    return ""


def render(ops, lay, family, meta=None, page_mm=None, dpi=300):
    canvas = lay["canvas"]
    W = canvas["w"]
    H = canvas["h"]
    nw = canvas.get("natural_w") or W
    nh = canvas.get("natural_h") or H
    meta = meta or {}
    out = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<svg xmlns="http://www.w3.org/2000/svg" '
               'xmlns:xlink="http://www.w3.org/1999/xlink" '
               'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" version="1.1" '
               'width="%s" height="%s" viewBox="0 0 %s %s" '
               'data-dpi="%s" data-scale="%s" data-generator="routefig %s">'
               % (_num(W), _num(H), _num(nw), _num(nh), dpi,
                  _num(canvas.get("scale", 1.0)), meta.get("version", "1.0")))
    comment = {
        "title": meta.get("title", ""),
        "case_id": meta.get("case_id", ""),
        "sources": meta.get("sources", {}),
        "elements": meta.get("element_count", 0),
        "note": "Editable source of record. Layers are <g id=\"layer-...\">; "
                "each element carries data-src with its evidence id.",
    }
    out.append("<metadata>%s</metadata>" % _esc(json.dumps(comment, ensure_ascii=False)))
    out.append("<title>%s</title>" % _esc(meta.get("title", "")))
    out.append("<desc>%s</desc>" % _esc(meta.get("description", "")))

    by_layer = {}
    for op in ops:
        by_layer.setdefault(op.get("layer", "nodes"), []).append(op)
    for layer in LAYER_ORDER:
        if layer not in by_layer:
            continue
        out.append('<g id="layer-%s" data-layer="%s" inkscape:groupmode="layer" '
                   'inkscape:label="%s">' % (layer, layer, layer))
        for op in by_layer[layer]:
            s = op_to_svg(op, family)
            if s:
                out.append(s)
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def stats(ops):
    layers = {}
    data = 0
    texts = 0
    for op in ops:
        layers[op.get("layer", "?")] = layers.get(op.get("layer", "?"), 0) + 1
        if op.get("data"):
            data += 1
        if op.get("op") == "text":
            texts += 1
    return {"primitives": len(ops), "layers": layers, "with_evidence": data,
            "text_primitives": texts}
