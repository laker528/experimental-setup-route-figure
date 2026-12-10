"""Matplotlib backend: the same primitive list rendered as vector PDF or PNG.

Used when the SVG converters (cairosvg / rsvg-convert / Inkscape) are absent.
Fonts are embedded as TrueType subsets (pdf.fonttype 42), so Chinese labels stay
selectable and never fall back to empty boxes.
"""

import os
import re

_TOKEN = re.compile(r"([MLQCZmlqcz])([^MLQCZmlqcz]*)")


def _path_from_d(d):
    from matplotlib.path import Path

    verts, codes = [], []
    cx = cy = 0.0
    for cmd, args in _TOKEN.findall(d or ""):
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?", args)]
        rel = cmd.islower()
        c = cmd.upper()
        if c == "M":
            for i in range(0, len(nums) - 1, 2):
                x, y = nums[i], nums[i + 1]
                x, y = (cx + x, cy + y) if rel else (x, y)
                verts.append((x, y))
                codes.append(Path.MOVETO if i == 0 else Path.LINETO)
                cx, cy = x, y
        elif c == "L":
            for i in range(0, len(nums) - 1, 2):
                x, y = nums[i], nums[i + 1]
                x, y = (cx + x, cy + y) if rel else (x, y)
                verts.append((x, y))
                codes.append(Path.LINETO)
                cx, cy = x, y
        elif c == "Q":
            for i in range(0, len(nums) - 3, 4):
                x1, y1, x2, y2 = nums[i:i + 4]
                if rel:
                    x1, y1, x2, y2 = cx + x1, cy + y1, cx + x2, cy + y2
                verts.extend([(x1, y1), (x2, y2)])
                codes.extend([Path.CURVE3, Path.CURVE3])
                cx, cy = x2, y2
        elif c == "C":
            for i in range(0, len(nums) - 5, 6):
                x1, y1, x2, y2, x3, y3 = nums[i:i + 6]
                if rel:
                    x1, y1, x2, y2, x3, y3 = (cx + x1, cy + y1, cx + x2,
                                              cy + y2, cx + x3, cy + y3)
                verts.extend([(x1, y1), (x2, y2), (x3, y3)])
                codes.extend([Path.CURVE4, Path.CURVE4, Path.CURVE4])
                cx, cy = x3, y3
        elif c == "Z":
            verts.append((verts[0] if verts else (0, 0)))
            codes.append(Path.CLOSEPOLY)
    if not verts:
        return None
    return Path(verts, codes)


def _dash(style):
    if not style:
        return "solid"
    try:
        vals = tuple(float(v) for v in str(style).split(",") if str(v).strip())
        return (0, vals) if vals else "solid"
    except ValueError:
        return "solid"


def render(ops, path, canvas, font=None, dpi=300, fmt=None, page_mm=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    from matplotlib.patches import (Circle, Ellipse, FancyBboxPatch, Polygon,
                                    Rectangle)
    from matplotlib.path import Path as MPath
    from matplotlib.patches import PathPatch

    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "none"

    W = float(canvas["w"])
    H = float(canvas["h"])
    nw = float(canvas.get("natural_w") or W)
    nh = float(canvas.get("natural_h") or H)
    if page_mm:
        w_in = float(page_mm) / 25.4
        h_in = w_in * H / W
    else:
        w_in, h_in = W / float(dpi), H / float(dpi)

    fig = plt.figure(figsize=(w_in, h_in), dpi=float(dpi))
    s = min(W / nw, H / nh)
    ax = fig.add_axes([0.0, 1.0 - (nh * s / H), nw * s / W, nh * s / H])
    ax.set_xlim(0, nw)
    ax.set_ylim(nh, 0)
    ax.axis("off")

    fp = None
    if font and font.get("path") and os.path.exists(font["path"]):
        try:
            fp = FontProperties(fname=font["path"])
        except Exception:
            fp = None
    family = (font or {}).get("family") or "DejaVu Sans"
    if fp is None:
        try:
            fp = FontProperties(family=family)
        except Exception:
            fp = None

    for op in ops:
        kind = op["op"]
        fill = op.get("fill") if op.get("fill") not in (None, "none") else "none"
        stroke = op.get("stroke") if op.get("stroke") not in (None, "none") else "none"
        sw = float(op.get("sw") or 0)
        alpha = float(op.get("opacity", 1) or 1)
        if kind == "rect":
            if op.get("rx"):
                patch = FancyBboxPatch((op["x"], op["y"]), op["w"], op["h"],
                                       boxstyle="round,pad=0,rounding_size=%s" % op["rx"],
                                       facecolor=fill, edgecolor=stroke,
                                       linewidth=sw if stroke != "none" else 0, alpha=alpha)
            else:
                patch = Rectangle((op["x"], op["y"]), op["w"], op["h"],
                                  facecolor=fill, edgecolor=stroke,
                                  linewidth=sw if stroke != "none" else 0, alpha=alpha)
            if stroke != "none" and op.get("dash"):
                patch.set_linestyle(_dash(op["dash"]))
            ax.add_patch(patch)
        elif kind == "circle":
            ax.add_patch(Circle((op["cx"], op["cy"]), op["r"], facecolor=fill,
                                edgecolor=stroke, linewidth=sw if stroke != "none" else 0))
        elif kind == "ellipse":
            ax.add_patch(Ellipse((op["cx"], op["cy"]), op["rx"] * 2, op["ry"] * 2,
                                 facecolor=fill, edgecolor=stroke,
                                 linewidth=sw if stroke != "none" else 0))
        elif kind == "line":
            kw = {"color": stroke if stroke != "none" else "#000000",
                  "linewidth": sw or 1.0, "alpha": alpha, "solid_capstyle": "round"}
            if op.get("dash"):
                kw["linestyle"] = _dash(op["dash"])
            ax.plot([op["x1"], op["x2"]], [op["y1"], op["y2"]], **kw)
        elif kind in ("poly", "polyline"):
            pts = [tuple(p) for p in op["pts"]]
            if op.get("closed"):
                ax.add_patch(Polygon(pts, closed=True, facecolor=fill,
                                     edgecolor=stroke,
                                     linewidth=sw if stroke != "none" else 0))
            else:
                xs, ys = zip(*pts)
                kw = {"color": stroke if stroke != "none" else "#000000",
                      "linewidth": sw or 1.0}
                if op.get("dash"):
                    kw["linestyle"] = _dash(op["dash"])
                ax.plot(xs, ys, **kw)
        elif kind == "path":
            p = _path_from_d(op.get("d"))
            if p is None:
                continue
            ax.add_patch(PathPatch(p, facecolor=fill, edgecolor=stroke,
                                   linewidth=sw if stroke != "none" else 0,
                                   linestyle=_dash(op.get("dash"))))
        elif kind == "text":
            ha = {"start": "left", "middle": "center", "end": "right"}.get(op.get("anchor"), "left")
            ax.text(op["x"], op["y"], op.get("s", ""), fontsize=float(op.get("size", 12)),
                    color=op.get("fill") or "#111111", ha=ha, va="baseline",
                    fontproperties=fp, fontweight="bold" if op.get("bold") else "normal")

    fig.savefig(path, format=fmt or ("pdf" if path.lower().endswith(".pdf") else "png"),
                dpi=float(dpi), facecolor=canvas.get("background", "#ffffff"),
                edgecolor="none")
    plt.close(fig)
    return {"backend": "matplotlib-pdf" if path.lower().endswith(".pdf") else "matplotlib-png",
            "path": path, "primitives": len(ops),
            "page_mm": [round(w_in * 25.4, 1), round(h_in * 25.4, 1)]}
