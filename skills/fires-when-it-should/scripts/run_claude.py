#!/usr/bin/env python3
"""Fires When It Should: run the asks headless in Claude Code and record which skill fired.

Usage:
  python3 run_claude.py count --asks ASKS.json --shelf SHELF.json --pass quick --runs 1
  python3 run_claude.py run   --asks ASKS.json --shelf SHELF.json --pass quick --runs 1
                              --out RESULTS.json --budget-usd 5 [options]

Each run is one fresh `claude -p` session:
  claude -p --output-format stream-json --verbose --no-session-persistence
         --max-turns 3 --permission-mode dontAsk --strict-mcp-config
         --allowedTools Skill Read Glob Grep
         --disallowedTools Bash Edit Write NotebookEdit WebFetch WebSearch
         --max-budget-usd <this run's share of the ceiling> -- ASK
so test runs can read but never change files, start none of the user's MCP servers,
and add nothing to the user's history. The user's skills, plugins and hooks still load.

Claude-only options:
  --budget-usd N          the dollar ceiling the user agreed to; runs stop when it is spent
  --max-turns N           turns per run (default 3; the Skill call comes early)
  --plugin-dir DIR        load a plugin folder for these runs only (repeatable), without installing it
  --save-transcripts DIR  keep each run's output, for checking by hand
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import detect_fired  # noqa: E402
import runner  # noqa: E402

USAGE = __doc__.strip() + "\n" + runner.USAGE_COMMON

DENIED = ["Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch"]
ALLOWED = ["Skill", "Read", "Glob", "Grep"]


def skill_off_settings(skill_id):
    return json.dumps({"skillOverrides": {common.bare(skill_id): "off"},
                       "permissions": {"deny": ["Skill(%s)" % skill_id, "Skill(%s)" % common.bare(skill_id)]}})


def command(a, prompt, budget_left):
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--max-turns", str(a["max_turns"] or 3), "--permission-mode", "dontAsk", "--strict-mcp-config",
           "--allowedTools"] + ALLOWED + ["--disallowedTools"] + DENIED
    if budget_left is not None:
        cmd += ["--max-budget-usd", "%.2f" % max(budget_left, 0.01)]
    if a["model"]:
        cmd += ["--model", a["model"]]
    for d in a["plugin_dir"]:
        cmd += ["--plugin-dir", os.path.abspath(d)]
    if a["skill_off"]:
        cmd += ["--settings", skill_off_settings(a["skill_off"])]
    return cmd + list(a["app_args"]) + ["--", prompt]


def result_info(text):
    cost, reply, usage = None, "", {}
    for ev in common.jsonl_text(text):
        if ev.get("type") == "result":
            if isinstance(ev.get("total_cost_usd"), (int, float)):
                cost = ev["total_cost_usd"]
            if isinstance(ev.get("result"), str):
                reply = ev["result"]
            if isinstance(ev.get("usage"), dict):
                usage = {k: v for k, v in ev["usage"].items() if isinstance(v, (int, float))}
    return cost, reply, usage


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("count", "run"):
        print(USAGE)
        return 2
    a = runner.parse(argv, extra_flags=("--budget-usd", "--max-turns", "--save-transcripts"),
                     extra_lists=("--plugin-dir",))
    asks, shelf, rows = runner.load(a, "claude")
    n = runner.sessions(rows, a["runs"])
    if a["cmd"] == "count":
        print(json.dumps({"app": "claude", "pass": a["pass"], "asks": len(rows), "runs": a["runs"], "sessions": n}))
        return 0
    if not a["dry_run"] and not shutil.which("claude"):
        print("claude is not on PATH here. Run this where Claude Code is installed and signed in.")
        return 2
    if not a["out"]:
        print("--out is needed")
        return 2
    ceiling = float(a["budget_usd"]) if a["budget_usd"] else None
    # Each run gets a cap of its own: three times its fair share of the ceiling, at least $0.25.
    per_run = None if ceiling is None else max(0.25, 3.0 * ceiling / max(n, 1))
    spent, out_rows, stopped_at = 0.0, [], None

    def meta():
        return {"pass": a["pass"], "app": "claude", "runs": a["runs"], "sessions": len(out_rows),
                "ceiling_usd": ceiling, "spent_usd": round(spent, 4), "stopped_at": stopped_at,
                "skill_off": a["skill_off"], "model": a["model"], "when": common.now_iso()}
    cwd, tmp = runner.work_folder(a)
    try:
        for ask in rows:
            for r in range(a["runs"]):
                left = None if ceiling is None else min(ceiling - spent, per_run)
                if left is not None and left <= 0:
                    stopped_at = stopped_at or ask["id"]
                    out_rows.append({"pass": a["pass"], "app": "claude", "ask": ask["id"], "run": r + 1,
                                     "fired": [], "first": None, "status": "not-run",
                                     "error": "the agreed ceiling was spent", "cost_usd": 0, "tokens": {},
                                     "reply": "", "skill_off": a["skill_off"], "when": common.now_iso()})
                    continue
                cmd = command(a, ask["text"], left)
                if a["dry_run"]:
                    print(json.dumps(cmd))
                    continue
                text, err, _ = runner.run_process(cmd, cwd, dict(os.environ), a["timeout"])
                found = detect_fired.claude_fired(text)
                cost, reply, usage = result_info(text)
                if err and err.endswith(": ") and reply:
                    err += reply[:160]
                # A run with no cost figure (stopped or cut off) is counted at its whole cap.
                spent += cost if cost is not None else (left or 0)
                if a["save_transcripts"]:
                    os.makedirs(a["save_transcripts"], exist_ok=True)
                    with open(os.path.join(a["save_transcripts"], "claude-%s-%s-%d.jsonl" % (
                            a["pass"], ask["id"], r + 1)), "w", encoding="utf-8") as f:
                        f.write(text)
                out_rows.append({"pass": a["pass"], "app": "claude", "ask": ask["id"], "run": r + 1,
                                 "fired": found["fired"], "first": found["first"],
                                 "status": found["status"] if not err or found["fired"] else "error",
                                 "error": err, "cost_usd": cost, "tokens": usage, "reply": reply[:2000],
                                 "skill_off": a["skill_off"], "when": common.now_iso()})
                runner.merge_results(a["out"], out_rows, meta())
                print("%-5s run %d  fired=%s%s" % (ask["id"], r + 1, found["first"] or "none",
                                                   "  ERROR " + err if err else ""), file=sys.stderr)
    finally:
        runner.cleanup(tmp)
    if a["dry_run"]:
        return 0
    runner.merge_results(a["out"], out_rows, meta())
    print(json.dumps(meta()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
