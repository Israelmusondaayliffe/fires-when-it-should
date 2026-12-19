#!/usr/bin/env python3
"""Fires When It Should: remember the report folder, the confirmed asks and the shelf between runs.

Usage:
  python3 state.py where                         print the report folder, if one was picked
  python3 state.py set-folder DIR                pick the report folder (asked once)
  python3 state.py save --folder DIR --asks ASKS.json --shelf SHELF.json --grades GRADES.json
                        [--results RESULTS.json]
  python3 state.py plan --folder DIR --asks NEW_ASKS.json --shelf SHELF.json
                        --out PLAN.json [--merged-out ASKS.json]

The folder choice is kept in ~/.config/fires-when-it-should/config.json
($XDG_CONFIG_HOME is used when set). Everything else lives in the report folder,
in .fires-when-it-should/state.json: the confirmed, cleaned ask list with its
expected skills, a fingerprint of each skill, the competing pairs and the
score from each run; with --results, also results.json, so a rerun can start
from the last runs and only test what changed. Run transcripts are never kept.

`plan` works out a rerun: asks that are new since last time (for the user's
yes), skills that are new, changed or gone, and the asks to run again, which
are the new asks, the asks of changed skills and the asks of the skills they
compete with. It also gives the size of a full run over every ask, kept ones
included, so the deeper run can be offered after every rerun.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "fires-when-it-should", "config.json")


def state_path(folder):
    return os.path.join(folder, ".fires-when-it-should", "state.json")


def fingerprints(shelf):
    out = {}
    for app in ("claude", "codex"):
        if app in shelf:
            out[app] = {s["id"]: s.get("hash") for s in shelf[app]["skills"] if s.get("enabled")}
    return out


def save(folder, asks, shelf, grades, results=None):
    path = state_path(folder)
    if results is not None:
        common.write_json(os.path.join(os.path.dirname(path), "results.json"), results)
    old = common.read_json(path, {}) or {}
    history = old.get("history", [])
    entry = {"when": common.now_iso(), "scores": {}}
    for app, a in (grades or {}).get("apps", {}).items():
        entry["scores"][app] = a.get("score_after")
    history.append(entry)
    competing = {app: [p["skills"] for p in a.get("competing", [])] for app, a in (grades or {}).get("apps", {}).items()}
    kept = [{k: x.get(k) for k in ("id", "text", "apps", "expected", "source")}
            for x in asks["asks"] if x.get("confirmed")]
    data = {"version": 1, "saved": common.now_iso(), "asks": kept, "skills": fingerprints(shelf),
            "competing": competing, "history": history[-20:]}
    common.write_json(path, data)
    return data


def plan(folder, new_asks, shelf):
    st = common.read_json(state_path(folder))
    if not st:
        return {"first_run": True, "new_asks": [a["id"] for a in new_asks["asks"]], "rerun_asks": [],
                "changed": {}, "full_run_asks": len(new_asks["asks"])}
    kept = st["asks"]
    rows = merged(folder, new_asks)["asks"]
    fresh = [a for a in rows if not a.get("kept")]
    now = fingerprints(shelf)
    changed = {}
    for app, skills in now.items():
        before = st["skills"].get(app, {})
        changed[app] = {
            "new": sorted(k for k in skills if k not in before),
            "changed": sorted(k for k in skills if k in before and skills[k] != before[k]),
            "gone": sorted(k for k in before if k not in skills),
        }
    touched = set()
    for app, c in changed.items():
        names = {common.bare(x) for x in c["new"] + c["changed"] + c["gone"]}
        for pair in st.get("competing", {}).get(app, []):
            if names & {common.bare(x) for x in pair}:
                names |= {common.bare(x) for x in pair}
        touched |= names
    rerun = [a["id"] for a in kept if a.get("expected") and common.bare(a["expected"]) in touched]
    return {"first_run": False, "kept_asks": len(kept), "new_asks": [a["id"] for a in fresh],
            "new_ask_texts": {a["id"]: a["text"] for a in fresh}, "changed": changed, "rerun_asks": rerun,
            "full_run_asks": len(kept) + len(fresh), "last_scores": (st.get("history") or [{}])[-1].get("scores")}


def merged(folder, new_asks):
    """Kept asks first (with their confirmed expected skills), then the new ones, with fresh ids."""
    st = common.read_json(state_path(folder)) or {"asks": []}
    known = {common.norm_text(a["text"]) for a in st["asks"]}
    rows = [dict(a, confirmed=True, kept=True) for a in st["asks"]]
    old_runs = (common.read_json(os.path.join(os.path.dirname(state_path(folder)), "results.json")) or {}).get("runs", [])
    # New ids start above every id used before, kept or dropped, so an old run never lands on a new ask.
    used = [a["id"] for a in rows] + [r["ask"] for r in old_runs]
    n = max([int(i[1:]) for i in used if i[1:].isdigit()] + [0])
    for a in new_asks["asks"]:
        if common.norm_text(a["text"]) in known:
            continue
        n += 1
        rows.append(dict(a, id="a%d" % n, kept=False))
    return {"version": 1, "made": common.now_iso(), "asks": rows}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__.strip())
        return 2
    cmd = argv[0]
    if cmd == "where":
        cfg = common.read_json(config_path(), {}) or {}
        if cfg.get("report_folder"):
            print(cfg["report_folder"])
            return 0
        print("")
        return 1
    if cmd == "set-folder" and len(argv) == 2:
        folder = os.path.abspath(os.path.expanduser(argv[1]))
        os.makedirs(folder, exist_ok=True)
        common.write_json(config_path(), {"report_folder": folder})
        print(folder)
        return 0
    opts = {"--folder": None, "--asks": None, "--shelf": None, "--grades": None, "--results": None, "--out": None,
            "--merged-out": None}
    for i in range(1, len(argv) - 1, 2):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
    if cmd == "save" and opts["--folder"] and opts["--asks"] and opts["--shelf"]:
        data = save(opts["--folder"], common.read_json(opts["--asks"]), common.read_json(opts["--shelf"]),
                    common.read_json(opts["--grades"], {}) if opts["--grades"] else {},
                    common.read_json(opts["--results"]) if opts["--results"] else None)
        print("Kept %d confirmed asks in %s." % (len(data["asks"]), state_path(opts["--folder"])))
        return 0
    if cmd == "plan" and opts["--folder"] and opts["--asks"] and opts["--shelf"] and opts["--out"]:
        new_asks = common.read_json(opts["--asks"])
        p = plan(opts["--folder"], new_asks, common.read_json(opts["--shelf"]))
        common.write_json(opts["--out"], p)
        if opts["--merged-out"]:
            common.write_json(opts["--merged-out"], merged(opts["--folder"], new_asks))
        print(json.dumps({k: p[k] for k in ("first_run", "new_asks", "rerun_asks", "full_run_asks")}))
        return 0
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main())
