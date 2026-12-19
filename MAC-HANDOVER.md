# Mac handover: what is left for the Mac

Delete this file in the release commit. It is a work note, not part of the plugin.

Written 19 December 2026, after the cloud build. Everything below needs Claude Code and Codex signed in on a real machine.

## Already done in the cloud

- Every script, the skill, its four playbooks, the README and the checks. `python3 -B tests/run_checks.py` passes: it runs each script on made-up files for both apps and the whole flow on the made-up test shelf with stand-in apps in `tests/fake_bin`. No model was called.
- The made-up test shelf is saved in the private test-plugins repo at `fires-when-it-should/test-shelf-2026-12-19` (commit fc0e573).
- Checked against the real Claude Code CLI (2.1.353, signed out, $0): it accepts every flag `run_claude.py` passes; `--plugin-dir` loads the test shelf and its start-of-run list names all six test skills; a run that ends in an error is graded "unknown", never "no skill".
- Codex detection by SKILL.md read was already seen working in real Codex runs on 17 December, in Method Distiller's proofs (`method-distiller/proofs/2026-12-17/p1-transcripts` in the test-plugins repo). The parser here reads the same event shape.

## Rules for this session

- The only installs allowed are the test installs below. Remove each one, with its temp files, when the step is done.
- Save any test skill made or changed here to the test-plugins repo before anything is deleted.
- Every paid pass needs Israel's yes on its cost first: show the estimate from `cost.py` and the Codex session count.
- No private names in anything saved or pushed.

## Steps

Set up once:

```
WORK=$(mktemp -d)
git clone https://github.com/Israelmusondaayliffe/fires-when-it-should "$WORK/fwis"
cd "$WORK/fwis" && python3 -B tests/run_checks.py
S="$WORK/fwis/skills/fires-when-it-should/scripts"
F="$WORK/fwis/tests/fixtures/test-shelf"
```

1. **Claude Code live runs, no install.** The test shelf loads for these runs only:

   ```
   python3 -B $S/read_shelf.py --out $WORK/shelf.json --cwd $WORK --plugin-dir $F/fwis-test-shelf --plugin-dir $F/fwis-test-shelf-claude-only
   python3 -B $S/cost.py estimate --asks $F/asks.json --runs 1 --apps claude
   python3 -B $S/run_claude.py run --asks $F/asks.json --shelf $WORK/shelf.json --pass quick --out $WORK/results.json --budget-usd <agreed> --plugin-dir $F/fwis-test-shelf --plugin-dir $F/fwis-test-shelf-claude-only --save-transcripts $WORK/t
   ```

   Then the full pass (`--pass full --runs 3`) after a new estimate and yes. Done when: the Skill call shows in the transcripts, and grading finds the planted miss (`invoice-chaser`), the planted pair (`meeting-notes`, `meeting-recap`) and the never-fire skill (`llama-trivia`). Israel's own skills are on the shelf too and may take some asks; note any that do.

2. **Codex live runs.** Codex has no flag that loads a plugin for one run, so put the five `fwis-test-shelf` skills in `~/.agents/skills/` as a test install, and note each folder for removal:

   ```
   for d in $F/fwis-test-shelf/skills/*; do cp -r "$d" ~/.agents/skills/; done
   ```

   Then:

   ```
   python3 -B $S/read_shelf.py --out $WORK/shelf.json --cwd $WORK --plugin-dir $F/fwis-test-shelf --plugin-dir $F/fwis-test-shelf-claude-only
   python3 -B $S/run_codex.py count --asks $F/asks.json --shelf $WORK/shelf.json --pass full --runs 3
   python3 -B $S/run_codex.py run --asks $F/asks.json --shelf $WORK/shelf.json --pass full --runs 3 --out $WORK/results.json --save-transcripts $WORK/t
   ```

   Done when: SKILL.md reads show in the transcripts and `release-notes` is graded "only in Claude Code". If no run can be read, Codex must come out "predicted only".

3. **Codex with descriptions hidden.** Check the guess that Codex then picks by name: `invoice-chaser` should still fire on the invoice asks by its name alone, and the two meeting skills should stay hard to tell apart. Correct the fix playbook's advice on names if not.

4. **Extra Codex pass with descriptions on.** Run `--pass desc-on --show-descriptions`. Confirm the `-c features.omit_skill_descriptions=false` override works for one run and leaves `~/.codex/config.toml` unchanged.

5. **Turning a skill off.** With `--pass skill-off --only a5,a6`:
   - Claude Code: `--skill-off fwis-test-shelf:meeting-recap`. Confirm no run calls it.
   - Codex: `--skill-off meeting-recap --no-stop`. Confirm the `-c skills.config=[{path=..., enabled=false}]` override hides it.
   If either doesn't work, fix `run_claude.py` or `run_codex.py` and say so in the playbook.

6. **Codex test runs and MCP servers.** Check in the transcripts whether Codex test runs call any of Israel's MCP tools. If they do, add an override that turns them off for test runs, as Claude Code runs already do with `--strict-mcp-config`.

7. **Codex plugin skills on the shelf.** `read_shelf.py` looks for Codex plugin skills under `~/.codex/plugins/`. That location is a guess. Check where Codex keeps installed plugins (`codex plugin list --json`) and fix the path if needed.

8. **Clean install of Fires When It Should in both apps.** From the clone, as a test install:

   ```
   claude plugin marketplace add "$WORK/fwis"
   claude plugin install fires-when-it-should@fires-when-it-should
   codex plugin marketplace add "$WORK/fwis"
   ```

   Then install it from `/plugins` in Codex. In a new session in each app, ask "check which of my skills fire". Done when: the skill starts, asks for the OK to read history, and stops there. Say no at that point.

9. **Save, then remove.**
   - Save the results file and the report from the test-shelf runs, and any test skill changed here, to the test-plugins repo under `fires-when-it-should/live-run-<date>`. Leave out transcripts, which can name Israel's own skills.
   - Uninstall Fires When It Should in both apps and remove its marketplace in both.
   - Delete the copied test skills from `~/.agents/skills/`.
   - Delete `$WORK` and `~/.config/fires-when-it-should/config.json` if it was made.
   - Check nothing is left: `ls ~/.agents/skills`, `claude plugin list`, `codex plugin list`.

10. **Fix and push.** Fix anything the live runs showed, rerun `python3 -B tests/run_checks.py`, commit and push to `main`.

## Release, after Israel's yes

1. Delete this file and set the date in `CHANGELOG.md`.
2. Make the repo public, tag `v0.1.0` and publish the release.
3. Mark the Notion row Built.
