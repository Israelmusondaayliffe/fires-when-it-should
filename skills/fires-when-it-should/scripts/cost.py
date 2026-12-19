#!/usr/bin/env python3
"""Fires When It Should: cost estimates before runs and totals after.

Usage:
  python3 cost.py estimate --asks ASKS.json --runs 3 [--apps claude,codex]
                           [--results RESULTS.json] [--from-pass quick] [--only a1,a2]
  python3 cost.py total --results RESULTS.json

Claude Code prints a dollar figure for each run; Codex prints tokens only.
Before any paid run there is no figure to go on, so the first estimate uses a
guess of about $0.10 a Claude Code session and gives Codex as a session count;
the quick pass then replaces the guess with what the runs really cost.
The suggested ceiling is the estimate plus a quarter, rounded up to the dollar.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

GUESS_PER_CLAUDE_SESSION = 0.10


def averages(results, from_pass):
    runs = [r for r in (results or {}).get("runs", []) if r["pass"] == from_pass and r.get("status") == "seen"]
    c = [r["cost_usd"] for r in runs if r["app"] == "claude" and isinstance(r.get("cost_usd"), (int, float))]
    x = [sum(r["tokens"].get(k, 0) for k in ("input_tokens", "output_tokens")) for r in runs
         if r["app"] == "codex" and r.get("tokens")]
    return (sum(c) / len(c) if c else None), (sum(x) / len(x) if x else None), len(c), len(x)


def estimate(asks, runs, apps, results=None, from_pass="quick", only=None):
    rows = [a for a in asks["asks"] if not only or a["id"] in only]
    per_claude, per_codex, nc, nx = averages(results, from_pass)
    out = {"asks": len(rows), "runs": runs}
    if "claude" in apps:
        sessions = len(rows) * runs
        each = per_claude if per_claude is not None else GUESS_PER_CLAUDE_SESSION
        est = sessions * each
        out["claude"] = {"sessions": sessions, "per_session_usd": round(each, 4),
                         "basis": "%d %s runs" % (nc, from_pass) if per_claude is not None else "a guess before any run",
                         "estimate_usd": round(est, 2), "suggested_ceiling_usd": max(1, math.ceil(est * 1.25))}
    if "codex" in apps:
        sessions = len(rows) * runs
        out["codex"] = {"sessions": sessions,
                        "per_session_tokens": int(per_codex) if per_codex is not None else None,
                        "estimate_tokens": int(per_codex * sessions) if per_codex is not None else None,
                        "basis": "%d %s runs" % (nx, from_pass) if per_codex is not None else "no runs yet",
                        "note": "Codex reports tokens, not dollars, and has no spending cap; "
                                "the yes covers this many sessions."}
    return out


def total(results):
    out = {}
    for r in (results or {}).get("runs", []):
        key = (r["app"], r["pass"])
        t = out.setdefault(key, {"app": r["app"], "pass": r["pass"], "sessions": 0, "usd": 0.0, "tokens": 0})
        t["sessions"] += 1
        if isinstance(r.get("cost_usd"), (int, float)):
            t["usd"] += r["cost_usd"]
        t["tokens"] += sum((r.get("tokens") or {}).get(k, 0) for k in ("input_tokens", "output_tokens"))
    rows = sorted(out.values(), key=lambda t: (t["app"], t["pass"]))
    for t in rows:
        t["usd"] = round(t["usd"], 4)
    return {"passes": rows, "claude_usd": round(sum(t["usd"] for t in rows if t["app"] == "claude"), 4),
            "codex_tokens": sum(t["tokens"] for t in rows if t["app"] == "codex")}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("estimate", "total"):
        print(__doc__.strip())
        return 2
    opts = {"--asks": None, "--runs": "1", "--apps": "claude,codex", "--results": None, "--from-pass": "quick",
            "--only": None}
    for i in range(1, len(argv) - 1, 2):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
    results = common.read_json(opts["--results"]) if opts["--results"] else None
    if argv[0] == "total":
        print(json.dumps(total(results), indent=2))
        return 0
    asks = common.read_json(opts["--asks"]) if opts["--asks"] else None
    if not asks:
        print(__doc__.strip())
        return 2
    only = [x for x in (opts["--only"] or "").split(",") if x]
    print(json.dumps(estimate(asks, int(opts["--runs"]), opts["--apps"].split(","), results, opts["--from-pass"],
                              only or None), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
