#!/usr/bin/env python3
"""Fires When It Should: read the user's past asks from local history in Claude Code and Codex.

Usage:
  python3 read_history.py --out RAW.json [--apps claude,codex] [--days 90] [--limit 200]
                          [--claude-home DIR] [--codex-home DIR] [--count-only]

Reads, newest first:
  Claude Code  history.jsonl (typed prompts), then projects/*/*.jsonl (session files)
  Codex        history.jsonl, then sessions/YYYY/MM/DD/rollout-*.jsonl
Homes default to $CLAUDE_CONFIG_DIR or ~/.claude, and $CODEX_HOME or ~/.codex.

Skips slash commands, asks under three words, pasted blocks over 1,500
characters and repeats. RAW.json still holds private details: run
strip_private.py on it next, and delete it once the report is written.
--count-only prints how many asks each app has without writing anything.
"""
import glob
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

MAX_CHARS = 1500
MIN_WORDS = 3
SKIP_PREFIXES = ("/", "<command-", "<local-command", "<system-reminder", "<bash-", "<user-memory",
                 "caveat:", "[request interrupted")


def keep(text):
    t = (text or "").strip()
    if not t or len(t) > MAX_CHARS:
        return False
    if t.lower().startswith(SKIP_PREFIXES):
        return False
    return len(re.findall(r"\w+", t)) >= MIN_WORDS


def to_epoch(value):
    """Seconds since 1970 from an ISO string, seconds or milliseconds."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value / 1000.0 if value > 1e11 else float(value)
    s = str(value)
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return to_epoch(float(s))
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})", s)
    if m:
        import calendar
        return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))
    return None


def message_text(content):
    """Text a person typed, from a Claude Code message's content. Tool results return None."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_result":
                return None
            if block.get("type") == "text" and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts) if parts else None
    return None


def claude_asks(home):
    out = []
    for ev in common.read_jsonl(os.path.join(home, "history.jsonl")):
        text = ev.get("display") or ev.get("text") or ev.get("prompt")
        if isinstance(text, str):
            out.append((to_epoch(ev.get("timestamp")), text, "claude-history"))
    for path in glob.glob(os.path.join(home, "projects", "*", "*.jsonl")):
        for ev in common.read_jsonl(path):
            if ev.get("type") != "user" or ev.get("isMeta") or ev.get("isSidechain"):
                continue
            msg = ev.get("message") or {}
            if msg.get("role", "user") != "user":
                continue
            text = message_text(msg.get("content"))
            if text:
                out.append((to_epoch(ev.get("timestamp")), text, "claude-session"))
    return out


def codex_asks(home):
    out = []
    for ev in common.read_jsonl(os.path.join(home, "history.jsonl")):
        text = ev.get("text")
        if isinstance(text, str):
            out.append((to_epoch(ev.get("ts")), text, "codex-history"))
    for path in glob.glob(os.path.join(home, "sessions", "**", "rollout-*.jsonl"), recursive=True):
        for ev in common.read_jsonl(path):
            p = ev.get("payload") or {}
            text = None
            if ev.get("type") == "event_msg" and p.get("type") == "user_message":
                text = p.get("message")
            # Codex 0.179 writes what the user typed as a completed UserMessage item.
            item = p.get("item") or {}
            if ev.get("type") == "event_msg" and p.get("type") == "item_completed" and \
                    item.get("type") == "UserMessage":
                parts = item.get("content")
                if isinstance(parts, list):
                    text = "\n".join(x.get("text", "") for x in parts
                                     if isinstance(x, dict) and x.get("type") == "text").strip() or None
                elif isinstance(parts, str):
                    text = parts
            if isinstance(text, str):
                out.append((to_epoch(ev.get("timestamp")), text, "codex-session"))
    return out


def gather(apps, claude_dir, codex_dir, days, limit):
    found = []
    counts = {}
    if "claude" in apps:
        rows = claude_asks(claude_dir)
        found += [("claude",) + r for r in rows]
        counts["claude_seen"] = len(rows)
    if "codex" in apps:
        rows = codex_asks(codex_dir)
        found += [("codex",) + r for r in rows]
        counts["codex_seen"] = len(rows)
    cutoff = time.time() - days * 86400 if days else None
    merged = {}
    skipped = 0
    for app, when, text, source in found:
        if cutoff and when and when < cutoff:
            continue
        if not keep(text):
            skipped += 1
            continue
        key = common.norm_text(text)
        row = merged.get(key)
        if row is None:
            row = merged[key] = {"text": text.strip(), "apps": [], "sources": [], "when": when or 0, "times": 0}
        row["times"] += 1
        if app not in row["apps"]:
            row["apps"].append(app)
        if source not in row["sources"]:
            row["sources"].append(source)
        row["when"] = max(row["when"], when or 0)
    rows = sorted(merged.values(), key=lambda r: r["when"], reverse=True)
    if limit:
        rows = rows[:limit]
    for r in rows:
        r["when"] = common.iso_from_epoch(r["when"]) if r["when"] else None
        r["source"] = "history"
    counts["skipped"] = skipped
    counts["kept"] = len(rows)
    for app in apps:
        counts[app + "_kept"] = sum(1 for r in rows if app in r["apps"])
    return {"version": 1, "made": common.now_iso(), "private": True, "asks": rows, "counts": counts}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {"--apps": "claude,codex", "--days": "90", "--limit": "200", "--claude-home": common.claude_home(),
            "--codex-home": common.codex_home(), "--out": None}
    count_only = False
    i = 0
    while i < len(argv):
        if argv[i] == "--count-only":
            count_only = True
            i += 1
        elif argv[i] in opts and i + 1 < len(argv):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            print(__doc__.strip())
            return 2
    apps = [a.strip() for a in opts["--apps"].split(",") if a.strip()]
    result = gather(apps, os.path.expanduser(opts["--claude-home"]), os.path.expanduser(opts["--codex-home"]),
                    int(opts["--days"]), int(opts["--limit"]))
    if count_only:
        print(common.json.dumps(result["counts"]))
        return 0
    if not opts["--out"]:
        print(__doc__.strip())
        return 2
    common.write_json(opts["--out"], result)
    c = result["counts"]
    print("%d asks kept (%s); %d skipped as commands, very short or pasted text; repeats merged." % (
        c["kept"], ", ".join("%s %d" % (a, c.get(a + "_kept", 0)) for a in apps), c["skipped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
