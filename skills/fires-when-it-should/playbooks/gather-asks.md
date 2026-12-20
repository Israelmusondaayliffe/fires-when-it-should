# Gather asks

Goal: a confirmed list of the user's real asks, cleaned of private details, each with the skill that should fire (or "none").

## 1. The report folder

```
python3 SCRIPTS/state.py where
```

If it prints a folder, use it. If not, ask once where reports should go and save the answer:

```
python3 SCRIPTS/state.py set-folder <folder>
```

If the folder already has `.fires-when-it-should/state.json`, this is a rerun: follow "Reruns" in `report.md` alongside the steps below.

## 2. The user's OK

Say plainly what will be read, then ask:

- Claude Code: `~/.claude/history.jsonl` and the session files in `~/.claude/projects/`
- Codex: `~/.codex/history.jsonl` and the session files in `~/.codex/sessions/`
- only the text of what they asked is kept, private details are stripped, they see the cleaned list before anything runs, and the raw copy is deleted at the end

Count first, at no cost:

```
python3 SCRIPTS/read_history.py --count-only
```

If they say no, or there is no history, ask them for about 10 things they ask their apps to do, in their own words. Write them to `WORK/raw.json` as `{"asks": [{"text": "...", "apps": ["claude", "codex"], "source": "user"}]}` and go to step 4.

## 3. Read the history

```
python3 SCRIPTS/read_history.py --out WORK/raw.json
```

Defaults: the last 90 days, the 200 newest asks, both apps. Fewer than 5 asks: ask the user for more to reach about 10.

## 4. Strip private details

Look through `WORK/raw.json` for people's names and business names. Pass them in, with the user's own name if you know it:

```
python3 SCRIPTS/strip_private.py WORK/raw.json --out WORK/asks.json --names "Name One,Name Two"
```

It replaces keys, emails, links, paths, phone numbers, handles and those names with markers like `[email]`, and adds the computer's user name and git name itself.

An ask that points at something it doesn't include ("this transcript", "these commits") makes a test run look for the missing file and ask for it instead of picking a skill. Live runs showed this. Mark such asks and offer to add a short made-up example of the input to each, so the ask stands on its own.

Show the cleaned list as a numbered table (id and text). Ask the user to drop any ask they don't want tested and to say if anything private is left. Fix what they point out in `WORK/asks.json`. Then delete the raw copy:

```
rm WORK/raw.json
```

## 5. The shelf

```
python3 SCRIPTS/read_shelf.py --out WORK/shelf.json --cwd <the folder they usually work in>
```

Personal and project skills count as the user's own. Installed plugins count as someone else's unless the user says a plugin is theirs; rerun with `--own-plugin <name>` for each one they name.

## 6. Expected skills, in one pass

For each ask, propose the skill that should fire, or "none" when no skill fits. Use the skill names and descriptions in `WORK/shelf.json`. A skill installed in one app only can still be expected; the other app will mark it "only in".

Show one table: ask, proposed skill, and a short reason when it isn't obvious. Also list the plugins you are treating as the user's own. Ask the user to correct both in one reply. Write their answers into `WORK/asks.json`: set `expected` (a bare skill name or "none") and `confirmed: true` on every ask they kept.

Next: `check-shelf.md`.
