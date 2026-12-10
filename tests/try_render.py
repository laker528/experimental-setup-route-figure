"""Local smoke test: normalise a spec, lay it out, draw, export, report."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

from diagramlib import draw, export, fonts, layout, spec as specmod, svgio  # noqa: E402

spec_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "apparatus_spec.json")
outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "out")
os.makedirs(outdir, exist_ok=True)

raw = json.load(open(spec_path, encoding="utf-8"))
spec, issues = specmod.normalize(raw)
print("issues:", issues)
font = fonts.discover()
family = fonts.stack_for_svg(font, spec.get("style", {}).get("font_extra") or [])
print("font:", font["family"], font["path"], "covers_cjk", font["covers_cjk"])

lay = layout.build(spec, font=font, width_limit=spec["canvas"]["width_px"])
print("canvas:", lay["canvas"])
print("nodes:", [(n["id"], tuple(round(v, 1) for v in n["box"])) for n in lay["nodes"]])
print("edges:", [(e["id"], [tuple(round(c, 1) for c in p) for p in e["pts"]]) for e in lay["edges"]])
ops = draw.build(spec, lay, family)
print("ops:", svgio.stats(ops))
man = export.export_all(ops, lay, spec, family, outdir, font=font)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ("attempts", "fonts", "sha256", "candidates")}
                  for k, v in man.items()}, ensure_ascii=False, indent=2))
print("png size", man["png"].get("pixel"), "pdf", man["pdf"].get("page_mm"))
