#!/usr/bin/env python3
"""Fires When It Should: write the one Markdown report.

Usage:
  python3 write_report.py --asks ASKS.json --shelf SHELF.json --results RESULTS.json --out REPORT.md
                          [--fired FIRED.json] [--predictions PREDICTIONS.json]
                          [--rewrites REWRITES.json] [--adds-nothing ADDS.json]
                          [--plan PLAN.json] [--date YYYY-MM-DD]

The report opens with the before and after score for each app, then shows, for
every ask, the skill expected against the skill that fired (x of n), then the
misses, competing pairs, skills that never fired, skills that may add nothing,
the rewrites before and after, and the cost. On a rerun it says what changed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import cost  # noqa: E402
import grade  # noqa: E402

NAMES = grade.APP_NAMES


def cell(text, limit=70):
    t = " ".join(str(text or "").split()).replace("|", "/")
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


def pct(pair):
    done, total = pair
    return "%d of %d" % (done, total) if total else "none run"


def picks_text(j):
    if not j or not j.get("n"):
        return "not run"
    parts = ["%s %d" % (k, v) for k, v in sorted(j["picks"].items(), key=lambda kv: -kv[1])]
    return "%s (of %d)" % (", ".join(parts), j["n"])


def build(asks, shelf, results, fired=None, predictions=None, rewrites=None, adds=None, plan=None, date=None):
    g = grade.grade(asks, shelf, results, fired)
    apps = [a for a in grade.APPS if a in g["apps"]]
    by_id = {a["id"]: a for a in asks["asks"]}
    L = []
    L.append("# Fires When It Should report")
    L.append("")
    L.append("%s · %s · %d asks" % (date or common.now_iso()[:10], " and ".join(NAMES[a] for a in apps),
                                     len([a for a in asks["asks"] if a.get("expected")])))
    L.append("")
    L.append("## Score")
    L.append("")
    L.append("| App | Before | After | Note |")
    L.append("| --- | --- | --- | --- |")
    for app in apps:
        a = g["apps"][app]
        notes = []
        if a["predicted_only"]:
            notes.append("predicted only: no run could be read")
        if app == "codex" and shelf.get("codex", {}).get("settings", {}).get("descriptions_hidden"):
            notes.append("skill descriptions hidden, as Codex ships")
        L.append("| %s | %s | %s | %s |" % (NAMES[app], pct(a["score_before"]), pct(a["score_after"]),
                                            "; ".join(notes) or ""))
    L.append("")
    L.append("An ask passes when the expected skill, or no skill for \"none\", is picked in at least 2 of 3 runs.")
    if plan and not plan.get("first_run"):
        L.append("")
        L.append("## What changed since last time")
        L.append("")
        L.append("- **New asks:** %d" % len(plan.get("new_asks", [])))
        for app, c in (plan.get("changed") or {}).items():
            bits = ["%d %s" % (len(c[k]), k) for k in ("new", "changed", "gone") if c.get(k)]
            L.append("- **%s skills:** %s" % (NAMES.get(app, app), ", ".join(bits) or "no change"))
        if plan.get("last_scores"):
            last = ", ".join("%s %s" % (NAMES.get(k, k), pct(v)) for k, v in plan["last_scores"].items() if v)
            L.append("- **Last score:** %s" % last)
        L.append("- **Asks run again:** %d of %d; the rest kept their last result." % (
            len(set(plan.get("rerun_asks", [])) | set(plan.get("new_asks", []))), plan.get("full_run_asks", 0)))
    if fired:
        L.append("")
        L.append("## Already fired in past sessions (free)")
        L.append("")
        for app in apps:
            rows = fired.get(app) or {}
            if not rows:
                L.append("- **%s:** no skill fired in the %d days read." % (NAMES[app], fired.get("days", 0)))
                continue
            top = sorted(rows.items(), key=lambda kv: -kv[1]["count"])[:8]
            L.append("- **%s:** %s." % (NAMES[app], ", ".join("%s %d" % (k, v["count"]) for k, v in top)))
    if predictions:
        L.append("")
        L.append("## Predictions from the descriptions (free, not runs)")
        L.append("")
        for app in apps:
            p = predictions.get(app) or {}
            if not p:
                continue
            wrong = [aid for aid, pick in p.items() if aid in by_id and by_id[aid].get("expected") and
                     common.bare(pick or "none") != common.bare(by_id[aid]["expected"])]
            L.append("- **%s:** %d of %d asks predicted to pick the expected skill%s." % (
                NAMES[app], len(p) - len(wrong), len(p), "; predicted misses: " + ", ".join(wrong) if wrong else ""))
    for app in apps:
        a = g["apps"][app]
        L.append("")
        L.append("## Each ask in %s" % NAMES[app])
        L.append("")
        changed = any(r.get("before", {}).get("passname") != r.get("after", {}).get("passname")
                      for r in a["rows"] if r.get("after"))
        if changed:
            L.append("| Ask | Expected | Before | After | Result |")
            L.append("| --- | --- | --- | --- | --- |")
        else:
            L.append("| Ask | Expected | Fired | Result |")
            L.append("| --- | --- | --- | --- |")
        for r in a["rows"]:
            result = r["result"]
            if r.get("after", {}).get("unstable") and result not in ("unknown",):
                result += ", unstable"
            fired_txt = picks_text(r.get("after")) if r.get("after") else "-"
            if changed:
                before_txt = picks_text(r.get("before")) if r.get("before") else "-"
                L.append("| %s %s | %s | %s | %s | %s |" % (r["ask"], cell(r["text"], 60), r["expected"], before_txt,
                                                          fired_txt, result))
            else:
                L.append("| %s %s | %s | %s | %s |" % (r["ask"], cell(r["text"], 60), r["expected"], fired_txt,
                                                     result))
    L.append("")
    L.append("## Misses")
    L.append("")
    any_miss = False
    for app in apps:
        a = g["apps"][app]
        for aid in a["misses"]:
            r = next(x for x in a["rows"] if x["ask"] == aid)
            others = [k for k in r["after"]["picks"] if k not in (common.bare(r["expected"]), "none")]
            L.append("- **%s, %s:** %s should fire on \"%s\" but %s." % (
                NAMES[app], aid, r["expected"], cell(r["text"], 80),
                " and ".join(others) + " fired instead"
                if others else "no skill fired"))
            any_miss = True
        for aid in a["false_fires"]:
            r = next(x for x in a["rows"] if x["ask"] == aid)
            L.append("- **%s, %s:** no skill should fire on \"%s\" but %s did." % (
                NAMES[app], aid, cell(r["text"], 80), " and ".join(k for k in r["after"]["picks"] if k != "none")))
            any_miss = True
    if not any_miss:
        L.append("None.")
    L.append("")
    L.append("## Competing pairs")
    L.append("")
    any_pair = False
    for app in apps:
        for p in g["apps"][app]["competing"]:
            L.append("- **%s:** %s and %s compete on %s (%d %s went to the other one)." % (
                NAMES[app], p["skills"][0], p["skills"][1], ", ".join(p["asks"]), p["runs"],
                "run" if p["runs"] == 1 else "runs"))
            any_pair = True
    if not any_pair:
        L.append("None.")
    L.append("")
    L.append("## Never fired")
    L.append("")
    any_never = False
    for app in apps:
        never = g["apps"][app]["never_fired"]
        if never:
            L.append("- **%s:** %s." % (NAMES[app], ", ".join(never)))
            any_never = True
    if not any_never:
        L.append("None.")
    L.append("")
    L.append("## May add nothing")
    L.append("")
    if adds:
        for x in adds:
            L.append("- **%s, %s:** with it turned off, \"%s\" was answered %s. %s" % (
                NAMES.get(x.get("app"), x.get("app")), x.get("skill"), cell(by_id.get(x.get("ask"), {}).get("text"), 60),
                x.get("verdict", "the same"), x.get("note", "")))
        L.append("")
        L.append("This only flags; nothing was removed.")
    else:
        L.append("Not checked. It is an optional paid check for skills that never fire or compete.")
    L.append("")
    L.append("## Rewrites before and after")
    L.append("")
    if rewrites:
        for x in rewrites:
            L.append("- **%s, round %s%s:** %s" % (x.get("skill"), x.get("round", 1),
                                                  "" if x.get("saved", True) else ", not saved",
                                                  x.get("result", "")))
            L.append("    - Before: %s" % cell(x.get("before"), 400))
            L.append("    - After: %s" % cell(x.get("after"), 400))
    else:
        L.append("No descriptions were changed.")
    others = [r for app in apps for r in g["apps"][app]["rows"] if str(r.get("result", "")).startswith("only in")]
    if others:
        L.append("")
        L.append("## Only in one app")
        L.append("")
        seen = set()
        for app in apps:
            for r in g["apps"][app]["rows"]:
                if str(r.get("result", "")).startswith("only in") and (r["expected"], app) not in seen:
                    seen.add((r["expected"], app))
                    L.append("- **%s** is %s, so it isn't counted as a miss in %s. Adding it there would let "
                             "%s use it." % (r["expected"], r["result"].replace("only in", "only in"), NAMES[app],
                                             NAMES[app]))
    if "codex" in apps:
        st = shelf["codex"].get("settings", {})
        L.append("")
        L.append("## Codex setting")
        L.append("")
        if st.get("descriptions_hidden"):
            L.append("Codex is hiding skill descriptions, as it does by default, so it picks mostly by skill name. "
                     "Clear skill names matter most there. To show descriptions, add this to ~/.codex/config.toml:")
            L.append("")
            L.append("```toml\n[features]\nomit_skill_descriptions = false\n```")
            side = g["apps"]["codex"].get("desc-on")
            if side:
                ok = sum(1 for x in side if x["result"] == "pass")
                L.append("")
                L.append("With descriptions turned on for the extra pass, %d of %d asks passed." % (ok, len(side)))
        else:
            L.append("Codex is showing skill descriptions.")
    t = cost.total(results)
    L.append("")
    L.append("## Cost")
    L.append("")
    L.append("| App | Pass | Sessions | Cost |")
    L.append("| --- | --- | --- | --- |")
    rank = list(grade.ORDER) + list(grade.SIDE)
    for p in sorted(t["passes"], key=lambda p: (p["app"], rank.index(p["pass"]) if p["pass"] in rank else 99)):
        L.append("| %s | %s | %d | %s |" % (NAMES[p["app"]], p["pass"], p["sessions"],
                                           "$%.2f" % p["usd"] if p["app"] == "claude" else "%d tokens" % p["tokens"]))
    L.append("")
    L.append("Claude Code: $%.2f in all, as Claude Code reports it. Codex: %d tokens, as Codex reports them; "
             "runs stopped early once a skill was read report no tokens." % (t["claude_usd"], t["codex_tokens"]))
    if plan and not plan.get("first_run"):
        L.append("")
        L.append("## Deeper run")
        L.append("")
        L.append("A full run over all %d asks, kept ones included, is available. It needs a new cost estimate "
                 "and a yes first." % plan.get("full_run_asks", 0))
    return "\n".join(L) + "\n", g


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {k: None for k in ("--asks", "--shelf", "--results", "--out", "--fired", "--predictions", "--rewrites",
                              "--adds-nothing", "--plan", "--date")}
    for i in range(0, len(argv) - 1, 2):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
    if not all(opts[k] for k in ("--asks", "--shelf", "--results", "--out")):
        print(__doc__.strip())
        return 2

    def j(k):
        return common.read_json(opts[k]) if opts[k] else None

    text, _ = build(j("--asks"), j("--shelf"), j("--results") or {"runs": []}, j("--fired"), j("--predictions"),
                    j("--rewrites"), j("--adds-nothing"), j("--plan"), opts["--date"])
    os.makedirs(os.path.dirname(os.path.abspath(opts["--out"])), exist_ok=True)
    with open(opts["--out"], "w", encoding="utf-8") as f:
        f.write(text)
    print("Report written: %s" % opts["--out"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
