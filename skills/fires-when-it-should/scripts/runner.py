"""Shared loop for run_claude.py and run_codex.py. Standard library only."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

PASSES = ("quick", "full", "fix-1", "fix-2", "fix-3", "retry", "desc-on", "skill-off", "rerun")

USAGE_COMMON = """
Common options:
  --asks ASKS.json        the confirmed ask list (expected skills set)
  --shelf SHELF.json      from read_shelf.py
  --out RESULTS.json      results are added to this file; earlier passes are kept
  --pass NAME             one of: %s
  --runs N                runs per ask (quick: 1, full: 3)
  --only a1,a4            run only these asks
  --cwd DIR               folder each run starts in (default: a new empty folder)
  --timeout S             seconds before a run is stopped (default 300)
  --model NAME            model to pass to the app
  --skill-off ID          run with this skill turned off (the "adds nothing" check)
  --app-arg ARG           pass one more argument to the app, as the user would
  --dry-run               print the commands and write nothing
""" % ", ".join(PASSES)


def parse(argv, extra_flags=(), extra_lists=()):
    a = {"asks": None, "shelf": None, "out": None, "pass": None, "runs": 1, "only": None, "cwd": None,
         "timeout": 300, "model": None, "skill_off": None, "app_args": [], "dry_run": False, "cmd": None}
    for f in extra_flags:
        a[f.lstrip("-").replace("-", "_")] = None
    for f in extra_lists:
        a[f.lstrip("-").replace("-", "_")] = []
    i = 0
    if argv and not argv[0].startswith("-"):
        a["cmd"] = argv[0]
        i = 1
    while i < len(argv):
        w = argv[i]
        val = argv[i + 1] if i + 1 < len(argv) else None
        key = w.lstrip("-").replace("-", "_")
        if w == "--dry-run":
            a["dry_run"] = True
            i += 1
        elif w.startswith("--app-arg="):
            a["app_args"].append(w.split("=", 1)[1])
            i += 1
        elif w == "--app-arg":
            a["app_args"].append(val)
            i += 2
        elif w in extra_lists:
            a[key].append(val)
            i += 2
        elif w in [x for x in extra_flags if x.startswith("--show") or x.startswith("--no-")]:
            a[key] = True
            i += 1
        elif key in a and val is not None:
            a[key] = val
            i += 2
        else:
            raise SystemExit("unknown option %s" % w)
    a["runs"] = int(a["runs"])
    a["timeout"] = int(a["timeout"])
    if a["only"]:
        a["only"] = [x.strip() for x in a["only"].split(",") if x.strip()]
    return a


def load(a, app):
    asks = common.read_json(a["asks"]) if a["asks"] else None
    shelf = common.read_json(a["shelf"]) if a["shelf"] else None
    if not asks or not shelf:
        raise SystemExit("--asks and --shelf must point to readable files")
    if a["pass"] not in PASSES:
        raise SystemExit("--pass must be one of " + ", ".join(PASSES))
    rows = [x for x in asks["asks"] if (not a["only"] or x["id"] in a["only"])
            and x.get("confirmed") and x.get("expected") is not None]
    rows = [x for x in rows if not x.get("apps_only") or app in x["apps_only"]]
    return asks, shelf, rows


def sessions(rows, runs):
    return len(rows) * runs


def run_process(cmd, cwd, env, timeout, stop_when=None):
    """Run a command, reading its output as it comes. stop_when(text) -> True stops it early.
    Returns (output, error or None, stopped_early)."""
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, text=True, bufsize=1, start_new_session=True)
    except OSError as e:
        return "", "could not start: %s" % e, False
    timed_out = []

    def kill_all():
        """Stop the app and anything it started, so a wrapper can't keep it running."""
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, AttributeError):
            proc.kill()

    def on_timeout():
        timed_out.append(True)
        kill_all()

    timer = threading.Timer(timeout, on_timeout)
    timer.start()
    lines, stopped = [], False
    try:
        for line in proc.stdout:
            lines.append(line)
            if stop_when and stop_when("".join(lines)):
                stopped = True
                kill_all()
                break
    finally:
        timer.cancel()
        try:
            _, err = proc.communicate(timeout=10)
        except (subprocess.TimeoutExpired, ValueError):
            kill_all()
            err = ""
    text = "".join(lines)
    if stopped:
        return text, None, True
    if timed_out:
        return text, "stopped after %d seconds" % timeout, False
    if proc.returncode not in (0, None):
        return text, "exit %s: %s" % (proc.returncode, (err or "").strip()[-300:]), False
    return text, None, False


def work_folder(a):
    if a["cwd"]:
        return os.path.abspath(a["cwd"]), None
    tmp = tempfile.mkdtemp(prefix="fwis-run-")
    return tmp, tmp


def merge_results(path, new_rows, meta):
    data = common.read_json(path) if path and os.path.exists(path) else None
    if not data:
        data = {"version": 1, "runs": [], "passes": []}
    def key(r):
        return (r["pass"], r["app"], r["ask"], r.get("skill_off"), r.get("run"))

    def group(r):
        return (r["pass"], r["app"], r["ask"], r.get("skill_off"))
    old = {key(r): r for r in data["runs"]}
    groups = {group(n) for n in new_rows}
    merged_runs = [r for r in data["runs"] if group(r) not in groups]
    for n in new_rows:
        k = key(n)
        # A run the ceiling stopped never replaces a run that was made earlier.
        if n.get("status") == "not-run" and k in old and old[k].get("status") != "not-run":
            merged_runs.append(old[k])
        else:
            merged_runs.append(n)
    data["runs"] = merged_runs
    data["passes"] = [p for p in data.get("passes", []) if not (p["pass"] == meta["pass"] and p["app"] == meta["app"]
                                                                and p.get("skill_off") == meta.get("skill_off"))]
    data["passes"].append(meta)
    common.write_json(path, data)
    return data


def cleanup(tmp):
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
