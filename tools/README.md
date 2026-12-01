# How the site's data is kept

`data.json` in the repository root is the only file the site reads for its daily
data: `{ summary, signals, europe, events: [...], detections: [...] }`.
Everything else in the root (page, maps, icons) changes rarely.

## The tool

`tools/hpai.py` checks `data.json` and applies small change files to it.

```
python3 -I tools/hpai.py status   data.json                # what is in the file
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

The private Claude artifact reads a Claude database. A cloud session cannot
save that database to a file, so the site cannot be refreshed by exporting it.
Updates to the site are therefore made as change files against `data.json`.
