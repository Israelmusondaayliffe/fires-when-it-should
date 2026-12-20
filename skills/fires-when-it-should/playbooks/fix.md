# Fix

Goal: make the user's own skills fire when they should, in up to 3 rounds, and suggest fixes for everyone else's.

Start from `WORK/grades.json`: misses, fired-when-it-shouldn't, competing pairs and never-fired skills, per app.

## The user's own skills

1. For each failing skill that is the user's own (`own: true` in the shelf), draft a new description in this form:

   > Use this skill whenever a user says [...]

   Fill the brackets with the user's own asks that should fire it, as short phrases from the cleaned list, plus close variants. Keep any line from the old description that says what the skill does. Stay under 1,024 characters.

2. For a competing pair, rewrite both so each names its own asks and leaves out the other's. Where it helps, add "Not for [...]" naming the other skill's asks.

3. Show each skill's description before and after, and wait for a yes on each (one yes can cover all). Then save it, keeping a backup:

   ```
   python3 SCRIPTS/rewrite.py <path to SKILL.md> "<new description>" --backup WORK/backups
   ```

   Add each one to `WORK/rewrites.json`: `{"skill", "app", "round", "before", "after", "saved": true, "result"}`.

4. Codex with descriptions hidden picks by the skill's name, so a new description won't reach it. Live runs on 19 December 2026 bore this out: a skill named `invoice-chaser` with a vague description fired on every invoice ask, and two skills named `meeting-notes` and `meeting-recap` were mixed up. If a skill still misses in Codex, suggest a clearer name in the report, and for a pair, names that say how the two differ. Rename only on an explicit yes, since the user calls the skill by that name. When descriptions are shown, a vague description can lose an ask the name alone would have won, so fix the description too.

## Rerun

Re-read the shelf so the runs see the new descriptions, then rerun only the failed asks plus the asks of any skill that competes with a changed skill:

```
python3 SCRIPTS/read_shelf.py --out WORK/shelf.json --cwd <same folder as before>
python3 SCRIPTS/grade.py --asks WORK/asks.json --shelf WORK/shelf.json --results WORK/results.json --failed
python3 SCRIPTS/run_claude.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass fix-1 --runs 3 --only <ids> --out WORK/results.json --budget-usd <what is left>
python3 SCRIPTS/run_codex.py run --asks WORK/asks.json --shelf WORK/shelf.json --pass fix-1 --runs 3 --only <ids> --out WORK/results.json
```

Claude Code reruns need no new yes while they stay inside the agreed ceiling. Codex has no ceiling, so show its session count and wait for a yes.

Grade again. Repeat with `fix-2` and `fix-3` for what still fails. After round 3, stop and write the report. Then ask once whether to try again with a different approach: research how other skills with the same job are described and named, propose that, and run it as `--pass retry` after a yes.

## Someone else's skills

Never edit them. In the report, give the suggested description or name, so the user can send it to the plugin's maker.

If a skill of theirs never fires or takes asks that belong to another skill, offer to turn it off. Show the exact change and wait for a yes. Back up the file before changing it.

- Claude Code: add `"Skill(<plugin>:<skill>)"` to `permissions.deny` in `~/.claude/settings.json`. A `skillOverrides` entry does not reach marketplace plugins.
- Codex: add to `~/.codex/config.toml`:

  ```toml
  [[skills.config]]
  path = "<path to its SKILL.md>"
  enabled = false
  ```

Next: `report.md`.
