#!/usr/bin/env python3
"""Fires When It Should: list the skills installed in Claude Code and Codex.

Usage:
  python3 read_shelf.py --out SHELF.json [--apps claude,codex] [--cwd DIR]
                        [--claude-home DIR] [--codex-home DIR] [--home DIR]
                        [--plugin-dir DIR ...] [--codex-plugin-dir DIR ...]
                        [--claude-init STREAM.jsonl] [--own-plugin NAME ...]

Claude Code: personal skills (~/.claude/skills), project skills (CWD/.claude/skills)
and installed plugins (~/.claude/plugins/installed_plugins.json), minus plugins
turned off in settings. --claude-init takes the stream-json output of one
`claude -p` run; its start-of-run list is what the model really sees, and the
shelf is checked against it.

Codex: ~/.agents/skills, .agents/skills from CWD up to the repo root,
$CODEX_HOME/skills, /etc/codex/skills and the skills of installed, turned-on
plugins (`codex plugin list --json`, read from $CODEX_HOME/plugins/cache). Also reads whether Codex hides skill descriptions
(the default since 0.176.0) and which skills config.toml turns off.

Each skill is marked own (the user's to edit: personal or project skills and
plugins named with --own-plugin) or not (someone else's plugin, never edited).
"""
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

LISTING_CHARS_CLAUDE = 8000   # about 1% of a 200k-token context; an estimate
LISTING_CHARS_CODEX = 8000    # Codex's stated fallback budget when the context size is unknown
DESC_LIMIT = 1024


def skill_dirs(root):
    return sorted(glob.glob(os.path.join(root, "*", "SKILL.md")))


def plugin_name(plugin_root, manifest_dir):
    data = common.read_json(os.path.join(plugin_root, manifest_dir, "plugin.json"), {}) or {}
    return data.get("name") or os.path.basename(os.path.normpath(plugin_root))


def implicit_allowed(skill_md):
    """Codex: agents/openai.yaml can stop a skill from firing on its own."""
    y = os.path.join(os.path.dirname(skill_md), "agents", "openai.yaml")
    try:
        with open(y, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return True
    m = re.search(r"allow_implicit_invocation:\s*(true|false)", text)
    return not (m and m.group(1) == "false")


def entry(skill_md, app, source, own, plugin=None, enabled=True):
    s = common.read_skill(skill_md)
    if not s:
        return None
    sid = "%s:%s" % (plugin, s["name"]) if plugin else s["name"]
    return {"id": sid, "name": s["name"], "plugin": plugin, "app": app, "source": source, "own": own,
            "enabled": enabled, "implicit": implicit_allowed(skill_md) if app == "codex" else True,
            "path": s["path"], "description": s["description"], "desc_chars": len(s["description"]),
            "hash": s["hash"]}


# ---------- Claude Code ----------

def claude_settings(home, cwd):
    merged = {"enabledPlugins": {}, "skillOverrides": {}}
    for p in (os.path.join(home, "settings.json"), os.path.join(cwd, ".claude", "settings.json"),
              os.path.join(cwd, ".claude", "settings.local.json")):
        data = common.read_json(p, {}) or {}
        for k in merged:
            if isinstance(data.get(k), dict):
                merged[k].update(data[k])
    return merged


def installed_claude_plugins(home):
    data = common.read_json(os.path.join(home, "plugins", "installed_plugins.json"), {}) or {}
    plugins = data.get("plugins", {}) if isinstance(data, dict) else {}
    out = []
    for key, val in plugins.items():
        rows = val if isinstance(val, list) else [val]
        for row in rows:
            if isinstance(row, dict) and row.get("installPath"):
                out.append((key, os.path.expanduser(row["installPath"])))
                break
    return out


def claude_shelf(home, cwd, extra_dirs, own_plugins):
    settings = claude_settings(home, cwd)
    off = {k for k, v in settings["skillOverrides"].items() if v == "off"}
    skills = []
    for p in skill_dirs(os.path.join(home, "skills")):
        skills.append(entry(p, "claude", "personal", True))
    for p in skill_dirs(os.path.join(cwd, ".claude", "skills")):
        skills.append(entry(p, "claude", "project", True))
    for key, root in installed_claude_plugins(home):
        enabled = settings["enabledPlugins"].get(key, True) is not False
        name = plugin_name(root, ".claude-plugin")
        for p in skill_dirs(os.path.join(root, "skills")):
            skills.append(entry(p, "claude", "plugin", name in own_plugins, name, enabled))
    for root in extra_dirs:
        name = plugin_name(root, ".claude-plugin")
        for p in skill_dirs(os.path.join(root, "skills")):
            skills.append(entry(p, "claude", "plugin-dir", True if not own_plugins else name in own_plugins,
                                name))
    skills = [s for s in skills if s]
    for s in skills:
        if s["name"] in off and s["source"] in ("personal", "project"):
            s["enabled"] = False
    return {"skills": skills, "settings": {"skill_overrides_off": sorted(off)}}


def claude_init_names(path):
    """Skill names from the init event of a `claude -p --output-format stream-json --verbose` run."""
    for ev in common.read_jsonl(path):
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            names = ev.get("skills") or []
            return [n if isinstance(n, str) else n.get("name") for n in names if n]
    return None


# ---------- Codex ----------

def codex_config(home):
    try:
        with open(os.path.join(home, "config.toml"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    hidden = True
    section = ""
    disabled, current = [], None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            section = line.strip("[] ")
            if line.startswith("[[") and section == "skills.config":
                current = {}
                disabled.append(current)
            else:
                current = None
            continue
        m = re.match(r"^([A-Za-z0-9_.\"]+)\s*=\s*(.+)$", line)
        if not m:
            continue
        key, val = m.group(1).strip('"'), m.group(2).strip()
        full = key if not section else section + "." + key
        if full in ("features.omit_skill_descriptions",):
            hidden = val.lower() == "true"
        if current is not None:
            current[key] = val.strip('"').strip("'") if key == "path" else val.lower()
    off_paths = [os.path.expanduser(d.get("path", "")) for d in disabled if d.get("enabled") == "false"]
    return {"descriptions_hidden": hidden, "off_paths": off_paths,
            "note": "Codex hides skill descriptions unless config.toml sets "
                    "[features] omit_skill_descriptions = false." if hidden else "Descriptions are shown."}


def repo_skill_roots(cwd):
    roots, d = [], os.path.abspath(cwd)
    while True:
        roots.append(os.path.join(d, ".agents", "skills"))
        if os.path.exists(os.path.join(d, ".git")):
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return roots



def newest(dirs):
    def key(d):
        return [int(x) if x.isdigit() else x for x in re.split(r"[.+-]", os.path.basename(d))]
    try:
        return sorted(dirs, key=key)[-1] if dirs else None
    except TypeError:
        return sorted(dirs)[-1]


def codex_plugin_roots(home):
    """Codex keeps installed plugins in $CODEX_HOME/plugins/cache/<marketplace>/<plugin>/<version>/.
    The cache also holds old versions and plugins that are no longer installed, so the
    installed, turned-on list comes from `codex plugin list --json` when Codex is there."""
    cache = os.path.join(home, "plugins", "cache")
    installed = None
    try:
        if os.path.realpath(home) != os.path.realpath(common.codex_home()):
            raise OSError("not the live Codex home")
        env = dict(os.environ, CODEX_HOME=home)
        out = subprocess.run(["codex", "plugin", "list", "--json"], capture_output=True, text=True,
                             timeout=60, env=env, stdin=subprocess.DEVNULL)
        if out.returncode == 0:
            installed = [p for p in json.loads(out.stdout).get("installed", []) if p.get("enabled", True)]
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        installed = None
    roots = []
    if installed is not None:
        for p in installed:
            d = newest(glob.glob(os.path.join(cache, p.get("marketplaceName", ""), p.get("name", ""), "*")))
            src = (p.get("source") or {}).get("path")
            d = d or (src if src and os.path.isdir(src) else None)
            if d:
                roots.append(d)
        return roots
    for plug in sorted(glob.glob(os.path.join(cache, "*", "*"))):
        d = newest([v for v in glob.glob(os.path.join(plug, "*")) if os.path.isdir(v)])
        if d:
            roots.append(d)
    return roots


def codex_shelf(home, user_home, cwd, extra_dirs, own_plugins):
    cfg = codex_config(home)
    skills, seen = [], set()

    def add(p, source, own, plugin=None):
        real = os.path.realpath(p)
        if real in seen:
            return
        seen.add(real)
        e = entry(p, "codex", source, own, plugin)
        if e:
            if os.path.normpath(e["path"]) in [os.path.normpath(x) for x in cfg["off_paths"]] or \
                    os.path.normpath(os.path.dirname(e["path"])) in [os.path.normpath(x) for x in cfg["off_paths"]]:
                e["enabled"] = False
            skills.append(e)

    for root in repo_skill_roots(cwd):
        for p in skill_dirs(root):
            add(p, "project", True)
    for p in skill_dirs(os.path.join(user_home, ".agents", "skills")):
        add(p, "personal", True)
    for p in skill_dirs(os.path.join(home, "skills")):
        add(p, "personal", True)
    for p in skill_dirs(os.path.join(home, "skills", ".system")):
        add(p, "system", False)
    for p in skill_dirs("/etc/codex/skills"):
        add(p, "admin", False)
    for root in codex_plugin_roots(home):
        name = plugin_name(root, ".codex-plugin")
        if name == os.path.basename(os.path.normpath(root)) and "%scache%s" % (os.sep, os.sep) in root:
            name = os.path.basename(os.path.dirname(os.path.normpath(root)))  # cache/<market>/<plugin>/<version>
        for p in sorted(glob.glob(os.path.join(root, "**", "skills", "*", "SKILL.md"), recursive=True)):
            add(p, "plugin", bool(name and name in own_plugins), name)
    for root in extra_dirs:
        name = plugin_name(root, ".codex-plugin")
        for p in skill_dirs(os.path.join(root, "skills")):
            add(p, "plugin-dir", True if not own_plugins else name in own_plugins, name)
    return {"skills": skills, "settings": {"descriptions_hidden": cfg["descriptions_hidden"],
                                           "note": cfg["note"], "off_paths": cfg["off_paths"]}}


# ---------- both ----------

def warnings(app, shelf):
    out = []
    live = [s for s in shelf["skills"] if s["enabled"]]
    for s in live:
        if s["desc_chars"] > DESC_LIMIT:
            out.append("%s: description is %d characters, over %d." % (s["id"], s["desc_chars"], DESC_LIMIT))
        if not s["description"]:
            out.append("%s: has no description." % s["id"])
    total = sum(s["desc_chars"] + len(s["name"]) + 4 for s in live)
    budget = LISTING_CHARS_CLAUDE if app == "claude" else LISTING_CHARS_CODEX
    if app == "codex" and shelf["settings"].get("descriptions_hidden"):
        total = sum(len(s["name"]) + 4 for s in live)
    if total > budget:
        out.append("The skill list is about %d characters, over the estimated budget of about %d; "
                   "the app may shorten or drop some descriptions." % (total, budget))
    shelf["listing_chars"] = total
    return out


def build(apps, claude_dir, codex_dir, user_home, cwd, plugin_dirs, codex_plugin_dirs, claude_init, own_plugins):
    result = {"version": 1, "made": common.now_iso(), "cwd": os.path.abspath(cwd)}
    for app in apps:
        if app == "claude":
            shelf = claude_shelf(claude_dir, cwd, plugin_dirs, own_plugins)
            if claude_init:
                names = claude_init_names(claude_init)
                if names is not None:
                    bares = {common.bare(n) for n in names} | set(names)
                    for s in shelf["skills"]:
                        s["listed"] = s["id"] in bares or s["name"] in bares
                    known = {s["id"] for s in shelf["skills"]} | {s["name"] for s in shelf["skills"]}
                    for n in names:
                        if n not in known and common.bare(n) not in known:
                            shelf["skills"].append({"id": n, "name": common.bare(n), "plugin": None, "app": "claude",
                                                    "source": "listed", "own": False, "enabled": True,
                                                    "implicit": True, "path": None, "description": "",
                                                    "desc_chars": 0, "hash": None, "listed": True})
        else:
            shelf = codex_shelf(codex_dir, user_home, cwd, codex_plugin_dirs, own_plugins)
        shelf["warnings"] = warnings(app, shelf)
        result[app] = shelf
    names = {app: {s["name"] for s in result[app]["skills"] if s["enabled"]} for app in apps}
    for app in apps:
        for s in result[app]["skills"]:
            others = [a for a in apps if a != app]
            s["only_here"] = bool(others) and all(s["name"] not in names[a] for a in others)
    return result


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {"--apps": "claude,codex", "--cwd": os.getcwd(), "--claude-home": common.claude_home(),
            "--codex-home": common.codex_home(), "--home": os.path.expanduser("~"), "--out": None,
            "--claude-init": None}
    lists = {"--plugin-dir": [], "--codex-plugin-dir": [], "--own-plugin": []}
    i = 0
    while i < len(argv):
        w = argv[i]
        if w in opts and i + 1 < len(argv):
            opts[w] = argv[i + 1]
            i += 2
        elif w in lists and i + 1 < len(argv):
            lists[w].append(argv[i + 1])
            i += 2
        else:
            print(__doc__.strip())
            return 2
    if not opts["--out"]:
        print(__doc__.strip())
        return 2
    apps = [a.strip() for a in opts["--apps"].split(",") if a.strip()]
    result = build(apps, os.path.expanduser(opts["--claude-home"]), os.path.expanduser(opts["--codex-home"]),
                   os.path.expanduser(opts["--home"]), opts["--cwd"],
                   [os.path.abspath(p) for p in lists["--plugin-dir"]],
                   [os.path.abspath(p) for p in lists["--codex-plugin-dir"]], opts["--claude-init"],
                   set(lists["--own-plugin"]))
    common.write_json(opts["--out"], result)
    for app in apps:
        live = [s for s in result[app]["skills"] if s["enabled"]]
        print("%s: %d skills (%d yours, %d others', %d turned off)." % (
            "Claude Code" if app == "claude" else "Codex", len(live), sum(1 for s in live if s["own"]),
            sum(1 for s in live if not s["own"]), len(result[app]["skills"]) - len(live)))
        if app == "codex":
            print("Codex: " + result[app]["settings"]["note"])
        for w in result[app]["warnings"]:
            print("  warning: " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
