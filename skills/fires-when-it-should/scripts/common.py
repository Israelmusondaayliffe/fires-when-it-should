"""Shared helpers for Fires When It Should. Standard library only, Python 3.9+."""
import hashlib
import json
import os
import re
import shlex
import time

VERSION = "0.1.0"


# ---------- files ----------

def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def read_jsonl(path):
    """Yield each JSON object in a .jsonl file, skipping lines that don't parse."""
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return
    with f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if isinstance(obj, dict):
                yield obj


def jsonl_text(text):
    """Yield each JSON object in a block of .jsonl text."""
    for raw in (text or "").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            yield obj


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def iso_from_epoch(seconds):
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(seconds)))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def file_hash(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            h.update(f.read())
    except OSError:
        return None
    return h.hexdigest()[:16]


# ---------- app homes ----------

def claude_home():
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")


def codex_home():
    return os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")


# ---------- SKILL.md ----------

def frontmatter(text):
    """Read the simple YAML frontmatter of a SKILL.md: plain, quoted and folded values."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    lines = text[3:end].splitlines()
    out, key, block, style = {}, None, [], None
    for line in lines + ["__end__: x"]:
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            if key is not None and style is not None:
                joiner = " " if style == ">" else "\n"
                out[key] = joiner.join(b.strip() for b in block if b.strip()).strip()
            key, val = m.group(1), m.group(2).strip()
            block, style = [], None
            if val in (">", ">-", "|", "|-", ">+", "|+"):
                style = val[0]
            else:
                if len(val) >= 2 and val[0] == val[-1] == '"':
                    try:
                        val = json.loads(val)
                    except ValueError:
                        val = val[1:-1]
                elif len(val) >= 2 and val[0] == val[-1] == "'":
                    val = val[1:-1].replace("''", "'")
                out[key] = val
        elif style is not None:
            block.append(line)
        elif key is not None and line.startswith((" ", "\t")) and line.strip() and isinstance(out.get(key), str):
            out[key] = (out[key] + " " + line.strip()).strip()
    out.pop("__end__", None)
    return out


def read_skill(path):
    """Name, description and hash of a SKILL.md, or None when it can't be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    fm = frontmatter(text)
    folder = os.path.basename(os.path.dirname(path))
    return {
        "name": fm.get("name") or folder,
        "description": fm.get("description", ""),
        "path": os.path.abspath(path),
        "hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
    }


def set_description(path, new_description):
    """Replace the description line in a SKILL.md frontmatter. Returns the old text."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.startswith("---"):
        raise ValueError("no frontmatter in %s" % path)
    end = text.find("\n---", 3)
    head, rest = text[3:end], text[end:]
    lines = head.splitlines()
    out, skipping, done = [], False, False
    quoted = json.dumps(new_description, ensure_ascii=False)
    for line in lines:
        if skipping:
            if line.startswith((" ", "\t")) or not line.strip():
                continue
            skipping = False
        if re.match(r"^description:", line) and not done:
            out.append("description: " + quoted)
            skipping = True
            done = True
            continue
        out.append(line)
    if not done:
        out.append("description: " + quoted)
    new_text = "---" + "\n".join(out) + rest
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_text)
    return text


def bare(skill_id):
    """plugin:skill -> skill."""
    return (skill_id or "").split(":")[-1]


# ---------- shell commands (Codex) ----------

READ_COMMANDS = {"cat", "sed", "head", "tail", "less", "more", "nl", "bat", "awk", "view", "type",
                 "get-content", "gc"}
PEEK_LINES = 20


def expand_braces(word):
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    out = []
    for part in m.group(1).split(","):
        out += expand_braces(word[:m.start()] + part + word[m.end():])
    return out


def is_peek(words):
    """head -12 FILE or sed -n '1,12p' FILE reads only the top of a file."""
    prog = os.path.basename(words[0]).lower()
    n = 10 if prog == "head" else None
    for i, w in enumerate(words[1:], start=1):
        if prog == "head":
            if re.fullmatch(r"-\d+", w):
                n = int(w[1:])
            elif w in ("-n", "--lines") and i + 1 < len(words) and words[i + 1].isdigit():
                n = int(words[i + 1])
            elif re.fullmatch(r"-n\d+|--lines=\d+", w):
                n = int(re.sub(r"\D", "", w))
        elif prog == "sed":
            m = re.fullmatch(r"(\d+),(\d+)p", w)
            if m and int(m.group(1)) <= 1:
                n = int(m.group(2))
    return n is not None and n <= PEEK_LINES


def shell_words(command):
    if isinstance(command, list):
        command = " ".join(shlex.quote(str(c)) for c in command)
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=";&|")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return re.findall(r"[;&|]+|[^\s;&|]+", command)


SKILL_MD_RX = re.compile(r"(?:^|/)skills/(?:[^/\s]+/)*?([A-Za-z0-9_.-]+)/SKILL\.md$")


def skill_reads(command, depth=0):
    """Paths of SKILL.md files that a shell command reads beyond a short peek. Only the
    command counts, never its output, since a search that prints a path hasn't opened it."""
    words = shell_words(command)
    while words and (os.path.basename(words[0]) == "env" or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])):
        words = words[1:]
    if depth < 3 and len(words) >= 3 and os.path.basename(words[0]) in ("bash", "sh", "zsh") \
            and words[1] in ("-c", "-lc", "-ic", "-l"):
        rest = words[2:] if words[1] != "-l" else words[3:] if len(words) > 3 and words[2] == "-c" else []
        if rest:
            return skill_reads(rest[0], depth + 1)
    segments, current = [], []
    for w in words + [";"]:
        if w in ("|", "||", "&&", ";", "&"):
            segments.append((current, w))
            current = []
        else:
            current.append(w)
    found, folder = [], ""
    for i, (segment, sep) in enumerate(segments):
        if not segment:
            continue
        piped_to_peek = sep == "|" and i + 1 < len(segments) and segments[i + 1][0] and is_peek(segments[i + 1][0])
        if segment[0] == "cd" and len(segment) > 1:
            folder = os.path.join(folder, segment[1])
        elif os.path.basename(segment[0]).lower() in READ_COMMANDS and not is_peek(segment) and not piped_to_peek:
            for w2 in segment[1:]:
                for x in expand_braces(w2):
                    for cand in (x, os.path.join(folder, x)):
                        if cand.endswith("SKILL.md") and SKILL_MD_RX.search(cand.replace("\\", "/")):
                            if cand not in found:
                                found.append(cand)
                            break
    return found


def skill_from_path(path, codex_skills):
    """Match a SKILL.md path to a shelf skill: the exact path first, then the skill's folder name."""
    norm = os.path.normpath(path.replace("\\", "/"))
    for s in codex_skills:
        if s.get("path") and os.path.normpath(s["path"]) == norm:
            return s["id"]
    m = SKILL_MD_RX.search(norm)
    folder = m.group(1) if m else os.path.basename(os.path.dirname(norm))
    for s in codex_skills:
        if s.get("path") and os.path.basename(os.path.dirname(s["path"])) == folder:
            return s["id"]
    for s in codex_skills:
        if bare(s["id"]) == folder or s.get("name") == folder:
            return s["id"]
    return folder


def plain_words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def norm_text(text):
    return " ".join(plain_words(text))
