#!/usr/bin/env python3
"""Fires When It Should: run the asks headless in Codex and record which skill fired.

Usage:
  python3 run_codex.py count --asks ASKS.json --shelf SHELF.json --pass quick --runs 1
  python3 run_codex.py run   --asks ASKS.json --shelf SHELF.json --pass quick --runs 1
                             --out RESULTS.json [options]

Each run is one fresh, read-only Codex session that saves nothing:
  codex exec --json --ephemeral --skip-git-repo-check --sandbox read-only ASK
It uses the user's own Codex setup, so the shelf tested is the one they have.
Codex prints token counts, not dollars, and has no spending cap, so the user's
yes covers the number of sessions shown by `count`.

A run stops as soon as a SKILL.md read shows which skill fired, to save tokens;
--no-stop lets every run finish (needed for the "adds nothing" check, which
compares answers).

Codex-only options:
  --show-descriptions     the extra pass: turn skill descriptions on for these runs only
                          (-c features.omit_skill_descriptions=false); the user's config is not changed
  --no-stop               let each run finish instead of stopping once a skill is read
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


def skill_off_arg(shelf, skill_id):
    for s in shelf.get("codex", {}).get("skills", []):
        if s["id"] == skill_id or common.bare(s["id"]) == common.bare(skill_id):
            return "skills.config=[{path=%s, enabled=false}]" % json.dumps(s["path"])
    raise SystemExit("%s is not on the Codex shelf" % skill_id)


def command(a, shelf, prompt):
    cmd = ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only"]
    if a["model"]:
        cmd += ["-m", a["model"]]
    if a["show_descriptions"]:
        cmd += ["-c", "features.omit_skill_descriptions=false"]
    if a["skill_off"]:
        cmd += ["-c", skill_off_arg(shelf, a["skill_off"])]
    # An ask that starts with "-" would be read as an option.
    return cmd + list(a["app_args"]) + (["--", prompt] if prompt.startswith("-") else [prompt])


def run_info(text):
    reply, tokens = "", {}
    for ev in common.jsonl_text(text):
        if ev.get("type") == "item.completed":
            item = ev.get("item") or {}
            if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                reply = item["text"]
        if ev.get("type") == "turn.completed" and isinstance(ev.get("usage"), dict):
            for k, v in ev["usage"].items():
                if isinstance(v, (int, float)):
                    tokens[k] = tokens.get(k, 0) + v
    return reply, tokens


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("count", "run"):
        print(USAGE)
        return 2
    a = runner.parse(argv, extra_flags=("--show-descriptions", "--no-stop", "--save-transcripts"))
    asks, shelf, rows = runner.load(a, "codex")
    n = runner.sessions(rows, a["runs"])
    if a["cmd"] == "count":
        print(json.dumps({"app": "codex", "pass": a["pass"], "asks": len(rows), "runs": a["runs"], "sessions": n,
                          "descriptions_visible": bool(a["show_descriptions"]) or
                          not shelf.get("codex", {}).get("settings", {}).get("descriptions_hidden", True)}))
        return 0
    if not a["dry_run"] and not shutil.which("codex"):
        print("codex is not on PATH here. Run this where Codex is installed and signed in.")
        return 2
    if not a["out"]:
        print("--out is needed")
        return 2
    skills = shelf.get("codex", {}).get("skills", [])
    visible = bool(a["show_descriptions"]) or not shelf.get("codex", {}).get("settings", {}).get(
        "descriptions_hidden", True)

    def stop_when(text):
        return bool(detect_fired.codex_fired(text, skills)["fired"])

    out_rows = []

    def meta():
        return {"pass": a["pass"], "app": "codex", "runs": a["runs"], "sessions": len(out_rows),
                "descriptions_visible": visible, "skill_off": a["skill_off"], "model": a["model"],
                "tokens": sum(sum(r["tokens"].get(k, 0) for k in ("input_tokens", "output_tokens"))
                              for r in out_rows), "when": common.now_iso()}
    cwd, tmp = runner.work_folder(a)
    try:
        for ask in rows:
            for r in range(a["runs"]):
                cmd = command(a, shelf, ask["text"])
                if a["dry_run"]:
                    print(json.dumps(cmd))
                    continue
                text, err, early = runner.run_process(cmd, cwd, dict(os.environ), a["timeout"],
                                                      None if a["no_stop"] else stop_when)
                found = detect_fired.codex_fired(text, skills)
                reply, tokens = run_info(text)
                if a["save_transcripts"]:
                    os.makedirs(a["save_transcripts"], exist_ok=True)
                    with open(os.path.join(a["save_transcripts"], "codex-%s-%s-%d.jsonl" % (
                            a["pass"], ask["id"], r + 1)), "w", encoding="utf-8") as f:
                        f.write(text)
                out_rows.append({"pass": a["pass"], "app": "codex", "ask": ask["id"], "run": r + 1,
                                 "fired": found["fired"], "first": found["first"],
                                 "status": found["status"] if not err or found["fired"] else "error",
                                 "error": err, "cost_usd": None, "tokens": tokens, "stopped_early": early,
                                 "reply": reply[:2000], "skill_off": a["skill_off"],
                                 "descriptions_visible": visible, "when": common.now_iso()})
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
