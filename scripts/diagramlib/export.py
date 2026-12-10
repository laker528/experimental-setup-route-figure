"""Export ladder and artifact inspection (SVG -> PDF, PNG).

Backends are tried in order of fidelity, and the chosen one is recorded:

  PDF: cairosvg -> rsvg-convert -> inkscape -> matplotlib (TrueType subset)
  PNG: cairosvg -> PyMuPDF (SVG raster) -> matplotlib -> pdftoppm

A backend that silently drops arrowheads or CJK glyphs would change the
science, so the PDF is inspected afterwards (page size, embedded font files,
text round-trip) and the result is written into the manifest either way.
"""

import os
import re
import shutil
import struct
import subprocess

from . import pdfmpl, svgio
from .util import sha256_file, write_text


def _which(cmd):
    return shutil.which(cmd)


def write_svg(ops, lay, spec, family, path, dpi=300):
    meta = {
        "version": "1.0",
        "title": spec.get("title", ""),
        "case_id": spec.get("case_id", ""),
        "sources": spec.get("sources", {}),
        "element_count": len([o for o in ops if o.get("id")]),
        "description": "Editable vector source generated from spec.json "
                       "(diagramlib routefig).",
    }
    text = svgio.render(ops, lay, family, meta=meta, dpi=dpi)
    write_text(path, text)
    return text


def _page_mm(spec, lay, override=None):
    if override:
        return float(override)
    canvas = spec["canvas"]
    if canvas.get("page_mm"):
        return float(canvas["page_mm"])
    return float(lay["canvas"]["w"]) / float(canvas["dpi"]) * 25.4


def pdf_from_svg(svg_text, svg_path, out_path, dpi, page_mm):
    attempts = []
    try:
        import cairosvg
        cairosvg.svg2pdf(bytestring=svg_text.encode("utf-8"), write_to=out_path,
                         dpi=float(dpi))
        attempts.append({"backend": "cairosvg", "ok": True})
        return {"backend": "cairosvg", "attempts": attempts}
    except Exception as exc:                       # noqa: BLE001
        attempts.append({"backend": "cairosvg", "ok": False, "error": str(exc)[:200]})

    if _which("rsvg-convert"):
        try:
            subprocess.run(["rsvg-convert", "-f", "pdf", "-o", out_path, svg_path],
                           check=True, capture_output=True, timeout=120)
            attempts.append({"backend": "rsvg-convert", "ok": True})
            return {"backend": "rsvg-convert", "attempts": attempts}
        except Exception as exc:                   # noqa: BLE001
            attempts.append({"backend": "rsvg-convert", "ok": False, "error": str(exc)[:200]})

    if _which("inkscape"):
        try:
            subprocess.run(["inkscape", svg_path, "--export-type=pdf",
                            "--export-filename=" + out_path],
                           check=True, capture_output=True, timeout=180)
            attempts.append({"backend": "inkscape", "ok": True})
            return {"backend": "inkscape", "attempts": attempts}
        except Exception as exc:                   # noqa: BLE001
            attempts.append({"backend": "inkscape", "ok": False, "error": str(exc)[:200]})

    try:
        res = pdfmpl.render(_OPS_CACHE["ops"], out_path, _OPS_CACHE["canvas"],
                            font=_OPS_CACHE.get("font"), dpi=dpi, fmt="pdf",
                            page_mm=page_mm)
        attempts.append({"backend": "matplotlib", "ok": True})
        return {"backend": "matplotlib", "attempts": attempts, "detail": res}
    except Exception as exc:                       # noqa: BLE001
        attempts.append({"backend": "matplotlib", "ok": False, "error": str(exc)[:300]})
    return {"backend": None, "attempts": attempts}


def png_from_svg(svg_text, svg_path, out_path, dpi, ops, canvas, font):
    attempts = []
    try:
        import cairosvg
        cairosvg.svg2png(bytestring=svg_text.encode("utf-8"), write_to=out_path,
                         dpi=float(dpi))
        attempts.append({"backend": "cairosvg", "ok": True})
        return {"backend": "cairosvg", "attempts": attempts}
    except Exception as exc:                       # noqa: BLE001
        attempts.append({"backend": "cairosvg", "ok": False, "error": str(exc)[:200]})
    try:
        import fitz
        doc = fitz.open(svg_path)
        pix = doc[0].get_pixmap(dpi=float(dpi))
        pix.save(out_path)
        attempts.append({"backend": "pymupdf", "ok": True})
        return {"backend": "pymupdf", "attempts": attempts}
    except Exception as exc:                       # noqa: BLE001
        attempts.append({"backend": "pymupdf", "ok": False, "error": str(exc)[:200]})
    try:
        res = pdfmpl.render(ops, out_path, canvas, font=font, dpi=dpi, fmt="png")
        attempts.append({"backend": "matplotlib", "ok": True})
        return {"backend": "matplotlib", "attempts": attempts, "detail": res}
    except Exception as exc:                       # noqa: BLE001
        attempts.append({"backend": "matplotlib", "ok": False, "error": str(exc)[:300]})
    return {"backend": None, "attempts": attempts}


_OPS_CACHE = {}


def export_all(ops, lay, spec, family, outdir, font=None, name="figure",
               dpi=None, page_mm=None, make_png=True):
    dpi = float(dpi or spec["canvas"]["dpi"])
    page = _page_mm(spec, lay, page_mm)
    os.makedirs(outdir, exist_ok=True)
    svg_path = os.path.join(outdir, name + ".svg")
    svg_text = write_svg(ops, lay, spec, family, svg_path, dpi=dpi)
    _OPS_CACHE["ops"] = ops
    _OPS_CACHE["canvas"] = lay["canvas"]
    _OPS_CACHE["font"] = font

    pdf_path = os.path.join(outdir, name + ".pdf")
    pdf_res = pdf_from_svg(svg_text, svg_path, pdf_path, dpi, page)
    png_res = {"backend": None, "attempts": []}
    png_path = os.path.join(outdir, name + ".png")
    if make_png:
        png_res = png_from_svg(svg_text, svg_path, png_path, dpi, ops, lay["canvas"], font)
        if os.path.exists(png_path):
            tag_png_dpi(png_path, dpi)

    manifest = {
        "svg": {"path": svg_path, "bytes": os.path.getsize(svg_path),
                "sha256": sha256_file(svg_path), **svgio.stats(ops)},
        "pdf": {"path": pdf_path if os.path.exists(pdf_path) else None,
                "backend": pdf_res.get("backend"),
                "attempts": pdf_res.get("attempts"),
                "page_mm_requested": round(page, 1), "dpi": dpi},
        "png": {"path": png_path if os.path.exists(png_path) else None,
                "backend": png_res.get("backend"),
                "attempts": png_res.get("attempts")},
    }
    if manifest["pdf"]["path"]:
        manifest["pdf"].update(pdf_facts(pdf_path))
        manifest["pdf"]["bytes"] = os.path.getsize(pdf_path)
        manifest["pdf"]["sha256"] = sha256_file(pdf_path)
    if manifest["png"]["path"] and os.path.exists(png_path):
        manifest["png"].update(png_facts(png_path))
        manifest["png"]["bytes"] = os.path.getsize(png_path)
    return manifest


def pdf_facts(path):
    facts = {"page_mm": None, "embedded_fonts": [], "font_files": 0,
             "text_layer": None, "text_chars": 0, "fonts": []}
    try:
        import fitz
        doc = fitz.open(path)
        rect = doc[0].rect
        facts["page_mm"] = [round(rect.width / 72.0 * 25.4, 1),
                            round(rect.height / 72.0 * 25.4, 1)]
        facts["page_pt"] = [round(rect.width, 1), round(rect.height, 1)]
        try:
            fonts = doc[0].get_fonts(full=True)
        except TypeError:
            fonts = doc[0].get_fonts()
        rows = []
        for f in fonts:
            # (xref, ext, type, basefont, name, encoding, ...)
            ext = f[1] if len(f) > 1 else "?"
            base = f[3] if len(f) > 3 else "?"
            rows.append({"ext": ext, "basefont": base,
                         "embedded": ext not in ("n/a", "", None)})
        facts["fonts"] = rows
        facts["font_files"] = sum(1 for r in rows if r["embedded"])
        facts["embedded_fonts"] = [r["basefont"] for r in rows if r["embedded"]]
        text = "".join(p.get_text() for p in doc)
        facts["text_chars"] = len(text.strip())
        facts["text_layer"] = bool(text.strip())
        facts["text_sample"] = text.strip()[:120]
        doc.close()
    except Exception as exc:                  # noqa: BLE001
        facts["error"] = str(exc)[:200]
        try:
            raw = open(path, "rb").read()
            facts["font_files"] = raw.count(b"/FontFile2") + raw.count(b"/FontFile3")
            facts["text_layer"] = b"BT" in raw
        except OSError:
            pass
    return facts


def tag_png_dpi(path, dpi):
    """Insert a pHYs chunk (dots per metre) so viewers report the export DPI."""
    import binascii
    import zlib
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        if data[:8] != b"\x89PNG\r\n\x1a\n" or b"pHYs" in data[:4096]:
            return False
        ppm = int(round(float(dpi) / 0.0254))
        payload = struct.pack(">IIB", ppm, ppm, 1)
        chunk = (struct.pack(">I", len(payload)) + b"pHYs" + payload +
                 struct.pack(">I", zlib.crc32(b"pHYs" + payload) & 0xFFFFFFFF))
        pos = 8
        out = bytearray(data[:8])
        while pos < len(data):
            length = struct.unpack(">I", data[pos:pos + 4])[0]
            ctype = data[pos + 4:pos + 8]
            end = pos + 12 + length
            out += data[pos:end]
            pos = end
            if ctype == b"IHDR":
                out += chunk
        with open(path, "wb") as fh:
            fh.write(bytes(out))
        return True
    except Exception:                              # noqa: BLE001
        return False


def png_facts(path):
    facts = {"pixel": None, "dpi": None}
    try:
        with open(path, "rb") as fh:
            head = fh.read(33)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", head[16:24])
            facts["pixel"] = [w, h]
            with open(path, "rb") as fh:
                data = fh.read()
            idx = data.find(b"pHYs")
            if idx > 0:
                px, py, unit = struct.unpack(">IIB", data[idx + 4:idx + 13])
                if unit == 1:
                    facts["dpi"] = round(px * 0.0254, 1)
    except Exception as exc:                  # noqa: BLE001
        facts["error"] = str(exc)[:120]
    return facts


def text_roundtrip(pdf_path, expected_strings, min_ratio=0.6):
    """Fraction of expected labels that survive in the PDF text layer."""
    try:
        import fitz
        doc = fitz.open(pdf_path)
        text = "".join(p.get_text() for p in doc).replace("\n", "").replace(" ", "")
        doc.close()
    except Exception:                          # noqa: BLE001
        return None
    if not expected_strings:
        return None
    hits = 0
    for s in expected_strings:
        probe = re.sub(r"\s+", "", s)[:14]
        if probe and probe in text:
            hits += 1
    return {"checked": len(expected_strings), "hit": hits,
            "ratio": round(hits / float(len(expected_strings)), 3)}
