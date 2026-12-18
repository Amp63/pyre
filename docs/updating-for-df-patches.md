# Updating pyre after a DiamondFire update

pyre's action methods, literals and sub-actions all come from DF's actiondump. The CodeClient recordings in `tests/fixtures/df/` record what DF actually stores when pyre's templates are placed. After a DF patch, update the actiondump, regenerate, then re-record to find anything DF now handles differently.

## 1. Update the actiondump and regenerate

1. Get the new actiondump by running `/getactiondump` on Node Beta, then minify it into `dfpyre/data/actiondump_min.json`:
   ```bash
   python -c "import json, sys; json.dump(json.load(open(sys.argv[1], encoding='utf-8')), open('dfpyre/data/actiondump_min.json', 'w', encoding='utf-8'), separators=(',', ':'))" path/to/actiondump.json
   ```
   This writes the same format as the current file, so the diff only shows real changes.
2. Regenerate, in this order:
   ```bash
   python -m dfpyre.scripts.action_literal_gen
   python -m dfpyre.scripts.particle_gen
   python -m dfpyre.scripts.action_gen
   ```
   If the generated code doesn't compile, a generator refuses to write its file and shows the bad line. The existing file is left as it was, so `dfpyre` still imports.

## 2. Run the tests offline

```bash
pytest -q
```

- **`test_actiondump.py` failures** point to actiondump data pyre can't use, such as a tag whose default isn't one of its options, or a condition that has no sub-action ID.
- **`"…" no longer has the same blocks as its recording`** is expected wherever actions were added or removed. That shifts the generated corpus, so the group named in the message needs re-recording.
- **Any other `test_df_recordings.py` failure** comes from a pyre code change. Recordings don't change unless you re-record.

## 3. Re-record in game

Setup: Minecraft open, the CodeClient API enabled in CodeClient's settings, and standing in code mode on a **throwaway test plot**. The first run asks you to approve scopes with `/auth`. After that, the token is reused until you restart the game.

Record in batches, and **clear the plot in game between batches**. CodeClient's `clear` doesn't work with DF's plot-clear menus, and the full corpus doesn't fit on a BASIC plot.

```bash
pytest tests/test_df_recordings.py --record-df -q                                          # hand-written corpus
pytest tests/test_df_recordings.py --record-df --df-corpus=subactions,repeat,control,select_obj -q
pytest tests/test_df_recordings.py --record-df --df-corpus=if_player,if_entity,if_game,if_var -q
pytest tests/test_df_recordings.py --record-df --df-corpus=player_action,game_action -q
pytest tests/test_df_recordings.py --record-df --df-corpus=entity_action -q
pytest tests/test_df_recordings.py --record-df --df-corpus=set_var -q
pytest tests/test_df_recordings.py --record-df --df-corpus=events -q
```

Templates are placed in swap mode, so templates that start with the same block are replaced, and anything else on the plot is left alone. If placement hangs and the player is frozen, run CodeClient's abort command in game. The test then fails with a placement error.

## 4. Review the results

Start with `git diff tests/fixtures/df/`. That diff shows every change in how DF stores pyre's output.

**A test fails with a diff.** DF stores something differently from what pyre builds. Either fix pyre to match, or, if the difference doesn't change meaning, normalize it away in `normalize_df()` in `tests/helpers.py`. Examples from earlier recordings:

- Conditions write their sub-action ID (e.g. `PIsNear`) into tag items, not their action name.
- Particle materials are stored as upper-case Bukkit names (`STONE`).
- SNBT number suffixes (`5.0d` vs `5.0`) and location `isBlock` don't change meaning, so they're normalized away.

**"Placed but not found in the scan".** DF refused the template. If the plot ran out of space, clear it and record smaller batches. Otherwise, one of the template's blocks is invalid. Find it with:

```bash
python tests/bisect_df_template.py "gen set_var 10"
```

This places each block as its own template and lists the ones DF refuses. It only handles blocks that stand alone, without brackets. If it freezes, the template it stopped on is the culprit. Abort in game, then decode that template.

Causes seen so far:

- **An action DF removed but the actiondump doesn't mark deprecated** (e.g. `CountValues`). Add it to `dfpyre/data/deprecated_actions.json` and regenerate.
- **An outdated sub-action ID.** `SUBACTION_LOOKUP` is derived from the actiondump, so this should only affect old IDs users still write. Add the old ID to `dfpyre/data/legacy_subactions.json`, mapped to its replacement, and pyre will convert it with a warning.

## 5. Commit

Commit the new actiondump, the regenerated files (`action_classes.py`, `action_literals.py`, `particle_item.py`), any data-file fixes, and the updated recordings together.
