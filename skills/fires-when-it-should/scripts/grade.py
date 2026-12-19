#!/usr/bin/env python3
"""Fires When It Should: grade the runs.

Usage:
  python3 grade.py --asks ASKS.json --shelf SHELF.json --results RESULTS.json
                   [--fired FIRED.json] [--out GRADES.json] [--failed]

For each app and ask: the expected skill against the skill that fired, as
"x of n". An ask passes when the expected skill (or no skill, for "none") is
picked in at least 2 of 3 runs. Asks whose pick changes between runs are
unstable. An ask whose expected skill isn't on that app's shelf is marked
"only in" the other app and left out of that app's score. An app where no run
could be read is "predicted only".

Before is the full pass (or the quick pass if there was no full one); after is
the newest run of each ask across the full, fix, retry and rerun passes.
--failed prints the ask ids that failed in their latest pass, for the next fix round.
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

ORDER = ["quick", "full", "rerun", "fix-1", "fix-2", "fix-3", "retry"]
SIDE = ("desc-on", "skill-off")
APPS = ("claude", "codex")
APP_NAMES = {"claude": "Claude Code", "codex": "Codex"}


def runs_for(results, app, ask, passes):
    return [r for r in results.get("runs", []) if r["app"] == app and r["ask"] == ask and r["pass"] in passes]


def pick_pass(results, app, ask, which):
    have = {r["pass"] for r in results.get("runs", []) if r["app"] == app and r["ask"] == ask}
    if which == "before":
        for p in ("full", "quick", "rerun"):
            if p in have:
                return p
        return None
    newest = {}
    for r in results.get("runs", []):
        if r["app"] == app and r["ask"] == ask and r["pass"] in ORDER and r["pass"] != "quick":
            newest[r["pass"]] = max(newest.get(r["pass"], ""), r.get("when") or "")
    if newest:
        return max(newest, key=lambda p: (newest[p], ORDER.index(p)))
    return "quick" if "quick" in have else None


def judge(runs, expected):
    seen = [r for r in runs if r.get("status") == "seen"]
    n = len(seen)
    if not n:
        return {"n": 0, "hits": 0, "result": "unknown", "picks": {}, "unstable": False}
    if len(runs) >= 2 and n < 2:
        return {"n": n, "hits": 0, "result": "too few readable runs", "picks": {}, "unstable": False,
                "too_few": True}
    picks = Counter(common.bare(r.get("first")) if r.get("first") else "none" for r in seen)
    want = common.bare(expected) if expected and expected != "none" else "none"
    hits = picks.get(want, 0)
    ok = hits * 3 >= 2 * n
    if ok:
        result = "pass"
    elif want == "none":
        result = "fired when it shouldn't"
    else:
        result = "miss"
    return {"n": n, "hits": hits, "result": result, "picks": dict(picks), "unstable": len(picks) > 1}


def grade(asks, shelf, results, fired=None):
    out = {"version": 1, "made": common.now_iso(), "apps": {}}
    for app in APPS:
        if app not in shelf:
            continue
        on_shelf = {s["name"] for s in shelf[app]["skills"] if s.get("enabled")}
        app_runs = [r for r in results.get("runs", []) if r["app"] == app]
        rows = []
        for ask in asks.get("asks", []):
            exp = ask.get("expected")
            if exp is None:
                continue
            row = {"ask": ask["id"], "text": ask["text"], "expected": exp}
            if exp != "none" and common.bare(exp) not in on_shelf:
                other = [APP_NAMES[a] for a in APPS if a != app and a in shelf and common.bare(exp) in
                         {s["name"] for s in shelf[a]["skills"] if s.get("enabled")}]
                row["result"] = "only in " + other[0] if other else "not on this shelf"
                row["scored"] = False
                rows.append(row)
                continue
            for which in ("before", "after"):
                p = pick_pass(results, app, ask["id"], which)
                row[which] = dict(judge(runs_for(results, app, ask["id"], [p]) if p else [], exp), passname=p)
            row["result"] = row["after"]["result"]
            row["scored"] = row["after"]["n"] > 0 and not row["after"].get("too_few")
            rows.append(row)
        scored = [r for r in rows if r.get("scored")]
        before = [r for r in rows if r.get("before", {}).get("n") and not r["before"].get("too_few")]
        app_out = {
            "rows": rows,
            "predicted_only": not any(r.get("status") == "seen" for r in app_runs),
            "score_before": [sum(1 for r in before if r["before"]["result"] == "pass"), len(before)],
            "score_after": [sum(1 for r in scored if r["result"] == "pass"), len(scored)],
            "misses": [r["ask"] for r in scored if r["result"] == "miss"],
            "false_fires": [r["ask"] for r in scored if r["result"] == "fired when it shouldn't"],
            "unstable": [r["ask"] for r in scored if r["after"]["unstable"]],
        }
        pairs = {}
        for r in scored:
            want = common.bare(r["expected"])
            if want == "none":
                continue
            for pick, count in r["after"]["picks"].items():
                if pick not in ("none", want):
                    key = tuple(sorted((want, pick)))
                    p = pairs.setdefault(key, {"skills": list(key), "asks": [], "runs": 0})
                    p["asks"].append(r["ask"])
                    p["runs"] += count
        app_out["competing"] = sorted(pairs.values(), key=lambda p: -p["runs"])
        ever = Counter()
        for r in app_runs:
            for s in r.get("fired") or []:
                ever[common.bare(s)] += 1
        hist = (fired or {}).get(app, {}) if fired else {}
        never = []
        for s in shelf[app]["skills"]:
            if not s.get("enabled") or not s.get("implicit", True):
                continue
            if ever.get(s["name"], 0) == 0 and hist.get(s["id"], hist.get(s["name"], {})).get("count", 0) == 0:
                never.append(s["id"])
        app_out["never_fired"] = [] if app_out["predicted_only"] else never
        app_out["fired_counts"] = dict(ever)
        for side in SIDE:
            side_rows = []
            for ask in asks.get("asks", []):
                exp = ask.get("expected")
                if exp is None or (exp != "none" and common.bare(exp) not in on_shelf):
                    continue
                runs = runs_for(results, app, ask["id"], [side])
                if runs:
                    side_rows.append(dict(judge(runs, ask.get("expected")), ask=ask["id"],
                                          skill_off=runs[0].get("skill_off")))
            if side_rows:
                app_out[side] = side_rows
        out["apps"][app] = app_out
    return out


def failed_asks(grades):
    ids = []
    for app_out in grades["apps"].values():
        for r in app_out["rows"]:
            if r.get("scored") and r["result"] != "pass" and r["ask"] not in ids:
                ids.append(r["ask"])
    return ids


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {"--asks": None, "--shelf": None, "--results": None, "--fired": None, "--out": None}
    show_failed = "--failed" in argv
    argv = [x for x in argv if x != "--failed"]
    for i in range(0, len(argv) - 1, 2):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
    if not (opts["--asks"] and opts["--shelf"] and opts["--results"]):
        print(__doc__.strip())
        return 2
    g = grade(common.read_json(opts["--asks"]), common.read_json(opts["--shelf"]),
              common.read_json(opts["--results"], {"runs": []}),
              common.read_json(opts["--fired"]) if opts["--fired"] else None)
    if opts["--out"]:
        common.write_json(opts["--out"], g)
    if show_failed:
        print(",".join(failed_asks(g)))
        return 0
    for app, a in g["apps"].items():
        print("%s: %d of %d asks pass (before: %d of %d)%s" % (
            APP_NAMES[app], a["score_after"][0], a["score_after"][1], a["score_before"][0], a["score_before"][1],
            ", predicted only" if a["predicted_only"] else ""))
        print("  misses: %s; competing pairs: %d; never fired: %s" % (
            ", ".join(a["misses"]) or "none", len(a["competing"]), ", ".join(a["never_fired"]) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
