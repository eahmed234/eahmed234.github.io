#!/usr/bin/env python3
"""Merge driver for rewrite-queue.sh with JOBS > 1: queue_merge.py <base> <ours> <theirs> <path>.

Notes finished side by side touch the same few shared files. Git alone would stop on them, or (merge=union)
interleave two appended sections around their common blank lines. Called by git only for docs/ and ledger/:
  - a log both sides appended to (done lists, audit log, deferred points): ours, then their new lines;
  - a ledger whose `- feeds:` line both sides extended: the line lists every note, the rest merges as usual.
Anything else goes to `git merge-file`; a real conflict exits 1, and the queue leaves the note unmerged.
"""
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


def main():
    base_f, ours_f, theirs_f, path = sys.argv[1:5]
    base, ours, theirs = read(base_f), read(ours_f), read(theirs_f)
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
    rc = subprocess.run(["git", "merge-file", "-q"] + (["--union"] if log else []) + [ours_f, base_f, theirs_f]).returncode
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
