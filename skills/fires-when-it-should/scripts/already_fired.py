#!/usr/bin/env python3
"""Fires When It Should: free pass over past sessions, counting which skills already fired.

Usage:
  python3 already_fired.py --out FIRED.json [--asks ASKS.json] [--shelf SHELF.json]
                           [--apps claude,codex] [--days 90]
                           [--claude-home DIR] [--codex-home DIR]

Claude Code session files (projects/*/*.jsonl): a Skill tool call.
Codex session files (sessions/**/rollout-*.jsonl): a shell command that reads a
SKILL.md beyond a short peek.

Costs nothing: it only reads files already on the computer. With --asks, each
fire is linked to the cleaned ask it answered when the texts match, so FIRED.json
holds skill names, counts, dates and ask ids, never the raw words of a session.
"""
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import read_history  # noqa: E402
import strip_private  # noqa: E402


def record(out, skill, when, prompt, ask_index):
    row = out.setdefault(skill, {"count": 0, "last": None, "asks": []})
    row["count"] += 1
    if when and (row["last"] is None or when > row["last"]):
        row["last"] = when
    if prompt is not None:
        key = common.norm_text(strip_private.clean(prompt, ask_index["names"]))
        aid = ask_index["by_text"].get(key)
        if aid and aid not in row["asks"]:
            row["asks"].append(aid)


def claude_pass(home, cutoff, ask_index):
    out, files = {}, 0
    for path in glob.glob(os.path.join(home, "projects", "*", "*.jsonl")):
        files += 1
        prompt = None
        for ev in common.read_jsonl(path):
            when = read_history.to_epoch(ev.get("timestamp"))
            if cutoff and when and when < cutoff:
                continue
            if ev.get("type") == "user" and not ev.get("isMeta"):
                text = read_history.message_text((ev.get("message") or {}).get("content"))
                if text and read_history.keep(text):
                    prompt = text
            if ev.get("type") != "assistant":
                continue
            for block in (ev.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                    name = (block.get("input") or {}).get("skill")
                    if name:
                        record(out, name, common.iso_from_epoch(when) if when else None, prompt, ask_index)
    return out, files


def rollout_commands(ev):
    p = ev.get("payload") or {}
    t = p.get("type")
    if ev.get("type") == "response_item" and t == "function_call":
        try:
            args = json.loads(p.get("arguments") or "{}")
        except ValueError:
            args = {}
        cmd = args.get("command") or args.get("cmd")
        if cmd:
            yield cmd
    elif ev.get("type") == "response_item" and t == "local_shell_call":
        cmd = (p.get("action") or {}).get("command")
        if cmd:
            yield cmd
    elif ev.get("type") == "event_msg" and t == "exec_command_begin":
        if p.get("command"):
            yield p["command"]


def codex_pass(home, cutoff, ask_index, codex_skills):
    out, files = {}, 0
    for path in glob.glob(os.path.join(home, "sessions", "**", "rollout-*.jsonl"), recursive=True):
        files += 1
        prompt, counted = None, set()
        for ev in common.read_jsonl(path):
            when = read_history.to_epoch(ev.get("timestamp"))
            if cutoff and when and when < cutoff:
                continue
            p = ev.get("payload") or {}
            if ev.get("type") == "event_msg" and p.get("type") == "user_message":
                prompt = p.get("message")
                counted = set()
            for cmd in rollout_commands(ev):
                for path_read in common.skill_reads(cmd):
                    sid = common.skill_from_path(path_read, codex_skills)
                    if sid in counted:
                        continue
                    counted.add(sid)
                    record(out, sid, common.iso_from_epoch(when) if when else None, prompt, ask_index)
    return out, files


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {"--out": None, "--asks": None, "--shelf": None, "--apps": "claude,codex", "--days": "90",
            "--claude-home": common.claude_home(), "--codex-home": common.codex_home(), "--names": ""}
    for i in range(0, len(argv) - 1, 2):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
    if not opts["--out"]:
        print(__doc__.strip())
        return 2
    asks = common.read_json(opts["--asks"], {"asks": []}) if opts["--asks"] else {"asks": []}
    names = [n for n in opts["--names"].split(",") if n.strip()]
    ask_index = {"by_text": {common.norm_text(a["text"]): a["id"] for a in asks["asks"]},
                 "names": strip_private.name_patterns(set(names) | strip_private.own_names())}
    shelf = common.read_json(opts["--shelf"], {}) if opts["--shelf"] else {}
    cutoff = time.time() - int(opts["--days"]) * 86400 if int(opts["--days"]) else None
    apps = [a.strip() for a in opts["--apps"].split(",") if a.strip()]
    result = {"version": 1, "made": common.now_iso(), "days": int(opts["--days"]), "files_read": {}}
    if "claude" in apps:
        result["claude"], result["files_read"]["claude"] = claude_pass(
            os.path.expanduser(opts["--claude-home"]), cutoff, ask_index)
    if "codex" in apps:
        result["codex"], result["files_read"]["codex"] = codex_pass(
            os.path.expanduser(opts["--codex-home"]), cutoff, ask_index,
            shelf.get("codex", {}).get("skills", []))
    common.write_json(opts["--out"], result)
    for app in apps:
        rows = result.get(app, {})
        print("%s: %d session files read, %d skills fired %d times." % (
            "Claude Code" if app == "claude" else "Codex", result["files_read"][app], len(rows),
            sum(r["count"] for r in rows.values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
