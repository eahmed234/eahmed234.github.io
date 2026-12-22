#!/usr/bin/env python3
"""
spot_check.py — acceptance sampling of finished notes by a human reader of Arabic.

    python3 spot_check.py make <note> … [--from docs/queue-done.txt] [--claims 30] [--seed N] [--out PATH]
    python3 spot_check.py ingest <results.json> … [--max-wrong 0] [--max-imprecise 0.05]
    python3 spot_check.py status [<batch id>]

make    draws a random sample of claims from a batch of notes and writes ONE self-contained HTML file to
        review/spotcheck/<batch>.html (and a manifest, <batch>.manifest.json, beside it). Each item shows the
        English claim in its sentence, the citation as the note gives it, and the Arabic of the cited
        page(s), matn and editors' apparatus apart, with the sentences most likely to be the source
        highlighted (a guess: the whole page is always there). The reviewer marks each item Right /
        Imprecise / Wrong / Can't tell, and exports a small JSON file to send back. About a third of the
        sample is frontmatter values, the epithet line and the lead paragraph; the rest is body sentences;
        the draw is spread across the notes. The same seed, notes and date give the same sheet.
ingest  checks a results file against its sheet's manifest (refusing an unknown batch or items that do not
        match), stores every reviewer's verdicts in docs/spot-checks/<batch>.json (tracked), and prints the
        outcome: PASS when there is no Wrong and Imprecise is at most 5% of the items judged (Can't tell is
        left out of the denominator and listed). Wrong and Imprecise items are printed as a fix list.
status  lists the batches, their notes, and whether each is unreviewed, passed or failed; with a batch id,
        prints that batch's full report again.

This script never edits a note, a ledger or a tag. Every note carries `unverified`; `verified` means that a
batch containing the note passed `ingest`, and only the owner (or an agent he asks in that conversation)
changes the tag. It keeps
nothing about a reviewer but the name they typed. Standard library only; reads the EPUBs through audit.py.
"""

import argparse
import datetime
import hashlib
import html
import json
import math
import os
import random
import re
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audit as A  # noqa: E402 — importing audit.py has no side effects (its main is guarded)

SHEET_DIR = os.path.join(HERE, "review", "spotcheck")
RECORD_DIR = os.path.join(HERE, "docs", "spot-checks")
MAX_PAGES = 4
# Frontmatter keys that are not claims about the subject (names, filing, and the source list itself).
FM_SKIP = {"title", "aliases", "tags", "type", "arabic", "primary_source", "cssclasses", "permalink",
           "publish", "draft", "date", "updated", "created"}
VERDICTS = ("right", "imprecise", "wrong", "cant_tell")
VERDICT_LABEL = {"right": "Right", "imprecise": "Imprecise", "wrong": "Wrong", "cant_tell": "Can't tell", None: "—"}
KIND_LABEL = {"frontmatter": "Summary box (frontmatter)", "epithet": "Epithet line", "lead": "Lead paragraph",
              "body": "Body"}
LEAD_KINDS = ("frontmatter", "epithet", "lead")

# A few English words of the notes' prose with the Arabic skeletons that usually render them — only to help
# the highlight find a sentence when a claim has few names or numbers. Skeleton form: no hamza seats,
# ة→ه, ى→ي, no doubled letters (see audit.ar_skeleton).
GLOSS = {
    "caravan": "عير|قافل", "camel": "بعير|ابل|جمل|ناق|راحل", "camels": "بعير|ابل|جمل|ناق|رواحل",
    "killed": "قتل", "kill": "قتل", "slain": "قتل", "killing": "قتل",
    "banner": "لوا|رايه", "standard": "لوا|رايه", "deputy": "استخلف|استعمل", "governed": "استخلف|استعمل",
    "prisoners": "اسر|اساري", "captive": "اسر|اساري", "captives": "اسر|اساري", "martyr": "شهيد|استشهد",
    "martyred": "شهيد|استشهد", "spoils": "غنيم|غنا", "booty": "غنيم|غنا", "horse": "فرس|خيل", "horses": "فرس|خيل",
    "mosque": "مسجد", "prayer": "صلا|صلي", "prayed": "صلي", "night": "ليل", "nights": "ليال",
    "month": "شهر", "months": "شهر", "year": "سنه|عام", "fled": "فر|هرب|انهزم", "sheep": "غنم|شاه",
    "sword": "سيف", "arrow": "سهم|نبل", "arrows": "سهم|نبل", "spear": "رمح", "wrote": "كتب", "letter": "كتاب|كتب",
    "returned": "رجع", "treaty": "عهد|صلح|موادع", "fighting": "قتال|حرب|كيد", "brothers": "اخا|اخي",
    "brotherhood": "اخا|اخي", "qiblah": "قبله", "sacred": "حرام", "fasting": "صوم|صيام", "fast": "صوم|صيام",
    "siege": "حاصر|حصار", "besieged": "حاصر", "palms": "نخل", "palm": "نخل", "expelled": "اجلا|اخرج",
    "exile": "اجلا", "betrayed": "غدر", "treachery": "غدر", "well": "بير", "messenger": "رسول",
    "bowl": "قصع|جفن|انا|قدح", "food": "طعام", "ate": "اكل", "peace": "سلام", "urine": "بول|ابوال",
    "healing": "شفا", "hypocrites": "منافق", "rock": "صخر", "stone": "حجر|صخر", "stones": "حجار",
}
# Capitalised English words that are not names (sentence openings and the like).
EN_CAPS = set("""after asked before but during for from god here however his in it its on one other paradise
some that the their then there these they this those though thus two when where whether which while who whoever
with within without also among and arabic english another both each every first last many most none only such
yet you your""".split())


# ════════════════════════════════════════════════════════════════════════════
#  Claims
# ════════════════════════════════════════════════════════════════════════════

REFGROUP_RE = re.compile(r"(?:[ \t]*\[\^[^\]]+\](?!:))+")
_ABBR = {"b", "no", "nos", "vol", "vols", "pp", "p", "n", "cf", "e.g", "i.e", "viz", "st", "d", "ca", "c", "ff"}


def clean(s):
    """Note markdown → plain reading text (wikilink display names, no footnote marks or emphasis)."""
    s = A.FOOTREF_RE.sub("", s)
    s = A.plain(s)
    s = re.sub(r"\*\*|__", "", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)|(?<=\S)\*(?![\w*])", "", s)
    s = re.sub(r"^\s*>\s?", "", s)
    s = re.sub(r"^\s*(?:[-+]|\d+\.)\s+", "", s)
    s = re.sub(r"^\s*\|\s*|\s*\|\s*$", "", s)        # a table row: cells joined by a dot
    s = re.sub(r"\s*\\?\|\s*", " \u00b7 ", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s


def sentence_bounds(t):
    """Offsets just after each sentence end in English text, skipping 'b.', 'no.' and initials."""
    out = []
    for m in re.finditer(r"[.!?][\"”’)\]]*\s+", t):
        w = re.search(r"([\w.]*)$", t[:m.start()]).group(1).lower()
        if w in _ABBR or (len(w) == 1 and w.isascii() and w.isalpha()):   # "b.", "no.", an initial; not "ﷺ."
            continue
        out.append(m.end())
    return out


def latin_letters(s):
    return len(re.findall(r"[A-Za-zĀ-ſḀ-ỿ]", s))


def units(cites):
    """How many pages (or ḥadīth reports) a citation group asks the reviewer to read."""
    n = 0
    for c in cites:
        if c.numbers:
            n += len(c.numbers)
        else:
            n += sum(b - a + 1 for _, a, b in c.refs)
    return n


def note_claims(name, note):
    """Every claim of a note: dicts with kind, section, text (the claim), before/after (context in its
    sentence), citation (as the note gives it), cites (audit.Citation list) and order."""
    fm, raw = note["fm"], note["raw"]
    ps_text = clean(str(fm.get("primary_source", "")))
    ps_cites = A.parse_citations(ps_text)
    out = []

    def add(kind, section, before, text, after, citation, cites, fallback=False, order=0):
        text = text.strip()
        if latin_letters(text) < 3:
            return
        out.append({"note": name, "kind": kind, "section": section, "before": before, "text": text,
                    "after": after, "citation": citation.strip(), "cites": cites, "fallback": fallback,
                    "order": order})

    # frontmatter
    fm_block = re.match(r"^---\n(.*?)\n---", raw, re.S)
    for k, (key, val) in enumerate(fm.items()):
        if key in FM_SKIP:
            continue
        vals = val if isinstance(val, list) else [val]
        value = "; ".join(clean(str(v)).strip().strip("\"'") for v in vals if str(v).strip())
        if not value.strip():
            continue
        own = A.parse_citations(value)
        field = key.replace("_", " ") + ": "
        if own:
            claim = value[:own[0].start].rstrip(" (;,")
            add("frontmatter", KIND_LABEL["frontmatter"], "", field + claim, "",
                "; ".join(c.text.strip(" ()") for c in own), own, order=k)
        else:
            add("frontmatter", KIND_LABEL["frontmatter"], "", field + value, "",
                "no footnote of its own; shown against the note's primary source: " + ps_text, ps_cites,
                fallback=True, order=k)

    # body
    lines = raw.split("\n")
    start = fm_block.end() if fm_block else 0
    first_line = raw[:start].count("\n") + 1 if fm_block else 0
    defs = {}
    for l in lines:
        m = A.FOOTDEF_RE.match(l)
        if m:
            defs[m.group(1)] = m.group(2).strip()
    section, seen_h1, lead_started, in_refs = "Lead", False, False, False
    for i, line in enumerate(lines[first_line:], first_line + 1):
        if A.FOOTDEF_RE.match(line) or not line.strip():
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            if len(h.group(1)) == 1:
                seen_h1 = True
                continue
            in_refs = bool(re.search(r"references|bibliograph|^sources?$", h.group(2), re.I))
            section = clean(h.group(2)).strip()
            continue
        if in_refs or line.strip().startswith(("|---", "| ---", "> [!")) or re.match(r"^\|?\s*:?-{3,}", line.strip()):
            continue
        if section == "Lead":
            s = line.strip()
            if seen_h1 and not lead_started and s.startswith("*") and not s.startswith("**"):
                kind, sec_label = "epithet", KIND_LABEL["epithet"]
            else:
                kind, sec_label = "lead", KIND_LABEL["lead"]
            lead_started = True
        else:
            kind, sec_label = "body", section
        # a bold run-in label ("**The month.** …") names the paragraph's topic: context, not a claim
        bl = re.match(r"^(\s*(?:>\s*)?)\*\*([^*]+?)\*\*[ \t]*", line)
        if bl and kind != "epithet":
            sec_label += " \u2014 " + clean(bl.group(2)).strip(" .:")
            line = bl.group(1) + line[bl.end():]

        # pieces: (raw text, citation display, cites) — a claim is the text before a citation group
        pieces = []
        groups = list(REFGROUP_RE.finditer(line))
        if groups:
            prev = 0
            for g in groups:
                keys = re.findall(r"\[\^([^\]]+)\]", g.group(0))
                ds = [defs.get(k, "") for k in keys]
                cites = [c for d in ds for c in A.parse_citations(d)]
                disp = " · ".join(clean(d).strip() for d in ds if d)
                pieces.append((line[prev:g.start()], disp, cites))
                prev = g.end()
            pieces.append((line[prev:], None, None))
        else:
            cs = A.parse_citations(line)
            prev = 0
            for c in cs:
                pieces.append((line[prev:c.start], clean(c.text).strip(" ()"), [c]))
                prev = c.end
            pieces.append((line[prev:], None, None))
        # the plain line, with each piece's span in it
        spans, text = [], ""
        for rawp, disp, cites in pieces:
            p = clean(rawp) if not spans else re.sub(r"^\s*>\s?", "", clean(rawp))
            spans.append((len(text), len(text) + len(p), disp, cites))
            text += p
        bounds = sentence_bounds(text)
        strip = lambda x, y: x + len(text[x:y]) - len(text[x:y].lstrip(" ,;:.)\u2014\u2013\u00b7-"))
        for n, (a, b, disp, cites) in enumerate(spans):
            a = strip(a, b)
            if latin_letters(text[a:b]) < 3:
                continue
            if cites is None:                       # text after the last citation on the line
                if latin_letters(text[a:b]) < 25 or re.match(r"(?:See|Compare|For)\b", text[a:b]):
                    continue                        # too short, or a cross-reference, not a claim
                cites, disp, fallback = ps_cites, ("no footnote; shown against the note's primary source: "
                                                   + ps_text), True
            else:
                fallback = False
            # The unit of the sample is one sentence: a footnote at the end of a paragraph certifies each
            # sentence before it, and a reviewer can judge a sentence where a paragraph is too much.
            cuts = [a] + [x for x in bounds if a < x < b] + [b]
            for k in range(len(cuts) - 1):
                p, q = strip(cuts[k], cuts[k + 1]), cuts[k + 1]
                if latin_letters(text[p:q]) < 3:
                    continue
                s0 = max([x for x in bounds if x <= p] or [0])          # this sentence's start
                ps = max([x for x in bounds if x < s0] or [0]) if s0 else 0   # …and the one before it
                e1 = min([x for x in bounds if x >= q] or [len(text)])
                before, after = text[ps:p], text[q:e1]
                if len(before) > 320:
                    before = "\u2026" + before[-320:].split(" ", 1)[-1]
                if len(after) > 240:
                    after = after[:240].rsplit(" ", 1)[0] + "\u2026"
                add(kind, sec_label, before, text[p:q], after.rstrip(), disp or "", cites, fallback,
                    order=100000 + i * 1000 + n * 50 + k)
    return out


# ════════════════════════════════════════════════════════════════════════════
#  Pages and the highlight
# ════════════════════════════════════════════════════════════════════════════

def page_blocks(corp, cites):
    """[(label, matn, tahqiq)] for a citation group: whole pages for Subul / al-Iṣābah / al-Bidāyah, the
    report itself (its pages if it cannot be cut out) for the Ṣaḥīḥayn."""
    blocks, seen = [], set()
    for c in cites:
        co = corp[c.book]
        if c.numbers:
            for n in c.numbers:
                if (c.book, n) in seen:
                    continue
                seen.add((c.book, n))
                keys, rep, notes, _ = co.report(n)
                if not keys:
                    blocks.append((f"{A.BOOK_LABEL[c.book]}, no. {n}", None, ""))
                    continue
                pages = [co.raw(*map(int, k.split(":"))) or ("", "") for k in keys]
                label = f"{A.BOOK_LABEL[c.book]}, no. {n}" + ("" if rep else f" (pages {', '.join(keys)})")
                blocks.append((label, rep, notes) if rep else
                              (label, "\n".join(r[0] for r in pages), "\n".join(r[1] for r in pages)))
            continue
        for v, a, b in c.refs:
            for p in range(a, b + 1):
                if (c.book, v, p) in seen:
                    continue
                seen.add((c.book, v, p))
                r = co.raw(v, p)
                label = f"{A.BOOK_LABEL[c.book]} {v}:{p}"
                blocks.append((label, r[0], r[1]) if r else (label, None, ""))
    return blocks


def split_sentences(text):
    """Arabic text → consecutive pieces that join back to the text exactly."""
    out = []
    for m in re.finditer(r"[^.؟!\n]*(?:[.؟!]+[ \t]*\n?|\n|$)", text):
        s = m.group(0)
        if not s:
            continue
        if len(s) > 420:                        # a long run: cut at commas too
            out += re.findall(r"[^،]+،?\s*|،", s)
        else:
            out.append(s)
    assert "".join(out) == text
    return out


class Highlighter:
    def __init__(self, name_words):
        self.name_words = name_words
        self._rx = {}

    def _compile(self, word, vocal):
        k = (word, vocal)
        if k not in self._rx:
            r = A.translit_regex(word, vocal)
            self._rx[k] = re.compile(r) if r else None
        return self._rx[k]

    def features(self, text):
        """What the page should contain if it supports the claim: names (skeleton regexes), numbers,
        quoted Arabic, a few glossed English words."""
        feats = {}
        for kind, words in A._term_phrases(text, self.name_words):
            for w in words:
                low = w.lower().strip(".,;:")
                if low in A.WEAK or low in A.TOLERATED:
                    continue
                rx = self._compile(w, kind == "italic")
                if rx:
                    feats.setdefault("t:" + rx.pattern, ("term", w, rx))
        for w in re.findall(r"(?<![\w-])[A-ZĀĪŪḤṢḌṬẒʿʾ][\wʿʾ’'-]{3,}", A.plain(text)):
            low = w.lower()
            if low in EN_CAPS or low in A.EN_STOP or low in A.WEAK:
                continue
            rx = self._compile(w, False)
            if rx:
                feats.setdefault("t:" + rx.pattern, ("term", w, rx))
        for n in A.english_numbers(A.plain(text)):
            feats.setdefault(f"n:{n}", ("num", str(n), n))
        for q in re.findall(r"«([^»]+)»", text):
            sk = A.ar_skeleton(q)
            if len(sk) >= 6:
                feats.setdefault("q:" + sk, ("quote", q[:20], sk))
        for w in re.findall(r"[a-z]+", text.lower()):
            if w in GLOSS:
                feats.setdefault("g:" + GLOSS[w], ("gloss", w, re.compile(GLOSS[w])))
        return list(feats.values())

    @staticmethod
    def hit(f, skel, nums):
        kind, _, m = f
        if kind == "num":
            return m in nums
        if kind == "quote":
            return m in skel
        return bool(m.search(skel))

    def mark(self, claim_text, context, blocks, prefer_tahqiq=False):
        """Split each block into sentences and choose the likeliest. Returns (rendered blocks, stats)."""
        feats = self.features(claim_text)
        if not feats:
            feats = self.features(context)
        segs = []                                # (block index, part, sentence)
        for bi, (label, matn, tq) in enumerate(blocks):
            for part, text in (("matn", matn), ("tahqiq", tq)):
                if text:
                    for s in split_sentences(text):
                        segs.append((bi, part, s))
        hits = []
        for _, _, s in segs:
            if not s.strip():
                hits.append(set())
                continue
            skel, nums = A.ar_skeleton(s), A.arabic_numbers(s)
            hits.append({k for k, f in enumerate(feats) if self.hit(f, skel, nums)})
        N = max(1, sum(1 for _, _, s in segs if s.strip()))
        df = [sum(1 for h in hits if k in h) for k in range(len(feats))]
        score = [sum(math.log(1 + N / df[k]) for k in h) for h in hits]
        best = max(score or [0])
        chosen = set()
        if best > 0:
            ranked = sorted(range(len(segs)), key=lambda j: (-score[j], j))
            for j in ranked[:3]:
                if score[j] >= 0.6 * best and (len(hits[j]) >= 2 or score[j] == best):
                    chosen.add(j)
        if prefer_tahqiq and not any(segs[j][1] == "tahqiq" for j in chosen):
            pass                                 # the guess stays where the words are
        rendered = [{"label": label, "matn": [], "tahqiq": [], "missing": matn is None}
                    for label, matn, tq in blocks]
        for j, (bi, part, s) in enumerate(segs):
            rendered[bi][part].append((s, j in chosen))
        top = max(chosen, key=lambda j: score[j]) if chosen else None
        stats = {"features": len(feats), "highlighted": len(chosen),
                 "top_features": len(hits[top]) if top is not None else 0,
                 "top_words": [feats[k][1] for k in sorted(hits[top])] if top is not None else []}
        return rendered, stats


# ════════════════════════════════════════════════════════════════════════════
#  make
# ════════════════════════════════════════════════════════════════════════════

def read_list(path):
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def draw(claims, quota, rng):
    """Round-robin over the notes (in shuffled order), a random claim from each in turn, so no note takes
    the sample."""
    by_note = OrderedDict()
    for c in claims:
        by_note.setdefault(c["note"], []).append(c)
    for lst in by_note.values():
        rng.shuffle(lst)
    order = list(by_note)
    rng.shuffle(order)
    picked = []
    while len(picked) < quota and any(by_note[n] for n in order):
        for n in order:
            if len(picked) >= quota:
                break
            if by_note[n]:
                picked.append(by_note[n].pop())
    return picked


def share(total, avail):
    """Split `total` as evenly as possible over groups holding `avail` items each (earlier groups take the
    odd ones), never giving a group more than it has."""
    q = [0] * len(avail)
    while total > 0 and any(q[i] < avail[i] for i in range(len(avail))):
        for i in range(len(avail)):
            if total and q[i] < avail[i]:
                q[i] += 1
                total -= 1
    return q


def digest(note, claim, citation):
    return hashlib.sha1("\x1f".join((note, claim, citation)).encode("utf-8")).hexdigest()[:12]


def cmd_make(a):
    names = list(a.notes)
    if a.from_file:
        names += read_list(a.from_file)
    if not names:
        sys.exit("Name the notes to sample, or give --from <file> (one note per line, # comments).")
    notes, aliases = A.load_notes()
    resolved = []
    for n in names:
        r = A.resolve_note(notes, n)
        if r not in resolved:
            resolved.append(r)
    seed = a.seed if a.seed is not None else random.SystemRandom().randrange(10000, 100000)
    date = a.date or datetime.date.today().isoformat()
    tag = hashlib.sha1(("\n".join(resolved) + f"|{a.claims}|{a.max_pages}").encode("utf-8")).hexdigest()[:6]
    batch = f"{date}-s{seed}-{tag}"

    corp = A.make_corpora(A.load_or_build_indices())
    pool, skipped = [], {"too_many_pages": 0, "frontmatter_source_too_long": 0, "no_page": 0}
    totals = {k: 0 for k in KIND_LABEL}
    for n in resolved:
        for c in note_claims(n, notes[n]):
            totals[c["kind"]] += 1
            u = units(c["cites"])
            if u == 0:
                skipped["no_page"] += 1
            elif u > a.max_pages:
                skipped["frontmatter_source_too_long" if c["fallback"] else "too_many_pages"] += 1
            else:
                pool.append(c)
    rng = random.Random(seed)
    lead_pool = [c for c in pool if c["kind"] in LEAD_KINDS]
    body_pool = [c for c in pool if c["kind"] == "body"]
    want_lead = min(len(lead_pool), round(a.claims / 3))
    want_body = min(len(body_pool), a.claims - want_lead)
    want_lead = min(len(lead_pool), a.claims - want_body)
    picked = []
    for kind, q in zip(LEAD_KINDS, share(want_lead, [sum(1 for c in lead_pool if c["kind"] == k) for k in LEAD_KINDS])):
        picked += draw([c for c in lead_pool if c["kind"] == kind], q, rng)
    picked += draw(body_pool, want_body, rng)
    rank = {n: i for i, n in enumerate(resolved)}
    picked.sort(key=lambda c: (rank[c["note"]], c["order"]))

    hl = Highlighter(A.build_name_words(notes, aliases))
    items = []
    for k, c in enumerate(picked, 1):
        blocks = page_blocks(corp, c["cites"])
        rendered, stats = hl.mark(c["text"], c["before"] + c["text"] + c["after"], blocks,
                                  prefer_tahqiq=any(x.tahqiq for x in c["cites"]))
        items.append({"id": k, "note": c["note"], "section": c["section"], "kind": c["kind"],
                      "claim": c["text"], "before": c["before"], "after": c["after"],
                      "citation": c["citation"], "fallback": c["fallback"],
                      "pages": [b["label"] for b in rendered], "blocks": rendered, "stats": stats,
                      "digest": digest(c["note"], c["text"], c["citation"])})

    manifest = {
        "batch": batch, "seed": seed, "date": date, "notes": resolved, "requested": a.claims,
        "max_pages": a.max_pages, "claims_in_batch": sum(totals.values()), "claims_by_kind": totals,
        "eligible": len(pool), "skipped": skipped,
        "items": [{k: it[k] for k in ("id", "note", "section", "kind", "claim", "citation", "pages", "digest")}
                  for it in items],
    }
    os.makedirs(SHEET_DIR, exist_ok=True)
    mpath = os.path.join(SHEET_DIR, batch + ".manifest.json")
    old = load_manifest(batch)
    if old and [i["digest"] for i in old["items"]] != [i["digest"] for i in manifest["items"]]:
        sys.exit(f"Batch {batch} already exists with different items (a sheet already sent out would no longer "
                 "match its results). Use another --seed or --date.")
    out = a.out or os.path.join(SHEET_DIR, batch + ".html")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_sheet(manifest, items))
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
        f.write("\n")

    mix = {k: sum(1 for i in items if i["kind"] == k) for k in KIND_LABEL}
    found = sum(1 for i in items if i["stats"]["highlighted"])
    print(f"Batch {batch}: {len(items)} items from {len({i['note'] for i in items})} of {len(resolved)} notes "
          f"(seed {seed}).")
    print(f"  mix: frontmatter {mix['frontmatter']}, epithet {mix['epithet']}, lead {mix['lead']}, body {mix['body']}")
    print(f"  claims in batch {sum(totals.values())}, eligible {len(pool)}; left out: "
          f"{skipped['too_many_pages']} citing more than {a.max_pages} pages, "
          f"{skipped['frontmatter_source_too_long']} uncited values whose primary source is longer than that, "
          f"{skipped['no_page']} with no page to show")
    print(f"  highlight: a likely sentence found for {found} of {len(items)} items")
    print(f"  sheet    → {os.path.relpath(out, HERE)}")
    print(f"  manifest → {os.path.relpath(mpath, HERE)}")
    return 0


# ── the sheet ─────────────────────────────────────────────────────────────────────────────────────────

def _e(s):
    return html.escape(s or "", quote=True)


def _inline(s):
    """Escaped English with «Arabic» set right-to-left."""
    return re.sub(r"«([^»]*)»", r'«<span class="ar" dir="rtl" lang="ar">\1</span>»', _e(s))


def _arabic(parts):
    # html.unescape: some EPUB pages carry entities encoded twice (&amp;quot;), shown raw by audit.py
    return "".join(f'<mark class="hl">{_e(html.unescape(s))}</mark>' if on else _e(html.unescape(s)) for s, on in parts)


def render_item(it, total):
    blocks = []
    for b in it["blocks"]:
        if b["missing"]:
            body = '<p class="nopage" dir="ltr">This page is not in the digital copy of the book.</p>'
        else:
            body = f'<div class="matn">{_arabic(b["matn"])}</div>'
            if b["tahqiq"]:
                body += ('<div class="tq"><div class="tqlabel" dir="ltr" lang="en">Editors’ footnotes '
                         '(added by the modern editors, not the author’s words)</div>'
                         f'{_arabic(b["tahqiq"])}</div>')
        blocks.append(f'<div class="pg"><div class="pglabel" dir="ltr" lang="en">{_e(b["label"])}</div>{body}</div>')
    n = it["stats"]["highlighted"]
    hlnote = (f'<span>{n} likely sentence{"s" if n != 1 else ""} highlighted — a guess; read around it.</span>'
              f'<button type="button" class="nexthl">Next highlight</button>' if n else
              '<span>No likely sentence found automatically: please look through the whole page.</span>')
    fb = ('<p class="fbnote">This is a value from the note’s summary box (or a sentence without its own '
          'footnote). It is shown against every page the note names as its main source.</p>' if it["fallback"] else "")
    choices = "".join(
        f'<label class="ch ch-{v}"><input type="radio" name="v{it["id"]}" value="{v}"><span>{VERDICT_LABEL[v]}</span></label>'
        for v in VERDICTS)
    return f"""
<section class="item" id="item-{it['id']}" data-id="{it['id']}">
  <div class="meta"><span class="num">{it['id']} of {total}</span> <b>{_e(it['note'])}</b> <span class="sec">· {_e(it['section'])}</span></div>
  <p class="claim"><span class="ctx">{_inline(it['before'])}</span><span class="cl">{_inline(it['claim'])}</span><span class="ctx">{_inline(it['after'])}</span></p>
  <p class="cite"><span class="k">Cited:</span> {_inline(it['citation'])}</p>{fb}
  <div class="hlbar">{hlnote}</div>
  <div class="pagebox" dir="rtl" lang="ar" tabindex="0">{''.join(blocks)}</div>
  <fieldset class="verdict"><legend>Does the page support the <span class="u">underlined</span> English?</legend>{choices}</fieldset>
  <textarea class="comment" rows="2" placeholder="Comment (optional): what does the page actually say?"></textarea>
</section>"""


def render_sheet(m, items):
    data = {"batch": m["batch"], "seed": m["seed"],
            "items": [{k: it[k] for k in ("id", "note", "section", "claim", "citation", "digest")} for it in items]}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    sk = m["skipped"]
    n_skip = sk["too_many_pages"] + sk["frontmatter_source_too_long"] + sk["no_page"]
    skip_line = (f"{m['claims_in_batch']} statements in these notes; {m['eligible']} could be shown with their pages. "
                 f"{n_skip} were left out of the draw: {sk['too_many_pages']} cite more than {m['max_pages']} pages, "
                 f"{sk['frontmatter_source_too_long']} summary-box values or uncited sentences have a main source "
                 f"longer than that, and {sk['no_page']} have no page to show.")
    total = len(items)
    body = "".join(render_item(it, total) for it in items)
    return PAGE.replace("%%TITLE%%", "Spot check " + _e(m["batch"])) \
        .replace("%%BATCH%%", _e(m["batch"])).replace("%%TOTAL%%", str(total)) \
        .replace("%%NOTES%%", str(len(m["notes"]))).replace("%%SKIP%%", _e(skip_line)) \
        .replace("%%ITEMS%%", body).replace("%%DATA%%", blob)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%%TITLE%%</title>
<style>
:root{--bg:#f7f5f0;--card:#fff;--ink:#1d1b18;--muted:#68625a;--line:#e2ddd3;--accent:#2f5d50;--accent-ink:#fff;
--page:#fbfaf6;--tq:#f1eee6;--hl:#ffe58a;--hl-ink:#1d1b18;--cl:#1d1b18;--clbg:#e7f0ec;
--right:#2e7d4f;--imprecise:#a86a00;--wrong:#b3261e;--cant:#5f6b73}
@media (prefers-color-scheme:dark){:root{--bg:#141311;--card:#1d1c19;--ink:#ece8e0;--muted:#a69f94;--line:#34312b;
--accent:#86c2ad;--accent-ink:#0e1c17;--page:#191815;--tq:#23211d;--hl:#6b5a12;--hl-ink:#fff6d6;--cl:#ece8e0;--clbg:#1f2c27;
--right:#6cc690;--imprecise:#e6b04f;--wrong:#f08a80;--cant:#9fadb6}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:break-word}
.wrap{max-width:780px;margin:0 auto;padding:0 16px}
header.top{padding:20px 0 4px}
h1{font-size:22px;margin:0 0 6px}
.intro p,.intro li{margin:0 0 10px}
.intro ul{padding-left:20px;margin:0 0 10px}
.intro b.v-right{color:var(--right)}.intro b.v-imprecise{color:var(--imprecise)}.intro b.v-wrong{color:var(--wrong)}.intro b.v-cant{color:var(--cant)}
.small{font-size:14px;color:var(--muted)}
.namebox{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:14px 0}
.namebox label{display:block;font-weight:600;margin-bottom:6px}
input[type=text],textarea{width:100%;font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:9px 10px}
.bar{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.bar .wrap{display:flex;flex-wrap:nowrap;gap:6px;align-items:center;padding-top:6px;padding-bottom:6px}
.prog{flex:1 1 auto;min-width:0}
.bar button{font-size:14px;padding:6px 10px;min-height:38px;white-space:nowrap;flex:none}
.prog .t{font-size:14px;font-weight:600}
.prog .track{height:6px;background:var(--line);border-radius:3px;overflow:hidden;margin-top:3px}
.prog .fill{height:100%;width:0;background:var(--accent);transition:width .2s}
button{font:inherit;font-size:15px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:8px 12px;cursor:pointer;min-height:40px}
button.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent);font-weight:600}
.item{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--line);border-radius:12px;padding:14px;margin:16px 0}
.item.a-right{border-left-color:var(--right)}.item.a-imprecise{border-left-color:var(--imprecise)}
.item.a-wrong{border-left-color:var(--wrong)}.item.a-cant_tell{border-left-color:var(--cant)}
.meta{font-size:14px;color:var(--muted);margin-bottom:8px}
.meta b{color:var(--ink)}
.meta .num{display:inline-block;background:var(--tq);border-radius:6px;padding:0 7px;margin-right:4px;color:var(--ink);font-weight:600}
.claim{font-size:18px;margin:0 0 8px}
.claim .ctx{color:var(--muted)}
.claim .cl{color:var(--cl);background:var(--clbg);text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px;text-decoration-color:var(--accent);border-radius:3px;padding:0 2px;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.cite{font-size:14px;color:var(--muted);margin:0 0 8px}
.cite .k{font-weight:600;color:var(--ink)}
.fbnote{font-size:14px;margin:0 0 8px;padding:8px 10px;border-radius:8px;background:var(--tq)}
.u{text-decoration:underline;text-decoration-color:var(--accent);text-decoration-thickness:2px}
.hlbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:14px;color:var(--muted);margin:4px 0 6px}
.hlbar button{font-size:14px;min-height:34px;padding:4px 10px}
.pagebox{position:relative;max-height:62vh;overflow:auto;overscroll-behavior:contain;background:var(--page);border:1px solid var(--line);border-radius:10px;padding:4px 14px 14px;
font-family:"Noto Naskh Arabic","Amiri","Scheherazade New","Geeza Pro","Traditional Arabic","Arabic Typesetting","Times New Roman",serif;font-size:21px;line-height:2.15;text-align:right}
.ar{font-family:"Noto Naskh Arabic","Amiri","Scheherazade New","Geeza Pro","Traditional Arabic",serif;font-size:1.15em}
.pg{margin-top:6px}
.pg+.pg{border-top:2px dashed var(--line);margin-top:14px}
.pglabel{position:sticky;top:0;background:var(--page);font:600 13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--muted);text-align:left;padding:8px 0 4px;z-index:1}
.matn,.tq{white-space:pre-wrap;overflow-wrap:anywhere}
.tq{margin-top:12px;padding:6px 10px 8px;background:var(--tq);border-radius:8px;font-size:18px;line-height:2}
.tqlabel{font:600 13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--muted);text-align:left;margin:4px 0}
.nopage{font:14px system-ui,sans-serif;color:var(--muted);text-align:left}
mark.hl{background:var(--hl);color:var(--hl-ink);border-radius:3px;padding:0 1px;-webkit-box-decoration-break:clone;box-decoration-break:clone}
mark.hl.cur{outline:2px solid var(--accent)}
fieldset.verdict{border:0;padding:0;margin:12px 0 8px;display:grid;grid-template-columns:1fr 1fr;gap:8px}
fieldset.verdict legend{font-size:15px;font-weight:600;margin-bottom:8px;padding:0}
@media (min-width:560px){fieldset.verdict{grid-template-columns:repeat(4,1fr)}}
.ch{position:relative;display:block}
.ch input{position:absolute;opacity:0;inset:0;margin:0}
.ch span{display:flex;align-items:center;justify-content:center;min-height:46px;border:2px solid var(--line);border-radius:10px;font-weight:600;cursor:pointer;text-align:center;padding:4px 6px;background:var(--bg)}
.ch input:focus-visible+span{outline:3px solid var(--accent);outline-offset:2px}
.ch-right input:checked+span{border-color:var(--right);background:var(--right);color:var(--card)}
.ch-imprecise input:checked+span{border-color:var(--imprecise);background:var(--imprecise);color:var(--card)}
.ch-wrong input:checked+span{border-color:var(--wrong);background:var(--wrong);color:var(--card)}
.ch-cant_tell input:checked+span{border-color:var(--cant);background:var(--cant);color:var(--card)}
.done{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin:24px 0 60px}
.done h2{font-size:19px;margin:0 0 8px}
.actions{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
#jsonout{display:none;margin-top:8px;font:13px/1.4 ui-monospace,monospace;min-height:140px}
#toast{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);background:var(--ink);color:var(--bg);padding:9px 14px;border-radius:8px;font-size:15px;display:none;max-width:calc(100% - 32px);z-index:9}
</style></head><body>
<header class="top"><div class="wrap">
<h1>Spot check: does the Arabic say what the English says?</h1>
<div class="intro">
<p>This is a sample of %%TOTAL%% statements taken at random from %%NOTES%% articles of an English encyclopedia of the Prophet&rsquo;s &#xFDFA; life (the S&#299;rah). Every statement in those articles is meant to rest on a page of a classical Arabic book, and each one names that page. Your job is to check a few of them against the page.</p>
<p>For each item: read the <span class="u">underlined</span> English (the grey words around it are only there so it makes sense; judge the underlined part). Then find the passage it rests on in the Arabic below it, and choose one answer:</p>
<ul>
<li><b class="v-right">Right</b> &mdash; the page says this.</li>
<li><b class="v-imprecise">Imprecise</b> &mdash; the page says something close, but the English is stronger, looser or slightly off (for example, the book says &ldquo;it is said&rdquo; and the English states it as fact, or a detail is slightly changed).</li>
<li><b class="v-wrong">Wrong</b> &mdash; the page does not say this, or says something different.</li>
<li><b class="v-cant">Can&rsquo;t tell</b> &mdash; you cannot decide (the wording is unclear to you, or you are unsure).</li>
</ul>
<p>The <mark class="hl">yellow</mark> sentences in the Arabic are a computer&rsquo;s guess at where to look. The guess can be wrong: if the statement is not there, read the rest of the page (scroll inside the Arabic box) before answering &ldquo;Wrong&rdquo;. Grey boxes headed &ldquo;Editors&rsquo; footnotes&rdquo; are notes added by the book&rsquo;s modern editors, not the author&rsquo;s own words.</p>
<p>You do not need to judge the style, or whether anything is missing &mdash; only whether what the English says is on the page. A comment is optional, but for Imprecise or Wrong a few words on what the page really says help a lot.</p>
<p>Your answers are kept in this browser as you go, so you can stop and come back. When you finish, press <b>Export results</b> and send the file back, or press <b>Copy results</b> and paste them into a message.</p>
<p class="small">Batch %%BATCH%%. %%SKIP%%</p>
<p class="small" id="storenote"></p>
</div>
<div class="namebox"><label for="reviewer">Your name</label><input type="text" id="reviewer" autocomplete="name" placeholder="Type your name once"></div>
</div></header>
<div class="bar"><div class="wrap">
<div class="prog"><div class="t" id="progt">0 of %%TOTAL%% answered</div><div class="track"><div class="fill" id="progf"></div></div></div>
<button type="button" id="nextq" title="Go to the next unanswered item">Next</button>
<button type="button" class="primary" id="export1">Export</button>
</div></div>
<main class="wrap">
%%ITEMS%%
<section class="done" id="finish"><h2>Send your results</h2>
<p>Thank you. Press <b>Export results</b> to save a small file and send it back. If saving a file is awkward on your phone, press <b>Copy results</b> and paste the text into a message.</p>
<div class="actions"><button type="button" class="primary" id="export2">Export results</button><button type="button" id="copy">Copy results</button></div>
<textarea id="jsonout" readonly></textarea>
</section>
</main>
<div id="toast"></div>
<script type="application/json" id="sheetdata">%%DATA%%</script>
<script>
(function(){
var D=JSON.parse(document.getElementById("sheetdata").textContent);
var KEY="spotcheck:"+D.batch, st={reviewer:"",answers:{}}, stored=true;
try{var s=localStorage.getItem(KEY);if(s){var p=JSON.parse(s);if(p&&typeof p==="object"){st.reviewer=p.reviewer||"";st.answers=p.answers||{};}}}catch(e){stored=false}
function save(){try{localStorage.setItem(KEY,JSON.stringify(st));stored=true}catch(e){stored=false}note()}
function note(){document.getElementById("storenote").textContent=stored?"":"Your browser is not letting this page save your answers. Please finish in one sitting and export before closing the page."}
function $(s,r){return (r||document).querySelector(s)}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))}
function toast(t){var e=$("#toast");e.textContent=t;e.style.display="block";clearTimeout(e._t);e._t=setTimeout(function(){e.style.display="none"},3500)}
var name=$("#reviewer");name.value=st.reviewer;
name.addEventListener("input",function(){st.reviewer=name.value;save()});
function answered(){return D.items.filter(function(it){var a=st.answers[it.id];return a&&a.verdict}).length}
function progress(){var n=answered(),t=D.items.length;$("#progt").textContent=n+" of "+t+" answered";$("#progf").style.width=(100*n/t)+"%"}
$$(".item").forEach(function(sec){
  var id=sec.getAttribute("data-id"),a=st.answers[id]||{},ta=$(".comment",sec);
  if(a.verdict){var r=$('input[value="'+a.verdict+'"]',sec);if(r){r.checked=true;sec.classList.add("a-"+a.verdict)}}
  ta.value=a.comment||"";
  $$("input[type=radio]",sec).forEach(function(r){r.addEventListener("change",function(){
    var x=st.answers[id]||(st.answers[id]={});x.verdict=r.value;
    sec.className=sec.className.replace(/\ba-\S+/g,"").trim();sec.classList.add("a-"+r.value);save();progress()})});
  ta.addEventListener("input",function(){var x=st.answers[id]||(st.answers[id]={});x.comment=ta.value;save()});
  var box=$(".pagebox",sec),btn=$(".nexthl",sec),k=0;
  if(btn)btn.addEventListener("click",function(){var ms=$$("mark.hl",box);if(!ms.length)return;k=(k+1)%ms.length;show(box,ms,k)});
});
function show(box,ms,k){ms.forEach(function(m){m.classList.remove("cur")});var m=ms[k];m.classList.add("cur");
  var lab=$(".pglabel",box),off=lab?lab.offsetHeight:0;box.scrollTop=Math.max(0,m.offsetTop-off-12)}
// Bring each page box to its first highlight once it is laid out and on screen (a box laid out while
// hidden has no offsets), and again after a resize unless the reader has scrolled it.
function first(box){var ms=$$("mark.hl",box);if(!ms.length||!box.clientHeight||box._moved)return;
  box._auto=true;show(box,ms,0);setTimeout(function(){box._auto=false},120)}
$$(".pagebox").forEach(function(box){box.addEventListener("scroll",function(){if(!box._auto)box._moved=true},{passive:true})});
function firstAll(){$$(".pagebox").forEach(first)}
if("IntersectionObserver" in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting)first(e.target)})});
  $$(".pagebox").forEach(function(b){io.observe(b)})}
firstAll();window.addEventListener("load",firstAll);window.addEventListener("resize",firstAll);
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(firstAll);
$("#nextq").addEventListener("click",function(){
  var it=D.items.filter(function(it){var a=st.answers[it.id];return !(a&&a.verdict)})[0];
  if(!it){toast("All answered. Export your results at the bottom.");$("#finish").scrollIntoView({behavior:"smooth"});return}
  var e=document.getElementById("item-"+it.id),bar=$(".bar");window.scrollTo({top:e.getBoundingClientRect().top+window.pageYOffset-bar.offsetHeight-8,behavior:"smooth"})});
function results(){
  return {batch:D.batch,seed:D.seed,reviewer:(st.reviewer||"").trim(),timestamp:new Date().toISOString(),
    items:D.items.map(function(it){var a=st.answers[it.id]||{};return {id:it.id,note:it.note,claim:it.claim,citation:it.citation,digest:it.digest,verdict:a.verdict||null,comment:(a.comment||"").trim()}})}}
function ready(){
  if(!(st.reviewer||"").trim()){toast("Please type your name at the top first.");name.focus();name.scrollIntoView({behavior:"smooth",block:"center"});return false}
  var n=answered(),t=D.items.length;if(n<t&&!confirm(n+" of "+t+" items answered. Send what you have?"))return false;return true}
function text(){return JSON.stringify(results(),null,1)}
function exp(){if(!ready())return;var t=text();
  try{var b=new Blob([t],{type:"application/json"}),u=URL.createObjectURL(b),a=document.createElement("a");
    a.href=u;a.download="spotcheck-"+D.batch+"-"+(st.reviewer.trim().replace(/[^A-Za-z0-9]+/g,"-").replace(/^-|-$/g,"")||"reviewer")+".json";
    document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(u);a.remove()},1000);toast("Results file saved. Please send it back.")}
  catch(e){showText(t);toast("Could not save a file: copy the text below instead.")}}
function showText(t){var o=$("#jsonout");o.style.display="block";o.value=t;o.focus();o.select()}
$("#export1").addEventListener("click",exp);$("#export2").addEventListener("click",exp);
$("#copy").addEventListener("click",function(){if(!ready())return;var t=text();
  function fallback(){showText(t);var ok=false;try{ok=document.execCommand("copy")}catch(e){}
    toast(ok?"Copied. Paste it into a message.":"Select the text below and copy it.")}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(function(){toast("Copied. Paste it into a message.")},fallback)}else fallback()});
note();progress();
})();
</script>
</body></html>
"""


# ════════════════════════════════════════════════════════════════════════════
#  ingest / status
# ════════════════════════════════════════════════════════════════════════════

def record_path(batch):
    return os.path.join(RECORD_DIR, batch + ".json")


def load_manifest(batch):
    if not re.fullmatch(r"[\w.-]+", batch or ""):
        return None
    mp = os.path.join(SHEET_DIR, batch + ".manifest.json")
    if os.path.exists(mp):
        return json.load(open(mp, encoding="utf-8"))
    rp = record_path(batch)
    if os.path.exists(rp):
        return json.load(open(rp, encoding="utf-8"))["manifest"]
    return None


def validate(res, man):
    """None if the results file belongs to this manifest, else the reason it does not."""
    if res.get("seed") != man["seed"]:
        return f"seed {res.get('seed')!r} is not the sheet's seed {man['seed']!r}"
    rev = res.get("reviewer")
    if not isinstance(rev, str) or not rev.strip():
        return "no reviewer name"
    items = res.get("items")
    if not isinstance(items, list):
        return "no list of items"
    want = {i["id"]: i for i in man["items"]}
    got = {}
    for it in items:
        if not isinstance(it, dict) or it.get("id") not in want:
            return f"item {it.get('id') if isinstance(it, dict) else it!r} is not on the sheet"
        if it["id"] in got:
            return f"item {it['id']} appears twice"
        m = want[it["id"]]
        for k in ("note", "claim", "citation"):
            if it.get(k) != m[k]:
                return f"item {it['id']}: its {k} does not match the sheet"
        if it.get("verdict") not in VERDICTS + (None,):
            return f"item {it['id']}: unknown verdict {it.get('verdict')!r}"
        got[it["id"]] = it
    if set(got) != set(want):
        missing = sorted(set(want) - set(got))
        return f"{len(missing)} of the sheet's items are missing (ids {missing[:8]})"
    return None


def tally(verdicts):
    c = {v: 0 for v in VERDICTS}
    c[None] = 0
    for v in verdicts:
        c[v if v in c else None] += 1
    judged = c["right"] + c["imprecise"] + c["wrong"]
    return c, judged


def outcome(verdicts, rule):
    c, judged = tally(verdicts)
    if judged == 0:
        return "NO RESULT", c, judged
    ok = c["wrong"] <= rule["max_wrong"] and c["imprecise"] / judged <= rule["max_imprecise"] + 1e-12
    return ("PASS" if ok else "FAIL"), c, judged


SEVERITY = {"wrong": 3, "imprecise": 2, "right": 1}


def combined(record):
    """Per item, the most severe judged verdict among the reviewers; Can't tell only if no one judged it."""
    out = {}
    for it in record["manifest"]["items"]:
        vs = [r["verdicts"].get(str(it["id"]), {}).get("verdict") for r in record["reviews"].values()]
        judged = [v for v in vs if v in SEVERITY]
        out[it["id"]] = max(judged, key=SEVERITY.get) if judged else ("cant_tell" if "cant_tell" in vs else None)
    return out


def _fmt_counts(c, judged, total):
    pct = f"{100 * c['imprecise'] / judged:.1f}%" if judged else "—"
    return (f"judged {judged} of {total}: right {c['right']}, imprecise {c['imprecise']} ({pct}), "
            f"wrong {c['wrong']}; can't tell {c['cant_tell']}; unanswered {c[None]}")


def report(record):
    man, rule = record["manifest"], record["rule"]
    items = {i["id"]: i for i in man["items"]}
    total = len(items)
    print(f"Batch {man['batch']}  (seed {man['seed']}, {man['date']}; {total} items from "
          f"{len({i['note'] for i in man['items']})} of {len(man['notes'])} notes)")
    print(f"Rule: PASS when wrong ≤ {rule['max_wrong']} and imprecise ≤ {100 * rule['max_imprecise']:g}% "
          f"of the items judged (Can't tell excluded).\n")
    for name, r in record["reviews"].items():
        res, c, judged = outcome([r["verdicts"].get(str(i), {}).get("verdict") for i in items], rule)
        print(f"  {name}  ({r['timestamp']}): {_fmt_counts(c, judged, total)}  → {res}")
    comb = combined(record)
    res, c, judged = outcome(list(comb.values()), rule)
    if len(record["reviews"]) > 1:
        print(f"\n  Combined (most severe verdict per item): {_fmt_counts(c, judged, total)}")
    print(f"\nRESULT: {res}")
    if judged < total / 2:
        print(f"  (only {judged} of {total} items judged — a provisional result; ask for the rest of the sheet)")

    if len(record["reviews"]) > 1:
        dis = []
        for i in items:
            vs = {n: r["verdicts"].get(str(i), {}).get("verdict") for n, r in record["reviews"].items()}
            given = {v for v in vs.values() if v}
            if len(given) > 1:
                dis.append((i, vs))
        print(f"\nDisagreements ({len(dis)}):")
        for i, vs in dis:
            it = items[i]
            print(f"  #{i} {it['note']} — “{_short(it['claim'])}”")
            print("      " + "; ".join(f"{n}: {VERDICT_LABEL[v]}" for n, v in vs.items()))
        if not dis:
            print("  none")

    cant = [i for i, v in comb.items() if v == "cant_tell"]
    if cant:
        print(f"\nCan't tell — for the owner to look at ({len(cant)}):")
        for i in cant:
            it = items[i]
            print(f"  #{i} {it['note']} · {it['section']} — “{_short(it['claim'])}”  [{it['citation']}]")
            for n, r in record["reviews"].items():
                cm = r["verdicts"].get(str(i), {}).get("comment")
                if cm:
                    print(f"      {n}: {cm}")

    bad = [i for i, v in comb.items() if v in ("wrong", "imprecise")]
    if bad:
        print(f"\n--- fix list: hand this to an agent ({len(bad)} item{'s' if len(bad) != 1 else ''}) ---")
        print(f"Spot check {man['batch']}: a reviewer reading the cited Arabic judged these claims wrong or "
              "imprecise. For each, read the cited page(s) in full (python3 audit.py --page …), correct the "
              "claim or its citation, and leave the unverified tag as it is.\n")
        for i in bad:
            it = items[i]
            print(f"- [[{it['note']}]] · {it['section']} — {VERDICT_LABEL[comb[i]].upper()}")
            print(f"  claim: “{it['claim']}”")
            print(f"  cites: {it['citation']}")
            print(f"  pages: {', '.join(it['pages'])}")
            for n, r in record["reviews"].items():
                v = r["verdicts"].get(str(i), {})
                if v.get("verdict") or v.get("comment"):
                    print(f"  {n}: {VERDICT_LABEL[v.get('verdict')]}" + (f" — {v['comment']}" if v.get("comment") else ""))
        print("--- end of fix list ---")
    return res


def _short(s, n=110):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def cmd_ingest(a):
    rule = {"max_wrong": a.max_wrong, "max_imprecise": a.max_imprecise}
    touched, refused = [], 0
    for path in a.results:
        try:
            res = json.load(open(path, encoding="utf-8"))
            if not isinstance(res, dict):
                raise ValueError("not a JSON object")
        except Exception as e:  # noqa: BLE001
            print(f"REFUSED {path}: not a results file ({e})")
            refused += 1
            continue
        batch = res.get("batch")
        man = load_manifest(batch) if isinstance(batch, str) else None
        if man is None:
            print(f"REFUSED {path}: unknown batch {batch!r} (no manifest in review/spotcheck/ or record in docs/spot-checks/)")
            refused += 1
            continue
        why = validate(res, man)
        if why:
            print(f"REFUSED {path}: does not match sheet {batch}: {why}")
            refused += 1
            continue
        rp = record_path(batch)
        if os.path.exists(rp):
            record = json.load(open(rp, encoding="utf-8"))
        else:
            record = {"manifest": {k: man[k] for k in ("batch", "seed", "date", "notes", "requested", "max_pages",
                                                       "claims_in_batch", "eligible", "skipped", "items")},
                      "reviews": {}}
        name = " ".join(res["reviewer"].split())
        same = next((n for n in record["reviews"] if n.casefold() == name.casefold()), None)
        if same:
            print(f"  (replacing the earlier results of {same})")
            del record["reviews"][same]
        record["reviews"][name] = {
            "timestamp": str(res.get("timestamp", ""))[:40],
            "verdicts": {str(it["id"]): {"verdict": it.get("verdict"), "comment": str(it.get("comment") or "").strip()}
                         for it in res["items"]}}
        record["rule"] = rule
        res_now, *_ = outcome(list(combined(record).values()), rule)
        record["result"] = res_now
        os.makedirs(RECORD_DIR, exist_ok=True)
        with open(rp, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"accepted {path} → {os.path.relpath(rp, HERE)} (reviewer {name})")
        if batch not in touched:
            touched.append(batch)
    code = 2 if refused else 0
    for batch in touched:
        print()
        record = json.load(open(record_path(batch), encoding="utf-8"))
        if report(record) != "PASS" and code == 0:
            code = 1
    return code


def cmd_status(a):
    if a.batch:
        rp = record_path(a.batch)
        if os.path.exists(rp):
            report(json.load(open(rp, encoding="utf-8")))
            return 0
        man = load_manifest(a.batch)
        if not man:
            sys.exit(f"Unknown batch {a.batch!r}.")
        print(f"Batch {a.batch}: unreviewed ({len(man['items'])} items). Notes: " + "; ".join(man["notes"]))
        return 0
    batches = {}
    for d, suffix in ((SHEET_DIR, ".manifest.json"), (RECORD_DIR, ".json")):
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.endswith(suffix) and not (d == RECORD_DIR and f.endswith(".manifest.json")):
                    batches.setdefault(f[:-len(suffix)], None)
    if not batches:
        print("No spot-check batches yet. Make one with: python3 spot_check.py make --from docs/queue-done.txt")
        return 0
    for b in sorted(batches):
        rp = record_path(b)
        if os.path.exists(rp):
            rec = json.load(open(rp, encoding="utf-8"))
            man = rec["manifest"]
            res, c, judged = outcome(list(combined(rec).values()), rec["rule"])
            state = (f"{'passed' if res == 'PASS' else 'failed' if res == 'FAIL' else 'no verdicts'} "
                     f"({len(rec['reviews'])} reviewer{'s' if len(rec['reviews']) != 1 else ''}: "
                     f"wrong {c['wrong']}, imprecise {c['imprecise']} of {judged} judged)")
        else:
            man = load_manifest(b)
            state = "unreviewed"
        print(f"{b}  {len(man['items'])} items — {state}")
        print("    notes: " + "; ".join(man["notes"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description="Acceptance sampling of finished notes by a reader of the Arabic.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make", help="write a review sheet (one self-contained HTML file) for a batch of notes")
    m.add_argument("notes", nargs="*", help="note names")
    m.add_argument("--from", dest="from_file", metavar="FILE", help="a list of notes, one per line, # comments")
    m.add_argument("--claims", type=int, default=30, help="sample size (default 30)")
    m.add_argument("--seed", type=int, help="random seed (default: a new one, printed)")
    m.add_argument("--date", help="the date in the batch id (default today; give it to reproduce a sheet)")
    m.add_argument("--max-pages", type=int, default=MAX_PAGES,
                   help=f"leave out claims citing more pages than this (default {MAX_PAGES})")
    m.add_argument("--out", help="where to write the HTML (default review/spotcheck/<batch>.html)")
    i = sub.add_parser("ingest", help="check returned results against their sheet and record them in docs/spot-checks/")
    i.add_argument("results", nargs="+", help="results JSON file(s) exported from a sheet")
    i.add_argument("--max-wrong", type=int, default=0, help="Wrong verdicts allowed for a pass (default 0)")
    i.add_argument("--max-imprecise", type=float, default=0.05,
                   help="largest share of Imprecise among the items judged for a pass (default 0.05)")
    s = sub.add_parser("status", help="list the batches and whether each is unreviewed, passed or failed")
    s.add_argument("batch", nargs="?", help="a batch id: print its full report")
    a = ap.parse_args()
    if a.cmd == "make" and a.claims < 1:
        sys.exit("--claims must be at least 1")
    return {"make": cmd_make, "ingest": cmd_ingest, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
