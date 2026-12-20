# Fires When It Should

Fires When It Should tests your whole shelf of installed skills against the things you really ask, in Claude Code and Codex. It finds the skills that miss, the pairs of skills that compete for the same ask, and the skills that never fire. Then it rewrites your own skills' descriptions, after your yes, and checks again.

Testing one skill tells you whether that skill fires. It doesn't tell you whether the skill next to it steals its asks, or whether half your shelf never fires at all. This plugin tests the whole shelf at once, on your own asks, and shows what each app really picked.

## Install

### Claude Code

```
claude plugin marketplace add Israelmusondaayliffe/fires-when-it-should
claude plugin install fires-when-it-should@fires-when-it-should
```

Or type `/plugin` in a session, add the marketplace `Israelmusondaayliffe/fires-when-it-should`, and install Fires When It Should from the list. Start a new session afterwards.

### Codex

```
codex plugin marketplace add Israelmusondaayliffe/fires-when-it-should
```

Then open `/plugins` in the command line, or the Plugins tab in the desktop app, and install Fires When It Should. Start a new chat afterwards.

### What you need

- Claude Code or Codex, or both, on a plan that includes them.
- Python 3.9 or newer. The plugin installs nothing else and needs no other skill or plugin.

## How to start it

Ask in your own words:

> Check which of my skills fire.

> Why didn't my skill trigger?

> My skills are fighting over the same asks.

Or start it by name: `/fires-when-it-should:fires-when-it-should` in Claude Code, `$fires-when-it-should` in Codex.

## What happens

1. **Your asks.** With your OK, it reads what you've asked before from local history in both apps. It keeps only the request text and strips keys, emails, links, file paths, phone numbers, handles and names. You see the cleaned list and drop anything you like. With no history, it asks you for about ten asks instead.
2. **The expected skill.** For each ask it proposes which skill should fire, or "none". You correct the list once.
3. **Two free passes.** It counts which skills already fired in your past sessions, and predicts each app's pick from the skill descriptions. Both cost nothing, and the predictions are labelled as predictions.
4. **Real runs.** After a cost estimate and your yes, it runs each ask once in each app to learn the real cost, then, after a second estimate and yes, three times. An ask passes when the right skill is picked in at least two of three runs.
5. **Fixes.** For your own skills, it drafts a new description in the form "Use this skill whenever a user says [...]", saves it after your yes and reruns what failed, for up to three rounds. It never edits anyone else's plugin; it suggests a fix and can turn a skill off for you, after your yes.
6. **One report.** It writes one Markdown report in a folder you pick once, keeps the confirmed ask list for next time and deletes its working copies.

Next time, it adds only your new asks, tests only new or changed skills and their rivals, and says what changed. After every rerun it offers a deeper full run over every ask.

## What it costs

The history pass and the predictions are free. Real runs use your own Claude Code or Codex plan, or your API credit. The quick pass shows what a run really costs before the full pass is priced. Claude Code stops at the dollar ceiling you agree. Codex reports tokens, not dollars, and has no spending cap, so your yes there covers the number of sessions shown.

## What stays private

- Raw history is read on your computer and deleted when the report is written.
- Only the cleaned request text goes into the test runs.
- Test runs can't change your files: Claude Code runs deny the writing tools and start none of your MCP servers, Codex runs are read-only, and neither app saves the test sessions to your history. They do load your own setup, so any hooks you have still run.
- Nothing is sent anywhere else.

## How it knows which skill fired

- **Claude Code:** the model calls the Skill tool, and the call names the skill.
- **Codex:** Codex has no "skill used" event, so a skill counts as fired when a command the model ran reads that skill's `SKILL.md` beyond a short peek. Only the command counts, never its output.

If a run can't be read, it is left out of the score. If no run of an app can be read, the report marks that app "predicted only". It never guesses.

## Codex hides skill descriptions

Codex hides skill descriptions from the model by default, so it picks mostly by skill name. Fires When It Should tests Codex the way you have it, says so in the report, and offers one extra pass with descriptions turned on for those runs only. Your settings are not changed. To let Codex see descriptions yourself, add this to `~/.codex/config.toml`:

```toml
[features]
omit_skill_descriptions = false
```

## Worked example

`tests/fixtures/test-shelf` holds a made-up shelf with planted problems: `invoice-chaser` has a description that never says when to use it, `meeting-notes` and `meeting-recap` say nearly the same thing, nobody asks about `llama-trivia`, and `release-notes` is installed in Claude Code only. Ten made-up asks go with it.

This is part of the report from the plugin's own checks, which run the whole flow on that shelf with stand-in apps. The full report is in [`tests/fixtures/expected-report.md`](tests/fixtures/expected-report.md).

```
## Score

| App | Before | After | Note |
| --- | --- | --- | --- |
| Claude Code | 7 of 10 | 10 of 10 |  |
| Codex | 9 of 9 | 9 of 9 | skill descriptions hidden, as Codex ships |

## Each ask in Claude Code

| Ask | Expected | Before | After | Result |
| --- | --- | --- | --- | --- |
| a3 Chase the client whose invoice is 30 days overdue | invoice-chaser | none 3 (of 3) | invoice-chaser 3 (of 3) | pass |
| a5 Summarise this meeting transcript into action items. Ana: w… | meeting-notes | meeting-recap 2, meeting-notes 1 (of 3) | meeting-notes 3 (of 3) | pass |

## Rewrites before and after

- invoice-chaser, round 1: saved after a yes
    - Before: Finance helper for money tasks.
    - After: Use this skill whenever a user says chase an overdue invoice, or write a reminder for an unpaid invoice.

## Only in one app

- release-notes is only in Claude Code, so it isn't counted as a miss in Codex.
```

The stand-in apps pick skills by shared words, so the numbers show how the report reads, not how a real model scores.

## Remove it

Uninstall the plugin in each app. Then delete your report folder if you don't want the reports, and `~/.config/fires-when-it-should/config.json`, which only remembers where that folder is. Nothing else is left behind.

## Checks

```
python3 -B tests/run_checks.py
```

They run every script on made-up files for both apps, and the whole flow on the made-up shelf with stand-in apps. No model is called.

## Licence

MIT. See [LICENSE](LICENSE).
