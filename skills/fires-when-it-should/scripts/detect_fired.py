#!/usr/bin/env python3
"""Fires When It Should: say which skill fired in one headless run.

Usage:
  python3 detect_fired.py claude TRANSCRIPT.jsonl
  python3 detect_fired.py codex TRANSCRIPT.jsonl [--shelf SHELF.json]

Claude Code (`claude -p --output-format stream-json --verbose`): a skill fired
when the model calls the Skill tool; the call names the skill.

Codex (`codex exec --json`): Codex has no skill event. A skill fired when a
command the agent ran reads that skill's SKILL.md beyond a short peek. Only the
command counts, never its output. A skill the user named with $name also counts.

Prints JSON: {"fired": [...in order], "first": ..., "status": "seen" | "unknown",
"detection": ...}. "unknown" means the run gave nothing to judge by (empty,
cut off before any event, or not JSON); that run is left out of the score and,
if every run is unknown, the app is marked "predicted only".
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def claude_fired(text):
    calls, refused, events, init_skills = [], set(), 0, None
    for ev in common.jsonl_text(text):
        events += 1
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            init_skills = ev.get("skills")
        content = (ev.get("message") or {}).get("content") if isinstance(ev.get("message"), dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if ev.get("type") == "assistant" and block.get("type") == "tool_use" and block.get("name") == "Skill":
                name = (block.get("input") or {}).get("skill") or (block.get("input") or {}).get("name")
                if name:
                    calls.append((block.get("id"), name))
            # A Skill call the app refused (a misspelled name, a skill turned off) did not fire it.
            if ev.get("type") == "user" and block.get("type") == "tool_result" and block.get("is_error"):
                refused.add(block.get("tool_use_id"))
    fired = []
    for cid, name in calls:
        if (cid is None or cid not in refused) and name not in fired:
            fired.append(name)
    results = [ev for ev in common.jsonl_text(text) if ev.get("type") == "result"]
    failed = any(r.get("is_error") for r in results)
    if fired:
        status, how = "seen", "Skill tool call"
    elif failed:
        status, how = "unknown", "the run ended in an error (%s)" % (
            results[-1].get("terminal_reason") or results[-1].get("subtype") or "no reason given")
    elif events and (init_skills is not None or results):
        status, how = "seen", "no Skill tool call"
    else:
        status, how = "unknown", "nothing to read"
    return {"fired": fired, "first": fired[0] if fired else None, "status": status, "detection": how}


def codex_commands(ev):
    """Shell commands in one Codex --json event."""
    item = ev.get("item") or {}
    if str(ev.get("type", "")).startswith("item.") and item.get("type") == "command_execution":
        cmd = item.get("command")
        if cmd:
            yield cmd


def codex_fired(text, codex_skills=()):
    fired, events, turns, failed = [], 0, 0, False
    names = {common.bare(s["id"]): s["id"] for s in codex_skills}
    for ev in common.jsonl_text(text):
        events += 1
        t = ev.get("type")
        if t == "turn.completed":
            turns += 1
        if t in ("turn.failed", "error"):
            failed = True
        item = ev.get("item") or {}
        if item.get("type") == "user_message" or t == "user_message":
            for m in re.findall(r"\$([A-Za-z0-9_.:-]+)", json.dumps(item)):
                sid = names.get(common.bare(m))
                if sid and sid not in fired:
                    fired.append(sid)
        for cmd in codex_commands(ev):
            for path in common.skill_reads(cmd):
                sid = common.skill_from_path(path, codex_skills)
                if sid not in fired:
                    fired.append(sid)
    if fired:
        status, how = "seen", "SKILL.md read"
    elif failed:
        status, how = "unknown", "the run ended in an error"
    elif events and turns:
        status, how = "seen", "no SKILL.md read"
    else:
        status, how = "unknown", "nothing to read"
    return {"fired": fired, "first": fired[0] if fired else None, "status": status, "detection": how}


def detect(app, text, shelf=None):
    if app == "claude":
        return claude_fired(text)
    skills = (shelf or {}).get("codex", {}).get("skills", []) if shelf else []
    return codex_fired(text, skills)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    shelf = None
    if "--shelf" in argv:
        i = argv.index("--shelf")
        shelf = common.read_json(argv[i + 1])
        del argv[i:i + 2]
    if len(argv) != 2 or argv[0] not in ("claude", "codex"):
        print(__doc__.strip())
        return 2
    try:
        with open(argv[1], encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as e:
        print("can't read %s: %s" % (argv[1], e))
        return 2
    print(json.dumps(detect(argv[0], text, shelf)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
