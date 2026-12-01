# Morning update: working instructions

For the scheduled session that refreshes HPAI Watch. Read all of this before you start.

## What you are updating

`data.json` in this repository is the only data file. The public site
(https://smhf7s7gkr-cyber.github.io/hpai-watch/) and Jay's private artifact both
read a copy of it. There is no database any more.

You change `data.json` only by writing one change file and running
`tools/hpai.py apply`. Never edit it directly. Run every script with `python3 -I`.

## 1. Read the research guide

The sources to check, how to read each one, and what every document and summary
block must contain are kept in the prompt of the scheduled task named
**"HPAI Watch research guide (keep off)"**, id `trig_017EjQSq9QfjzvNQiNsmemT7`.
That task is switched off on purpose and only stores the guide. Load the tool
that lists scheduled tasks (ToolSearch, "list_triggers"), list the tasks
including disabled ones, and read that prompt in full.

Follow the guide for:

- its section 2, RESEARCH (A to I): every source and how to read it;
- its sections 3 to 6: fields, ids (its "doc_id" is a document's `id` here),
  aggregation and de-duplication rules, and the contents of the summary,
  signals and Europe blocks. Raptors are always named by species.

Do not follow the guide for anything about the artifact database. Ignore its
sentence about ArtifactData, its step 1 (reading state), its step 7 (batch
writes) and every mention of versions or `if_version`. Do not call any database
tool. Its curl allow-list still holds; use WebFetch for every other host.

If you cannot read the guide, stop: log that with `hpai.py log`, push the log,
and say so. Do not research from memory.

Anything under "Amendments" at the end of this file overrides the guide.

## 2. See what the file holds now

```
python3 -I tools/hpai.py status data.json
python3 -I tools/hpai.py show data.json summary        # also: signals, europe, events
python3 -I tools/hpai.py find data.json --since 2026-11-15 --country US --category wild
python3 -I tools/hpai.py find data.json --state KS,MO --text owl
python3 -I tools/hpai.py get  data.json 2026-11-20-tx-dairy
```

`find` prints one line per document; add `--full` for whole documents and
`--events` to search die-off events. Do not print the whole file: it is about
300 KB. Your own scripts may read `data.json` (it is plain JSON) to compare it
with a downloaded table, but must not write it.

Before adding a document, check that the event is not already there: search by
state and date range, or by `--text`.

## 3. Write for the public

This file is public.

- Never write "Jay's states", and do not address Jay. The tool rejects any text
  containing "Jay's".
- Do not write a roll call of KS, MO, AZ, ID, UT and SD. Still make the extra
  source checks the guide asks for in those six states. Report what you find
  there like any other news: always in the detection log, and in the headline
  or notes only when it earns a place on its own.

## 4. Write one change file

Write `/home/claude/changes.json` (outside the repository; do not commit it).
The header of `tools/hpai.py` lists every key. How the guide's terms map:

| The guide says | In the change file |
|---|---|
| a new detection, or a full rewrite of one | `"upsert_detections": [ {whole document, with "id"} ]` |
| change a field or two of a detection | `"patch_detections": {"<id>": {"count": 3}}` (null removes a field) |
| delete a detection | `"delete_detections": ["<id>"]` |
| events | `upsert_events`, `patch_events`, `delete_events` |
| report/summary | `"set": {"summary": {...}}`, or just the part that changed, e.g. `"set": {"summary.tiles.dairy": {...}}` |
| report/signals | `"set": {"signals.wastewater": {...}}` and so on |
| report/europe | `"set": {"europe": {...}}` or a part of it |
| delete documents older than 110 days | `"prune_days": 110` (use it every run) |
| updatedAt | leave it out; `--stamp` writes it |

A small example:

```json
{
  "upsert_detections": [
    {"id": "2026-12-01-ks-barton-wild", "date": "2026-12-01", "dateApprox": false,
     "country": "US", "state": "KS", "county": "Barton", "category": "wild",
     "count": 3, "countUnit": "detections", "period": "Detected 1 Dec (collected 20 Nov)",
     "what": "Wild birds: 3 HPAI detections (2 mallards, 1 bald eagle) · raptors: bald eagle (Barton) · hunter harvest 2, morbidity/mortality 1",
     "source": "USDA APHIS wild-bird detections table",
     "url": "https://www.aphis.usda.gov/livestock-poultry-disease/avian/avian-influenza/hpai-detections/wild-birds"}
  ],
  "patch_detections": {"2026-11-20-tx-dairy": {"count": 2}},
  "set": {"summary.tiles.human": {"value": "76", "sub": "..."}},
  "prune_days": 110
}
```

## 5. Apply and check

```
python3 -I tools/hpai.py apply data.json /home/claude/changes.json --stamp
```

If it prints `ERROR`, nothing was written: correct the change file and run it
again. Then look at `git diff --stat`, run `status`, and `get` two of the
documents you added to see that they read correctly.

If nothing changed today, still apply `{"prune_days": 110}` with `--stamp` so
the "Updated" time moves, and say so in the log.

## 6. Publish, in this order

**a. The private artifact.** `data.json` was written by `tools/hpai.py` in your
own session. Publish that one file to Jay's artifact
https://claude.ai/artifact/T6jXRrsWK7T6dSrhraXgQF (slug
`d35a87de-e648-48b4-b1dd-b06eb7ef8aa0`): get the artifact's current version,
list its files, then publish from files with `base_version` set to that version
and `files` set to `[{"as": "data.json", "path": "/home/claude/hpai-watch/data.json"}]`.
Keep the default patch mode. Send no other file, no title and no icon.

**b. The run log.**

```
python3 -I tools/hpai.py log tools/run-log.md "added 12, updated 3, deleted 0; newest 2026-12-01; unreadable: none; artifact: published"
```

Name every source you could not read.

**c. The site.** Commit `data.json` and `tools/run-log.md` to `main` and push.
GitHub Pages serves `main`, so do not create a branch or a pull request.

```
git add data.json tools/run-log.md
git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit -m "Daily update YYYY-MM-DD"
git -c push.negotiate=true push origin main
```

If the push is rejected, run `git fetch --depth=50 origin main`, then
`git rebase origin/main`, and push once more. If it still fails, say so plainly
in your final summary.

## 7. Finish

End with the short plain summary the guide's last step describes: new, updated
and deleted documents by region, how far back the log reaches, sources that
could not be read, and any new raptor detections in full. Add whether the
artifact publish and the push succeeded.

## Amendments to the research guide

None yet. Newer rules go here.
