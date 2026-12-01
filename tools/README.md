# How the site's data is kept

`data.json` in the repository root is the only file the site reads for its daily
data: `{ summary, signals, europe, events: [...], detections: [...] }`.
Everything else in the root (page, maps, icons) changes rarely.

## Files here

- `hpai.py`: the tool described below.
- `DAILY_UPDATE.md`: working instructions for the scheduled morning update.
- `run-log.md`: one line per update run, newest first (created by the first run).

## The tool

`tools/hpai.py` checks `data.json` and applies small change files to it.

```
python3 -I tools/hpai.py status   data.json                # what is in the file
python3 -I tools/hpai.py find     data.json --state KS     # search it, one line per document
python3 -I tools/hpai.py validate data.json                # check it
python3 -I tools/hpai.py apply    data.json changes.json   # apply a change file
```

Add `--stamp` to `apply` to set both "Updated" times to now. The header of
`hpai.py` lists every key a change file can hold.

## Rules

- Do not edit `data.json` by hand. Write a change file and apply it; the tool
  refuses to write a result that fails its checks.
- The public copy carries no personal wording. Any text containing "Jay's"
  fails validation.
- Never invent detections, counts, places or dates. Official sources first.
- Publishing is a commit of `data.json` to `main`. GitHub Pages serves it within
  a minute or two, and the page re-reads `data.json` whenever it is opened.

## Why change files

The private Claude artifact used to read a Claude database. A cloud session
cannot save that database to a file, so the site could not be refreshed by
exporting it. Since December 2026 the artifact reads its own copy of
`data.json`, and every update is a change file applied to this one file.
