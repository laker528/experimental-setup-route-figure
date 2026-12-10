"""Deterministic text metrics (stdlib only).

Node sizing, wrapping, label placement and overflow checks all use these
functions, so the measured box and the rendered box cannot disagree.  ASCII
advances follow Helvetica AFM widths; CJK and full-width forms are 1 em; other
scripts use a conservative 0.58 em so that a wrong guess over-sizes a box
instead of clipping text.
"""

_ASCII_W = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667,
    "'": 191, "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333,
    ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584, ">": 584,
    "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556,
    "`": 333, "{": 334, "|": 260, "}": 334, "~": 584,
}
for _c in "0123456789":
    _ASCII_W[_c] = 556
for _c, _w in zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    [667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
     722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611],
):
    _ASCII_W[_c] = _w
for _c, _w in zip(
    "abcdefghijklmnopqrstuvwxyz",
    [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
     556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500],
):
    _ASCII_W[_c] = _w

_WIDE = ((0x2E80, 0x9FFF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFF00, 0xFF60))
_NARROW_NOBREAK = (0x00B0, 0x00D7, 0x2030, 0x2032, 0x2033)


def char_width(ch, size):
    o = ord(ch)
    if o < 128:
        return _ASCII_W.get(ch, 556) / 1000.0 * size
    if o in (0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026):
        return 0.7 * size
    if o in (0x2192, 0x2190, 0x2191, 0x2193, 0x21BB, 0x21B7, 0x2212):
        return 1.0 * size
    if o in _NARROW_NOBREAK:
        return 0.5 * size
    for lo, hi in _WIDE:
        if lo <= o <= hi:
            return 1.0 * size
    return 0.58 * size


def is_wide(ch):
    o = ord(ch)
    return any(lo <= o <= hi for lo, hi in _WIDE)


def text_width(s, size, bold=False, italic=False):
    w = sum(char_width(c, size) for c in str(s))
    if bold:
        w *= 1.04
    if italic:
        w *= 1.01
    return w


def has_cjk(s):
    return any(is_wide(c) for c in str(s))


def wrap(text, max_w, size, bold=False, break_long=True):
    """Greedy wrap.  Latin text breaks on spaces, CJK may break between chars."""
    text = str(text or "").replace("\r", " ").replace("\n", " ")
    if max_w <= 0:
        return [text]
    tokens = []
    buf = ""
    for ch in text:
        if is_wide(ch):
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        elif ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(" ")
        else:
            buf += ch
    if buf:
        tokens.append(buf)

    lines, cur = [], ""
    for tok in tokens:
        cand = cur + tok
        if not cur or text_width(cand.rstrip(), size, bold) <= max_w:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = "" if tok == " " else tok
    if cur.strip():
        lines.append(cur.rstrip())
    if not lines:
        return [""]
    if not break_long:
        return lines
    out = []
    for line in lines:
        while text_width(line, size, bold) > max_w and len(line) > 1:
            cut = len(line)
            while cut > 1 and text_width(line[:cut], size, bold) > max_w:
                cut -= 1
            out.append(line[:cut])
            line = line[cut:]
        out.append(line)
    return out or [""]


def line_height(size, tight=False):
    return size * (1.18 if tight else 1.32)


def fit_lines(text, max_w, size, max_lines=None, bold=False):
    lines = wrap(text, max_w, size, bold)
    if max_lines and len(lines) > max_lines:
        head = lines[:max_lines]
        last = head[-1]
        while last and text_width(last + "...", size, bold) > max_w:
            last = last[:-1]
        head[-1] = last + "..."
        return head, True
    return lines, False


def block_height(lines, size, leading=None):
    leading = leading or line_height(size)
    return len(lines) * leading


def ellipsize(text, max_w, size, bold=False):
    s = str(text or "")
    if text_width(s, size, bold) <= max_w:
        return s
    while s and text_width(s + "...", size, bold) > max_w:
        s = s[:-1]
    return s + "..."
