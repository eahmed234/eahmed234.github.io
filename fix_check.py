#!/usr/bin/env python3
"""What a fix changed in a note, and what looks broken in it: python3 fix_check.py "<note>" [--out FILE].

Compares the working copy with the last commit. Prints "CHANGED <blocks> FLAGS <n> HARD <n>", then the flags.
--out writes the changed paragraphs, before and after, for the check-fix session. Edits nothing.
Exit 0; 2 if a footnote mark has no definition or a definition is used nowhere (HARD: never a matter of taste).
"""
import difflib
import re
import subprocess
import sys

OPENERS = "In|On|At|The|He|She|It|They|When|After|Before|His|Her|Their|This|That|There|Then|Another|A|An|According"
MARK = re.compile(r"\[\^([^\]]+)\](?!:)")
DEF = re.compile(r"(?m)^\[\^([^\]]+)\]:")


def blocks(text):
    """Paragraphs of the body; each line of the frontmatter and each footnote definition on its own."""
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    front = m.group(0) if m else ""
    out = [l for l in front.split("\n") if l.strip()]
    for p in re.split(r"\n\s*\n", text[len(front):]):
        if p.strip():
            out += p.strip("\n").split("\n") if DEF.match(p.lstrip()) else [p.strip("\n")]
    return out


def flags(p):
    """Signs of a broken splice in one block."""
    t = re.sub(r"«[^»]*»", "«»", MARK.sub("", p))
    prose = not re.match(r"(#|\[\^|\||[-*] |\*[^*]|[\w-]+:|  )", p)
    out = []
    for m in re.finditer(r"[,;]\s+(?:%s)\s" % OPENERS, t):
        out.append("a sentence starts after a comma or semicolon: …" + t[max(0, m.start() - 25):m.end() + 15].strip() + "…")
    for m in re.finditer(r"(?<!\.)\.\.(?!\.)|,,|;;|,\.|;\.| [,;](?=\s)| \.(?=\s|$)", t):
        out.append("doubled or stray punctuation: …" + t[max(0, m.start() - 25):m.end() + 10].strip() + "…")
    for m in re.finditer(r"\b([A-Za-z]+) \1\b", t):
        out.append(f"a word twice: “{m.group(0)}”")
    if re.search(r"\s\[\^", p) and prose:
        out.append("a space before a footnote mark")
    for a, b, name in (("(", ")", "brackets"), ("[[", "]]", "link brackets"), ("“", "”", "quotation marks")):
        if t.count(a) != t.count(b):
            out.append(f"unbalanced {name}")
    if prose and t.count('"') % 2:
        out.append("unbalanced quotation marks")
    if prose and not re.search(r"[.!?:”\"»)\]*…]$", t.strip()):
        out.append("the paragraph does not end with a full stop")
    return out


def compare(old, new):
    """[(old blocks, new blocks, new flags)] for every changed place, and the hard problems of the whole note."""
    a, b, places = blocks(old), blocks(new), []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        was, now, found = a[i1:i2], b[j1:j2], []
        before = {f for p in was for f in flags(p)}
        found += [f for p in now for f in flags(p) if f not in before]
        if len(was) == len(now):
            for p, q in zip(was, now):
                if re.search(r"\]$", p) and MARK.search(p[-12:]) and not MARK.search(q[-12:]) and not DEF.match(q):
                    found.append("the paragraph's closing footnote is gone")
                lost = set(MARK.findall(p)) - set(MARK.findall(q))
                if lost and not DEF.match(p):
                    found.append("footnotes no longer in this paragraph: " + ", ".join(sorted(lost)))
        places.append((was, now, found))

    def hard(text):
        used, defined = set(MARK.findall(text)), set(DEF.findall(text))
        return [f"[^{k}] has no definition" for k in sorted(used - defined)] + \
               [f"[^{k}] is defined but used nowhere" for k in sorted(defined - used)]
    return places, [h for h in hard(new) if h not in hard(old)]


def main():
    args = sys.argv[1:]
    out = args[args.index("--out") + 1] if "--out" in args else None
    note = args[0]
    old = subprocess.run(["git", "show", f"HEAD:./{note}.md"], capture_output=True, text=True, check=True).stdout
    with open(note + ".md", encoding="utf-8") as fh:
        new = fh.read()
    places, hard = compare(old, new)
    soft = [f for _, _, fs in places for f in fs]
    print(f"CHANGED {len(places)} FLAGS {len(soft) + len(hard)} HARD {len(hard)}")
    for f in hard + soft:
        print("  - " + f)
    if out:
        lines = [f"# What the fix changed: {note}", ""]
        if hard:
            lines += ["**Must be resolved:**"] + ["- " + h for h in hard] + [""]
        for n, (was, now, found) in enumerate(places, 1):
            lines += [f"## Change {n}", "", "### Before", "", "\n\n".join(was) or "(nothing)", "",
                      "### After", "", "\n\n".join(now) or "(removed)", ""]
            if found:
                lines += ["**Look at:**"] + ["- " + f for f in found] + [""]
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    return 2 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
