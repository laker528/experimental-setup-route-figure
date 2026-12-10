"""Draft extraction: material -> candidate entities, connections, steps, stages.

This is a *draft*.  It proposes only what the text literally supports (a unit
name, a code, a numbered step, a flow verb between two named units) and marks
every proposal with the evidence id it came from.  Anything it cannot decide
stays out of the draft and appears in `gaps`, which is where the agent has to
read the material and decide.
"""

import json
import os
import re

from .util import as_str

_UNITS = ("反应釜", "反应器", "冷凝器", "换热器", "预热器", "储罐", "缓冲罐", "储液罐",
          "吸收塔", "精馏塔", "层析柱", "色谱柱", "柱", "泵", "阀门", "阀", "塔",
          "过滤器", "离心机", "干燥器", "烘箱", "马弗炉", "气瓶", "钢瓶", "收集瓶",
          "烧瓶", "流量计", "热电偶", "压力表", "传感器", "混合器", "分离器", "萃取器",
          "罐", "瓶", "槽", "釜", "炉")

_SHAPE = {
    "反应釜": "tank", "反应器": "column", "冷凝器": "hx", "换热器": "hx",
    "预热器": "hx", "储罐": "tank", "缓冲罐": "tank", "储液罐": "tank",
    "吸收塔": "column", "精馏塔": "column", "层析柱": "column", "色谱柱": "column",
    "柱": "column", "泵": "pump", "阀门": "valve", "阀": "valve", "塔": "column",
    "过滤器": "filter", "离心机": "centrifuge", "干燥器": "box", "烘箱": "furnace",
    "马弗炉": "furnace", "气瓶": "cylinder", "钢瓶": "cylinder",
    "收集瓶": "flask", "烧瓶": "flask", "流量计": "sensor", "热电偶": "sensor",
    "压力表": "sensor", "传感器": "sensor", "混合器": "box", "分离器": "tank",
    "萃取器": "tank", "罐": "tank", "瓶": "flask", "槽": "tank", "釜": "tank",
    "炉": "furnace", "机": "centrifuge", "表": "sensor", "计": "sensor",
}

_VERB_MEDIUM = [
    (("泵入", "泵送", "送入", "进料", "加料", "注入", "滴加", "输入"), "liquid"),
    (("通入", "吹扫", "载气", "进气", "通气"), "gas"),
    (("蒸汽", "汽化"), "steam"),
    (("冷却水", "循环水"), "water"),
    (("加热", "冷却", "换热", "供热"), "energy"),
    (("控制", "信号", "反馈", "监测"), "signal"),
    (("排出", "排放", "放空", "尾气", "废液"), "waste"),
    (("抽真空", "真空"), "vacuum"),
    (("采出", "流出", "收集", "冷凝", "转入", "转移", "返回", "循环", "回流", "输送"), "liquid"),
    (("卸料", "出料", "固体", "粉末"), "solid"),
]

_STEP_RE = re.compile(
    r"^\s*(?:\(?(\d{1,2})[\)\.、]|步骤\s*(\d+)|Step\s*(\d+)|第\s*([一二三四五六七八九十\d]+)\s*步)"
    r"[\s:：、\.]*(.+)$")
_STAGE_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:阶段\s*[一二三四五六七八九十\d]+|Phase\s*[IVX\d]+|"
    r"(?:研究内容|任务|课题)\s*[一二三四五六七八九十\d]+|WP\s*\d+)\s*[:：、\.]?\s*(.*)$")
_UNIT_RE = re.compile(
    r"((?:[\u4e00-\u9fff]{0,10})(?:%s))" % "|".join(sorted(_UNITS, key=len, reverse=True)))
_CODE_RE = re.compile(r"\b([A-Z]{1,3})\s*[-–]?\s*(\d{1,3})\b")
_NUM_UNIT_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*(°C|℃|K|MPa|kPa|bar|mL/min|mL·min-1|L/min|L/h|h|min|s|g|mg|kg|"
    r"mL|L|%|mmol/g|mol/L|rpm|Pa|W|kW|GJ/t)")


def _load_lexicon():
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(here, "assets", "lexicon.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:                              # noqa: BLE001
        return {}


def _sentences(text):
    text = re.sub(r"[ \t]+", " ", text)
    parts = re.split(r"(?<=[。；;！!？?\n])", text)
    return [p.strip() for p in parts if len(p.strip()) > 6]


def _medium_for(verb, sentence):
    for keys, medium in _VERB_MEDIUM:
        if any(k in verb for k in keys):
            return medium
    return "unknown"


def draft(case, inv, sources):
    """Return (spec_draft, report)."""
    gaps, notes = [], []
    corpus = []
    for key, src in sources.items():
        text = src.get("text") or ""
        if text:
            corpus.append((key, src, text))
    for rel, info in (inv.get("pdf_sources") or {}).items():
        for page in info.get("text", []):
            corpus.append((info["source"], {"ref": rel, "locator": "p.%d" % page["page"]},
                           page["text"]))
    for rel, info in (inv.get("table_sources") or {}).items():
        header = info.get("header") or []
        corpus.append((info["source"], {"ref": rel, "locator": "header"},
                       " ".join(as_str(h) for h in header)))

    full = "\n".join(t for _, _, t in corpus)
    if not full.strip():
        return None, {"gaps": ["材料中没有可解析文本：请直接阅读 PDF/图像并在 spec 中手写实体"],
                      "notes": ["no text"], "found": {}}

    # ---- steps
    steps = []
    seen_steps = set()
    structured = None
    if isinstance(case, dict):
        for key in ("steps", "procedure", "protocol"):
            if isinstance(case.get(key), list) and case[key]:
                structured = case[key]
                structured_key = key
                break
    if structured:
        for i, raw in enumerate(structured):
            if isinstance(raw, dict):
                label = as_str(raw.get("label") or raw.get("text") or raw.get("step") or raw.get("name"))
                cond = as_str(raw.get("condition") or "")
            else:
                label, cond = as_str(raw), ""
            if not label:
                continue
            steps.append({"order": i + 1, "label": label, "condition": cond,
                          "evidence": [_case_evidence(sources, structured_key)]})
    else:
        for key, src, text in corpus:
            for line in text.splitlines():
                m = _STEP_RE.match(line)
                if not m:
                    continue
                label = (m.group(5) or "").strip(" :：.")
                if len(label) < 4 or label in seen_steps:
                    continue
                seen_steps.add(label)
                steps.append({"order": int(m.group(1) or m.group(2) or m.group(3) or len(steps) + 1),
                              "label": label, "evidence": [key]})
    steps = steps[:40]
    for i, s in enumerate(steps, start=1):
        s["order"] = i

    # ---- entities (structured unit list first, then occurrences grouped by code)
    occ = []
    structured_units = None
    if isinstance(case, dict):
        for key in ("units", "equipment", "devices", "components", "apparatus"):
            if isinstance(case.get(key), list) and case[key]:
                structured_units = (key, case[key])
                break
    if structured_units:
        key, rows = structured_units
        ev = _case_evidence(sources, key)
        for i, raw in enumerate(rows):
            if not isinstance(raw, dict):
                name = as_str(raw)
                code = ""
            else:
                code = as_str(raw.get("code") or raw.get("tag") or raw.get("id") or "")
                name = as_str(raw.get("name") or raw.get("label") or raw.get("unit")
                              or raw.get("type") or code)
            base = next((u for u in sorted(_UNITS, key=len, reverse=True) if name.endswith(u)), "")
            if not code and not name:
                continue
            label = ("%s %s" % (code, name)).strip()
            shape = _SHAPE.get(base, "box")
            kind = "instrument" if base in ("流量计", "热电偶", "压力表", "传感器") else "unit"
            params = []
            if isinstance(raw, dict):
                for pk, pv in raw.items():
                    if pk in ("code", "tag", "id", "name", "label", "unit", "type"):
                        continue
                    if isinstance(pv, (int, float)):
                        unit, pname = _split_unit_key(pk)
                        params.append({"name": pname, "value": as_str(pv),
                                       "unit": unit,
                                       "text": ("%s %s" % (as_str(pv), unit)).strip(),
                                       "evidence": [ev]})
            occ.append({"code": code, "name": name or code, "base": base, "key": ev,
                        "pos": i, "label": label, "shape": shape, "kind": kind,
                        "params": params, "structured": True})

    for key, src, text in corpus:
        for m in _UNIT_RE.finditer(text):
            raw = m.group(1)
            base = next((u for u in sorted(_UNITS, key=len, reverse=True) if raw.endswith(u)), "")
            if not base or len(raw) < 2:
                continue
            name = re.sub(r"^(?:由|和|与|经|从|向|至|的|将|把|及|或|在|于|为|对|其中)+", "", raw)
            if not name:
                name = base
            tail = text[m.end():m.end() + 8]
            code_m = re.match(r"\s*(?:[（(]?\s*([A-Z]{1,3}\s*[-–]?\s*\d{1,3})\s*[)）]?)", tail)
            code = code_m.group(1).replace(" ", "") if code_m else ""
            occ.append({"code": code, "name": name, "base": base, "key": key, "pos": m.start()})

    groups = {}
    order = []
    for item in occ:
        code, name = item["code"], item["name"]
        gkey = code or ("name:" + name)
        if code and code in groups:
            gkey = code
        if gkey not in groups:
            groups[gkey] = {"code": code, "name": name, "base": item["base"],
                            "evidence": [], "params": item.get("params") or [],
                            "structured": item.get("structured", False),
                            "label": item.get("label"), "shape": item.get("shape"),
                            "kind": item.get("kind")}
            order.append(gkey)
        g = groups[gkey]
        if len(name) > len(g["name"]) and not g.get("structured"):
            g["name"] = name
            g["base"] = item["base"]
        if item.get("params"):
            g["params"] = item["params"]
        if item["key"] not in g["evidence"]:
            g["evidence"].append(item["key"])

    # a bare-name group merges into the coded group with the same base name
    coded_bases = {groups[k]["base"]: k for k in groups if groups[k]["code"]}
    for k in list(groups):
        if k.startswith("name:") and groups[k]["base"] in coded_bases:
            target = groups[coded_bases[groups[k]["base"]]]
            for ev in groups[k]["evidence"]:
                if ev not in target["evidence"]:
                    target["evidence"].append(ev)
            groups.pop(k)
            order.remove(k)

    entities = []
    for gkey in order:
        if gkey not in groups:
            continue
        g = groups[gkey]
        name, code, base = g["name"], g["code"], g["base"]
        label = g.get("label") or ((code + " " + name) if code else name)
        shape = g.get("shape") or _SHAPE.get(base, "box")
        kind = g.get("kind") or ("instrument" if base in ("流量计", "热电偶", "压力表", "传感器", "表", "计") else "unit")
        eid = _eid(code or name, len(entities) + 1)
        ent = {"id": eid, "label": label, "kind": kind, "shape": shape,
               "code": code, "evidence": g["evidence"]}
        if g.get("params"):
            ent["params"] = g["params"]
        entities.append(ent)
    entities = entities[:40]
    by_label = {e["label"]: e for e in entities}
    by_id = {e["id"]: e for e in entities}

    # ---- connections: two units in one sentence plus a flow verb
    connections = []
    verb_words = sorted({k for keys, _ in _VERB_MEDIUM for k in keys}, key=len, reverse=True)
    verb_re = re.compile("|".join(verb_words))
    for key, src, text in corpus:
        for sent in _sentences(text):
            hits = []
            for e in entities:
                pos = -1
                if e["code"]:
                    pos = sent.find(e["code"])
                if pos < 0:
                    pos = sent.find(e["label"].split(" ")[-1])
                if pos >= 0:
                    hits.append((pos, e["id"]))
            if len(hits) < 2:
                continue
            hits.sort()
            seq = []
            for _, eid in hits:
                if eid not in seq:
                    seq.append(eid)
            if len(seq) < 2:
                continue
            verb_m = verb_re.search(sent)
            if not verb_m:
                continue
            medium = _medium_for(verb_m.group(0), sent)
            for a, b in zip(seq, seq[1:]):
                cid = "c%d" % (len(connections) + 1)
                connections.append({
                    "id": cid, "source": a, "target": b,
                    "medium": medium, "verb": verb_m.group(0), "evidence": [key],
                    "label": "", "_sentence": sent[:160]})
    uniq, sig = [], set()
    for c in connections:
        s = (c["source"], c["target"], c["medium"])
        if s in sig:
            continue
        sig.add(s)
        uniq.append(c)
    connections = uniq[:40]

    # ---- parameters: numbers within a short window of the entity mention
    for e in entities:
        found = []
        probe = e["label"]
        short = probe.split(" ")[-1]
        for key, src, text in corpus:
            for sent in _sentences(text):
                pos = -1
                if e["code"]:
                    pos = sent.find(e["code"])
                if pos < 0:
                    pos = sent.find(short)
                if pos < 0:
                    continue
                for m in _NUM_UNIT_RE.finditer(sent):
                    if m.start() < pos - 34 or m.start() > pos + len(short) + 30:
                        continue
                    value, unit = m.group(1), m.group(2)
                    item = {"name": "", "value": value, "unit": unit,
                            "text": "%s %s" % (value, unit), "evidence": [key]}
                    if item["text"] not in [f["text"] for f in found]:
                        found.append(item)
                if len(found) >= 3:
                    break
            if len(found) >= 3:
                break
        if found:
            e["params"] = found[:3]

    # ---- stages (structured list first, then headings)
    stages = []
    structured_phases = []
    if isinstance(case, dict):
        for key in ("phases", "stages", "research_plan", "workpackages"):
            if isinstance(case.get(key), list) and case[key]:
                structured_phases = (key, case[key])
                break
    if structured_phases:
        key, rows = structured_phases
        for i, raw in enumerate(rows):
            if isinstance(raw, dict):
                label = as_str(raw.get("label") or raw.get("name") or raw.get("title") or
                               raw.get("phase") or "阶段 %d" % (i + 1))
                stages.append({
                    "id": as_str(raw.get("id") or "P%d" % (i + 1)), "order": i + 1,
                    "label": label,
                    "goal": as_str(raw.get("goal") or raw.get("objective") or raw.get("aim")),
                    "methods": [as_str(m) for m in raw.get("methods") or []],
                    "inputs": [as_str(m) for m in raw.get("inputs") or []],
                    "outputs": [as_str(m) for m in raw.get("outputs") or []],
                    "milestone": as_str(raw.get("milestone") or ""),
                    "depends_on": [as_str(d) for d in raw.get("depends_on") or []],
                    "evidence": [_case_evidence(sources, key)]})
    else:
        for key, src, text in corpus:
            lines = text.splitlines()
            for i, line in enumerate(lines):
                m = _STAGE_RE.match(line)
                if not m:
                    continue
                title = (m.group(1) or line).strip(" :：")
                body = " ".join(l.strip() for l in lines[i + 1:i + 4] if l.strip())
                stages.append({"id": "P%d" % (len(stages) + 1), "order": len(stages) + 1,
                               "label": title[:40] or "阶段 %d" % (len(stages) + 1),
                               "goal": body[:160], "methods": [], "inputs": [], "outputs": [],
                               "milestone": "", "evidence": [key]})
    stages = stages[:8]

    # ---- kind of figure
    if len(entities) >= 3 and len(connections) >= 2:
        dtype = "apparatus"
    elif len(stages) >= 2:
        dtype = "route"
    elif len(steps) >= 3:
        dtype = "process"
    elif len(entities) >= 3:
        dtype = "apparatus"
    else:
        dtype = "process" if steps else "apparatus"

    used_sources = {}
    for item in entities + connections + steps + stages:
        for r in item.get("evidence") or []:
            if r in sources:
                used_sources[r] = sources[r]
    if not used_sources and sources:
        used_sources = dict(list(sources.items())[:4])
        notes.append("no element could be tied to a source; first sources kept for review")

    title = ""
    if isinstance(case, dict):
        title = as_str(case.get("title") or case.get("name") or case.get("topic"))
    if not title:
        title = _guess_title(full) or "实验装置与技术路线图"

    spec = {
        "case_id": as_str((case or {}).get("case_id") or (case or {}).get("id") or ""),
        "title": title,
        "subtitle": "",
        "diagram_type": dtype,
        "sources": {k: {"kind": v.get("kind"), "ref": v.get("ref"), "locator": v.get("locator")}
                    for k, v in used_sources.items()},
        "entities": [{k: v for k, v in e.items() if not k.startswith("_")} for e in entities],
        "connections": [{k: v for k, v in c.items() if not k.startswith("_")} for c in connections],
        "steps": steps,
        "stages": stages,
        "legend": [],
        "unknowns": [],
    }

    # ---- gaps
    if not entities and dtype != "route":
        gaps.append("未识别到装置/单元名称：请阅读材料后手工填写 entities")
    if entities and not connections:
        gaps.append("识别到单元但未识别到明确的流向句：连接需人工判定（勿凭顺序臆造）")
    if dtype == "process" and not steps:
        gaps.append("未识别到编号步骤：请按材料顺序补 steps，并保持编号连续")
    if dtype == "route" and len(stages) < 2:
        gaps.append("阶段划分不足：请按材料目标/里程碑补 stages")
    no_ev = [e["id"] for e in entities if not e.get("evidence")]
    if no_ev:
        gaps.append("以下实体没有来源：%s" % ", ".join(no_ev))
    weak = [c["id"] for c in connections if c.get("medium") == "unknown"]
    if weak:
        gaps.append("以下连接的介质未能判定：%s（保留为 unknown，需人工确认）" % ", ".join(weak))

    report = {
        "diagram_type": dtype,
        "found": {"entities": len(entities), "connections": len(connections),
                  "steps": len(steps), "stages": len(stages)},
        "gaps": gaps,
        "notes": notes,
        "candidate_connections": [{"sentence": c.get("_sentence"), "source": c["source"],
                                   "target": c["target"], "verb": c["verb"]}
                                  for c in connections[:8]],
    }
    return spec, report


def _eid(base, n):
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", as_str(base))
    if not s:
        s = "E%d" % n
    if s[0].isdigit():
        s = "E" + s
    return s[:12]


def _case_evidence(sources, key):
    for sk, src in sources.items():
        if as_str(src.get("ref", "")).endswith("case.json:%s" % key) or key in as_str(src.get("ref")):
            return sk
    return next(iter(sources), "S1")


_UNIT_SUFFIX = {
    "L": "L", "mL": "mL", "g": "g", "kg": "kg", "C": "°C", "K": "K", "MPa": "MPa",
    "kPa": "kPa", "bar": "bar", "h": "h", "min": "min", "s": "s", "mL_min": "mL/min",
    "rpm": "rpm", "pct": "%", "V": "V", "W": "W", "kW": "kW", "m2_g": "m²/g",
}


def _unit_of(suffix):
    return _UNIT_SUFFIX.get(suffix, suffix.replace("_", " "))


def _split_unit_key(key):
    """`flow_mL_min` -> ("mL/min", "flow"); unknown suffixes stay in the name."""
    for token in sorted(_UNIT_SUFFIX, key=len, reverse=True):
        tail = "_" + token
        if key.endswith(tail):
            return _UNIT_SUFFIX[token], key[:-len(tail)]
    return "", key


def _guess_title(text):
    for line in text.splitlines():
        line = line.strip(" #*")
        if 6 <= len(line) <= 40 and not line.endswith("。"):
            return line
    return ""
