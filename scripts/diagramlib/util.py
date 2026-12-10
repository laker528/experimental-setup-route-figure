"""Small shared helpers: JSON IO, hashing, ids, and tolerant value access.

Stdlib only.  Every module in diagramlib imports from here so that file
handling, hashing and error reporting stay identical across the pipeline.
"""

import hashlib
import json
import os
import re
import sys


class SpecError(Exception):
    """Fatal problem with the diagram spec (exit code 2 in the CLI)."""


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except FileNotFoundError:
        if default is not None:
            return default
        raise SpecError("file not found: %s" % path)
    except (ValueError, OSError) as exc:
        raise SpecError("cannot read JSON %s: %s" % (path, exc))


def write_json(path, obj, indent=2):
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, sort_keys=False)
        fh.write("\n")
    return path


def read_text(path, limit=None):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        txt = fh.read()
    return txt[:limit] if limit else txt


def write_text(path, text):
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def slug(text, fallback="item"):
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", str(text or "")).strip("-")
    s = re.sub(r"-{2,}", "-", s)
    if not s:
        return fallback
    if s[0].isdigit():
        s = "id-" + s
    return s[:60]


def as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def as_str(value, default=""):
    if value is None:
        return default
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "; ".join(as_str(v) for v in value)
    if isinstance(value, dict):
        for key in ("text", "label", "value", "name", "content"):
            if key in value:
                return as_str(value[key])
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def deep_get(obj, *keys, default=None):
    cur = obj
    for key in keys:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def find_keys(obj, wanted, max_depth=3, _depth=0):
    """Case-insensitive search for the first matching key anywhere in a dict."""
    if not isinstance(obj, dict) or _depth > max_depth:
        return None
    lowered = {str(k).lower(): k for k in obj.keys()}
    for want in wanted:
        if want.lower() in lowered:
            return obj[lowered[want.lower()]]
    for value in obj.values():
        if isinstance(value, dict):
            hit = find_keys(value, wanted, max_depth, _depth + 1)
            if hit is not None:
                return hit
    return None


def log(msg, quiet=False):
    if not quiet:
        sys.stderr.write("[routefig] %s\n" % msg)
        sys.stderr.flush()


def fmt_num(value, digits=2):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return ("%%.%df" % digits % f).rstrip("0").rstrip(".")
