"""Result assembly: result.json, source map, manifest, checks and a readme.

`result.json` is the machine-readable answer for a case: it echoes the case's
output_contract, lists every entity / connection / step / stage with its
evidence, records the export facts and the check tally, and states limits
instead of hiding them.
"""

import csv
import os
import platform
import sys
import time

from . import __version__
from .util import as_list, as_str, write_json, write_text


def _contract(case):
    if not isinstance(case, dict):
        return {}
    for key in ("output_contract", "outputs", "deliverables", "required_outputs"):
        if key in case and case[key]:
            raw = case[key]
            if isinstance(raw, dict):
                return {as_str(k): as_str(v) for k, v in raw.items()}
            out = {}
            for item in as_list(raw):
                if isinstance(item, dict):
                    name = as_str(item.get("name") or item.get("id") or item.get("file")
                                  or item.get("path") or item.get("kind"))
                    desc = as_str(item.get("description") or item.get("format")
                                  or item.get("type") or "")
                    if name:
                        out[name] = desc
                else:
                    out[as_str(item)] = ""
            return out
    return {}


def _contract_value(field, files):
    low = field.lower()
    table = [
        (("result",), "result.json"),
        (("svg", "editable", "source file", "vector"), "figure.svg"),
        (("pdf",), "figure.pdf"),
        (("png", "preview", "raster", "image"), "figure.png"),
        (("spec",), "spec.json"),
        (("source_map", "provenance", "mapping", "source map"), "source_map.csv"),
        (("check",), "figure_checks.json"),
        (("manifest",), "figure_manifest.json"),
        (("caption",), "caption.txt"),
        (("readme", "report", "explanation"), "README_FIGURE.md"),
    ]
    for keys, name in table:
        if any(k in low for k in keys) and name in files:
            return name
    return None


def source_rows(spec):
    rows = []
    for e in spec["entities"]:
        rows.append({"element_id": "ent-" + e["id"], "type": "entity",
                     "label": e["label"], "kind": e["kind"],
                     "sources": ",".join(e["evidence"]),
                     "locators": "; ".join(_locator(spec, r) for r in e["evidence"])})
        for i, p in enumerate(e.get("params") or []):
            rows.append({"element_id": "prm-%s-%d" % (e["id"], i + 1), "type": "parameter",
                         "label": p.get("text", ""), "kind": "value",
                         "sources": ",".join(p.get("evidence") or e["evidence"]),
                         "locators": "; ".join(_locator(spec, r) for r in (p.get("evidence") or e["evidence"]))})
    for c in spec["connections"]:
        rows.append({"element_id": "rel-" + c["id"], "type": "connection",
                     "label": "%s -> %s (%s)" % (c["source"], c["target"], c.get("verb") or c["medium"]),
                     "kind": c["medium"], "sources": ",".join(c["evidence"]),
                     "locators": "; ".join(_locator(spec, r) for r in c["evidence"])})
    for s in spec["steps"]:
        rows.append({"element_id": "step-" + s["id"], "type": "step",
                     "label": "%d. %s" % (s["order"], s["label"]), "kind": s["kind"],
                     "sources": ",".join(s["evidence"]),
                     "locators": "; ".join(_locator(spec, r) for r in s["evidence"])})
    for s in spec["stages"]:
        rows.append({"element_id": "stage-" + s["id"], "type": "stage",
                     "label": "%s %s" % (s["id"], s["label"]), "kind": "stage",
                     "sources": ",".join(s["evidence"]),
                     "locators": "; ".join(_locator(spec, r) for r in s["evidence"])})
    return rows


def _locator(spec, ref):
    src = (spec.get("sources") or {}).get(ref) or {}
    loc = as_str(src.get("locator"))
    name = as_str(src.get("ref"))
    return ("%s %s" % (name, loc)).strip()


def build(spec, lay, ops, manifest, checks, case=None, files=None, status=None,
          limits=None, change_log=None, runtime=None):
    files = files or []
    contract = _contract(case or {})
    filled = {}
    unfilled = []
    for field in contract:
        val = _contract_value(field, set(files))
        filled[field] = val
        if val is None:
            unfilled.append(field)
    if unfilled:
        limits = list(limits or []) + [
            "output_contract field(s) with no matching artifact: " + ", ".join(unfilled)]

    counts = checks.get("counts", {})
    if status is None:
        if not files:
            status = "failed"
        elif counts.get("error"):
            status = "partial"
        elif counts.get("warn"):
            status = "success"
        else:
            status = "success"

    result = {
        "case_id": spec.get("case_id") or (case or {}).get("case_id") or "",
        "status": status,
        "diagram_type": spec["diagram_type"],
        "title": spec.get("title", ""),
        "skill": {"name": "setup-route-figure", "version": __version__},
        "outputs": {
            "svg": manifest.get("svg", {}).get("path"),
            "pdf": manifest.get("pdf", {}).get("path"),
            "png": manifest.get("png", {}).get("path"),
            "spec": "spec.json",
            "source_map": "source_map.csv",
            "checks": "figure_checks.json",
            "manifest": "figure_manifest.json",
            "readme": "README_FIGURE.md",
            "caption": "caption.txt",
        },
        "output_contract": {
            "requested": contract,
            "filled": filled,
            "unfilled": unfilled,
        },
        "elements": {
            "entities": [{"id": e["id"], "label": e["label"], "kind": e["kind"],
                          "shape": e["shape"], "stage": e.get("stage"),
                          "params": [p.get("text") for p in e.get("params") or []],
                          "evidence": e["evidence"]} for e in spec["entities"]],
            "connections": [{"id": c["id"], "source": c["source"], "target": c["target"],
                             "medium": c["medium"], "verb": c.get("verb"),
                             "label": c.get("label"), "evidence": c["evidence"]}
                            for c in spec["connections"]],
            "steps": [{"id": s["id"], "order": s["order"], "label": s["label"],
                       "kind": s["kind"], "condition": s.get("condition"),
                       "evidence": s["evidence"]} for s in spec["steps"]],
            "stages": [{"id": s["id"], "order": s["order"], "label": s["label"],
                        "goal": s.get("goal"), "milestone": s.get("milestone"),
                        "depends_on": s.get("depends_on"), "evidence": s["evidence"]}
                       for s in spec["stages"]],
        },
        "encoding": {
            "legend": [{"category": e.get("category"), "label": e.get("label"),
                        "encoding": e.get("encoding")} for e in spec.get("legend") or []],
            "canvas": {k: v for k, v in lay["canvas"].items() if k != "dpi"},
            "dpi": lay["canvas"].get("dpi"),
        },
        "export": {
            "pdf": {k: v for k, v in (manifest.get("pdf") or {}).items()
                    if k in ("backend", "page_mm", "page_pt", "font_files", "embedded_fonts",
                             "text_layer", "text_chars", "bytes", "sha256", "attempts")},
            "png": {k: v for k, v in (manifest.get("png") or {}).items()
                    if k in ("backend", "pixel", "dpi", "bytes", "attempts")},
            "svg": {k: v for k, v in (manifest.get("svg") or {}).items()
                    if k in ("bytes", "sha256", "primitives", "layers", "with_evidence",
                             "text_primitives")},
        },
        "evidence": {
            "sources": spec.get("sources") or {},
            "map": source_rows(spec),
            "coverage": _coverage(spec),
        },
        "checks": {"ok": checks.get("ok"), "counts": counts,
                   "errors": [i for i in checks.get("items", []) if i["severity"] == "error"],
                   "warnings": [i for i in checks.get("items", []) if i["severity"] == "warn"]},
        "uncertainty": {"unknowns": spec.get("unknowns") or [], "limits": limits or []},
        "change_log": change_log or [],
        "runtime": runtime or {},
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    return result


def _coverage(spec):
    total = len(spec["entities"]) + len(spec["connections"]) + len(spec["steps"]) + len(spec["stages"])
    if not total:
        return {"elements": 0, "with_evidence": 0, "ratio": None}
    with_ev = sum(1 for e in spec["entities"] if e["evidence"]) + \
        sum(1 for c in spec["connections"] if c["evidence"]) + \
        sum(1 for s in spec["steps"] if s["evidence"]) + \
        sum(1 for s in spec["stages"] if s["evidence"])
    return {"elements": total, "with_evidence": with_ev,
            "ratio": round(with_ev / float(total), 3)}


def write_outputs(result, spec, checks, manifest, outdir, caption=None):
    os.makedirs(outdir, exist_ok=True)
    files = []
    write_json(os.path.join(outdir, "result.json"), result)
    files.append("result.json")
    write_json(os.path.join(outdir, "figure_checks.json"), checks)
    files.append("figure_checks.json")
    write_json(os.path.join(outdir, "figure_manifest.json"), manifest)
    files.append("figure_manifest.json")
    write_json(os.path.join(outdir, "spec.json"), spec)
    files.append("spec.json")

    rows = source_rows(spec)
    csv_path = os.path.join(outdir, "source_map.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["element_id", "type", "label", "kind",
                                                "sources", "locators"])
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    files.append("source_map.csv")
    write_json(os.path.join(outdir, "source_map.json"),
               {"rows": rows, "sources": spec.get("sources") or {}})
    files.append("source_map.json")

    write_text(os.path.join(outdir, "caption.txt"), caption or default_caption(spec))
    files.append("caption.txt")
    write_text(os.path.join(outdir, "README_FIGURE.md"), readme(result, spec, checks, manifest))
    files.append("README_FIGURE.md")
    return files


def default_caption(spec):
    kind = spec["diagram_type"]
    n_ent = len(spec["entities"])
    n_con = len(spec["connections"])
    n_step = len(spec["steps"])
    n_stage = len(spec["stages"])
    if kind == "route":
        body = "技术路线图包含 %d 个阶段" % n_stage
    elif kind == "process":
        body = "工艺流程图包含 %d 个编号步骤" % n_step
    else:
        body = "装置流程示意图包含 %d 个单元与 %d 条连接" % (n_ent, n_con)
    unk = len(spec.get("unknowns") or [])
    tail = "；%d 处材料未说明的关系在图中以虚线/问号标出。" % unk if unk else "。"
    return "%s。%s%s" % (spec.get("title", ""), body, tail)


def readme(result, spec, checks, manifest):
    lines = ["# %s" % (spec.get("title") or "Figure"),
             "",
             "- 案例：`%s`" % (result.get("case_id") or "-"),
             "- 图型：%s" % spec["diagram_type"],
             "- 状态：**%s**" % result.get("status"),
             "- 生成时间：%s" % result.get("generated_at"),
             "",
             "## 图面内容",
             ""]
    if spec["entities"]:
        lines.append("| 元素 | 类型 | 标签 | 来源 |")
        lines.append("|---|---|---|---|")
        for e in spec["entities"]:
            lines.append("| `%s` | %s | %s | %s |" % (e["id"], e["kind"], e["label"],
                                                     ", ".join(e["evidence"]) or "-"))
    if spec["steps"]:
        lines.append("")
        lines.append("| 编号 | 步骤 | 来源 |")
        lines.append("|---|---|---|")
        for s in spec["steps"]:
            lines.append("| %d | %s | %s |" % (s["order"], s["label"],
                                               ", ".join(s["evidence"]) or "-"))
    if spec["stages"]:
        lines.append("")
        lines.append("| 阶段 | 目标 | 里程碑 | 来源 |")
        lines.append("|---|---|---|---|")
        for s in spec["stages"]:
            lines.append("| %s %s | %s | %s | %s |" % (s["id"], s["label"], s.get("goal") or "-",
                                                       s.get("milestone") or "-",
                                                       ", ".join(s["evidence"]) or "-"))
    if spec["connections"]:
        lines.append("")
        lines.append("| 连接 | 起点 → 终点 | 介质/语义 | 标注 | 来源 |")
        lines.append("|---|---|---|---|---|")
        for c in spec["connections"]:
            lines.append("| `%s` | %s → %s | %s | %s | %s |"
                         % (c["id"], c["source"], c["target"],
                            c.get("verb") or c["medium"], c.get("label") or "-",
                            ", ".join(c["evidence"]) or "-"))

    counts = checks.get("counts", {})
    lines += ["", "## 校验", "",
              "错误 %d 项，警告 %d 项，通过 %d 项。完整清单见 `figure_checks.json`。"
              % (counts.get("error", 0), counts.get("warn", 0), counts.get("pass", 0)), ""]
    errs = [i for i in checks.get("items", []) if i["severity"] == "error"]
    if errs:
        lines.append("未通过项：")
        for e in errs[:12]:
            lines.append("- `%s` %s" % (e["id"], e["message"]))
        lines.append("")
    pdf = manifest.get("pdf") or {}
    png = manifest.get("png") or {}
    lines += ["## 导出检查", "",
              "- SVG：%s 个图元，图层 %s" % (manifest.get("svg", {}).get("primitives", "?"),
                                           ", ".join(sorted(manifest.get("svg", {}).get("layers", {})))),
              "- PDF：%s；页面 %s mm；嵌入字体 %s 个（%s）；文本层 %s"
              % (pdf.get("backend") or "未生成", pdf.get("page_mm"),
                 pdf.get("font_files", 0), ", ".join(pdf.get("embedded_fonts", [])[:3]) or "-",
                 pdf.get("text_chars", 0)),
              "- PNG：%s；%s px；%s dpi" % (png.get("backend") or "未生成",
                                          png.get("pixel"), png.get("dpi") or "未标注"),
              ""]
    if result.get("uncertainty", {}).get("unknowns"):
        lines.append("## 材料未说明之处")
        lines.append("")
        for u in result["uncertainty"]["unknowns"]:
            lines.append("- `%s` %s（%s）" % (u.get("id"), u.get("text"), u.get("reason") or "未给出理由"))
        lines.append("")
    if result.get("uncertainty", {}).get("limits"):
        lines.append("## 限制")
        lines.append("")
        for l in result["uncertainty"]["limits"]:
            lines.append("- %s" % l)
        lines.append("")
    lines += ["## 复现", "",
              "```bash",
              "python3 scripts/routefig.py all --case /input/case.json \\",
              "  --spec spec.json --out <output-dir>",
              "```",
              "",
              "同一 `spec.json` + 同一脚本版本应给出同一张图（SVG 的 SHA256 记录在 "
              "`figure_manifest.json`）。"]
    return "\n".join(lines) + "\n"


def runtime_info():
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "skill_version": __version__}
