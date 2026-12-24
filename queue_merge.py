#!/usr/bin/env python3
"""Merge driver for rewrite-queue.sh with JOBS > 1: queue_merge.py <base> <ours> <theirs> <path>.

Notes finished side by side touch the same few shared files. Git alone would stop on them, or (merge=union)
interleave two appended sections around their common blank lines. Called by git only for docs/, ledger/,
link_names.json, site_search.json and the notes:
  - a log both sides appended to (done lists, audit log, deferred points): ours, then their new lines;
  - a ledger whose `- feeds:` line both sides extended: the line lists every note, the rest merges as usual;
  - link_names.json, merged entry by entry: what either side added or removed. Both giving one name two
    different meanings is a real conflict;
  - a note, above all the hub: git calls it a conflict when the two sides changed neighbouring lines. Where
    those lines are entries of a list or footnotes, each stands alone, and both changes are taken. The same
    for the one-line entries of site_search.json.
Anything else goes to `git merge-file`; a real conflict exits 1, and the queue leaves the note unmerged.
"""
import difflib
import json
import re
import subprocess
import sys

FEEDS = re.compile(r"(?m)^- feeds:[ \t]*(.*)$")


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def merge_feeds(base, ours, theirs):
    """Give all three texts one feeds line: ours plus the names only theirs added."""
    found = [FEEDS.search(t) for t in (base, ours, theirs)]
    if not all(found):
        return base, ours, theirs
    items = [[x.strip() for x in re.split(r"[,;]", m.group(1)) if x.strip()] for m in found]
    if items[2] == items[0]:
        line = found[1].group(0)
    elif items[1] == items[0]:
        line = found[2].group(0)
    else:
        new = [x for x in items[2] if x not in items[0] and x not in items[1]]
        line = ", ".join([found[1].group(0).rstrip()] + new)
    return tuple(FEEDS.sub(lambda _: line, t, count=1) for t in (base, ours, theirs))


class Conflict(Exception):
    pass


GONE = object()   # an entry that one of the three texts does not have


def merge_json(base, ours, theirs):
    """Three-way merge of parsed JSON: objects by key, lists as ordered sets, anything else whole."""
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    if isinstance(ours, dict) and isinstance(theirs, dict):
        old = base if isinstance(base, dict) else {}
        out = {}
        for key in list(ours) + [k for k in theirs if k not in ours]:
            value = merge_json(old.get(key, GONE), ours.get(key, GONE), theirs.get(key, GONE))
            if value is not GONE:
                out[key] = value
        return out
    if isinstance(ours, list) and isinstance(theirs, list):
        old = base if isinstance(base, list) else []
        return [x for x in ours if x in theirs or x not in old] + [x for x in theirs if x not in ours and x not in old]
    raise Conflict


def line_edits(base, side):
    """What `side` does to `base`: {line number: new line, or None}, {line number: lines put in before it}."""
    changed, added = {}, {}
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, side, autojunk=False).get_opcodes():
        if op == "insert":
            added[i1] = side[j1:j2]
        elif op == "delete":
            changed.update((i, None) for i in range(i1, i2))
        elif op == "replace":
            if i2 - i1 != j2 - j1:                       # which line became which is not certain
                raise Conflict
            changed.update(zip(range(i1, i2), side[j1:j2]))
    return changed, added


ENTRY = r"\s*- |\[\^"                                   # a list entry or a footnote of a note
JSON_ENTRY = r'\s*"[^"]+"(: "[^"]*")?,$'               # an entry on a line of its own, not the last of its list


def merge_entries(base, ours, theirs, entry=ENTRY):
    """Merge line by line, if every line that either side touched is an entry that stands alone."""
    base, ours, theirs = (t.splitlines(keepends=True) for t in (base, ours, theirs))
    (ch_a, add_a), (ch_b, add_b) = line_edits(base, ours), line_edits(base, theirs)
    touched = [base[i] for i in (*ch_a, *ch_b)] + [x for d in (ch_a, ch_b) for x in d.values() if x is not None]
    touched += [x for d in (add_a, add_b) for lines in d.values() for x in lines]
    if not all(re.match(entry, x) and x.endswith("\n") for x in touched):
        raise Conflict
    if any(ch_a[i] != ch_b[i] for i in ch_a.keys() & ch_b.keys()):
        raise Conflict
    changed, out = {**ch_a, **ch_b}, []
    for i in range(len(base) + 1):
        mine = add_a.get(i, [])
        out += mine + [x for x in add_b.get(i, []) if x not in mine]
        if i < len(base):
            line = changed.get(i, base[i])
            out += [] if line is None else [line]
    return "".join(out)


def main():
    base_f, ours_f, theirs_f, path = sys.argv[1:5]
    base, ours, theirs = read(base_f), read(ours_f), read(theirs_f)
    if path == "link_names.json":
        try:
            merged = merge_json(*(json.loads(t) for t in (base, ours, theirs)))
        except (Conflict, ValueError):                   # a real conflict, or not JSON: leave it to a person
            return 1
        write(ours_f, json.dumps(merged, ensure_ascii=False, indent=1) + ("\n" if ours.endswith("\n") else ""))
        return 0
    log = path.startswith("docs/")
    if log and ours.startswith(base) and theirs.startswith(base):
        if not base:                                     # both sides created the file: keep one header line
            head = ours.split("\n", 1)[0] + "\n"
            added = theirs[len(head):] if theirs.startswith(head) else theirs
        else:
            added = theirs[len(base):]
        write(ours_f, ours + ("" if not added or ours.endswith("\n") or not ours else "\n") + added)
        return 0
    if path.startswith("ledger/"):
        base, ours, theirs = merge_feeds(base, ours, theirs)
        for f, t in ((base_f, base), (ours_f, ours), (theirs_f, theirs)):
            write(f, t)
    if path == "site_search.json" or path.endswith(".md") and "/" not in path:
        done = subprocess.run(["git", "merge-file", "-p", "-q", ours_f, base_f, theirs_f], capture_output=True)
        if done.returncode:
            try:
                merged = merge_entries(base, ours, theirs, JSON_ENTRY if path.endswith(".json") else ENTRY)
                if path.endswith(".json"):
                    json.loads(merged)
            except (Conflict, ValueError):
                return 1
            write(ours_f, merged)
            return 0
    rc = subprocess.run(["git", "merge-file", "-q"] + (["--union"] if log else []) + [ours_f, base_f, theirs_f]).returncode
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
