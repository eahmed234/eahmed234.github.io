#!/usr/bin/env python3
"""
site_arabic.py — post-build step for nabiwiki (run by build.sh after site_feed.py).

Marks runs of Arabic text inside English pages with lang="ar" dir="rtl", so that screen readers read them
as Arabic. Only tags are added: no character of the text is changed, and what a sighted reader sees is
meant to stay the same:

  - a run starts and ends at a strong right-to-left character, so punctuation around it (« » ( ) . ،)
    stays outside and is laid out as before;
  - dir="rtl" isolates a span from its neighbours, so where one Arabic phrase is split over several
    elements or at an unpaired bracket, the pieces get lang="ar" only: isolating them would put the
    words in the wrong order;
  - the span has class "nw-ar", which custom.scss gives the surrounding font (not the Arabic block font).

Skipped: anything already inside lang="ar", code, scripts, styles, SVG, <title>, attributes, and a run
that is only honorific ligatures (ﷺ ﵁ …).

A second pass puts <bdi> round an ﷺ that is followed by a digit with nothing but punctuation between, which
is what a footnote number after it is. ﷺ is a right-to-left letter to the browser (﵁ and the rest are not),
so without isolation it pulls the full stop and the number over to its left: "³.ﷺ" for "ﷺ.³".

Usage: python3 site_arabic.py [public_dir]      (default: public)
"""

import os
import re
import sys
import unicodedata

TOKEN = re.compile(r"""<!--.*?-->|<(?:[^<>"']|"[^"]*"|'[^']*')*>|&#?\w+;|[^<&]+|[<&]""", re.S)
TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z][\w:-]*)")
VOID = set("area base br col embed hr img input link meta source track wbr".split())
SKIP = set("script style code pre kbd samp svg title textarea template".split())
BLOCK = set("address article aside blockquote body br button dd details dialog div dl dt figcaption figure "
            "footer h1 h2 h3 h4 h5 h6 head header hr html li main nav ol p section summary table tbody td "
            "tfoot th thead tr ul".split())
PAIRS = {")": "(", "]": "[", "}": "{", "»": "«"}
HONORIFICS = set(range(0xFD40, 0xFD50)) | {0xFDF2} | set(range(0xFDFA, 0xFE00))


def is_rtl(ch):
    return unicodedata.bidirectional(ch) in ("R", "AL")


def is_letter(ch):
    """An Arabic letter that makes a run worth marking (honorific ligatures alone do not)."""
    o = ord(ch)
    arabic = 0x600 <= o <= 0x6FF or 0x750 <= o <= 0x77F or 0x8A0 <= o <= 0x8FF or 0xFB50 <= o <= 0xFEFC
    return arabic and o not in HONORIFICS and unicodedata.category(ch).startswith("L")


def unpaired(text):
    """Positions of brackets and guillemets in text whose partner is not in it."""
    stack, bad = [], []
    for i, ch in enumerate(text):
        if ch in PAIRS.values():
            stack.append((ch, i))
        elif ch in PAIRS:
            if stack and stack[-1][0] == PAIRS[ch]:
                stack.pop()
            else:
                bad.append(i)
    return sorted(bad + [i for _, i in stack])


def find_runs(text):
    """[(start, end)] of the right-to-left runs: from a strong RTL character to the last one (and its
    combining marks) before any left-to-right letter."""
    runs, start, end = [], None, None
    for i, ch in enumerate(text):
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            start = i if start is None else start
            end = i + 1
        elif kind == "NSM" and end == i:
            end = i + 1
        elif kind == "L":
            if start is not None:
                runs.append((start, end))
            start = end = None
    if start is not None:
        runs.append((start, end))
    return runs


def mark_page(page):
    tokens = TOKEN.findall(page)
    stack = []                  # (tag, skips, is_arabic)
    runs = []                   # [token index, start, end, isolate]
    previous = None             # the last run, while only neutral characters have followed it
    for n, tok in enumerate(tokens):
        if tok.startswith("<") and len(tok) > 1:
            m = TAG.match(tok)
            if not m:
                continue
            closing, tag = m.group(1), m.group(2).lower()
            if tag in BLOCK:
                previous = None
            if closing:
                for i in range(len(stack) - 1, -1, -1):
                    if stack[i][0] == tag:
                        del stack[i:]
                        break
            elif tag not in VOID and not tok.endswith("/>"):
                stack.append((tag, tag in SKIP, bool(re.search(r"""\slang=["']ar\b""", tok))))
            continue
        if any(s[1] for s in stack):
            continue
        marked = any(s[2] for s in stack)
        if tok.startswith("&") and len(tok) > 1:
            continue                                        # &quot; &amp; …: neutral
        found = find_runs(tok)
        first_strong = next((ch for ch in tok if unicodedata.bidirectional(ch) in ("L", "R", "AL")), None)
        joined = previous is not None and first_strong is not None and is_rtl(first_strong)
        if joined:
            previous[3] = False                             # one phrase across elements: no isolation
        for k, (a, b) in enumerate(found):
            cuts = unpaired(tok[a:b])
            pieces, at = [], a
            for c in cuts + [b - a]:
                pieces += [(at + x, at + y) for x, y in find_runs(tok[at:a + c])]
                at = a + c + 1
            for j, (x, y) in enumerate(pieces):
                run = [n, x, y, not cuts and not (k == 0 and joined)]
                if not marked and any(is_letter(ch) for ch in tok[x:y]):
                    runs.append(run)
                previous = run
        if found:
            if any(unicodedata.bidirectional(ch) == "L" for ch in tok[found[-1][1]:]):
                previous = None
        elif first_strong is not None:
            previous = None
    for n, a, b, isolate in reversed(runs):                 # from the end, so offsets stay good
        attrs = ' dir="rtl"' if isolate else ""
        t = tokens[n]
        tokens[n] = f'{t[:a]}<span class="nw-ar" lang="ar"{attrs}>{t[a:b]}</span>{t[b:]}'
    return "".join(tokens), len(runs)


def isolate_honorifics(page):
    """<bdi> round each right-to-left honorific (ﷺ) whose next letter or digit, in the same block, is a digit."""
    tokens = TOKEN.findall(page)
    stack = []                  # (tag, skipped)
    last, wrap = None, []       # (token index, offset) of the honorific still waiting for its next character
    for n, tok in enumerate(tokens):
        if tok.startswith("<") and len(tok) > 1:
            m = TAG.match(tok)
            if not m:
                continue
            closing, tag = m.group(1), m.group(2).lower()
            if tag in BLOCK:
                last = None
            if closing:
                for i in range(len(stack) - 1, -1, -1):
                    if stack[i][0] == tag:
                        del stack[i:]
                        break
            elif tag not in VOID and not tok.endswith("/>"):
                stack.append((tag, tag in SKIP or tag == "bdi" or bool(re.search(r"""\sdir=["']rtl\b""", tok))))
            continue
        if any(s[1] for s in stack) or (tok.startswith("&") and len(tok) > 1):
            continue                                        # an isolated span counts as punctuation does
        for i, ch in enumerate(tok):
            kind = unicodedata.bidirectional(ch)
            if kind in ("L", "R", "AL"):
                last = (n, i) if kind == "AL" and ord(ch) in HONORIFICS else None
            elif kind in ("EN", "AN") and last:
                wrap.append(last)
                last = None
    for n, i in reversed(wrap):
        t = tokens[n]
        tokens[n] = f"{t[:i]}<bdi>{t[i]}</bdi>{t[i + 1:]}"
    return "".join(tokens), len(wrap)


def main(public):
    total = pages = isolated = 0
    for root, _, files in os.walk(public):
        for name in files:
            if not name.endswith(".html"):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8") as f:
                page = f.read()
            out, count = (page, 0) if 'class="nw-ar"' in page else mark_page(page)
            out, alone = isolate_honorifics(out)
            if count or alone:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(out)
                total += count
                pages += bool(count)
                isolated += alone
    print(f"Arabic: {total} runs marked lang=\"ar\" on {pages} pages; {isolated} ﷺ before a number isolated.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
