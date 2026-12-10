"""Intake: read the case, inventory its files, and build the evidence registry.

Nothing is assumed from the case id or from a figure label.  The agent gets a
machine-readable inventory (what exists, what parsed, what failed) plus an
evidence registry (`S1..Sn` with a locator for every snippet), which is what
every spec element later cites.
"""

import csv
import io
import json
import os
import re

from .util import as_str, read_text, write_json


TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".tsv", ".xml", ".tex"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
TABLE_EXT = {".csv", ".tsv", ".xlsx", ".xls"}


def _pdf_pages(path, max_pages=24):
    pages = []
    try:
        import fitz
        doc = fitz.open(path)
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            pages.append({"page": i + 1, "text": page.get_text()})
        doc.close()
    except Exception as exc:                       # noqa: BLE001
        err = str(exc)[:200]
        try:
            import subprocess
            out = subprocess.run(["pdftotext", "-layout", path, "-"],
                                 capture_output=True, text=True, timeout=120)
            text = out.stdout or ""
            chunks = text.split("\f")
            for i, chunk in enumerate(chunks[:max_pages]):
                pages.append({"page": i + 1, "text": chunk})
        except Exception as exc2:                  # noqa: BLE001
            return [], "pdf text extraction failed: %s / %s" % (err, str(exc2)[:120])
    return pages, None


def _tables(path):
    ext = os.path.splitext(path)[1].lower()
    rows = []
    try:
        if ext in (".csv", ".tsv"):
            text = read_text(path)
            dialect = "excel-tab" if ext == ".tsv" else "excel"
            reader = csv.reader(io.StringIO(text), dialect=dialect)
            for i, row in enumerate(reader):
                if i > 200:
                    break
                rows.append(row)
        elif ext in (".xlsx", ".xls"):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(path, data_only=True)
                ws = wb[wb.sheetnames[0]]
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i > 200:
                        break
                    rows.append([as_str(c) for c in row])
            except Exception as exc:               # noqa: BLE001
                return [], "xlsx read failed: %s" % str(exc)[:120]
    except Exception as exc:                       # noqa: BLE001
        return [], "table read failed: %s" % str(exc)[:120]
    return rows, None


def _svg_outline(path, limit=400):
    try:
        text = read_text(path, limit=200000)
    except OSError:
        return []
    items = []
    for m in re.finditer(r'<text[^>]*id="([^"]*)"[^>]*>([^<]{1,120})</text>', text):
        items.append({"id": m.group(1), "text": m.group(2)})
    if not items:
        for m in re.finditer(r"<text[^>]*>([^<]{1,120})</text>", text):
            items.append({"id": None, "text": m.group(1)})
    return items[:limit]


def inventory(case_path, case=None, extra_dirs=()):
    """Return (inventory, sources, notes)."""
    case_path = os.path.abspath(case_path) if case_path else None
    base = os.path.dirname(case_path) if case_path else os.getcwd()
    if case is None and case_path and os.path.exists(case_path):
        try:
            case = json.load(open(case_path, encoding="utf-8-sig"))
        except Exception as exc:                   # noqa: BLE001
            case = {"_read_error": str(exc)}

    inv = {"case_path": case_path, "case_dir": base, "keys": sorted((case or {}).keys()),
           "files": [], "pdfs": [], "tables": [], "images": [], "svgs": [],
           "task_md": None, "notes": []}
    sources = {}
    counter = [0]

    def add_source(kind, ref, locator, text="", path=None):
        counter[0] += 1
        key = "S%d" % counter[0]
        sources[key] = {"kind": kind, "ref": ref, "locator": locator,
                        "text": text.strip()[:4000], "path": path}
        return key

    # task.md sits beside case.json in most cases
    for cand in ("task.md", "TASK.md", "instruction.md"):
        p = os.path.join(base, cand)
        if os.path.exists(p):
            inv["task_md"] = p
            text = read_text(p)
            lines = text.splitlines()
            key = add_source("case_task", cand, "全文 %d 行" % len(lines), text[:3000], p)
            inv["task_source"] = key
            # numbered step blocks become their own evidence entries
            for i, line in enumerate(lines, start=1):
                m = re.match(r"\s*(?:\(?(\d{1,2})[\).、]|步骤\s*(\d+)|Step\s*(\d+)|第([一二三四五六七八九十]+)步)\s*(.+)",
                             line)
                if m and len(m.group(5)) > 4:
                    add_source("step_line", cand, "L%d" % i, line.strip(), p)
            break

    seen = set()
    roots = [base] + [d for d in extra_dirs if d and os.path.isdir(d)]
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in
                           ("__pycache__", "node_modules", ".git")]
            for name in sorted(filenames):
                path = os.path.join(dirpath, name)
                if path in seen:
                    continue
                seen.add(path)
                ext = os.path.splitext(name)[1].lower()
                rel = os.path.relpath(path, base)
                entry = {"path": path, "rel": rel, "ext": ext,
                         "bytes": os.path.getsize(path)}
                if ext == ".pdf":
                    pages, err = _pdf_pages(path)
                    entry["pages"] = len(pages)
                    entry["error"] = err
                    inv["pdfs"].append(entry)
                    if pages:
                        for pg in pages:
                            if pg["text"].strip():
                                pass
                        key = add_source("paper", rel, "PDF %d 页" % len(pages),
                                         "\n".join(p["text"] for p in pages)[:4000], path)
                        inv.setdefault("pdf_sources", {})[rel] = {
                            "source": key, "pages": len(pages),
                            "text": [{"page": p["page"], "text": p["text"][:20000]} for p in pages]}
                elif ext in TABLE_EXT:
                    rows, err = _tables(path)
                    entry["rows"] = len(rows)
                    entry["header"] = rows[0] if rows else []
                    entry["error"] = err
                    inv["tables"].append(entry)
                    if rows:
                        key = add_source("table", rel, "表头 + %d 行" % len(rows),
                                         " | ".join(rows[0])[:1000], path)
                        inv.setdefault("table_sources", {})[rel] = {
                            "source": key, "header": rows[0],
                            "rows": rows[1:21], "n_rows": len(rows)}
                elif ext in IMAGE_EXT:
                    entry["kind"] = "image"
                    inv["images"].append(entry)
                elif ext == ".svg":
                    items = _svg_outline(path)
                    entry["texts"] = items
                    inv["svgs"].append(entry)
                    add_source("svg", rel, "%d 个文本元素" % len(items),
                               "; ".join(i["text"] for i in items)[:800], path)
                elif ext in TEXT_EXT:
                    if name.lower() in ("task.md", "instruction.md"):
                        continue
                    text = read_text(path, limit=20000)
                    entry["chars"] = len(text)
                    inv["files"].append(entry)
                    add_source("text_file", rel, "全文", text[:1500], path)
                else:
                    inv["files"].append(entry)

    # case.json body may hold the material itself
    if isinstance(case, dict):
        for key in ("material", "input", "text", "description", "context", "sections"):
            val = case.get(key)
            if isinstance(val, str) and len(val) > 40:
                sk = add_source("case_field", "case.json:%s" % key, "字段 %s" % key, val[:4000])
                inv.setdefault("case_fields", {})[key] = sk
        # entities/units/steps already structured in the case
        for key in ("units", "equipment", "devices", "components", "apparatus"):
            if isinstance(case.get(key), list) and case[key]:
                add_source("case_field", "case.json:%s" % key, "%d 项" % len(case[key]),
                           json.dumps(case[key], ensure_ascii=False)[:2000])
                inv.setdefault("case_fields", {})[key] = "case.json:%s" % key
        for key in ("steps", "procedure", "protocol", "tasks", "phases", "stages"):
            if isinstance(case.get(key), list) and case[key]:
                add_source("case_field", "case.json:%s" % key, "%d 项" % len(case[key]),
                           json.dumps(case[key], ensure_ascii=False)[:2000])
                inv.setdefault("case_fields", {})[key] = "case.json:%s" % key

    if not sources:
        inv["notes"].append("no readable material found; only the case JSON exists")
    inv["sources"] = sources
    inv["source_count"] = len(sources)
    return inv, sources, inv["notes"]


def write_inventory(inv, sources, outdir):
    write_json(os.path.join(outdir, "input_inventory.json"), inv)
    write_json(os.path.join(outdir, "evidence_sources.json"), sources)
    return inv
