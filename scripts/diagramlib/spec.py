"""Diagram spec: schema, defaults, normalisation and derived encodings.

The spec is the single source of truth.  Everything drawn (boxes, ports,
pipes, arrowheads, step badges, stage bands, legend entries) is derived from
it, so the legend cannot disagree with the picture and the source map can be
checked element by element.
"""

import copy
import re

from . import textmetrics
from .util import SpecError, as_list, as_str

VERSION = "1.0"

# ---------------------------------------------------------------- encodings

MEDIA = {
    # medium: (label_zh, label_en, colour, dash, arrow, z)
    "liquid":      ("液相物料", "liquid",     "#1f6fb4", "",        "solid", 2),
    "solution":    ("溶液",     "solution",   "#1f6fb4", "",        "solid", 2),
    "gas":         ("气相",     "gas",        "#0f8b8d", "8,4",     "solid", 2),
    "steam":       ("蒸汽",     "steam",      "#7a5195", "10,4,2,4", "solid", 2),
    "water":       ("冷却水",   "cooling water", "#2aa6c9", "6,3",  "solid", 2),
    "energy":      ("能量/热流", "energy",    "#e07b00", "",        "solid", 2),
    "signal":      ("信号/控制", "signal",    "#6b4fa0", "2,4",     "solid", 2),
    "solid":       ("固相物料", "solid",      "#8a6d3b", "",        "solid", 2),
    "waste":       ("废液/尾气", "waste",     "#8c8c8c", "4,4",     "solid", 1),
    "vacuum":      ("真空",     "vacuum",     "#5c5c5c", "12,4,2,4", "solid", 1),
    "sequence":    ("流程顺序", "sequence",   "#3f5468", "",        "solid", 1),
    "unknown":     ("未说明介质", "unspecified", "#444444", "3,4",  "solid", 1),
}

KIND_STYLE = {
    "unit":      {"fill": "#eef2f7", "stroke": "#34495e", "shape": "box"},
    "device":    {"fill": "#eef2f7", "stroke": "#34495e", "shape": "box"},
    "instrument":{"fill": "#eaf4f4", "stroke": "#1f6f6f", "shape": "sensor"},
    "material":  {"fill": "#fdf3e3", "stroke": "#a9762c", "shape": "cylinder"},
    "stream":    {"fill": "#e8f1fa", "stroke": "#1f6fb4", "shape": "pill"},
    "step":      {"fill": "#ffffff", "stroke": "#2c3e50", "shape": "rounded"},
    "decision":  {"fill": "#fff6e0", "stroke": "#b7791f", "shape": "diamond"},
    "terminal":  {"fill": "#e8f5e9", "stroke": "#2e7d32", "shape": "pill"},
    "stage":     {"fill": "#f7f9fc", "stroke": "#5b6b7c", "shape": "box"},
    "note":      {"fill": "#fffbe6", "stroke": "#b8a04a", "shape": "document"},
    "sink":      {"fill": "#f2f2f2", "stroke": "#7f7f7f", "shape": "cylinder"},
    "group":     {"fill": "none",    "stroke": "#95a5a6", "shape": "box"},
}

SHAPES = ("box", "rounded", "tank", "pump", "column", "hx", "valve", "sensor",
          "cylinder", "flask", "furnace", "filter", "centrifuge", "diamond",
          "pill", "document", "none")

# scientific entity kinds reuse an apparatus glyph family but keep their own label
KIND_ALIAS = {
    "protein": "unit", "gene": "note", "complex": "unit", "cell": "group",
    "organelle": "group", "metabolite": "material", "process": "step",
    "pathway": "group", "reaction": "step", "tissue": "group", "species": "material",
}


def kind_style(kind):
    return KIND_STYLE.get(kind) or KIND_STYLE.get(KIND_ALIAS.get(kind, ""), KIND_STYLE["unit"])

SIDES = ("left", "right", "top", "bottom")

# effect vocabulary for mechanism-style relations (pathway / regulation figures)
EFFECTS = {
    "activate":  ("促进/激活", "arrow"),
    "inhibit":   ("抑制", "tbar"),
    "bind":      ("结合", "line"),
    "modify":    ("修饰", "dashed"),
    "transport": ("转运", "arrow"),
    "convert":   ("转化", "arrow"),
    "unknown":   ("关系未说明", "dotted"),
}

DEFAULT_CANVAS = {
    "width_px": 1800,
    "height_px": None,      # computed from content, clamped to [900, 2400]
    "dpi": 300,
    "margin": 56,
    "background": "#ffffff",
    "title_size": 26,
    "subtitle_size": 15,
    "label_size": 13,
    "param_size": 11,
    "legend_size": 12,
    "min_node_width": 148,
    "min_node_height": 66,
    "max_node_width": 280,
    "col_gap": 118,
    "row_gap": 46,
    "show_legend": True,
    "show_title": True,
}

DIAGRAM_TYPES = ("apparatus", "process", "route", "flow")

_ENTITY_ALIASES = ("entities", "units", "nodes", "devices", "items", "equipment", "components")
_EDGE_ALIASES = ("connections", "edges", "links", "pipes", "arrows", "relations", "flows")
_STEP_ALIASES = ("steps", "procedure", "operations", "sequence")
_STAGE_ALIASES = ("stages", "phases", "workpackages", "route", "milestones")


def _pick(d, names):
    for n in names:
        if n in d and d[n] is not None:
            return d[n]
    return None


def _norm_evidence(value):
    out = []
    for item in as_list(value):
        s = as_str(item).strip()
        if s and s not in out:
            out.append(s)
    return out


def _norm_ports(raw, kind):
    ports = []
    if isinstance(raw, dict):
        for pid, val in raw.items():
            if isinstance(val, dict):
                p = dict(val)
                p.setdefault("id", pid)
            else:
                p = {"id": pid, "side": as_str(val) or "right"}
            ports.append(p)
    else:
        for i, val in enumerate(as_list(raw)):
            if isinstance(val, dict):
                ports.append(dict(val))
            else:
                ports.append({"id": as_str(val) or "p%d" % (i + 1),
                              "side": SIDES[i % 4]})
    out = []
    for i, p in enumerate(ports):
        pid = as_str(p.get("id") or p.get("name") or "p%d" % (i + 1))
        side = as_str(p.get("side") or "right").lower()
        if side not in SIDES:
            side = "right"
        out.append({
            "id": pid,
            "side": side,
            "medium": as_str(p.get("medium") or "").lower() or None,
            "label": as_str(p.get("label") or ""),
            "at": p.get("at"),          # optional 0..1 position along the side
        })
    return out


def _default_ports(entities, connections):
    """Give every entity a left inlet and a right outlet, then add sides used by edges."""
    by_id = {e["id"]: e for e in entities}
    for c in connections:
        src, dst = by_id.get(c.get("source")), by_id.get(c.get("target"))
        if src is None or dst is None:
            continue
        sp = c.get("source_port")
        tp = c.get("target_port")
        if sp and sp not in [p["id"] for p in src["ports"]]:
            src["ports"].append({"id": sp, "side": "right", "medium": c.get("medium"), "label": "", "at": None})
        if tp and tp not in [p["id"] for p in dst["ports"]]:
            dst["ports"].append({"id": tp, "side": "left", "medium": c.get("medium"), "label": "", "at": None})
    for e in entities:
        if e["kind"] in ("material", "stream", "sink"):
            continue
        if not e["ports"]:
            e["ports"] = [
                {"id": "in", "side": "left", "medium": None, "label": "", "at": None},
                {"id": "out", "side": "right", "medium": None, "label": "", "at": None},
            ]
    return entities


def infer_diagram_type(spec):
    given = as_str(spec.get("diagram_type") or spec.get("type")).lower()
    if given in DIAGRAM_TYPES:
        return given
    if spec.get("stages"):
        return "route"
    if spec.get("steps"):
        return "process"
    if spec.get("entities"):
        return "apparatus"
    return "apparatus"


def medium_style(medium, style=None):
    key = as_str(medium or "unknown").lower()
    if key in ("liquid", "solution"):
        pass
    row = MEDIA.get(key) or MEDIA["unknown"]
    return {"label_zh": row[0], "label_en": row[1], "color": row[2],
            "dash": row[3], "arrow": row[4], "z": row[5]}


def normalize(spec, canvas_defaults=None):
    """Return (normalised_spec, issues).  Fatal structural errors raise SpecError."""
    if not isinstance(spec, dict):
        raise SpecError("spec must be a JSON object")
    spec = copy.deepcopy(spec)
    issues = []

    entities_raw = _pick(spec, _ENTITY_ALIASES) or []
    edges_raw = _pick(spec, _EDGE_ALIASES) or []
    steps_raw = _pick(spec, _STEP_ALIASES) or []
    stages_raw = _pick(spec, _STAGE_ALIASES) or []

    canvas = dict(DEFAULT_CANVAS)
    canvas.update(canvas_defaults or {})
    for key, val in (spec.get("canvas") or {}).items():
        if val is not None:
            canvas[key] = val
    spec["canvas"] = canvas

    spec["title"] = as_str(spec.get("title") or spec.get("name") or "").strip()
    spec["subtitle"] = as_str(spec.get("subtitle") or "").strip()
    spec["case_id"] = as_str(spec.get("case_id") or "").strip()
    spec["diagram_type"] = infer_diagram_type(spec)
    spec["version"] = as_str(spec.get("version") or VERSION)

    sources = {}
    for key, val in (spec.get("sources") or {}).items():
        if isinstance(val, dict):
            src = dict(val)
        else:
            src = {"ref": as_str(val)}
        src.setdefault("kind", "material")
        src.setdefault("ref", as_str(key))
        src.setdefault("locator", "")
        sources[as_str(key)] = src
    spec["sources"] = sources

    # ---- entities
    entities, seen = [], set()
    for i, raw in enumerate(as_list(entities_raw)):
        if not isinstance(raw, dict):
            raw = {"label": as_str(raw)}
        eid = as_str(raw.get("id") or raw.get("name") or "e%d" % (i + 1))
        eid = re.sub(r"\s+", "_", eid)
        if eid in seen:
            issues.append({"code": "dup_entity_id", "severity": "error",
                           "message": "duplicate entity id %r; renamed" % eid})
            eid = "%s_%d" % (eid, i + 1)
        seen.add(eid)
        kind = as_str(raw.get("kind") or raw.get("type") or "unit").lower()
        ks = kind_style(kind)
        shape = as_str(raw.get("shape") or ks["shape"]).lower()
        if shape not in SHAPES:
            shape = ks["shape"]
        label = as_str(raw.get("label") or raw.get("text") or raw.get("name") or eid)
        params = []
        for p in as_list(raw.get("params") or raw.get("parameters") or raw.get("values")):
            if isinstance(p, dict):
                k = as_str(p.get("name") or p.get("key") or p.get("label"))
                v = as_str(p.get("value") or p.get("val"))
                u = as_str(p.get("unit") or "")
                txt = ("%s: %s%s" % (k, v, (" " + u) if u else "")).strip(": ")
                params.append({"text": txt, "name": k, "value": v, "unit": u,
                               "source": as_str(p.get("source") or ""),
                               "evidence": _norm_evidence(p.get("evidence"))})
            else:
                txt = as_str(p)
                if txt:
                    params.append({"text": txt, "name": "", "value": "", "unit": "",
                                   "source": "", "evidence": []})
        entities.append({
            "id": eid,
            "label": label,
            "kind": kind,
            "shape": shape,
            "params": params,
            "ports": _norm_ports(raw.get("ports"), kind),
            "stage": as_str(raw.get("stage") or raw.get("phase") or "") or None,
            "col": raw.get("col"),
            "row": raw.get("row"),
            "lane": raw.get("lane"),
            "evidence": _norm_evidence(raw.get("evidence") or raw.get("sources")),
            "note": as_str(raw.get("note") or ""),
            "code": as_str(raw.get("code") or ""),
        })

    # ---- connections
    connections, seen = [], set()
    for i, raw in enumerate(as_list(edges_raw)):
        if not isinstance(raw, dict):
            raw = {"source": as_str(raw)}
        cid = as_str(raw.get("id") or "c%d" % (i + 1))
        if cid in seen:
            issues.append({"code": "dup_connection_id", "severity": "error",
                           "message": "duplicate connection id %r; renamed" % cid})
            cid = "%s_%d" % (cid, i + 1)
        seen.add(cid)
        medium = as_str(raw.get("medium") or raw.get("material") or raw.get("phase") or "").lower()
        verb = as_str(raw.get("verb") or raw.get("action") or "")
        if not medium:
            medium = _medium_from_text(verb) or "unknown"
        connections.append({
            "id": cid,
            "source": as_str(raw.get("source") or raw.get("from") or raw.get("start")),
            "target": as_str(raw.get("target") or raw.get("to") or raw.get("end")),
            "medium": medium,
            "verb": verb,
            "flow": as_str(raw.get("flow") or "forward"),
            "kind": as_str(raw.get("kind") or raw.get("semantic") or "material"),
            "effect": as_str(raw.get("effect") or raw.get("regulation")
                             or raw.get("relation_type") or "").lower(),
            "label": as_str(raw.get("label") or ""),
            "condition": as_str(raw.get("condition") or ""),
            "line": as_str(raw.get("line") or ""),
            "color": as_str(raw.get("color") or ""),
            "source_port": as_str(raw.get("source_port") or raw.get("from_port") or "") or None,
            "target_port": as_str(raw.get("target_port") or raw.get("to_port") or "") or None,
            "via": raw.get("via") or [],
            "evidence": _norm_evidence(raw.get("evidence") or raw.get("sources")),
            "note": as_str(raw.get("note") or ""),
        })

    entities = _default_ports(entities, connections)

    # ---- steps
    steps = []
    for i, raw in enumerate(as_list(steps_raw)):
        if not isinstance(raw, dict):
            raw = {"label": as_str(raw)}
        order = raw.get("order", raw.get("index", raw.get("no", i + 1)))
        try:
            order = int(order)
        except (TypeError, ValueError):
            order = i + 1
        steps.append({
            "id": as_str(raw.get("id") or "st%d" % order),
            "order": order,
            "label": as_str(raw.get("label") or raw.get("text") or raw.get("name")),
            "kind": as_str(raw.get("kind") or raw.get("type") or "process").lower(),
            "entity": as_str(raw.get("entity") or raw.get("unit") or "") or None,
            "condition": as_str(raw.get("condition") or ""),
            "lane": raw.get("lane"),
            "params": [as_str(p) for p in as_list(raw.get("params")) if as_str(p)],
            "evidence": _norm_evidence(raw.get("evidence") or raw.get("sources")),
            "note": as_str(raw.get("note") or ""),
        })
    steps.sort(key=lambda s: s["order"])

    # ---- stages
    stages = []
    for i, raw in enumerate(as_list(stages_raw)):
        if not isinstance(raw, dict):
            raw = {"label": as_str(raw)}
        stages.append({
            "id": as_str(raw.get("id") or "P%d" % (i + 1)),
            "label": as_str(raw.get("label") or raw.get("name") or "Stage %d" % (i + 1)),
            "goal": as_str(raw.get("goal") or raw.get("objective") or ""),
            "methods": [as_str(m) for m in as_list(raw.get("methods")) if as_str(m)],
            "inputs": [as_str(m) for m in as_list(raw.get("inputs")) if as_str(m)],
            "outputs": [as_str(m) for m in as_list(raw.get("outputs")) if as_str(m)],
            "milestone": as_str(raw.get("milestone") or ""),
            "depends_on": [as_str(d) for d in as_list(raw.get("depends_on") or raw.get("deps")) if as_str(d)],
            "entities": [as_str(x) for x in as_list(raw.get("entities")) if as_str(x)],
            "order": int(raw.get("order", i + 1) or i + 1),
            "evidence": _norm_evidence(raw.get("evidence") or raw.get("sources")),
            "note": as_str(raw.get("note") or ""),
        })
    stages.sort(key=lambda s: s["order"])

    unknowns = []
    for i, raw in enumerate(as_list(spec.get("unknowns"))):
        if isinstance(raw, dict):
            unknowns.append({"id": as_str(raw.get("id") or "u%d" % (i + 1)),
                             "text": as_str(raw.get("text") or raw.get("label")),
                             "reason": as_str(raw.get("reason") or "")})
        else:
            unknowns.append({"id": "u%d" % (i + 1), "text": as_str(raw), "reason": ""})

    spec["entities"], spec["connections"] = entities, connections
    spec["steps"], spec["stages"] = steps, stages
    spec["unknowns"] = unknowns
    spec["legend"] = _legend(spec)
    spec["style"] = _style(spec.get("style") or {})
    spec["insets"] = normalize_insets(spec)
    return spec, issues


def _medium_from_text(text):
    t = as_str(text)
    if not t:
        return None
    table = {
        "liquid": ("液", "溶液", "料液", "母液", "洗液"),
        "gas": ("气", "氮", "空气", "尾气", "氢"),
        "steam": ("蒸汽", "过热", "水蒸气"),
        "water": ("冷却水", "循环水", "冷水"),
        "energy": ("加热", "冷却", "供热", "换热", "热量", "电能"),
        "signal": ("信号", "控制", "反馈", "数据", "通信"),
        "solid": ("固体", "粉末", "颗粒", "晶体", "物料"),
        "waste": ("废", "排放", "尾气", "残液"),
        "vacuum": ("真空", "抽真空"),
    }
    for medium, keys in table.items():
        if any(k in t for k in keys):
            return medium
    return None


def _style(raw):
    style = {
        "font_family": as_str(raw.get("font_family") or ""),
        "font_extra": [as_str(x) for x in as_list(raw.get("font_extra")) if as_str(x)],
        "grid": bool(raw.get("grid", False)),
        "frame": bool(raw.get("frame", True)),
        "rounded": int(raw.get("rounded", 8) or 8),
        "line_width": float(raw.get("line_width", 2.0) or 2.0),
        "arrow_size": float(raw.get("arrow_size", 11) or 11),
        "palette": as_str(raw.get("palette") or "journal"),
        "accent": as_str(raw.get("accent") or "#1f3b57"),
        "labels_on_edges": bool(raw.get("labels_on_edges", True)),
        "step_badges": bool(raw.get("step_badges", True)),
        "numbering": as_str(raw.get("numbering") or "arabic"),
        "title_align": as_str(raw.get("title_align") or "left"),
    }
    return style


def _legend(spec):
    """Derive legend entries from what the figure actually uses, then merge explicit ones."""
    explicit = {}
    for raw in as_list(spec.get("legend")):
        if isinstance(raw, dict):
            key = as_str(raw.get("category") or raw.get("key") or raw.get("id"))
            explicit[key] = dict(raw)
        else:
            explicit[as_str(raw)] = {"category": as_str(raw)}

    used = []
    media = []
    for c in spec["connections"]:
        if c["medium"] not in media:
            media.append(c["medium"])
    for m in media:
        used.append(("medium:" + m, {
            "category": "medium:" + m,
            "label": as_str(explicit.get("medium:" + m, {}).get("label") or medium_style(m)["label_zh"]),
            "encoding": {"type": "line", "color": medium_style(m)["color"],
                         "dash": medium_style(m)["dash"] or None},
        }))
    if spec.get("diagram_type") in ("process", "route") and "sequence" not in media:
        used.append(("medium:sequence", {
            "category": "medium:sequence",
            "label": as_str(explicit.get("medium:sequence", {}).get("label") or "流程顺序"),
            "encoding": {"type": "line", "color": medium_style("sequence")["color"],
                         "dash": None},
        }))
    effects = []
    for c in spec["connections"]:
        eff = c.get("effect")
        if eff and eff not in effects:
            effects.append(eff)
    for eff in effects:
        key = "effect:" + eff
        if key in explicit:
            label = as_str(explicit[key].get("label") or EFFECTS.get(eff, (eff,))[0])
        else:
            label = EFFECTS.get(eff, (eff,))[0]
        used.append((key, {"category": key, "label": label,
                           "encoding": {"type": "marker", "marker": EFFECTS.get(eff, (eff, "arrow"))[1]}}))
    kinds = []
    for e in spec["entities"]:
        if e["kind"] not in kinds and e["kind"] not in ("stage",):
            kinds.append(e["kind"])
    for k in kinds:
        key = "kind:" + k
        ks = kind_style(k)
        used.append((key, {
            "category": key,
            "label": as_str(explicit.get(key, {}).get("label") or KIND_LABEL.get(k, k)),
            "encoding": {"type": "shape", "shape": ks["shape"],
                         "fill": ks["fill"], "stroke": ks["stroke"]},
        }))

    extra = []
    for key, val in explicit.items():
        if key in [u[0] for u in used] or not key:
            continue
        entry = dict(val)
        entry.setdefault("category", key)
        entry.setdefault("label", key)
        entry.setdefault("encoding", {})
        entry["_declared_only"] = True
        extra.append((key, entry))

    entries = [v for _, v in used] + [v for _, v in extra]
    for entry in entries:
        entry.setdefault("unused", False)
    if spec.get("canvas", {}).get("show_legend") is False:
        return []
    return entries


KIND_LABEL = {
    "unit": "装置单元", "device": "设备", "instrument": "仪表",
    "material": "物料/储罐", "stream": "物流", "step": "操作步骤",
    "decision": "判断/分支", "terminal": "起止", "stage": "阶段",
    "note": "说明", "sink": "排放/收集", "group": "分组",
    "protein": "蛋白", "gene": "基因", "complex": "复合物", "cell": "细胞",
    "organelle": "细胞器", "metabolite": "代谢物", "process": "过程",
    "pathway": "通路", "reaction": "反应", "tissue": "组织", "species": "物种",
}


def normalize_insets(spec):
    out = []
    for i, raw in enumerate(as_list(spec.get("insets") or spec.get("details"))):
        if not isinstance(raw, dict):
            continue
        out.append({
            "id": as_str(raw.get("id") or "inset%d" % (i + 1)),
            "title": as_str(raw.get("title") or raw.get("label") or "局部放大"),
            "entities": [as_str(x) for x in as_list(raw.get("entities") or raw.get("ids"))],
            "connections": [as_str(x) for x in as_list(raw.get("connections"))],
            "scale": float(raw.get("scale", 1.6) or 1.6),
            "bounds": raw.get("bounds"),
            "evidence": _norm_evidence(raw.get("evidence")),
        })
    return out


def entity_index(spec):
    return {e["id"]: e for e in spec["entities"]}


def connection_endpoints(spec, conn):
    idx = entity_index(spec)
    return idx.get(conn.get("source")), idx.get(conn.get("target"))


def pick_port(entity, side, medium=None, preferred=None):
    """Choose the port on `side` that best matches the medium, else create a hint."""
    ports = entity.get("ports") or []
    if preferred:
        for p in ports:
            if p["id"] == preferred:
                return p
    same = [p for p in ports if p["side"] == side]
    for p in same:
        if medium and p.get("medium") == medium:
            return p
    if same:
        return same[len(same) // 2]
    return {"id": "%s_%s" % (side[0], side), "side": side, "medium": medium, "label": "", "at": None}


def legend_signature(spec):
    return [(e.get("category"), e.get("label"), tuple(sorted((e.get("encoding") or {}).items()))) for e in spec.get("legend", [])]


def used_media(spec):
    return [m for m in dict.fromkeys(c["medium"] for c in spec["connections"])]


def text_fields(spec):
    """Every string that will be rendered (for glyph-coverage checks)."""
    out = [spec.get("title", ""), spec.get("subtitle", "")]
    for e in spec["entities"]:
        out.append(e["label"])
        out.extend(p["text"] for p in e["params"])
    for c in spec["connections"]:
        out.extend([c["label"], c["verb"], c["condition"]])
    for s in spec["steps"]:
        out.append(s["label"])
    for st in spec["stages"]:
        out.extend([st["label"], st["goal"], st["milestone"]] + st["methods"] + st["inputs"] + st["outputs"])
    for lg in spec["legend"]:
        out.append(as_str(lg.get("label")))
    return [t for t in out if t]
