# Check the shelf

Goal: for every confirmed ask, which skill each app really picks, 3 runs each, at a cost the user agreed to.

## 1. Free pass: what already fired

```
python3 SCRIPTS/already_fired.py --out WORK/fired.json --asks WORK/asks.json --shelf WORK/shelf.json
```

It reads past session files only, so it costs nothing. Tell the user, in a line or two, which skills fired most and which never fired in that time.

## 2. Free pass: predictions

Predict which skill each app would pick for each ask, from what that app shows the model:

- Claude Code: skill names and descriptions.
- Codex with descriptions hidden (`shelf.codex.settings.descriptions_hidden` is true): skill names only.

Write `WORK/predictions.json` as `{"claude": {"a1": "skill-or-none", ...}, "codex": {...}}`. Call them predictions everywhere; they are not runs.

## 3. Which apps can run here

```
command -v claude
command -v codex
```

An app that is missing or not signed in can't be run here. Ask the user whether to run it somewhere it is set up; otherwise it stays "predicted only" in the report.

## 4. Quick pass: estimate, yes, run

```
python3 SCRIPTS/cost.py estimate --asks WORK/asks.json --runs 1
```

Before any run the Claude Code figure is a guess of about $0.10 a session; say so. Codex is given as a session count, since it reports tokens, not dollars, and has no spending cap. Suggest the dollar ceiling the estimate gives and ask the user to agree to it or name their own. Then:

```
python3 SCRIPTS/run_claude.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass quick --runs 1 --out WORK/results.json --budget-usd <ceiling>
python3 SCRIPTS/run_codex.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass quick --runs 1 --out WORK/results.json
```

Add `--cwd <folder>` when project skills matter, and `--model <name>` if the user wants a model other than their default.

## 5. Full pass: estimate, yes, run

```
python3 SCRIPTS/cost.py estimate --asks WORK/asks.json --runs 3 --results WORK/results.json
```

This estimate uses what the quick pass really cost. Show it, agree a ceiling, then run both apps again with `--pass full --runs 3`.

## 6. Grade

```
python3 SCRIPTS/grade.py --asks WORK/asks.json --shelf WORK/shelf.json --results WORK/results.json --fired WORK/fired.json --out WORK/grades.json
```

An ask passes when the expected skill (or no skill, for "none") is picked in at least 2 of 3 runs. Asks whose pick changes between runs are unstable. Tell the user the score in each app and what failed.

## 7. Extra Codex pass with descriptions on (offer it)

When Codex hides descriptions, offer one extra paid pass with them turned on for these runs only. The user's Codex settings are not changed. Show the session count from `run_codex.py count ... --runs 3`, wait for a yes, then:

```
python3 SCRIPTS/run_codex.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass desc-on --runs 3 --show-descriptions --out WORK/results.json
```

## 8. "Adds nothing" check (optional, paid)

Only for skills that never fired or that compete. Pick 1 or 2 asks for each: the asks a competing skill took, or for a never-fired skill the asks closest to its description. Show the session count and wait for a yes. Run them with the skill turned off, letting Codex runs finish so there is an answer to compare:

```
python3 SCRIPTS/run_claude.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass skill-off --only a5 --skill-off <skill id> --out WORK/results.json --budget-usd <left>
python3 SCRIPTS/run_codex.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass skill-off --only a5 --skill-off <skill id> --no-stop --out WORK/results.json
```

Compare each answer with the skill off against the full pass's answer with it on. Write `WORK/adds-nothing.json` as a list of `{"skill", "app", "ask", "verdict": "the same" | "worse without it" | "better without it", "note"}`. This only flags; never remove a skill for it.

In Codex the override hides the skill from the list, but the files stay on disk, and a run that goes looking can still find and read them. When a run read the turned-off skill, write "found it on disk" in the note and judge the other runs only.

Next: `fix.md` if anything failed, otherwise `report.md`.
