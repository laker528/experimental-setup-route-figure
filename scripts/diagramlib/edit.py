"""Source-preserving edit mode: change text/attributes by element id.

Editing must not move the picture.  The geometry hash covers every coordinate
attribute but excludes text content, so a rename keeps the hash and a
re-layout does not.  PDF/PNG are re-exported from the edited SVG.
"""

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET

from . import export
from .util import SpecError, read_text, write_text

SVG_NS = "http://www.w3.org/2000/svg"
_GEOM_ATTRS = ("x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "x1", "y1",
               "x2", "y2", "points", "d", "transform", "viewBox", "width", "height")


def outline(svg_path):
    tree = ET.parse(svg_path)
    root = tree.getroot()
    items = []
    for el in root.iter():
        eid = el.get("id")
        if not eid:
            continue
        tag = el.tag.split("}")[-1]
        items.append({"id": eid, "tag": tag, "text": (el.text or "").strip()[:120],
                      "class": el.get("class"), "src": el.get("data-src")})
    return items


def geometry_hash(svg_path):
    """Hash of element structure + coordinates, independent of text and formatting."""
    tree = ET.parse(svg_path)
    root = tree.getroot()
    rows = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        geo = []
        for key in _GEOM_ATTRS:
            if key in el.attrib:
                val = el.attrib[key]
                nums = re.findall(r"-?\d+\.?\d*", val)
                geo.append((key, ",".join("%.2f" % float(n) for n in nums) if nums else val))
        rows.append((tag, el.get("id") or "", el.get("class") or "", sorted(geo)))
    blob = json.dumps(rows, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def apply(svg_path, changes, outdir, dpi=300):
    raw = read_text(svg_path)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    ET.register_namespace("inkscape", "http://www.inkscape.org/namespaces/inkscape")
    tree = ET.parse(svg_path)
    root = tree.getroot()
    index = {}
    for el in root.iter():
        if el.get("id"):
            index.setdefault(el.get("id"), el)

    applied, unresolved = [], []
    for change in changes:
        target = change.get("target") or change.get("id")
        el = index.get(target)
        if el is None:
            unresolved.append(target)
            continue
        before = {"text": (el.text or ""), "attrs": dict(el.attrib)}
        if "text" in change:
            el.text = str(change["text"])
        for key, val in (change.get("attrs") or {}).items():
            el.set(key, str(val))
        applied.append({"target": target, "note": change.get("note", ""),
                        "before": before["text"], "after": el.text or "",
                        "attr_changes": change.get("attrs") or {}})
    if unresolved:
        raise SpecError("unresolved edit targets: %s" % ", ".join(str(u) for u in unresolved))

    out_svg = os.path.join(outdir, "figure.svg")
    os.makedirs(outdir, exist_ok=True)
    write_text(out_svg, ET.tostring(root, encoding="unicode"))
    # re-export from the edited SVG (no re-layout)
    res = {"svg": out_svg, "pdf": None, "png": None, "backend": None}
    try:
        import cairosvg
        pdf_path = os.path.join(outdir, "figure.pdf")
        png_path = os.path.join(outdir, "figure.png")
        cairosvg.svg2pdf(url=out_svg, write_to=pdf_path, dpi=float(dpi))
        cairosvg.svg2png(url=out_svg, write_to=png_path, dpi=float(dpi))
        res.update({"pdf": pdf_path, "png": png_path, "backend": "cairosvg"})
    except Exception as exc:                       # noqa: BLE001
        res["error"] = str(exc)[:200]
    return res, applied


def edit(svg_path, changes, outdir, dpi=300):
    before = geometry_hash(svg_path)
    res, applied = apply(svg_path, changes, outdir, dpi=dpi)
    after = geometry_hash(res["svg"])
    res["geometry_preserved"] = before == after
    res["geometry_hash_before"] = before
    res["geometry_hash_after"] = after
    res["applied"] = applied
    return res
