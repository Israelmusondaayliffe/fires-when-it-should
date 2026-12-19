# Report

Goal: one Markdown report in the user's folder, the confirmed asks kept for next time, nothing else left behind.

## 1. Write it

```
python3 SCRIPTS/write_report.py --asks WORK/asks.json --shelf WORK/shelf.json --results WORK/results.json \
  --fired WORK/fired.json --predictions WORK/predictions.json --rewrites WORK/rewrites.json \
  --adds-nothing WORK/adds-nothing.json --out <folder>/fires-when-it-should-report-<YYYY-MM-DD>.md
```

Leave out any input that wasn't made. On a rerun, add `--plan WORK/plan.json`.

The report opens with the score before and after in each app, then shows every ask's expected skill against the skill that fired (x of n), then the misses, competing pairs, never-fired skills, skills that may add nothing, rewrites before and after, the Codex setting and the cost. Add suggested fixes for other people's skills under the misses or pairs they belong to.

## 2. Keep what's needed for next time

```
python3 SCRIPTS/state.py save --folder <folder> --asks WORK/asks.json --shelf WORK/shelf.json --grades WORK/grades.json --results WORK/results.json
```

This keeps the confirmed, cleaned asks with their expected skills, a fingerprint of each skill, the competing pairs, the score and the run results (picks, costs and answers, no transcripts).

## 3. Clean up

Delete `WORK`, with its working copies, transcripts and backups:

```
rm -r WORK
```

Check that nothing else was made outside the report folder and `~/.config/fires-when-it-should/config.json`.

## 4. Tell the user

In a few lines: the score before and after in each app, the biggest finding, where the report is, and the one next step to offer (a fix round, the extra Codex pass, or the deeper full run).

## Reruns

When `.fires-when-it-should/state.json` exists in the folder:

1. Gather asks as in `gather-asks.md` steps 2 to 5, then work out what's new:

   ```
   python3 SCRIPTS/state.py plan --folder <folder> --asks WORK/asks.json --shelf WORK/shelf.json --out WORK/plan.json --merged-out WORK/merged-asks.json
   ```

2. Show only the new asks for a yes, and set their expected skills. Kept asks keep theirs. Use `WORK/merged-asks.json` as the ask list from here on, and start from the last results so kept asks keep their last result:

   ```
   cp <folder>/.fires-when-it-should/results.json WORK/results.json
   ```
3. Test only the new asks plus `rerun_asks` (asks of new or changed skills and of the skills they compete with), with `--pass rerun --only <ids>`, after a cost estimate and a yes.
4. Write the report with `--plan WORK/plan.json`, so it says what changed since last time.
5. Always offer the deeper full run over every ask, kept ones included. Show its estimate (`cost.py estimate --runs 3 --results ...`) and run it as `--pass full` only after a yes.
