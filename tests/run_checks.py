#!/usr/bin/env python3
"""Fires When It Should checks. Standard library only; no model is called.

  python3 -B tests/run_checks.py            run every check
  python3 -B tests/run_checks.py --write    also rewrite tests/fixtures/expected-report.md

The end-to-end check runs the whole flow on the made-up test shelf with the
stand-in apps in tests/fake_bin, in a throwaway home folder that is deleted after.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "fires-when-it-should", "scripts")
FIX = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SCRIPTS)
sys.dont_write_bytecode = True

import common  # noqa: E402
import cost  # noqa: E402
import detect_fired  # noqa: E402
import grade  # noqa: E402
import read_history  # noqa: E402
import read_shelf  # noqa: E402
import rewrite  # noqa: E402
import run_claude  # noqa: E402
import runner  # noqa: E402
import state  # noqa: E402
import strip_private  # noqa: E402
import write_report  # noqa: E402

FAILS = []
PASSED = [0]


def check(name, ok, detail=""):
    if ok:
        PASSED[0] += 1
    else:
        FAILS.append("%s %s" % (name, detail))
        print("FAIL " + name + (" : " + str(detail) if detail else ""))


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------- shared helpers ----------

def check_common():
    fm = common.frontmatter("---\nname: x\ndescription: >\n  one\n  two\nlicense: MIT\n---\nbody")
    check("frontmatter folded", fm == {"name": "x", "description": "one two", "license": "MIT"}, fm)
    fm = common.frontmatter('---\nname: x\ndescription: "say \\"hi\\" now"\n---\n')
    check("frontmatter quoted", fm.get("description") == 'say "hi" now', fm)
    tmp = tempfile.mkdtemp()
    try:
        p = os.path.join(tmp, "s", "SKILL.md")
        os.makedirs(os.path.dirname(p))
        with open(p, "w") as f:
            f.write("---\nname: s\ndescription: |\n  old\n  text\nlicense: MIT\n---\n# Body\nkeep me\n")
        old = common.set_description(p, 'Use this skill whenever a user says "chase an invoice".')
        new = common.read_skill(p)
        check("rewrite keeps body", "keep me" in text(p) and "license: MIT" in text(p), text(p))
        check("rewrite sets description", new["description"] == 'Use this skill whenever a user says "chase an invoice".',
              new)
        check("rewrite returns old text", "old" in old)
    finally:
        shutil.rmtree(tmp)
    reads = common.skill_reads
    check("read: cat in zsh -lc", reads("/bin/zsh -lc 'cat /a/codex-home/skills/five-whys/SKILL.md && ls -la'")
          == ["/a/codex-home/skills/five-whys/SKILL.md"])
    check("read: head -5 is a peek", reads("head -5 ~/.agents/skills/x/SKILL.md") == [])
    check("read: sed 1,200p counts", reads("sed -n '1,200p' ~/.agents/skills/x/SKILL.md") != [])
    check("read: rg is not a read", reads("rg --files ~/.agents/skills | grep SKILL.md") == [])
    check("read: cd then relative", reads("cd ~/.agents/skills/meeting-recap && cat SKILL.md") != [])
    check("read: list form", reads(["bash", "-lc", "cat /x/skills/recipe-scaler/SKILL.md"]) != [])
    check("read: braces", len(reads("cat ~/.agents/skills/{a,b}/SKILL.md")) == 2)
    skills = [{"id": "p:recipe-scaler", "name": "recipe-scaler", "path": "/home/u/.agents/skills/recipe-scaler/SKILL.md"}]
    check("path to skill by folder", common.skill_from_path("/tmp/codex-home/skills/recipe-scaler/SKILL.md", skills)
          == "p:recipe-scaler")
    check("path to unknown skill", common.skill_from_path("/x/skills/other/SKILL.md", skills) == "other")


# ---------- private details ----------

def check_strip():
    planted = {
        "email": "write to dana.reyes@example.com",
        "key": "use sk-abcdefghijklmnop1234 now",
        "github": "token ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234",
        "aws": "AKIAABCDEFGHIJKLMNOP is the id",
        "assign": "password=hunter2secret",
        "path": "open /Users/dana/work/plan.md",
        "home": "see ~/Documents/deck.pdf",
        "windows": r"C:\Users\dana\notes.txt please",
        "phone": "call +1 415 555 0100",
        "handle": "ping @dana_r about it",
        "link": "read https://docs.example.com/private?id=12",
        "name": "tell Dana Reyes and Reyes",
    }
    secrets = ["dana.reyes@example.com", "sk-abcdefghijklmnop1234", "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234",
               "AKIAABCDEFGHIJKLMNOP", "hunter2secret", "/Users/dana", "~/Documents", "C:\\Users", "555 0100",
               "@dana_r", "private?id", "Dana", "Reyes"]
    rx = strip_private.name_patterns({"Dana Reyes"})
    for kind, sample in planted.items():
        out = strip_private.clean(sample, rx)
        leak = [s for s in secrets if s.lower() in out.lower()]
        check("strip %s" % kind, not leak, (out, leak))
    keep = "Double this recipe for 8 people; version 2.3.1 ships on 2026-12-19 at 10:30"
    check("strip keeps plain text", strip_private.clean(keep, rx) == keep, strip_private.clean(keep, rx))
    check("strip keeps the domain of a link", "example.com" in strip_private.clean(planted["link"], rx))


# ---------- history ----------

def check_history():
    r = read_history.gather(["claude", "codex"], os.path.join(FIX, "homes", "claude"), os.path.join(FIX, "homes", "codex"),
                            0, 200)
    texts = [a["text"] for a in r["asks"]]
    check("history: slash command skipped", "/clear" not in texts)
    check("history: short ask skipped", "ok" not in texts)
    check("history: helper prompt skipped", not any("helper's own prompt" in t for t in texts))
    check("history: tool result skipped", not any("Launching skill" in t for t in texts))
    check("history: meta skipped", not any("<command-name>" in t for t in texts))
    pancake = [a for a in r["asks"] if a["text"].startswith("Double this pancake")]
    check("history: repeat merged across apps", len(pancake) == 1 and set(pancake[0]["apps"]) == {"claude", "codex"},
          pancake)
    check("history: session text block read", any("recap of the standup" in t for t in texts))
    check("history: codex rollout read", any(t == "Rename these files to lowercase" for t in texts))
    check("history: counts", r["counts"]["kept"] == len(r["asks"]) == 6, r["counts"])
    cleaned = strip_private.clean_asks(r, ["Sam Tester"])
    blob = json.dumps(cleaned)
    for s in ("sam.tester@example.com", "sk-test1234567890", "/Users/sam", "Sam Tester"):
        check("history cleaned: %s gone" % s, s not in blob)
    check("history cleaned: ids", [a["id"] for a in cleaned["asks"]] == ["a%d" % i for i in range(1, 7)])
    tmp = tempfile.mkdtemp()
    try:
        d = os.path.join(tmp, "sessions", "2026", "12", "19")
        os.makedirs(d)
        with open(os.path.join(d, "rollout-2026-12-19T10-00-00-x.jsonl"), "w") as f:
            f.write(json.dumps({"timestamp": "2026-12-19T10:00:00Z", "type": "event_msg", "payload": {
                "type": "item_completed", "item": {"type": "UserMessage", "id": "u1", "content": [
                    {"type": "text", "text": "Halve the lasagna recipe for two of us"}]}}}) + "\n")
        r2 = read_history.gather(["codex"], "/nonexistent/a", tmp, 0, 10)
        check("history: codex 0.179 UserMessage item read",
              [a["text"] for a in r2["asks"]] == ["Halve the lasagna recipe for two of us"], r2["asks"])
    finally:
        shutil.rmtree(tmp)
    check("history: missing homes are fine",
          read_history.gather(["claude", "codex"], "/nonexistent/a", "/nonexistent/b", 0, 10)["counts"]["kept"] == 0)


# ---------- shelf ----------

def make_homes(tmp):
    shelf = os.path.join(FIX, "test-shelf")
    home = os.path.join(tmp, "home")
    claude = os.path.join(home, ".claude")
    codex = os.path.join(home, ".codex")
    for d in (claude, codex, os.path.join(home, ".agents", "skills"), os.path.join(home, "work")):
        os.makedirs(d, exist_ok=True)
    main = os.path.join(tmp, "plugins", "fwis-test-shelf")
    only = os.path.join(tmp, "plugins", "fwis-test-shelf-claude-only")
    shutil.copytree(os.path.join(shelf, "fwis-test-shelf"), main)
    shutil.copytree(os.path.join(shelf, "fwis-test-shelf-claude-only"), only)
    for name in os.listdir(os.path.join(main, "skills")):
        shutil.copytree(os.path.join(main, "skills", name), os.path.join(home, ".agents", "skills", name))
    return {"home": home, "claude": claude, "codex": codex, "main": main, "only": only,
            "work": os.path.join(home, "work")}


def check_shelf():
    tmp = tempfile.mkdtemp()
    try:
        h = make_homes(tmp)
        common.write_json(os.path.join(h["claude"], "plugins", "installed_plugins.json"), {
            "version": 2, "plugins": {"fwis-test-shelf@local": [{"scope": "user", "installPath": h["main"]}],
                                      "fwis-test-shelf-claude-only@local": [{"scope": "user", "installPath": h["only"]}]}})
        common.write_json(os.path.join(h["claude"], "settings.json"), {"enabledPlugins": {}})
        os.makedirs(os.path.join(h["claude"], "skills", "my-own"))
        with open(os.path.join(h["claude"], "skills", "my-own", "SKILL.md"), "w") as f:
            f.write("---\nname: my-own\ndescription: Mine.\n---\n")
        with open(os.path.join(h["codex"], "config.toml"), "w") as f:
            f.write('model = "x"\n\n[[skills.config]]\npath = "%s"\nenabled = false\n' %
                    os.path.join(h["home"], ".agents", "skills", "llama-trivia", "SKILL.md"))
        s = read_shelf.build(["claude", "codex"], h["claude"], h["codex"], h["home"], h["work"], [], [], None, set())
        ids = {x["id"] for x in s["claude"]["skills"]}
        check("shelf: claude plugin ids", "fwis-test-shelf:invoice-chaser" in ids and "my-own" in ids, ids)
        mine = [x for x in s["claude"]["skills"] if x["id"] == "my-own"][0]
        theirs = [x for x in s["claude"]["skills"] if x["id"] == "fwis-test-shelf:recipe-scaler"][0]
        check("shelf: personal skill is own", mine["own"] is True)
        check("shelf: installed plugin is someone else's", theirs["own"] is False)
        check("shelf: codex hides descriptions by default", s["codex"]["settings"]["descriptions_hidden"] is True)
        llama = [x for x in s["codex"]["skills"] if x["name"] == "llama-trivia"][0]
        check("shelf: codex skill turned off in config", llama["enabled"] is False, llama)
        rel = [x for x in s["claude"]["skills"] if x["name"] == "release-notes"][0]
        check("shelf: one-app skill marked", rel["only_here"] is True)
        common.write_json(os.path.join(h["claude"], "settings.json"),
                          {"enabledPlugins": {"fwis-test-shelf-claude-only@local": False}})
        with open(os.path.join(h["codex"], "config.toml"), "w") as f:
            f.write("[features]\nomit_skill_descriptions = false\n")
        s = read_shelf.build(["claude", "codex"], h["claude"], h["codex"], h["home"], h["work"], [], [], None,
                             {"fwis-test-shelf"})
        rel = [x for x in s["claude"]["skills"] if x["name"] == "release-notes"][0]
        check("shelf: plugin turned off in settings", rel["enabled"] is False)
        check("shelf: codex descriptions on", s["codex"]["settings"]["descriptions_hidden"] is False)
        theirs = [x for x in s["claude"]["skills"] if x["id"] == "fwis-test-shelf:recipe-scaler"][0]
        check("shelf: --own-plugin makes a plugin own", theirs["own"] is True)
        s = read_shelf.build(["claude"], h["claude"], h["codex"], h["home"], h["work"], [], [],
                             os.path.join(FIX, "transcripts", "claude-fired.jsonl"), set())
        listed = {x["id"]: x.get("listed") for x in s["claude"]["skills"]}
        check("shelf: init list marks listed skills", listed.get("fwis-test-shelf:recipe-scaler") is True and
              listed.get("fwis-test-shelf:llama-trivia") is False, listed)
    finally:
        shutil.rmtree(tmp)


def check_claude_refused_skill_call():
    lines = [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Skill",
                                                       "input": {"skill": "p:invoke-chaser"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                                                  "content": "Unknown skill: p:invoke-chaser"}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Skill",
                                                       "input": {"skill": "p:invoice-chaser"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2",
                                                  "content": "Launching skill: p:invoice-chaser"}]}},
        {"type": "result", "subtype": "error_max_turns", "is_error": True},
    ]
    r = detect_fired.claude_fired("\n".join(json.dumps(x) for x in lines))
    check("detect: a refused Skill call does not count", r["fired"] == ["p:invoice-chaser"] and r["status"] == "seen", r)


def check_codex_isolation():
    import run_codex
    a = {"model": None, "show_descriptions": False, "skill_off": None, "app_args": []}
    off = ["-c", 'mcp_servers.cua_repl={command="/usr/bin/true",enabled=false}']
    cmd = run_codex.command(a, {}, "hello", off)
    check("codex run: connectors off", cmd[cmd.index("--disable") + 1] == "apps", cmd)
    check("codex run: MCP stubs passed", off[1] in cmd and cmd[-1] == "hello", cmd)
    tmp = tempfile.mkdtemp()
    try:
        for v in ("0.1.9", "0.1.10"):
            d = os.path.join(tmp, "plugins", "cache", "mk", "p", v, "skills", "s")
            os.makedirs(d)
            with open(os.path.join(d, "SKILL.md"), "w") as f:
                f.write("---\nname: s\ndescription: S.\n---\n")
        roots = read_shelf.codex_plugin_roots(tmp)
        os.makedirs(os.path.join(tmp, "home"))
        sh = read_shelf.codex_shelf(tmp, os.path.join(tmp, "home"), os.path.join(tmp, "home"), [], set())
        check("shelf: codex cache plugin named by folder, not version",
              [x["id"] for x in sh["skills"]] == ["p:s"], [x["id"] for x in sh["skills"]])
        check("shelf: codex cache gives newest version once", roots == [os.path.join(tmp, "plugins", "cache", "mk", "p", "0.1.10")], roots)
    finally:
        shutil.rmtree(tmp)


# ---------- detection ----------

def check_detect():
    t = os.path.join(FIX, "transcripts")
    d = detect_fired.claude_fired(text(os.path.join(t, "claude-fired.jsonl")))
    check("claude: Skill call", d["first"] == "fwis-test-shelf:recipe-scaler" and d["status"] == "seen", d)
    d = detect_fired.claude_fired(text(os.path.join(t, "claude-none.jsonl")))
    check("claude: no skill", d["first"] is None and d["status"] == "seen", d)
    d = detect_fired.claude_fired(text(os.path.join(t, "claude-api-error.jsonl")))
    check("claude: a failed run is unknown, not 'none'", d["status"] == "unknown" and "api_error" in d["detection"], d)
    d = detect_fired.claude_fired(text(os.path.join(t, "claude-cut-off.jsonl")))
    check("claude: cut off is unknown", d["status"] == "unknown", d)
    skills = [{"id": "recipe-scaler", "name": "recipe-scaler", "path": "/h/.agents/skills/recipe-scaler/SKILL.md"},
              {"id": "meeting-notes", "name": "meeting-notes", "path": "/h/.agents/skills/meeting-notes/SKILL.md"},
              {"id": "meeting-recap", "name": "meeting-recap", "path": "/h/.agents/skills/meeting-recap/SKILL.md"}]
    d = detect_fired.codex_fired(text(os.path.join(t, "codex-fired.jsonl")), skills)
    check("codex: SKILL.md read", d["first"] == "recipe-scaler" and d["status"] == "seen", d)
    d = detect_fired.codex_fired(text(os.path.join(t, "codex-peek-only.jsonl")), skills)
    check("codex: peek and search are not a fire", d["fired"] == [] and d["status"] == "seen", d)
    d = detect_fired.codex_fired(text(os.path.join(t, "codex-cd-then-read.jsonl")), skills)
    check("codex: order kept", d["fired"] == ["meeting-recap", "meeting-notes"], d)
    d = detect_fired.codex_fired("", skills)
    check("codex: empty is unknown", d["status"] == "unknown", d)


# ---------- grading, cost, state ----------

def fake_results():
    runs = []

    def add(app, ask, firsts, p="full"):
        for i, f in enumerate(firsts, 1):
            runs.append({"pass": p, "app": app, "ask": ask, "run": i, "first": f, "fired": [f] if f else [],
                         "status": "seen", "cost_usd": 0.05 if app == "claude" else None,
                         "tokens": {} if app == "claude" else {"input_tokens": 1000, "output_tokens": 10}})
    add("claude", "a1", ["p:recipe-scaler"] * 3)
    add("claude", "a3", [None, None, "p:invoice-chaser"])
    add("claude", "a5", ["p:meeting-notes", "p:meeting-recap", "p:meeting-notes"])
    add("claude", "a8", [None, "p:recipe-scaler", "p:recipe-scaler"])
    add("claude", "a3", ["p:invoice-chaser"] * 3, "fix-1")
    return {"version": 1, "runs": runs}


def small_inputs():
    asks = {"asks": [{"id": "a1", "text": "double the recipe", "expected": "recipe-scaler", "confirmed": True},
                     {"id": "a3", "text": "chase the invoice", "expected": "invoice-chaser", "confirmed": True},
                     {"id": "a5", "text": "summarise the meeting", "expected": "meeting-notes", "confirmed": True},
                     {"id": "a7", "text": "write release notes", "expected": "release-notes", "confirmed": True},
                     {"id": "a8", "text": "capital of portugal", "expected": "none", "confirmed": True}]}

    def sk(name, app):
        return {"id": "p:" + name if app == "claude" else name, "name": name, "enabled": True, "implicit": True,
                "hash": "h-" + name, "path": "/x/%s/SKILL.md" % name}
    names = ["recipe-scaler", "invoice-chaser", "meeting-notes", "meeting-recap", "llama-trivia"]
    shelf = {"claude": {"skills": [sk(n, "claude") for n in names + ["release-notes"]], "settings": {}},
             "codex": {"skills": [sk(n, "codex") for n in names], "settings": {"descriptions_hidden": True}}}
    return asks, shelf


def check_grade_cost_state():
    asks, shelf = small_inputs()
    g = grade.grade(asks, shelf, fake_results())
    c = g["apps"]["claude"]
    rows = {r["ask"]: r for r in c["rows"]}
    check("grade: 3 of 3 passes", rows["a1"]["result"] == "pass")
    check("grade: before is the full pass", rows["a3"]["before"]["result"] == "miss" and rows["a3"]["before"]["hits"] == 1)
    check("grade: after is the latest fix", rows["a3"]["result"] == "pass" and rows["a3"]["after"]["passname"] == "fix-1")
    check("grade: 2 of 3 passes but unstable", rows["a5"]["result"] == "pass" and rows["a5"]["after"]["unstable"])
    check("grade: fired when it shouldn't", rows["a8"]["result"] == "fired when it shouldn't")
    check("grade: competing pair", [p["skills"] for p in c["competing"]] == [["meeting-notes", "meeting-recap"]],
          c["competing"])
    check("grade: never fired", "p:llama-trivia" in c["never_fired"] and "p:recipe-scaler" not in c["never_fired"],
          c["never_fired"])
    codex_rows = {r["ask"]: r for r in g["apps"]["codex"]["rows"]}
    check("grade: only in the other app", codex_rows["a7"]["result"] == "only in Claude Code", codex_rows["a7"])
    check("grade: codex predicted only with no runs", g["apps"]["codex"]["predicted_only"] is True)
    check("grade: scores", c["score_before"] == [2, 4] and c["score_after"] == [3, 4],
          (c["score_before"], c["score_after"]))
    check("grade: failed asks", grade.failed_asks(g) == ["a8"], grade.failed_asks(g))
    e = cost.estimate(asks, 3, ["claude", "codex"])
    check("cost: guess before any run", e["claude"]["per_session_usd"] == 0.10 and e["claude"]["sessions"] == 15, e)
    e = cost.estimate(asks, 3, ["claude", "codex"], fake_results(), "full")
    check("cost: from real runs", e["claude"]["per_session_usd"] == 0.05 and e["claude"]["suggested_ceiling_usd"] == 1, e)
    t = cost.total(fake_results())
    check("cost: totals", t["claude_usd"] == 0.75, t)
    tmp = tempfile.mkdtemp()
    try:
        state.save(tmp, asks, shelf, g)
        shelf2 = json.loads(json.dumps(shelf))
        for s in shelf2["claude"]["skills"]:
            if s["name"] == "meeting-recap":
                s["hash"] = "changed"
        new = {"asks": [{"id": "a1", "text": "Double the recipe!", "expected": None},
                        {"id": "a2", "text": "make a llama joke", "expected": None}]}
        p = state.plan(tmp, new, shelf2)
        check("state: new ask found", len(p["new_asks"]) == 1 and p["new_ask_texts"][p["new_asks"][0]] == "make a llama joke",
              p)
        check("state: changed skill", p["changed"]["claude"]["changed"] == ["p:meeting-recap"], p["changed"])
        check("state: competitor's asks rerun", p["rerun_asks"] == ["a5"], p["rerun_asks"])
        check("state: full run size", p["full_run_asks"] == 6, p["full_run_asks"])
        m = state.merged(tmp, new)
        check("state: merged ids continue", [a["id"] for a in m["asks"]][-1] == "a9", [a["id"] for a in m["asks"]])
    finally:
        shutil.rmtree(tmp)


# ---------- cases from the code review, kept as regressions ----------

def check_review_cases():
    rx = strip_private.name_patterns({"Will Dev"})
    leaks = {
        "ANTHROPIC_API_KEY=abc123short": "abc123short",
        "GITHUB_TOKEN=abc123xyz789": "abc123xyz789",
        '{"api_key": "abc"}': '"abc"',
        "run --token abc now": "abc",
        "Authorization: Bearer abcdefgh1234": "abcdefgh1234",
        "sk_live_abcdefghijklmnop": "sk_live",
        "glpat-abcdefghij12": "glpat-",
        "hf_abcdefghijklmnopqrstuv": "hf_abc",
        "call (555) 123-4567": "123-4567",
    }
    for sample, secret in leaks.items():
        out = strip_private.clean(sample, rx)
        check("review: strip %s" % sample[:20], secret not in out, out)
    for sample in ("I will fix the dev server", "meet 2024-12-19 10:30 at 192.168.1.10", "install @types/node",
                   "the token in the header is wrong"):
        check("review: keep '%s'" % sample, strip_private.clean(sample, rx) == sample, strip_private.clean(sample, rx))
    check("review: capitalised name part stripped", strip_private.clean("Will said so", rx) == "[name] said so")
    fm = common.frontmatter("---\nname: x\ndescription: Use this when\n  or a recap.\nlicense: MIT\n---\n")
    check("review: wrapped plain description", fm.get("description") == "Use this when or a recap.", fm)
    tmp = tempfile.mkdtemp()
    try:
        paths = []
        for where in ("personal", "project"):
            p = os.path.join(tmp, where, "notes", "SKILL.md")
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as f:
                f.write("---\nname: notes\ndescription: Use this when\n  or a recap.\nlicense: MIT\n---\n# %s\n" % where)
            paths.append(p)
        common.set_description(paths[0], "New one.")
        check("review: rewrite drops the wrapped line", "or a recap" not in text(paths[0]) and
              common.read_skill(paths[0])["description"] == "New one." and "license: MIT" in text(paths[0]), text(paths[0]))
        check("review: backups don't collide", rewrite.backup_name(paths[0]) != rewrite.backup_name(paths[1]))
        start = __import__("time").time()
        out, err, _ = runner.run_process([sys.executable, "-c", "import subprocess, time; subprocess.Popen(['sleep', '30']);"
                                          " print('x', flush=True); time.sleep(30)"], tmp, dict(os.environ), 2)
        took = __import__("time").time() - start
        check("review: timeout stops the child's children too", took < 8 and err and "stopped" in err, (took, err))
        res = os.path.join(tmp, "r.json")
        base = {"pass": "skill-off", "app": "claude", "ask": "a5", "run": 1, "status": "seen"}
        runner.merge_results(res, [dict(base, skill_off="x")], {"pass": "skill-off", "app": "claude", "skill_off": "x"})
        runner.merge_results(res, [dict(base, skill_off="y")], {"pass": "skill-off", "app": "claude", "skill_off": "y"})
        check("review: skill-off checks on one ask both kept", len(common.read_json(res)["runs"]) == 2)
        runner.merge_results(res, [dict(base, skill_off="x", status="not-run")], {"pass": "skill-off", "app": "claude"})
        kept = [r for r in common.read_json(res)["runs"] if r["skill_off"] == "x"]
        check("review: a not-run row never replaces a real run", len(kept) == 1 and kept[0]["status"] == "seen", kept)
    finally:
        shutil.rmtree(tmp)
    check("review: one readable run of three is too few",
          grade.judge([{"status": "seen", "first": "x"}, {"status": "error"}, {"status": "error"}], "x")["result"]
          == "too few readable runs")
    skills = [{"id": "notes", "name": "notes", "path": "/h/.agents/skills/notes/SKILL.md"}]
    d = detect_fired.codex_fired('{"type":"turn.started"}\n{"type":"turn.failed","error":{"message":"x"}}\n', skills)
    check("review: codex turn.failed is unknown", d["status"] == "unknown", d)
    d = detect_fired.codex_fired('{"type":"item.completed","item":{"type":"user_message","text":"why is $PATH empty, $20"}}\n'
                                 '{"type":"turn.completed"}\n', skills)
    check("review: $WORD that names no skill is not a fire", d["fired"] == [], d)
    reads = common.skill_reads
    check("review: plain head is a peek", reads("head ~/.agents/skills/x/SKILL.md") == [])
    check("review: cat piped into head is a peek", reads("cat ~/.agents/skills/x/SKILL.md | head -5") == [])
    check("review: env bash -lc unwrapped", reads("/usr/bin/env bash -lc 'cat /a/skills/x/SKILL.md'") != [])
    a = runner.parse(["run", "--pass", "quick"], extra_flags=("--budget-usd", "--max-turns", "--save-transcripts"),
                     extra_lists=("--plugin-dir",))
    cmd = run_claude.command(a, "- add tests", 1.0)
    check("review: ask after --", cmd[-2:] == ["--", "- add tests"], cmd[-3:])
    asks = {"asks": [{"id": "a1", "text": "x", "expected": "s", "confirmed": True},
                     {"id": "a2", "text": "y", "expected": None, "confirmed": False}]}
    tmp = tempfile.mkdtemp()
    try:
        common.write_json(os.path.join(tmp, "asks.json"), asks)
        common.write_json(os.path.join(tmp, "shelf.json"), {"claude": {"skills": []}})
        a["asks"], a["shelf"] = os.path.join(tmp, "asks.json"), os.path.join(tmp, "shelf.json")
        _, _, rows = runner.load(a, "claude")
        check("review: unconfirmed asks are not run", [r["id"] for r in rows] == ["a1"], rows)
        os.makedirs(os.path.join(tmp, ".fires-when-it-should"))
        common.write_json(os.path.join(tmp, ".fires-when-it-should", "state.json"),
                          {"asks": [{"id": "a1", "text": "x", "expected": "s"}]})
        common.write_json(os.path.join(tmp, ".fires-when-it-should", "results.json"),
                          {"runs": [{"ask": "a10", "pass": "full", "app": "claude"}]})
        m = state.merged(tmp, {"asks": [{"id": "a1", "text": "brand new"}]})
        check("review: new ids start above dropped ones", m["asks"][-1]["id"] == "a11", m["asks"])
    finally:
        shutil.rmtree(tmp)


# ---------- whole flow with stand-in apps ----------

def run(script, *args, env):
    p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args), env=env,
                       capture_output=True, text=True, cwd=env["HOME"])
    if p.returncode != 0:
        raise AssertionError("%s failed: %s %s" % (script, p.stdout, p.stderr))
    return p.stdout


def check_end_to_end(write):
    tmp = tempfile.mkdtemp(prefix="fwis-check-")
    try:
        h = make_homes(tmp)
        env = dict(os.environ)
        env.update({"HOME": h["home"], "CLAUDE_CONFIG_DIR": h["claude"], "CODEX_HOME": h["codex"],
                    "FWIS_FAKE_STATE": os.path.join(tmp, "fake-state.json"), "XDG_CONFIG_HOME": os.path.join(tmp, "cfg"),
                    "PATH": os.path.join(ROOT, "tests", "fake_bin") + os.pathsep + env.get("PATH", "")})
        w = lambda name: os.path.join(tmp, name)  # noqa: E731
        plug = ["--plugin-dir", h["main"], "--plugin-dir", h["only"]]
        run("read_shelf.py", "--out", w("shelf.json"), "--cwd", h["work"], *plug, env=env)
        shutil.copy(os.path.join(FIX, "test-shelf", "asks.json"), w("asks.json"))
        base = ["--asks", w("asks.json"), "--shelf", w("shelf.json"), "--out", w("results.json")]
        out = run("run_claude.py", "count", "--asks", w("asks.json"), "--shelf", w("shelf.json"), "--pass", "quick",
                  env=env)
        check("e2e: count", json.loads(out)["sessions"] == 10, out)
        run("run_claude.py", "run", *base, "--pass", "quick", "--budget-usd", "1", *plug, env=env)
        est = json.loads(run("cost.py", "estimate", "--asks", w("asks.json"), "--runs", "3", "--results",
                             w("results.json"), env=env))
        check("e2e: estimate from quick pass", est["claude"]["per_session_usd"] == 0.02 and est["codex"]["sessions"] == 30,
              est)
        run("run_claude.py", "run", *base, "--pass", "full", "--runs", "3", "--budget-usd", "5", *plug, env=env)
        run("run_codex.py", "run", *base, "--pass", "full", "--runs", "3", env=env)
        g = grade.grade(common.read_json(w("asks.json")), common.read_json(w("shelf.json")),
                        common.read_json(w("results.json")))
        cl, cx = g["apps"]["claude"], g["apps"]["codex"]
        check("e2e: planted miss found", {"a3", "a4"} <= set(cl["misses"]), cl["misses"])
        check("e2e: planted pair found in both apps",
              [p["skills"] for p in cl["competing"]] == [["meeting-notes", "meeting-recap"]] and
              [p["skills"] for p in cx["competing"]] == [["meeting-notes", "meeting-recap"]],
              (cl["competing"], cx["competing"]))
        check("e2e: planted never-fire found in both apps",
              "fwis-test-shelf:llama-trivia" in cl["never_fired"] and "llama-trivia" in cx["never_fired"],
              (cl["never_fired"], cx["never_fired"]))
        a7 = [r for r in cx["rows"] if r["ask"] == "a7"][0]
        check("e2e: one-app skill not a miss", a7["result"] == "only in Claude Code", a7)
        check("e2e: ceiling respected", common.read_json(w("results.json"))["passes"][-2]["spent_usd"] <= 5)
        # fix round 1: rewrite the user's own skills, then rerun the failed asks and the pair's asks
        rewrites = []
        for skill, new in (("invoice-chaser", "Use this skill whenever a user says chase an overdue invoice, or write a "
                                              "reminder for an unpaid invoice."),
                           ("meeting-recap", "Use this skill whenever a user says recap, catch me up, or what did I "
                                             "miss in a standup.")):
            path = os.path.join(h["main"], "skills", skill, "SKILL.md")
            before = common.read_skill(path)["description"]
            common.set_description(path, new)
            rewrites.append({"skill": skill, "app": "claude", "round": 1, "before": before, "after": new,
                             "saved": True, "result": "saved after a yes"})
        common.write_json(w("rewrites.json"), rewrites)
        failed = run("grade.py", "--asks", w("asks.json"), "--shelf", w("shelf.json"), "--results", w("results.json"),
                     "--failed", env=env).strip()
        only = ",".join(sorted(set(failed.split(",")) | {"a5", "a6", "a10"}, key=lambda x: int(x[1:])))
        run("read_shelf.py", "--out", w("shelf.json"), "--cwd", h["work"], *plug, env=env)
        run("run_claude.py", "run", *base, "--pass", "fix-1", "--runs", "3", "--only", only, "--budget-usd", "2", *plug,
            env=env)
        run("run_codex.py", "run", *base, "--pass", "desc-on", "--runs", "3", "--show-descriptions", env=env)
        g = grade.grade(common.read_json(w("asks.json")), common.read_json(w("shelf.json")),
                        common.read_json(w("results.json")))
        cl = g["apps"]["claude"]
        check("e2e: fix round clears the miss", cl["misses"] == [] and cl["score_after"] == [10, 10],
              (cl["misses"], cl["score_after"]))
        check("e2e: before score kept", cl["score_before"][0] <= 8 and cl["score_before"][1] == 10, cl["score_before"])
        check("e2e: descriptions-on pass graded", len(g["apps"]["codex"]["desc-on"]) == 9, g["apps"]["codex"].get("desc-on"))
        # report, saved state and a rerun plan
        run("write_report.py", "--asks", w("asks.json"), "--shelf", w("shelf.json"), "--results", w("results.json"),
            "--rewrites", w("rewrites.json"), "--out", w("report.md"), "--date", "2026-12-19", env=env)
        report = text(w("report.md"))
        for heading in ("## Score", "## Each ask in Claude Code", "## Each ask in Codex", "## Misses", "## Competing pairs",
                        "## Never fired", "## May add nothing", "## Rewrites before and after", "## Cost",
                        "## Codex setting", "## Only in one app"):
            check("e2e: report has %s" % heading, heading in report)
        expected = os.path.join(FIX, "expected-report.md")
        if write:
            with open(expected, "w", encoding="utf-8") as f:
                f.write(report)
        check("e2e: report matches the expected report", os.path.exists(expected) and text(expected) == report,
              "rerun with --write after checking the change by hand")
        run("state.py", "set-folder", w("reports"), env=env)
        where = run("state.py", "where", env=env).strip()
        check("e2e: folder remembered", where == w("reports"), where)
        common.write_json(w("grades.json"), g)
        run("state.py", "save", "--folder", w("reports"), "--asks", w("asks.json"), "--shelf", w("shelf.json"),
            "--grades", w("grades.json"), env=env)
        common.write_json(w("new-asks.json"), {"asks": [{"id": "a1", "text": "Tell me a llama fact", "expected": None}]})
        out = json.loads(run("state.py", "plan", "--folder", w("reports"), "--asks", w("new-asks.json"), "--shelf",
                             w("shelf.json"), "--out", w("plan.json"), env=env))
        check("e2e: rerun finds the new ask and offers a full run", out["new_asks"] == ["a11"] and out["full_run_asks"] == 11,
              out)
        # A run with no cost figure is counted at its whole cap, so the ceiling still holds.
        nocost = dict(env, FWIS_FAKE_NO_COST="1")
        run("run_claude.py", "run", "--asks", w("asks.json"), "--shelf", w("shelf.json"), "--out", w("nocost.json"),
            "--pass", "quick", "--budget-usd", "1", *plug, env=nocost)
        rows = common.read_json(w("nocost.json"))["runs"]
        check("e2e: ceiling holds when runs report no cost",
              sum(1 for r in rows if r["status"] != "not-run") == 4 and len(rows) == 10, [r["status"] for r in rows])
        leftovers = [x for x in os.listdir(tmp) if x.startswith("fwis-run-")]
        check("e2e: no run folders left behind", not leftovers, leftovers)
    finally:
        shutil.rmtree(tmp)
    stray = [x for x in os.listdir(tempfile.gettempdir()) if x.startswith("fwis-run-")]
    check("e2e: no run folders left in the temp folder", not stray, stray)


# ---------- the package itself ----------

def check_package():
    for app in (".claude-plugin", ".codex-plugin"):
        m = common.read_json(os.path.join(ROOT, app, "plugin.json"))
        check("manifest %s reads" % app, m and m.get("name") == "fires-when-it-should", m)
        check("manifest %s version" % app, m and m.get("version") == common.VERSION, m and m.get("version"))
    skill = common.read_skill(os.path.join(ROOT, "skills", "fires-when-it-should", "SKILL.md"))
    check("skill has a name and description", skill and skill["name"] == "fires-when-it-should" and skill["description"])
    check("description under 1024 characters", skill and len(skill["description"]) <= 1024)
    body = text(os.path.join(ROOT, "skills", "fires-when-it-should", "SKILL.md"))
    check("SKILL.md under 500 lines", body.count("\n") < 500)
    for p in ("gather-asks.md", "check-shelf.md", "fix.md", "report.md"):
        path = os.path.join(ROOT, "skills", "fires-when-it-should", "playbooks", p)
        check("playbook %s exists" % p, os.path.exists(path))
        if os.path.exists(path):
            check("SKILL.md points to %s" % p, "playbooks/" + p in body)
    for name in sorted(os.listdir(SCRIPTS)):
        if name.endswith(".py"):
            try:
                compile(text(os.path.join(SCRIPTS, name)), name, "exec")
                ok = True
            except SyntaxError:
                ok = False
            check("script compiles: %s" % name, ok)
    readme = text(os.path.join(ROOT, "README.md"))
    expected = text(os.path.join(FIX, "expected-report.md"))
    block = readme.split("## Worked example", 1)[1].split("```", 2)[1]
    rows = [ln for ln in block.splitlines() if ln.startswith("| ") and "---" not in ln and "Ask |" not in ln
            and "App |" not in ln]
    check("README example rows come from the expected report", rows and all(r in expected for r in rows),
          [r for r in rows if r not in expected])
    docs = [os.path.join(ROOT, "README.md"), os.path.join(ROOT, "skills", "fires-when-it-should", "SKILL.md")] + [
        os.path.join(ROOT, "skills", "fires-when-it-should", "playbooks", p) for p in
        ("gather-asks.md", "check-shelf.md", "fix.md", "report.md")]
    for d in docs:
        body = text(d)
        check("no em dash in %s" % os.path.basename(d), "\u2014" not in body)
        for script in set(__import__("re").findall(r"SCRIPTS/([a-z_]+\.py)", body)):
            check("%s names a real script: %s" % (os.path.basename(d), script),
                  os.path.exists(os.path.join(SCRIPTS, script)))
    for root, _, files in os.walk(ROOT):
        if "/.git" in root or "/tests/" in root + "/":
            continue
        for f in files:
            if f.endswith((".pyc", ".tmp")) or f == ".DS_Store":
                check("no leftovers", False, os.path.join(root, f))


def main():
    write = "--write" in sys.argv
    for fn in (check_common, check_strip, check_history, check_shelf, check_claude_refused_skill_call, check_codex_isolation, check_detect, check_grade_cost_state,
               check_review_cases,
               lambda: check_end_to_end(write), check_package):
        try:
            fn()
        except Exception as e:  # a check that crashes is a failed check
            import traceback
            traceback.print_exc()
            check(getattr(fn, "__name__", "check"), False, repr(e))
    print("%d checks passed, %d failed." % (PASSED[0], len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
