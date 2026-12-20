---
name: fires-when-it-should
description: "Test the whole shelf of installed skills against the things the user really asks, in Claude Code and Codex. Finds skills that miss, pairs of skills competing for the same ask and skills that never fire, then rewrites the user's own skill descriptions after a yes and writes one report. Use this skill whenever a user says check my skills, test my skill shelf, which of my skills fire, why didn't my skill trigger, my skills are fighting, or audit my installed skills."
license: MIT
---

# Fires When It Should

Test every installed skill against the user's real asks, in each app they use, and fix what doesn't fire when it should.

`SCRIPTS` below means the `scripts` folder next to this file. `WORK` means a new folder made for this run with `mktemp -d`; it holds working copies and is deleted at the end.

## The flow

1. **Gather asks:** follow `playbooks/gather-asks.md`. Read the user's own asks from local history, with their OK, strip private details, show the cleaned list for a yes, and set the expected skill for each ask in one pass.
2. **Check the shelf:** follow `playbooks/check-shelf.md`. Two free passes first (what already fired, and predictions from the descriptions), then a cost estimate and a yes, a quick paid pass, a second estimate and a yes, and the full pass of 3 runs per ask in each app.
3. **Fix:** follow `playbooks/fix.md`. Rewrite the user's own skill descriptions after a yes, rerun what failed, for up to 3 rounds. Other people's plugins are never edited.
4. **Report:** follow `playbooks/report.md`. Write one Markdown report in the folder the user picked, keep the confirmed ask list for next time, delete the working copies. On every rerun, offer the deeper full run.

## Where the user says yes

Stop and wait for the user's answer at each of these, and nowhere else. Asking ends the turn: do no more work, reading and predictions included, until they answer, even in a run where no one can reply.

- reading their session history (or asking them for about 10 asks instead)
- the cleaned ask list
- the expected skill for each ask, and which plugins are their own
- every paid pass, after its cost estimate: quick, full, the extra Codex pass with descriptions on, the "adds nothing" check, Codex fix reruns, a retry with a different approach, the deeper full run
- each rewrite of one of their skills, before it is saved
- turning off someone else's skill, before any setting changes

## Rules

- Install nothing. Change no app settings except a skill the user said yes to turning off.
- Never edit a skill in someone else's plugin. Report it with a suggested fix instead.
- Only the cleaned request text goes into the test runs. Raw history stays on the computer and is deleted with `WORK`.
- Test runs can't change files: Claude Code runs deny writing tools and start no MCP servers; Codex runs are read-only and turn off connectors and MCP servers for the run, since the read-only sandbox does not cover them. Neither app saves the test sessions. They do load the user's own setup, hooks included; say so before the first paid pass.
- Never guess which skill fired. If a run can't be read, it is left out of the score; if no run of an app can be read, that app is "predicted only".
- Claude Code stops at the dollar ceiling the user agreed. Codex has no ceiling setting, so its yes covers the number of sessions shown.
- Each app is tested on its own shelf. A skill installed in only one app is marked "only in" that app, not counted as a miss in the other.
- Codex hides skill descriptions by default and then picks mostly by name. Test Codex as the user has it, say so in the report, and offer the extra pass with descriptions on.
- Rewritten descriptions take the plain form "Use this skill whenever a user says [...]", filled with the user's own asks.

## Done when

The report is in the user's folder with the score before and after, every ask's expected and fired skill in each app tested, the misses, competing pairs, never-fired skills, rewrites and cost; the confirmed ask list is kept; `WORK` is gone; and the user has been offered the next step (a fix round, the extra Codex pass, or on a rerun the deeper full run).
