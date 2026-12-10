"""Font discovery and CJK coverage checks.

The figure must not turn Chinese labels into boxes after export.  This module
locates a real font file on the runtime, verifies that it actually contains the
characters the spec uses, and hands the same family/file to the SVG, the PDF
backend and the PNG backend.  Nothing is downloaded and no font is bundled.
"""

import os
import re
import subprocess

from . import textmetrics

_CJK_PROBE = "图装釜泵冷凝回流路线阶段"
_PREFERRED = (
    "noto sans cjk sc", "noto sans sc", "source han sans sc", "source han sans",
    "microsoft yahei", "微软雅黑", "simhei", "黑体", "pingfang sc",
    "hiragino sans gb", "wenquanyi zen hei", "wenquanyi micro hei",
    "droid sans fallback", "arphic", "noto sans cjk", "simsun", "宋体",
    "arial unicode ms", "dejavu sans",
)

_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_KNOWN = [
    # Windows
    ("Microsoft YaHei", os.path.join(_WIN_FONTS, "msyh.ttc")),
    ("Microsoft YaHei", os.path.join(_WIN_FONTS, "msyh.ttf")),
    ("SimHei", os.path.join(_WIN_FONTS, "simhei.ttf")),
    ("SimSun", os.path.join(_WIN_FONTS, "simsun.ttc")),
    ("DengXian", os.path.join(_WIN_FONTS, "Deng.ttf")),
    # Debian/Ubuntu
    ("Noto Sans CJK SC", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ("Noto Sans CJK SC", "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf"),
    ("Noto Sans CJK SC", "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc"),
    ("Noto Sans CJK SC", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
    ("Noto Sans SC", "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf"),
    ("WenQuanYi Zen Hei", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
    ("WenQuanYi Micro Hei", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    ("Droid Sans Fallback", "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"),
    ("AR PL UMing CN", "/usr/share/fonts/truetype/arphic/uming.ttc"),
    # macOS
    ("PingFang SC", "/System/Library/Fonts/PingFang.ttc"),
    ("Hiragino Sans GB", "/System/Library/Fonts/Hiragino Sans GB.ttc"),
    ("STHeiti", "/System/Library/Fonts/STHeiti Light.ttc"),
]

_CACHE = {}


def _family_from_file(path):
    """Read the font's own family name; fall back to the file stem."""
    try:
        from fontTools.ttLib import TTFont, TTCollection
        font = None
        if path.lower().endswith((".ttc", ".otc")):
            coll = TTCollection(path, lazy=True)
            font = coll.fonts[0] if coll.fonts else None
        else:
            font = TTFont(path, lazy=True, fontNumber=0)
        if font is not None:
            names = font["name"].names
            for nid in (16, 1, 4):
                for rec in names:
                    if rec.nameID == nid and rec.platformID == 3:
                        val = rec.toUnicode().strip()
                        if val:
                            return val
    except Exception:
        pass
    stem = os.path.splitext(os.path.basename(path))[0]
    return re.sub(r"[-_](Regular|regular|Bold|Light)$", "", stem)


def _covers(path, text):
    """True when the font cmap contains every character of `text`."""
    try:
        from fontTools.ttLib import TTFont, TTCollection
        font = None
        if path.lower().endswith((".ttc", ".otc")):
            coll = TTCollection(path, lazy=True)
            font = coll.fonts[0] if coll.fonts else None
        else:
            font = TTFont(path, lazy=True, fontNumber=0)
        if font is None:
            return False
        cmap = font.getBestCmap() or {}
        missing = [c for c in text if ord(c) not in cmap and not c.isspace()]
        return not missing
    except Exception:
        return False


def _from_fontconfig():
    try:
        out = subprocess.run(
            ["fc-list", ":lang=zh", "file", "family"],
            capture_output=True, text=True, timeout=20,
        )
    except Exception:
        return []
    rows = []
    for line in (out.stdout or "").splitlines():
        parts = [p.strip() for p in line.split(":")]
        if not parts:
            continue
        path = parts[0]
        family = parts[1].split(",")[0].strip() if len(parts) > 1 else ""
        if path and os.path.exists(path):
            rows.append((family, path))
    return rows


def _rank(family, path):
    low = (family + " " + os.path.basename(path)).lower()
    for i, pref in enumerate(_PREFERRED):
        if pref in low:
            return i
    return len(_PREFERRED) + 5


def candidates():
    rows = []
    seen = set()
    env = os.environ.get("ROUTEFIG_FONT")
    if env and os.path.exists(env):
        rows.append((_family_from_file(env), env))
        seen.add(os.path.abspath(env))
    for family, path in _KNOWN:
        if os.path.exists(path) and os.path.abspath(path) not in seen:
            rows.append((family, path))
            seen.add(os.path.abspath(path))
    for family, path in _from_fontconfig():
        if os.path.abspath(path) not in seen:
            rows.append((family, path))
            seen.add(os.path.abspath(path))
    rows.sort(key=lambda r: _rank(*r))
    return rows


def discover(sample=None, prefer_cjk=True):
    """Return the best available font description.

    Keys: family, path, covers_cjk, coverage_source, source, candidates.
    """
    sample = sample or _CJK_PROBE
    key = (sample, prefer_cjk)
    if key in _CACHE:
        return _CACHE[key]

    rows = candidates()
    chosen = None
    for family, path in rows:
        covers = _covers(path, sample)
        if prefer_cjk and not covers:
            continue
        if not family:
            family = _family_from_file(path)
        chosen = {
            "family": family,
            "path": path,
            "covers_cjk": covers,
            "coverage_source": "fontTools cmap probe" if _have_fonttools() else "unverified (fontTools absent)",
            "source": "ROUTEFIG_FONT" if os.environ.get("ROUTEFIG_FONT") == path else "discovered",
            "candidates": [{"family": f, "path": p} for f, p in rows[:8]],
        }
        break

    if chosen is None:
        latin = None
        for family, path in rows:
            latin = {"family": family or _family_from_file(path), "path": path}
            break
        chosen = {
            "family": (latin or {}).get("family", "DejaVu Sans"),
            "path": (latin or {}).get("path"),
            "covers_cjk": False,
            "coverage_source": "no CJK-capable font found on this runtime",
            "source": "fallback",
            "candidates": [{"family": f, "path": p} for f, p in rows[:8]],
        }
    _CACHE[key] = chosen
    return chosen


def _have_fonttools():
    try:
        import fontTools  # noqa: F401
        return True
    except Exception:
        return False


def stack_for_svg(font, extra=()):
    """CSS font-family list: discovered family first, then generic fallbacks."""
    names = []
    if font.get("family"):
        names.append(font["family"])
    for name in extra:
        if name and name not in names:
            names.append(name)
    for name in ("Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",
                 "WenQuanYi Zen Hei", "DejaVu Sans", "sans-serif"):
        if name not in names:
            names.append(name)
    return ", ".join('"%s"' % n if " " in n and n != "sans-serif" else n for n in names)


def missing_glyphs(font, texts):
    """Characters used by `texts` that the chosen font cannot draw."""
    if not font.get("path"):
        return sorted({c for t in texts for c in str(t) if textmetrics.has_cjk(c)}) if not font.get("covers_cjk") else []
    try:
        from fontTools.ttLib import TTFont, TTCollection
        path = font["path"]
        if path.lower().endswith((".ttc", ".otc")):
            coll = TTCollection(path, lazy=True)
            f = coll.fonts[0]
        else:
            f = TTFont(path, lazy=True, fontNumber=0)
        cmap = f.getBestCmap() or {}
    except Exception:
        return [] if font.get("covers_cjk") else sorted({c for t in texts for c in str(t) if textmetrics.has_cjk(c)})
    missing = set()
    for text in texts:
        for ch in str(text):
            if ch.isspace():
                continue
            if ord(ch) not in cmap:
                missing.add(ch)
    return sorted(missing)
