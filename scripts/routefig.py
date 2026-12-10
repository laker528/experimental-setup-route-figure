#!/usr/bin/env python3
"""routefig - build an apparatus / process / technical-route figure from material.

Commands
  ingest     inventory the case directory and build the evidence registry
  init-spec  write a draft spec (heuristic, evidence-tagged) to review and edit
  plan       lay out a spec and report canvas size, boxes, edges and issues
  render     write SVG + PDF + PNG + manifest from a spec
  validate   run semantic, geometric and artifact checks, write figure_checks.json
  all        init/plan/render/validate/result in one pass
  outline    list editable element ids and text of an existing SVG
  edit       apply text/attribute changes to an SVG without moving geometry
  doctor     report which fonts and export backends this runtime has

Exit codes: 0 ok, 1 warnings only, 2 spec error.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from diagramlib import __version__, checks as checksmod, draw, edit as editmod  # noqa: E402
from diagramlib import export, extract, fonts, intake, layout, result as resultmod  # noqa: E402
from diagramlib import spec as specmod, svgio  # noqa: E402
from diagramlib.util import SpecError, log, read_json, write_json  # noqa: E402


def _case_path(args):
    if args.case:
        return args.case
    for cand in ("/input/case.json", os.path.join("input", "case.json"), "case.json"):
        if os.path.exists(cand):
            return cand
    return None


def _load_case(args):
    path = _case_path(args)
    if path and os.path.exists(path):
        try:
            return path, read_json(path)
        except SpecError as exc:
            log("case.json unreadable: %s" % exc)
            return path, {}
    if getattr(args, "require_case", False):
        raise SpecError("case.json not found (looked for /input/case.json, input/case.json "
                        "and case.json); pass --case PATH")
    return path, None


def _font(spec):
    sample = "".join(specmod.text_fields(spec))
    font = fonts.discover(sample=sample or None)
    if spec.get("style", {}).get("font_family"):
        font = dict(font)
        font["family"] = spec["style"]["font_family"]
    family = fonts.stack_for_svg(font, spec.get("style", {}).get("font_extra") or [])
    return font, family


def _parse_spec(args):
    spec, issues = specmod.normalize(read_json(args.spec))
    for it in issues:
        log("%s: %s" % (it["severity"], it["message"]))
    return spec


# ------------------------------------------------------------------ commands

def cmd_ingest(args):
    case_path, case = _load_case(args)
    inv, sources, notes = intake.inventory(case_path, case)
    os.makedirs(args.out, exist_ok=True)
    intake.write_inventory(inv, sources, args.out)
    summary = {"case": case_path, "sources": len(sources),
               "pdfs": len(inv["pdfs"]), "tables": len(inv["tables"]),
               "images": len(inv["images"]), "svgs": len(inv["svgs"]),
               "task_md": inv["task_md"], "notes": notes,
               "case_keys": inv["keys"]}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_init_spec(args):
    case_path, case = _load_case(args)
    inv, sources, notes = intake.inventory(case_path, case)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    spec, report = extract.draft(case or {}, inv, sources)
    if spec is None:
        print(json.dumps({"ok": False, "gaps": report.get("gaps")}, ensure_ascii=False, indent=2))
        return 2
    spec.setdefault("canvas", {})
    write_json(args.out, spec)
    write_json(os.path.join(os.path.dirname(os.path.abspath(args.out)), "extract_report.json"), report)
    print(json.dumps({"ok": True, "spec": args.out, "found": report["found"],
                      "diagram_type": report["diagram_type"],
                      "gaps": report["gaps"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_plan(args):
    spec = _parse_spec(args)
    font, family = _font(spec)
    lay = layout.build(spec, font=font, width_limit=spec["canvas"]["width_px"])
    lay["insets"] = layout.place_insets(spec, lay, spec["canvas"])
    issues = checksmod.semantic(spec, lay) + checksmod.geometric(spec, lay)
    errs = [i for i in issues if i["severity"] == "error"]
    summary = {
        "diagram_type": spec["diagram_type"],
        "entities": len(spec["entities"]),
        "connections": len(spec["connections"]),
        "steps": len(spec["steps"]),
        "stages": len(spec["stages"]),
        "credits": {"canvas_px": [round(lay["canvas"]["w"]), round(lay["canvas"]["h"])],
                    "scale": round(lay["canvas"]["scale"], 3),
                    "natural_px": [round(lay["canvas"]["natural_w"]),
                                   round(lay["canvas"]["natural_h"])]},
        "boxes": [{"id": n["id"], "box": [round(v, 1) for v in n["box"]]} for n in lay["nodes"]],
        "edges": len(lay["edges"]),
        "unknown_media": [c["id"] for c in spec["connections"] if c["medium"] == "unknown"],
        "errors": [i["message"] for i in errs],
        "warnings": [i["message"] for i in issues if i["severity"] == "warn"],
        "font": {"family": font.get("family"), "covers_cjk": font.get("covers_cjk")},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 2 if errs else 0


def _render(spec, args, make_png=True):
    font, family = _font(spec)
    lay = layout.build(spec, font=font, width_limit=spec["canvas"]["width_px"])
    lay["insets"] = layout.place_insets(spec, lay, spec["canvas"])
    ops = draw.build(spec, lay, family)
    # draw insets after the main scene so they sit on top
    ops += draw.draw_insets(lay, spec["canvas"], spec.get("style") or {}, family)
    manifest = export.export_all(ops, lay, spec, family, args.out, font=font,
                                 name=args.name, dpi=args.dpi, page_mm=args.page_mm,
                                 make_png=make_png)
    return lay, ops, manifest, font, family


def cmd_render(args):
    spec = _parse_spec(args)
    lay, ops, manifest, font, family = _render(spec, args)
    write_json(os.path.join(args.out, "spec.json"), spec)
    write_json(os.path.join(args.out, "figure_manifest.json"), manifest)
    print(json.dumps({"out": args.out, "svg": manifest["svg"]["path"],
                      "pdf": manifest["pdf"].get("path"),
                      "png": manifest["png"].get("path"),
                      "pdf_backend": manifest["pdf"].get("backend"),
                      "png_backend": manifest["png"].get("backend"),
                      "primitives": manifest["svg"]["primitives"],
                      "canvas_px": [round(lay["canvas"]["w"]), round(lay["canvas"]["h"])]},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args):
    spec = _parse_spec(args)
    font, family = _font(spec)
    lay = layout.build(spec, font=font, width_limit=spec["canvas"]["width_px"])
    lay["insets"] = layout.place_insets(spec, lay, spec["canvas"])
    ops = draw.build(spec, lay, family)
    ops += draw.draw_insets(lay, spec["canvas"], spec.get("style") or {}, family)
    svg_path = os.path.join(args.out, args.name + ".svg")
    pdf_path = os.path.join(args.out, args.name + ".pdf")
    png_path = os.path.join(args.out, args.name + ".png")
    manifest = {"svg": {"path": svg_path if os.path.exists(svg_path) else None},
                "pdf": {"path": pdf_path if os.path.exists(pdf_path) else None},
                "png": {"path": png_path if os.path.exists(png_path) else None}}
    if manifest["pdf"]["path"]:
        manifest["pdf"].update(export.pdf_facts(pdf_path))
        manifest["pdf"]["page_mm_requested"] = (round(lay["canvas"]["w"] /
                                                      spec["canvas"]["dpi"] * 25.4, 1))
        manifest["pdf"]["backend"] = "on-disk"
    if manifest["png"]["path"]:
        manifest["png"].update(export.png_facts(png_path))
    svg_text = open(svg_path, encoding="utf-8").read() if manifest["svg"]["path"] else ""
    report = checksmod.run(spec, lay, ops, manifest, svg_text, font)
    write_json(os.path.join(args.out, "figure_checks.json"), report)
    print(json.dumps({"ok": report["ok"], "counts": report["counts"],
                      "items": report["items"] if args.verbose else
                      [i for i in report["items"] if i["severity"] in ("error", "warn")]},
                     ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


def cmd_all(args):
    spec_path = args.spec
    case_path = _case_path(args)
    case = None
    if case_path and os.path.exists(case_path):
        try:
            case = read_json(case_path)
        except SpecError as exc:
            log("case.json unreadable: %s" % exc)
    if not spec_path and not case_path:
        raise SpecError("case.json not found (looked for /input/case.json, input/case.json "
                        "and case.json); pass --case PATH or --spec PATH")

    if not spec_path:
        inv, sources, notes = intake.inventory(case_path, case)
        draft, report = extract.draft(case or {}, inv, sources)
        if draft is None:
            print(json.dumps({"ok": False, "status": "failed",
                              "reason": "no material text", "gaps": report.get("gaps")},
                             ensure_ascii=False, indent=2))
            return 2
        os.makedirs(args.out, exist_ok=True)
        spec_path = os.path.join(args.out, "spec_draft.json")
        write_json(spec_path, draft)
        log("no --spec given: drafted %s (review it before trusting the figure)" % spec_path)
        args.spec = spec_path

    spec = _parse_spec(args)
    if case_path and not spec.get("case_id"):
        spec["case_id"] = str((case or {}).get("case_id") or (case or {}).get("id") or "")
    lay, ops, manifest, font, family = _render(spec, args)

    svg_text = open(manifest["svg"]["path"], encoding="utf-8").read()
    probes = [op["s"] for op in ops if op.get("op") == "text" and op.get("s")][:20]
    manifest["pdf"]["roundtrip"] = (export.text_roundtrip(manifest["pdf"]["path"], probes)
                                    if manifest["pdf"].get("path") else None)
    report = checksmod.run(spec, lay, ops, manifest, svg_text, font)
    files = resultmod.write_outputs(
        resultmod.build(spec, lay, ops, manifest, report, case=case,
                        files=["result.json", "figure.svg", "figure.pdf", "figure.png",
                               "spec.json", "source_map.csv", "figure_checks.json",
                               "figure_manifest.json", "README_FIGURE.md", "caption.txt"],
                        runtime=resultmod.runtime_info()),
        spec, report, manifest, args.out)
    write_json(os.path.join(args.out, "spec.json"), spec)
    res = read_json(os.path.join(args.out, "result.json"))
    print(json.dumps({"status": res["status"], "out": args.out,
                      "counts": report["counts"],
                      "pdf": manifest["pdf"].get("backend"),
                      "png": manifest["png"].get("backend"),
                      "errors": [i["message"] for i in report["items"] if i["severity"] == "error"]},
                     ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


def cmd_outline(args):
    items = editmod.outline(args.svg)
    print(json.dumps({"elements": items, "geometry_hash": editmod.geometry_hash(args.svg)},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_edit(args):
    changes = read_json(args.changes)
    if isinstance(changes, dict):
        changes = changes.get("changes") or []
    res = editmod.edit(args.svg, changes, args.out, dpi=args.dpi)
    write_json(os.path.join(args.out, "edit_report.json"), res)
    print(json.dumps({k: v for k, v in res.items() if k != "applied"},
                     ensure_ascii=False, indent=2))
    return 0 if res.get("geometry_preserved") else 1


def cmd_doctor(args):
    font = fonts.discover()
    info = {"version": __version__, "python": sys.version.split()[0],
            "font": {k: font.get(k) for k in ("family", "path", "covers_cjk",
                                              "coverage_source", "source")},
            "backends": {}}
    for mod in ("cairosvg", "fitz", "matplotlib", "fontTools", "openpyxl", "PIL"):
        try:
            __import__(mod)
            info["backends"][mod] = True
        except Exception:                          # noqa: BLE001
            info["backends"][mod] = False
    import shutil
    for cmd in ("rsvg-convert", "inkscape", "pdftotext", "pdftoppm"):
        info["backends"][cmd] = bool(shutil.which(cmd))
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


# ------------------------------------------------------------------ parser

def main(argv=None):
    parser = argparse.ArgumentParser(prog="routefig", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version="routefig " + __version__)
    sub = parser.add_subparsers(dest="cmd")

    def common(p, out_required=True):
        p.add_argument("--case", help="path to case.json (default: /input/case.json)")
        p.add_argument("--out", required=out_required, help="output directory")
        p.add_argument("--name", default="figure", help="output basename (default figure)")

    p = sub.add_parser("ingest"); common(p); p.set_defaults(func=cmd_ingest, require_case=True)
    p = sub.add_parser("init-spec")
    p.add_argument("--case", help="path to case.json (default: /input/case.json)")
    p.add_argument("--out", required=True, help="spec JSON path to write")
    p.add_argument("--name", default="figure")
    p.set_defaults(func=cmd_init_spec, require_case=True)
    p = sub.add_parser("plan"); p.add_argument("--spec", required=True); p.set_defaults(func=cmd_plan)
    p = sub.add_parser("render"); common(p)
    p.add_argument("--spec", required=True)
    p.add_argument("--dpi", type=float, default=None)
    p.add_argument("--page-mm", type=float, default=None)
    p.set_defaults(func=cmd_render)
    p = sub.add_parser("validate"); common(p)
    p.add_argument("--spec", required=True)
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("all"); common(p)
    p.add_argument("--spec", default=None)
    p.add_argument("--dpi", type=float, default=None)
    p.add_argument("--page-mm", type=float, default=None)
    p.set_defaults(func=cmd_all)
    p = sub.add_parser("outline"); p.add_argument("--svg", required=True); p.set_defaults(func=cmd_outline)
    p = sub.add_parser("edit")
    p.add_argument("--svg", required=True); p.add_argument("--changes", required=True)
    p.add_argument("--out", required=True); p.add_argument("--dpi", type=float, default=300)
    p.set_defaults(func=cmd_edit)
    p = sub.add_parser("doctor"); p.set_defaults(func=cmd_doctor)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except SpecError as exc:
        sys.stderr.write("spec error: %s\n" % exc)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
