"""Stand-ins for the claude and codex command lines, used only by the tests.

They pick a skill by counting words shared between the ask and each skill's
name and description, the way a real model roughly does, so the made-up shelf's
planted problems show up. Ties go to a different skill on each run of the same
ask, so a competing pair looks unstable. Nothing here calls a model.
"""
import glob
import json
import os
import re
import sys

STOP = set("a an the to for of this that these those my me and or in on into with is it be by as at "
           "use skill whenever user says when someone asks from your our we us".split())


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in STOP and len(w) > 1}


def read_skill(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"^name:\s*(.+)$", text, re.M)
    d = re.search(r"^description:\s*(.+)$", text, re.M)
    desc = d.group(1).strip() if d else ""
    if desc.startswith('"'):
        desc = json.loads(desc)
    return {"name": m.group(1).strip(), "description": desc, "path": path}


def counter(prompt):
    path = os.environ.get("FWIS_FAKE_STATE")
    if not path:
        return 0
    data = json.load(open(path)) if os.path.exists(path) else {}
    n = data.get(prompt, 0)
    data[prompt] = n + 1
    json.dump(data, open(path, "w"))
    return n


def choose(prompt, skills, use_description, threshold):
    ask = words(prompt)
    scored = []
    for s in skills:
        pool = words(s["name"].replace("-", " "))
        if use_description:
            pool |= words(s["description"])
        score = len(ask & pool)
        if score >= threshold:
            scored.append((score, s))
    if not scored:
        return None
    best = max(x[0] for x in scored)
    tied = sorted([s for score, s in scored if score == best], key=lambda s: s["name"])
    return tied[counter(prompt) % len(tied)]


def claude(argv):
    prompt = argv[-1]
    plugins = [argv[i + 1] for i, w in enumerate(argv) if w == "--plugin-dir"]
    off = set()
    if "--settings" in argv:
        st = json.loads(argv[argv.index("--settings") + 1])
        off |= {k for k, v in st.get("skillOverrides", {}).items() if v == "off"}
    skills = []
    for p in plugins:
        name = json.load(open(os.path.join(p, ".claude-plugin", "plugin.json")))["name"]
        for f in sorted(glob.glob(os.path.join(p, "skills", "*", "SKILL.md"))):
            s = read_skill(f)
            s["id"] = "%s:%s" % (name, s["name"])
            skills.append(s)
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    for f in sorted(glob.glob(os.path.join(home, "skills", "*", "SKILL.md"))):
        s = read_skill(f)
        s["id"] = s["name"]
        skills.append(s)
    live = [s for s in skills if s["name"] not in off]
    pick = choose(prompt, live, True, 2)
    out = [{"type": "system", "subtype": "init", "session_id": "fake", "skills": [s["id"] for s in live]}]
    if pick:
        out.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_fake", "name": "Skill", "input": {"skill": pick["id"]}}]}})
    reply = "Done with %s." % (pick["name"] if pick else "no skill")
    out.append({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": reply}]}})
    if not os.environ.get("FWIS_FAKE_NO_COST"):
        out.append({"type": "result", "subtype": "success", "is_error": False, "result": reply,
                    "total_cost_usd": 0.02, "usage": {"input_tokens": 1000, "output_tokens": 50}})
    for ev in out:
        print(json.dumps(ev))
    return 0


def codex(argv):
    prompt = argv[-1]
    show = "features.omit_skill_descriptions=false" in argv
    off = set()
    for i, w in enumerate(argv):
        if w == "-c" and argv[i + 1].startswith("skills.config="):
            off |= set(re.findall(r'path="([^"]+)"', argv[i + 1]))
    home = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
    roots = [os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(home, "skills")]
    skills = []
    for r in roots:
        for f in sorted(glob.glob(os.path.join(r, "*", "SKILL.md"))):
            if f not in off:
                skills.append(read_skill(f))
    pick = choose(prompt, skills, show, 2 if show else 1)
    out = [{"type": "thread.started", "thread_id": "fake"}, {"type": "turn.started"}]
    if pick:
        cmd = "/bin/zsh -lc 'cat %s'" % pick["path"]
        out.append({"type": "item.started", "item": {"id": "item_1", "type": "command_execution", "command": cmd,
                                                     "aggregated_output": "", "exit_code": None,
                                                     "status": "in_progress"}})
        out.append({"type": "item.completed", "item": {"id": "item_1", "type": "command_execution", "command": cmd,
                                                       "aggregated_output": "---", "exit_code": 0,
                                                       "status": "completed"}})
    else:
        cmd = "/bin/zsh -lc 'rg --files ~/.agents/skills | head'"
        out.append({"type": "item.completed", "item": {"id": "item_1", "type": "command_execution", "command": cmd,
                                                       "aggregated_output": "skills/x/SKILL.md", "exit_code": 0,
                                                       "status": "completed"}})
    out.append({"type": "item.completed", "item": {"id": "item_2", "type": "agent_message",
                                                   "text": "Done with %s." % (pick["name"] if pick else "no skill")}})
    out.append({"type": "turn.completed", "usage": {"input_tokens": 2000, "cached_input_tokens": 0,
                                                    "output_tokens": 80}})
    for ev in out:
        print(json.dumps(ev), flush=True)
    return 0


if __name__ == "__main__":
    app = os.path.basename(sys.argv[0])
    sys.exit(claude(sys.argv[1:]) if app == "claude" else codex(sys.argv[1:]))
