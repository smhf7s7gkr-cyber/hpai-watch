#!/usr/bin/env python3
"""HPAI Watch data tool.

data.json is the one file the site reads. This tool reads it, checks it and
applies small change files to it, so nobody has to handle 300 KB of JSON by hand.

Reading (prints a little at a time; never print the whole file):
  python3 -I tools/hpai.py status   data.json
  python3 -I tools/hpai.py show     data.json summary        (or signals, europe, events)
  python3 -I tools/hpai.py find     data.json --since 2026-11-15 --state KS,MO --text owl
        filters: --since --until (dates), --state --country --category (comma lists),
                 --text (in county, what, source), --full (whole documents), --events
  python3 -I tools/hpai.py get      data.json ID [ID ...]    whole documents by id

Changing:
  python3 -I tools/hpai.py validate data.json
  python3 -I tools/hpai.py apply    data.json changes.json [--stamp] [--allow-shrink]
  python3 -I tools/hpai.py log      tools/run-log.md "one line about this run"

A change file is JSON with any of these keys (applied in this order):

  "replace": [{"path": "summary.headline", "find": "old text", "with": "new text"}]
        exact text swap inside one string; "find" must occur exactly once
  "set":     {"summary": {...}, "signals.wastewater": {...}, "europe.tiles.wild.value": "342"}
        replace the value at a path (dots for keys, [n] for list items)
  "delete":  [{"path": "summary.notes[2]", "startswith": "Old note"}]
        remove a key or list item; "startswith" (optional) must match its text
  "upsert_detections": [{"id": "2026-12-01-ks-barton-wild", "date": "2026-12-01", ...}]
        whole documents: added when the id is new, replaced when it exists
  "patch_detections":  {"2026-11-20-tx-dairy": {"count": 2, "county": null}}
        change some fields of an existing document; null removes a field
  "delete_detections": ["2026-08-10-wi-unknown-wild"]
  "upsert_events", "patch_events", "delete_events": the same, for die-off events
  "prune_days": 110
        drop detections older than this many days (and finished events that old)

--stamp sets summary.updatedAt and europe.updatedAt to the current time.
Nothing is written unless the result passes validation. The file is public and
must not carry personal wording: any text containing "Jay's" fails validation.
"""
import datetime
import json
import re
import sys

TOP_KEYS = ["summary", "signals", "europe", "events", "detections"]
COUNTRIES = {"US", "CA", "EU", "UK"}
CATEGORIES = {"commercial", "backyard", "wild", "mammal", "dairy", "human", "other"}
SUMMARY_TILES = ["poultry", "dairy", "wild", "mammals", "canada", "human"]
PERSONAL = re.compile(r"\bJay['’]s\b", re.IGNORECASE)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PATH_PART = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def order_doc(doc):
    """Keys in alphabetical order with "id" last, as the site file has always had."""
    out = {k: doc[k] for k in sorted(doc) if k != "id"}
    out["id"] = doc["id"]
    return out


def normalize(data):
    """Newest first, then by id; fixed top-level order."""
    for coll in ("events", "detections"):
        docs = [order_doc(d) for d in data[coll]]
        docs.sort(key=lambda d: d["id"])
        docs.sort(key=lambda d: d.get("date", ""), reverse=True)
        data[coll] = docs
    return {k: data[k] for k in TOP_KEYS}


def strings(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from strings(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def valid_date(s):
    if not isinstance(s, str) or not DATE.match(s):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def valid_stamp(s):
    try:
        datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def validate(data):
    errors, warnings = [], []
    if not isinstance(data, dict) or sorted(data) != sorted(TOP_KEYS):
        return [f"top-level keys must be exactly {TOP_KEYS}"], warnings

    summary, europe = data["summary"], data["europe"]
    for name, block in (("summary", summary), ("europe", europe)):
        if not isinstance(block, dict):
            errors.append(f"{name} must be an object")
            continue
        if not isinstance(block.get("headline"), str) or not block["headline"].strip():
            errors.append(f"{name}.headline is missing")
        if not valid_stamp(block.get("updatedAt")):
            errors.append(f"{name}.updatedAt is not a valid time")
        tiles = block.get("tiles")
        if not isinstance(tiles, dict) or not tiles:
            errors.append(f"{name}.tiles is missing")
        else:
            for key, tile in tiles.items():
                if not isinstance(tile, dict) or "value" not in tile or "sub" not in tile:
                    errors.append(f"{name}.tiles.{key} needs value and sub")
        for i, note in enumerate(block.get("notes") or []):
            if not isinstance(note, dict) or not isinstance(note.get("text"), str):
                errors.append(f"{name}.notes[{i}] needs text")
    if isinstance(summary, dict) and isinstance(summary.get("tiles"), dict):
        for key in SUMMARY_TILES:
            if key not in summary["tiles"]:
                errors.append(f"summary.tiles.{key} is missing")
    if not isinstance(data["signals"], dict):
        errors.append("signals must be an object")

    for coll in ("detections", "events"):
        docs = data[coll]
        if not isinstance(docs, list):
            errors.append(f"{coll} must be a list")
            continue
        seen = set()
        for i, doc in enumerate(docs):
            where = f"{coll}[{i}]"
            if not isinstance(doc, dict) or not isinstance(doc.get("id"), str) or not doc["id"]:
                errors.append(f"{where} has no id")
                continue
            where = f"{coll} {doc['id']}"
            if doc["id"] in seen:
                errors.append(f"{where}: duplicate id")
            seen.add(doc["id"])
            if not re.match(r"^[a-z0-9-]+$", doc["id"]):
                warnings.append(f"{where}: id should be lowercase letters, digits and hyphens")
            if not valid_date(doc.get("date")):
                errors.append(f"{where}: date must be YYYY-MM-DD")
            if not isinstance(doc.get("state"), str) or not doc["state"]:
                errors.append(f"{where}: state (area code) is missing")
            for field in ("source", "url"):
                if not isinstance(doc.get(field), str) or not doc[field]:
                    errors.append(f"{where}: {field} is missing")
            if isinstance(doc.get("url"), str) and not doc["url"].startswith(("http://", "https://")):
                errors.append(f"{where}: url must start with http")
            if "count" in doc and (isinstance(doc["count"], bool) or not isinstance(doc["count"], (int, float))):
                errors.append(f"{where}: count must be a number")
            if "country" in doc and doc["country"] not in COUNTRIES:
                errors.append(f"{where}: country must be one of {sorted(COUNTRIES)}")
            if coll == "detections":
                if doc.get("country") not in COUNTRIES:
                    errors.append(f"{where}: country is missing")
                if doc.get("category") not in CATEGORIES:
                    errors.append(f"{where}: category must be one of {sorted(CATEGORIES)}")
                if not isinstance(doc.get("what"), str) or not doc["what"]:
                    errors.append(f"{where}: what is missing")
        if coll == "detections" and not docs:
            errors.append("detections is empty")

    for path, text in strings(data):
        if PERSONAL.search(text):
            errors.append(f"personal wording (\"Jay's\") at {path}")
    return errors, warnings


def parse_path(path):
    parts = []
    for key, index in PATH_PART.findall(path):
        parts.append(key if key else int(index))
    if not parts:
        raise ValueError(f"bad path: {path!r}")
    return parts


def walk(data, path):
    """Return (container, last key) for a path such as summary.notes[2].text."""
    parts = parse_path(path)
    node = data
    for part in parts[:-1]:
        node = node[part]
    return node, parts[-1]


def text_of(value):
    if isinstance(value, dict):
        return str(value.get("text", ""))
    return str(value)


def upsert(docs, new_docs, report, label):
    by_id = {d["id"]: i for i, d in enumerate(docs)}
    for doc in new_docs:
        if not isinstance(doc, dict) or not doc.get("id"):
            raise ValueError(f"{label}: every document needs an id")
        if doc["id"] in by_id:
            docs[by_id[doc["id"]]] = doc
            report[f"{label} updated"] += 1
        else:
            by_id[doc["id"]] = len(docs)
            docs.append(doc)
            report[f"{label} added"] += 1


def patch(docs, patches, report, label):
    by_id = {d["id"]: d for d in docs}
    for doc_id, fields in patches.items():
        if doc_id not in by_id:
            raise ValueError(f"patch: {label} {doc_id} does not exist")
        if "id" in fields:
            raise ValueError(f"patch: {label} {doc_id}: an id cannot be changed")
        for key, value in fields.items():
            if value is None:
                by_id[doc_id].pop(key, None)
            else:
                by_id[doc_id][key] = value
        report[f"{label} patched"] += 1


def remove(docs, ids, report, label):
    wanted = set(ids)
    present = {d["id"] for d in docs}
    for missing in sorted(wanted - present):
        print(f"note: {label} {missing} was not there to delete")
    kept = [d for d in docs if d["id"] not in wanted]
    report[f"{label} deleted"] += len(docs) - len(kept)
    return kept


def apply_changes(data, changes, today, stamp):
    report = {k: 0 for k in (
        "text replaced", "values set", "items deleted",
        "detections added", "detections updated", "detections deleted",
        "detections patched", "events added", "events updated", "events deleted",
        "events patched", "pruned")}

    for op in changes.get("replace", []):
        node, key = walk(data, op["path"])
        current = node[key]
        if not isinstance(current, str):
            raise ValueError(f"replace: {op['path']} is not text")
        if current.count(op["find"]) != 1:
            raise ValueError(f"replace: {op['find']!r} occurs {current.count(op['find'])} times in {op['path']} (need exactly 1)")
        node[key] = current.replace(op["find"], op["with"])
        report["text replaced"] += 1

    for path, value in changes.get("set", {}).items():
        node, key = walk(data, path)
        node[key] = value
        report["values set"] += 1

    # delete from the end so earlier list positions stay valid
    deletes = [op if isinstance(op, dict) else {"path": op} for op in changes.get("delete", [])]
    deletes.sort(key=lambda o: [(1, p) if isinstance(p, int) else (0, p) for p in parse_path(o["path"])], reverse=True)
    for op in deletes:
        node, key = walk(data, op["path"])
        if "startswith" in op and not text_of(node[key]).startswith(op["startswith"]):
            raise ValueError(f"delete: {op['path']} does not start with {op['startswith']!r}")
        del node[key]
        report["items deleted"] += 1

    for label in ("detections", "events"):
        upsert(data[label], changes.get(f"upsert_{label}", []), report, label)
        patch(data[label], changes.get(f"patch_{label}", {}), report, label)
        data[label] = remove(data[label], changes.get(f"delete_{label}", []), report, label)

    days = changes.get("prune_days")
    if days:
        cutoff = (today - datetime.timedelta(days=int(days))).isoformat()
        before = len(data["detections"]) + len(data["events"])
        data["detections"] = [d for d in data["detections"] if d.get("date", "9999") >= cutoff]
        data["events"] = [e for e in data["events"]
                          if e.get("date", "9999") >= cutoff or e.get("status") == "ongoing"]
        report["pruned"] = before - len(data["detections"]) - len(data["events"])

    if stamp:
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data["summary"]["updatedAt"] = now
        data["europe"]["updatedAt"] = now
    return report


def status(data):
    dets = data["detections"]
    dates = sorted(d["date"] for d in dets if d.get("date"))
    print(f"updated: summary {data['summary'].get('updatedAt')} | europe {data['europe'].get('updatedAt')}")
    print(f"detections: {len(dets)} ({dates[0]} to {dates[-1]}) | events: {len(data['events'])}")
    for field in ("country", "category"):
        counts = {}
        for d in dets:
            counts[d.get(field)] = counts.get(d.get(field), 0) + 1
        print(f"  by {field}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))
    print("  newest: " + ", ".join(d["id"] for d in sorted(dets, key=lambda d: d["date"], reverse=True)[:5]))


def show(problems, kind):
    for line in problems[:40]:
        print(f"{kind}: {line}")
    if len(problems) > 40:
        print(f"{kind}: ... and {len(problems) - 40} more")


def cmd_show(data, block):
    if block not in TOP_KEYS:
        raise ValueError(f"show: choose one of {TOP_KEYS[:4]}")
    if block == "detections":
        raise ValueError("show: detections is too large to print; use find")
    if block == "events":
        for doc in data["events"]:
            print(dumps(doc))
    else:
        print(json.dumps(data[block], ensure_ascii=False, indent=1))


def cmd_find(data, opts):
    def wanted(name):
        value = opts.get(name)
        return {v.strip().lower() for v in value.split(",")} if value else None

    states, countries, categories = wanted("state"), wanted("country"), wanted("category")
    text = (opts.get("text") or "").lower()
    docs = data["events"] if "events" in opts else data["detections"]
    shown = 0
    for doc in docs:
        date = doc.get("date", "")
        if opts.get("since") and date < opts["since"]:
            continue
        if opts.get("until") and date > opts["until"]:
            continue
        if states and str(doc.get("state", "")).lower() not in states:
            continue
        if countries and str(doc.get("country", "")).lower() not in countries:
            continue
        if categories and str(doc.get("category", "")).lower() not in categories:
            continue
        if text and text not in " ".join(str(doc.get(k, "")) for k in ("county", "what", "source", "species", "id")).lower():
            continue
        shown += 1
        if "full" in opts:
            print(dumps(doc))
        else:
            count = f"{doc['count']} {doc.get('countUnit', '')}".strip() if "count" in doc else "-"
            what = str(doc.get("what", doc.get("species", "")))
            print(" | ".join([doc["id"], date, str(doc.get("state", "")), str(doc.get("county", "-")),
                              str(doc.get("category", doc.get("kind", ""))), count, what[:110]]))
    print(f"({shown} of {len(docs)} shown)")


def cmd_get(data, ids):
    by_id = {d["id"]: d for d in data["detections"] + data["events"]}
    for doc_id in ids:
        print(dumps(by_id[doc_id]) if doc_id in by_id else f"not found: {doc_id}")


def cmd_log(path, text):
    """Newest line first; keep the last 90 runs."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = "# Run log\n\nOne line per run, newest first. Written by tools/hpai.py log.\n\n"
    try:
        with open(path, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if ln.startswith("- ")]
    except FileNotFoundError:
        lines = []
    lines.insert(0, f"- {stamp} | " + " ".join(text.split()))
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines[:90]) + "\n")
    print(f"Logged to {path}.")


def cmd_apply(data, data_path, change_path, flags):
    before = dumps(data)
    count_before = len(data["detections"])
    today = datetime.datetime.now(datetime.timezone.utc).date()
    report = apply_changes(data, load(change_path), today, "stamp" in flags)
    data = normalize(data)
    errors, warnings = validate(data)
    show(warnings, "warning")
    if errors:
        show(errors, "ERROR")
        print("Nothing written.")
        return 1
    if len(data["detections"]) < 0.75 * count_before and "allow-shrink" not in flags:
        print(f"ERROR: detections would drop from {count_before} to {len(data['detections'])}. "
              "Nothing written (use --allow-shrink if that is intended).")
        return 1
    after = dumps(data)
    print(", ".join(f"{k} {v}" for k, v in report.items() if v) or "no changes requested")
    if after == before:
        print("NO CHANGE: data.json already matches.")
        return 0
    with open(data_path, "w", encoding="utf-8") as f:
        f.write(after)
    print(f"Wrote {data_path}: {len(data['detections'])} detections, {len(data['events'])} events, "
          f"{len(after.encode('utf-8'))} bytes, updated {data['summary'].get('updatedAt')}.")
    return 0


def main(argv):
    opts, args, i = {}, [], 1
    valued = {"since", "until", "state", "country", "category", "text"}
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("--"):
            name = arg[2:]
            if name in valued:
                if i + 1 >= len(argv):
                    raise ValueError(f"--{name} needs a value")
                opts[name] = argv[i + 1]
                i += 1
            else:
                opts[name] = True
        else:
            args.append(arg)
        i += 1
    commands = ("status", "show", "find", "get", "validate", "apply", "log")
    if len(args) < 2 or args[0] not in commands:
        print(__doc__)
        return 2
    command = args[0]
    if command == "log":
        if len(args) < 3:
            raise ValueError("log needs a file and a line of text")
        cmd_log(args[1], args[2])
        return 0

    data = load(args[1])
    if command == "status":
        status(data)
    elif command == "show":
        if len(args) < 3:
            raise ValueError("show needs a block name: summary, signals, europe or events")
        cmd_show(data, args[2])
    elif command == "find":
        cmd_find(data, opts)
    elif command == "get":
        cmd_get(data, args[2:])
    elif command == "validate":
        errors, warnings = validate(data)
        show(warnings, "warning")
        show(errors, "ERROR")
        print("OK" if not errors else f"{len(errors)} error(s)")
        return 1 if errors else 0
    elif command == "apply":
        if len(args) < 3:
            raise ValueError("apply needs a change file")
        return cmd_apply(data, args[1], args[2], opts)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (ValueError, KeyError, IndexError, TypeError) as problem:
        print(f"ERROR: {problem}\nNothing written.")
        sys.exit(1)
