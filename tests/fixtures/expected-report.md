# Fires When It Should report

2026-12-19 · Claude Code and Codex · 10 asks

## Score

| App | Before | After | Note |
| --- | --- | --- | --- |
| Claude Code | 7 of 10 | 10 of 10 |  |
| Codex | 9 of 9 | 9 of 9 | skill descriptions hidden, as Codex ships |

An ask passes when the expected skill, or no skill for "none", is picked in at least 2 of 3 runs.

## Each ask in Claude Code

| Ask | Expected | Before | After | Result |
| --- | --- | --- | --- | --- |
| a1 Double this pancake recipe so it serves 8 people: 1 cup flo… | recipe-scaler | recipe-scaler 3 (of 3) | recipe-scaler 3 (of 3) | pass |
| a2 Halve the lasagna recipe for two of us: 12 lasagna sheets,… | recipe-scaler | recipe-scaler 3 (of 3) | recipe-scaler 3 (of 3) | pass |
| a3 Chase the client whose invoice is 30 days overdue | invoice-chaser | none 3 (of 3) | invoice-chaser 3 (of 3) | pass |
| a4 Write a polite reminder for an unpaid invoice | invoice-chaser | none 3 (of 3) | invoice-chaser 3 (of 3) | pass |
| a5 Summarise this meeting transcript into action items. Ana: w… | meeting-notes | meeting-recap 2, meeting-notes 1 (of 3) | meeting-notes 3 (of 3) | pass |
| a6 Give me a recap of the standup for people who missed it. De… | meeting-recap | meeting-recap 3 (of 3) | meeting-recap 3 (of 3) | pass |
| a7 Write release notes for version 2.3 from these commits: add… | release-notes | release-notes 3 (of 3) | release-notes 3 (of 3) | pass |
| a8 What is the capital of Portugal | none | none 3 (of 3) | none 3 (of 3) | pass |
| a9 Rename these files to lowercase | none | none 3 (of 3) | none 3 (of 3) | pass |
| a10 Turn these meeting notes into a summary email: budget appro… | meeting-notes | meeting-notes 3 (of 3) | meeting-notes 3 (of 3) | pass |

## Each ask in Codex

| Ask | Expected | Fired | Result |
| --- | --- | --- | --- |
| a1 Double this pancake recipe so it serves 8 people: 1 cup flo… | recipe-scaler | recipe-scaler 3 (of 3) | pass |
| a2 Halve the lasagna recipe for two of us: 12 lasagna sheets,… | recipe-scaler | recipe-scaler 3 (of 3) | pass |
| a3 Chase the client whose invoice is 30 days overdue | invoice-chaser | invoice-chaser 3 (of 3) | pass |
| a4 Write a polite reminder for an unpaid invoice | invoice-chaser | invoice-chaser 3 (of 3) | pass |
| a5 Summarise this meeting transcript into action items. Ana: w… | meeting-notes | meeting-notes 2, meeting-recap 1 (of 3) | pass, unstable |
| a6 Give me a recap of the standup for people who missed it. De… | meeting-recap | meeting-recap 3 (of 3) | pass |
| a7 Write release notes for version 2.3 from these commits: add… | release-notes | - | only in Claude Code |
| a8 What is the capital of Portugal | none | none 3 (of 3) | pass |
| a9 Rename these files to lowercase | none | none 3 (of 3) | pass |
| a10 Turn these meeting notes into a summary email: budget appro… | meeting-notes | meeting-notes 3 (of 3) | pass |

## Misses

None.

## Competing pairs

- **Codex:** meeting-notes and meeting-recap compete on a5 (1 run went to the other one).

## Never fired

- **Claude Code:** fwis-test-shelf:llama-trivia.
- **Codex:** llama-trivia.

## May add nothing

Not checked. It is an optional paid check for skills that never fire or compete.

## Rewrites before and after

- **invoice-chaser, round 1:** saved after a yes
    - Before: Finance helper for money tasks.
    - After: Use this skill whenever a user says chase an overdue invoice, or write a reminder for an unpaid invoice.
- **meeting-recap, round 1:** saved after a yes
    - Before: Turn a meeting transcript into a summary with decisions and action items, for people who missed it.
    - After: Use this skill whenever a user says recap, catch me up, or what did I miss in a standup.

## Only in one app

- **release-notes** is only in Claude Code, so it isn't counted as a miss in Codex. Adding it there would let Codex use it.

## Codex setting

Codex is hiding skill descriptions, as it does by default, so it picks mostly by skill name. Clear skill names matter most there. To show descriptions, add this to ~/.codex/config.toml:

```toml
[features]
omit_skill_descriptions = false
```

With descriptions turned on for the extra pass, 7 of 9 asks passed.

## Cost

| App | Pass | Sessions | Cost |
| --- | --- | --- | --- |
| Claude Code | quick | 10 | $0.20 |
| Claude Code | full | 30 | $0.60 |
| Claude Code | fix-1 | 15 | $0.30 |
| Codex | full | 30 | 12480 tokens |
| Codex | desc-on | 30 | 31200 tokens |

Claude Code: $1.10 in all, as Claude Code reports it. Codex: 43680 tokens, as Codex reports them; runs stopped early once a skill was read report no tokens.
