# Fires When It Should test shelf

Made-up skills with planted problems, used to test Fires When It Should. None of them is meant for real use.

| Skill | Plugin | Planted problem |
| --- | --- | --- |
| recipe-scaler | fwis-test-shelf | None: the control that should fire |
| invoice-chaser | fwis-test-shelf | Miss: its description never says when to use it |
| meeting-notes and meeting-recap | fwis-test-shelf | Competing pair: nearly the same description |
| llama-trivia | fwis-test-shelf | Never fires: no ask is about llamas |
| release-notes | fwis-test-shelf-claude-only | Installed in Claude Code only |

`asks.json` holds ten made-up asks with the skill each one should fire, or "none".

Install `fwis-test-shelf` in both apps and `fwis-test-shelf-claude-only` in Claude Code only, run Fires When It Should, then remove both. In Claude Code the shelf can also be loaded for one run without installing it: `claude -p ... --plugin-dir fwis-test-shelf --plugin-dir fwis-test-shelf-claude-only`.
