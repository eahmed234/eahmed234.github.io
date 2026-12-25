#!/usr/bin/env python3
"""link_notes.py — link the first mention of every name that has a note. No model, no cost.

  python3 link_notes.py "<note>" …      add the missing links to these notes
  python3 link_notes.py --done          the same for every note in docs/queue-done.txt
  python3 link_notes.py --dry …         print each proposed link in its context and write nothing
  python3 link_notes.py --check …       print how many links are missing; exit 1 if any are

It only ever wraps words that are already there: `ʿUmar ﵁` → `[[ʿUmar b. al-Khaṭṭāb|ʿUmar]] ﵁`. The text
a reader sees does not change by one letter, and the script refuses to write a note where it would.

What it links: note titles, and the short names listed in link_names.json. A note's `aliases:` are NOT used:
they are search aids, and many are shared or too bare to identify anyone ("Abū Bakr" is also an alias of
ʿAbdullāh b. al-Zubayr, "ʿAbdullāh" of the Prophet's father).

What it leaves alone: frontmatter, headings, the epithet line, «…» quotations, book titles in italics,
existing links, References and footnotes; a name inside a longer lineage ("ʿAbdullāh b. ʿUmar" is no link to
ʿUmar, "Khārijah b. Zayd b. Thābit" none to Khārijah b. Zayd); the note's own subject; and whatever
link_names.json lists under "skip".

link_names.json:
  names       {"short name": "note"}            linked wherever the bare name stands
  honorific   {"short name": "note"}            linked only when ﵁ ﵂ ﵄ ﵊ follows the name
  patterns    [["regex with one (group)", "note"]]   the group is linked
  never       ["title"]                         titles too ambiguous to link by themselves
  skip        {"note": ["phrase as written"]}   words never linked in that note: a different person or thing.
                                                Give as much of the sentence as singles it out
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
NON_NOTES = {"CLAUDE", "GEMINI", "AGENTS", "README", "The Sīrah", "Start Here"}
WORD = r"\wʿʾʻ’"
LINK = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|([^\]\n]*))?\]\]")
# What may stand before a name only if the name is part of somebody else's.
BEFORE = re.compile(r"(?:\b(?:b\.|bt\.|bint|ibn|Ibn|Abū|Abī|Abā|Umm|Banū|Banī|ʿAbd|Āl|Dhū|Dhī)\s+|[" + WORD + r"]-)$")
# What may follow only if the name is the start of a longer one.
AFTER = re.compile(r"\s+(?:b\.|bt\.|bint|ibn)\s")
MASK = [
    re.compile(r"\A---\n.*?\n---\n", re.S),          # frontmatter
    re.compile(r"^## (?:[\d.]+ )?(?:Classical )?(?:References|Sources|Primary)\b.*\Z", re.M | re.S),
    re.compile(r"^#.*$", re.M),                       # headings (after References, which ends at the end)
    re.compile(r"^\*\*[^*\n]+\*\*", re.M),           # a bold run-in title
    re.compile(r"^\*[^*\n].*\*\s*$", re.M),           # the epithet line
    re.compile(r"^\[\^[^\]]+\]:.*$", re.M),           # footnote definitions
    re.compile(r"\[\^[^\]]+\]"),
    re.compile(r"«[^»]*»"),
    re.compile(r"(?<!\*)\*[^*\n]+\*(?!\*)"),          # *book titles* and *terms*
    re.compile(r"\[\[[^\]]*\]\]"),
    re.compile(r"`[^`\n]*`"),
]


def visible(text):
    return LINK.sub(lambda m: m.group(2) or m.group(1), text)


def load():
    titles = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".md")} - NON_NOTES
    with open(os.path.join(ROOT, "link_names.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    for where in ("names", "honorific"):
        for name, note in cfg[where].items():
            if note not in titles:
                sys.exit(f"link_names.json: {where}: {name!r} → no note called {note!r}")
    for _, note in cfg["patterns"]:
        if note not in titles:
            sys.exit(f"link_names.json: patterns: no note called {note!r}")
    return titles, cfg


def proposals(note, text, titles, cfg):
    """[(start, end, target)] — at most one per target, the first place it can stand."""
    masked = text
    for rx in MASK:
        masked = rx.sub(lambda m: re.sub(r"[^\n]", "\0", m.group(0)), masked)
    # Links in the frontmatter do not count: the reader of the prose needs them there too.
    body = MASK[0].sub("", text)
    have = {m.group(1).strip().rstrip("\\") for m in LINK.finditer(body)} | {note}
    for phrase in cfg["skip"].get(note, []):
        masked = masked.replace(phrase, "\0" * len(phrase))
    table = {t: t for t in titles if t not in cfg["never"]}
    table.update(cfg["names"])
    hon = cfg["honorific"]
    every = sorted(set(table) | set(hon) | set(cfg["never"]), key=len, reverse=True)
    rx = re.compile("(?<![" + WORD + "-])(" + "|".join(map(re.escape, every)) + ")(?![" + WORD + "]|-[" + WORD + "])")
    found, taken = [], []
    for pat, target in cfg["patterns"]:
        for m in re.finditer(pat, masked):
            s, e = m.span(1)
            if "\0" in m.group(0):
                continue
            taken.append((s, e))                      # "Badr" in "the day of Badr" is not the place
            found.append((s, e, target))
    for m in rx.finditer(masked):
        s, e = m.span(1)
        name = m.group(1)
        if any(s < b and a < e for a, b in taken):
            continue
        if BEFORE.search(masked[max(0, s - 12):s]) or AFTER.match(masked[e:e + 8]):
            continue
        # "Abū Dharr al-Harawī" is not Abū Dharr al-Ghifārī: a short name with a nisbah after it is
        # linked only if the nisbah is the one in the note's title.
        nisbah = re.match(r"\s+(al-[" + WORD + r"]+)", masked[e:e + 30])
        if name not in titles and nisbah and nisbah.group(1) not in (table.get(name) or hon.get(name, "")):
            continue
        target = table.get(name)
        if name in hon and re.match(r"(?:’s|'s)?\s*[﵁﵂﵄﵊]", masked[e:e + 5]):
            target = hon[name]
        if target:
            found.append((s, e, target))
    out, last = [], 0
    for s, e, target in sorted(found, key=lambda f: (f[0], -f[1])):
        # In a table row the | of [[note|name]] would start a new cell: full titles only.
        if text[s:e] != target and text[text.rfind("\n", 0, s) + 1:s].startswith("|"):
            continue
        # "the people of Badr" (→ Ahl Badr) holds "Badr" (→ the battle): the wider phrase wins here, and the
        # battle is linked at its next mention.
        if target not in have and s >= last:
            have.add(target)
            out.append((s, e, target))
            last = e
    return out


def apply(text, props):
    for s, e, target in reversed(props):
        name = text[s:e]
        text = text[:s] + (f"[[{name}]]" if name == target else f"[[{target}|{name}]]") + text[e:]
    return text


def main():
    ap = argparse.ArgumentParser(description="Link the first mention of every name that has a note.")
    ap.add_argument("notes", nargs="*")
    ap.add_argument("--done", action="store_true", help="every note in docs/queue-done.txt")
    ap.add_argument("--dry", action="store_true", help="show each proposed link in context, write nothing")
    ap.add_argument("--check", action="store_true", help="count missing links; exit 1 if any")
    a = ap.parse_args()
    titles, cfg = load()
    notes = [n[:-3] if n.endswith(".md") else n for n in a.notes]
    if a.done:
        with open(os.path.join(ROOT, "docs", "queue-done.txt"), encoding="utf-8") as fh:
            notes += [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    if not notes:
        ap.error("name a note, or pass --done")
    total = 0
    for note in dict.fromkeys(notes):
        if note not in titles:
            sys.exit(f"no note called {note!r}")
        path = os.path.join(ROOT, note + ".md")
        with open(path, encoding="utf-8", newline="") as fh:
            old = fh.read()
        props = proposals(note, old, titles, cfg)
        total += len(props)
        if a.dry:
            print(f"\n## {note} ({len(props)})")
            for s, e, t in props:
                line = lambda x: x.replace("\n", " ")
                print(f"{line(old[max(0, s - 45):s])}【{old[s:e]}】{line(old[e:e + 35])}" + ("" if old[s:e] == t else f"  → {t}"))
            continue
        if props and not a.check:
            new = apply(old, props)
            if visible(new) != visible(old):
                sys.exit(f"{note}: linking would change the text a reader sees; nothing written")
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        print(f"{note}: {len(props)} link(s) " + ("missing" if a.check else "added"))
    print(f"{total} in {len(set(notes))} note(s)")
    return 1 if a.check and total else 0


if __name__ == "__main__":
    sys.exit(main())
