#!/usr/bin/env python3
"""Fires When It Should: strip private details from a list of asks.

Usage:
  python3 strip_private.py RAW.json --out ASKS.json [--names "Name One,Name Two"]
  python3 strip_private.py --text "some text" [--names ...]

Keeps only the request text. Replaces keys and tokens, email addresses, links,
file paths, phone numbers, @handles and the names given (plus the computer's own
user name and git name) with a marker such as [email]. Prints how many of each
kind were removed. Standard library only.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

PATTERNS = [
    ("key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("key", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")),
    ("key", re.compile(r"\b(?:sk|pk|rk)[-_](?:live_|test_|proj-|ant-)?[A-Za-z0-9_-]{12,}")),
    ("key", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("key", re.compile(r"\bglpat-[A-Za-z0-9_-]{10,}|\bhf_[A-Za-z0-9]{20,}|\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("key", re.compile(r"\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{30,}")),
    ("key", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}")),
    ("key", re.compile(r"(?i)(?<![\w-])([\w-]*?(?:password|passwd|passphrase|secret|token|api[_-]?key|auth)[\w-]*[\"']?)"
                       r"(\s*[:=]\s*)(?!\[)(\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)")),
    ("key", re.compile(r"(?i)(--?(?:password|passwd|secret|token|api[_-]?key|auth)[\w-]*)(\s+)(?!\[)([^\s-][^\s]*)")),
    ("key", re.compile(r"\b[0-9a-fA-F]{32,}\b")),
    ("key", re.compile(r"\b(?=[A-Za-z0-9+/_-]*[0-9])(?=[A-Za-z0-9+/_-]*[A-Z])(?=[A-Za-z0-9+/_-]*[a-z])[A-Za-z0-9+/_-]{40,}={0,2}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("link", re.compile(r"\bhttps?://[^\s)>\]\"']+")),
    ("path", re.compile(r"(?:\b[A-Za-z]:\\|\\\\)[^\s\"'<>|]+")),
    ("path", re.compile(r"(?:~|\$HOME)(?:/[^\s\"'<>|:;,)]+)+")),
    ("path", re.compile(r"(?<![\w.@])/(?:[^\s\"'<>|:;,)/]+/)+[^\s\"'<>|:;,)]*")),
    ("phone", re.compile(r"(?<![\w.:-])\+\d[\d\s().-]{7,}\d(?![\w.:-])")),
    ("phone", re.compile(r"(?<![\w.:-])(?:\(\d{2,4}\)\s?)?\d{3,4}[\s.-]\d{3,4}(?:[\s.-]\d{2,4})?(?![\w.:/-])")),
    ("handle", re.compile(r"(?<![\w@])@[A-Za-z0-9_][A-Za-z0-9_.-]{1,38}\b(?![/.\w-])")),
]


def own_names():
    """The computer's user name, home folder name and git name, which history often holds."""
    names = set()
    for v in (os.environ.get("USER"), os.environ.get("LOGNAME"), os.path.basename(os.path.expanduser("~"))):
        if v and len(v) >= 3 and v not in ("root", "user", "runner", "home"):
            names.add(v)
    try:
        out = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True,
                             timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    for part in re.split(r"\s+", out):
        if len(part) >= 3:
            names.add(part)
    return names


def name_patterns(names):
    """Whole names match in any case. A single word (a first name, a surname, a login) matches only
    as written or with a capital first letter, so "Will" is stripped but "I will" is kept."""
    whole, parts = set(), set()
    for n in names:
        n = (n or "").strip()
        if len(n) < 2:
            continue
        words = re.split(r"\s+", n)
        if len(words) > 1:
            whole.add(n)
        parts.update(p for p in words if len(p) >= 3)
    out = []
    for n in sorted(whole, key=len, reverse=True):
        out.append(re.compile(r"(?i)(?<![\w])%s(?![\w])" % re.escape(n)))
    for p in sorted(parts, key=len, reverse=True):
        forms = {p, p[0].upper() + p[1:]}
        out.append(re.compile(r"(?<![\w])(?:%s)(?![\w])" % "|".join(re.escape(f) for f in sorted(forms))))
    return out


def clean(text, names_rx=None, counts=None):
    """Return text with private details replaced by markers."""
    counts = counts if counts is not None else {}
    out = text or ""
    for kind, rx in PATTERNS:
        def sub(m, kind=kind):
            counts[kind] = counts.get(kind, 0) + 1
            if kind == "key" and m.lastindex and m.lastindex >= 3:
                return m.group(1) + m.group(2) + "[key]"
            if kind == "link":
                host = re.match(r"https?://([^/:?#]+)", m.group(0))
                return "[link to %s]" % host.group(1) if host else "[link]"
            return "[%s]" % kind
        out = rx.sub(sub, out)
    for rx in names_rx or []:
        def subn(m):
            counts["name"] = counts.get("name", 0) + 1
            return "[name]"
        out = rx.sub(subn, out)
    return re.sub(r"[ \t]+", " ", out).strip()


def clean_asks(raw, names=()):
    counts = {}
    rx = name_patterns(set(names) | own_names())
    asks, seen = [], set()
    for i, a in enumerate(raw.get("asks", []), start=1):
        text = clean(a.get("text", ""), rx, counts)
        key = common.norm_text(text)
        if not key or key in seen:
            continue
        seen.add(key)
        asks.append({"id": "a%d" % (len(asks) + 1), "text": text, "apps": a.get("apps", []),
                     "source": a.get("source", "history"), "expected": None, "confirmed": False})
    return {"version": 1, "made": common.now_iso(), "asks": asks, "removed": counts}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    names, out, text, src = [], None, None, None
    i = 0
    while i < len(argv):
        w = argv[i]
        if w == "--names" and i + 1 < len(argv):
            names += [n for n in argv[i + 1].split(",") if n.strip()]
            i += 2
        elif w == "--out" and i + 1 < len(argv):
            out = argv[i + 1]
            i += 2
        elif w == "--text" and i + 1 < len(argv):
            text = argv[i + 1]
            i += 2
        else:
            src = w
            i += 1
    if text is not None:
        counts = {}
        print(clean(text, name_patterns(set(names) | own_names()), counts))
        return 0
    if not src or not out:
        print(__doc__.strip())
        return 2
    raw = common.read_json(src)
    if raw is None:
        print("can't read %s" % src)
        return 2
    result = clean_asks(raw, names)
    common.write_json(out, result)
    print("%d asks kept. Removed: %s" % (len(result["asks"]), ", ".join(
        "%d %s" % (v, k) for k, v in sorted(result["removed"].items())) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
