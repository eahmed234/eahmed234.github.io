#!/usr/bin/env python3
"""
audit.py — integrity and source-verification triage for nabiwiki.

Structural checks (these set the exit code):
  1. Citation bounds   every cited vol:page of Subul al-Hudā / al-Iṣābah exists in the EPUB.
  2. Hub completeness  every note is linked from The Sīrah.md.
  3. Wrapped links     no wikilink contains a line break.
  4. Frontmatter       title / arabic / type / tags present; primary_source on content notes.
  5. Link integrity    unresolved wikilink targets (informational: eager links are by design).
  6. Alias collisions  no name (alias, or extra search name in site_search.json) is claimed by two
                       notes unless site_search.json settles it ("primary" or "ambiguous").

Content triage (informational — a list for a human to look at, never a verdict):
  Each line of a note is split at its citations; the text before a citation is a
  "claim", and it is checked against the Arabic text of the pages it cites.
  7. numbers     numerals in the claim that appear on none of the cited pages
                 (Arabic-Indic / Western digits and Arabic number words).
  8. terms       transliterated names / terms whose consonantal skeleton is absent
                 from the cited pages.
  9. quotes      Arabic «…» quotations not found on the cited pages.
 10. apparatus   a term found only in the taḥqīq of a page cited as matn.
 11. uncited     substantive prose lines carrying no citation to either book.
 12. other-work  direct citations of works other than the two canonical books.
 A missing item that does occur within a few pages of the citation is reported with
 "found at V:P" — the typical signature of a close-but-wrong citation.

Usage:
  python3 audit.py                     summary of everything
  python3 audit.py --note "Abū Dujānah"  full findings for one note
  python3 audit.py --content           full findings for every note
  python3 audit.py --report review/_triage.md   write the full triage as Markdown
  python3 audit.py --sheet "Sariyyat al-Ghamr"  write a source sheet for a human verifier
  python3 audit.py --page S 6:77-78    print cited pages (S = Subul al-Hudā, I = al-Iṣābah, B = al-Bidāyah)
  python3 audit.py --page K 3039       print a ḥadīth by number (K = al-Bukhārī, M = Muslim)
  python3 audit.py --links             list every unresolved wikilink
  python3 audit.py --citations         list every out-of-bounds citation
  python3 audit.py --reindex           rebuild the EPUB page index cache
"""

import argparse
import builtins
import glob
import html
import json
import math
import os
import re
import sys
import zipfile
import difflib
from collections import Counter, defaultdict

VAULT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCES_DIR = os.path.join(VAULT_DIR, "sources")
REVIEW_DIR = os.path.join(VAULT_DIR, "review")
CACHE_FILE = os.path.join(SOURCES_DIR, ".index_cache.json")
NON_NOTES = {"GEMINI.md", "CLAUDE.md", "README.md", "AGENTS.md"}
SEARCH_CFG = os.path.join(VAULT_DIR, "site_search.json")   # search names and alias rulings (see site_search.py)

# The canonical sources (see CLAUDE.md, "Sources", and docs/handbook.md, "Sourcing rules"). kind "page" is cited vol:page;
# kind "hadith" is cited by ḥadīth number.
SOURCES = {
    "S": {"label": "Subul al-Hudā", "file": "1693.epub", "kind": "page", "key": "subul"},
    "I": {"label": "al-Iṣābah", "file": "9767.epub", "kind": "page", "key": "isabah"},
    "B": {"label": "al-Bidāyah", "file": "4445.epub", "kind": "page", "key": "bidayah"},
    "K": {"label": "Ṣaḥīḥ al-Bukhārī", "file": "1681.epub", "kind": "hadith", "key": "bukhari"},
    "M": {"label": "Ṣaḥīḥ Muslim", "file": "1727.epub", "kind": "hadith", "key": "muslim"},
}
BOOK_LABEL = {k: v["label"] for k, v in SOURCES.items()}
# al-Bidāyah (ed. al-Turkī) is a source only for what follows the Prophet's ﷺ death: vol. 8, p. 79
# ("events after his death and before his burial") onward. Earlier pages are out of scope.
BIDAYAH_FROM = (8, 79)
# Ḥadīth number at the start of a report: al-Bukhārī "٦٨٨٧ - …"; Muslim (ʿAbd al-Bāqī) "١٣٠ - (٧٦) …",
# where the bracketed number is the standard one.
# Muslim prints the running number before the bracketed one in several shapes: «١ - (n)», «١ م - (n)»,
# «١ - م- (n)», «١ - ٠ (n)»; and «(n/ m)» for one report that carries two numbers.
_M_PREFIX = r"(?:[٠-٩]+[ \t]*(?:م[ \t]*)?-[ \t]*(?:م[ \t]*-?[ \t]*|٠[ \t]*)?)"
_M_NUMBER = r"(?:م-?[ \t]*)?\([ \t]*([٠-٩]+)(?:[ \t]*/[ \t]*([٠-٩]+))?[ \t]*\)"
HADITH_START = {
    "K": re.compile(r"^([٠-٩]+)\s*-"),
    "M": re.compile("^" + _M_PREFIX + "?" + _M_NUMBER),
}
_M_MARK = re.compile(r"(?:^|(?<=\s))(" + _M_PREFIX + ")?" + _M_NUMBER)
# al-Bukhārī also numbers inside a paragraph («… ٣٠٠ - وكان …») and jointly («٤٠٨ - ٤٠٩ -», «٤٢٤٦ ٤٢٤٧ -»).
_K_ONE = r"[٠-٩]+(?:[ \t]*\([ \t]*م[ \t]*\))?"
_K_MARK = re.compile(r"(?<![٠-٩/⦗])" + _K_ONE + r"(?:[ \t]*[-–ـ]?[ \t]*" + _K_ONE + r")*[ \t]*[-–ـ]?")
# Faults of these two EPUBs, each checked against its text: (book, printed number, opening words) → the
# numbers that the report really carries.
_NUMBER_FIXES = {
    ("K", 3027, ""): (3027, 3028),            # 3028 is not numbered apart: it is inside 3027
    ("K", 4515, ""): (4513, 4514, 4515),      # likewise 4513 and 4514
    ("K", 3934, "قال: فحدثت"): (4034,),       # misprint
    ("K", 6592, "حدثنا علي"): (6591,),        # misprint
    ("M", 4575, ""): (2575,),                 # misprint
    ("M", 399, "وحدثني زهير"): (299,),                # misprint, 1:245
    ("M", 722, "حدثنا أبو"): (822,),                  # misprint, 1:563
    ("M", 722, "وحدثنا أبو"): (822,),                 # misprint, 1:564
    ("M", 722, "وحدثناه إسحاق"): (822,),              # misprint, 1:564
    ("M", 722, "حدثنا شيبان"): (822,),                # misprint, 1:564
    ("M", 722, "حدثنا عبد"): (822,),                  # misprint, 1:565
    ("M", 722, "حدثنا محمد"): (822,),                 # misprint, 1:565
    ("M", 1034, "حدثنا يحيى"): (1024,),               # misprint, 2:710
    ("M", 1028, "وحدثناه ابن"): (1024,),              # misprint, 2:710
    ("M", 1028, "حدثنا أبو"): (1024,),                # misprint, 2:710
    ("M", 1566, "حدثنا عبد"): (1066,),                # misprint, 2:748
    ("M", 1078, "وحدثناه أبو"): (1068,),              # misprint, 2:750
    ("M", 1067, "حدثني زهير"): (1076,),               # misprint, 2:756
    ("M", 1437, "حدثنا يحيى"): (1427,),               # misprint, 2:1042
    ("M", 1437, "وحدثنا محمد بن عبيد"): (1427,),      # misprint, 2:1042
    ("M", 1437, "وحدثنا إسحاق"): (1427,),             # misprint, 2:1042
    ("M", 1437, "وحدثناه محمد"): (1427,),             # misprint, 2:1043
    ("M", 1689, "وحدثنا أبو"): (1683,),               # misprint, 3:1311
    ("M", 2138, "حدثنا يحيي"): (2183,),               # misprint, 4:1717
    ("M", 2138, "وحدثنا أبو"): (2183,),               # misprint, 4:1717
    ("M", 2203, "حدثني أبو"): (2202,),                # misprint, 4:1728
    ("M", 2383, "حدثني زهير"): (2483,),               # misprint, 4:1930
    ("M", 2195, "حدثنا قتيبة"): (2495,),              # misprint, 4:1942
    ("M", 2602, "حدثنا أحمد"): (2620,),               # misprint, 4:2023
    ("M", 3409, "وحدثناه شيبان"): (2309,),            # misprint, 4:1804
    ("M", 2880, "حدثنا عبيد"): (2780,),               # misprint, 4:2144
    ("M", 2880, "وحدثناه يحيى"): (2780,),             # misprint, 4:2145
    ("M", 960, "حدثنا أبو"): (961,),                  # misprint, 2:661
    ("M", 960, "وحدثنيه القاسم"): (961,),             # misprint, 2:661
    ("M", 161, "حدثني عبد الله بن هاشم"): (162,),     # misprint, 1:147
    ("M", 161, "حدثنا شيبان"): (162,),                # misprint, 1:147
}


def _fix_numbers(book, nums, after):
    for (b, printed, opening), real in _NUMBER_FIXES.items():
        if b == book and nums == [printed] and after.startswith(opening):
            return list(real)
    return nums


def report_markers(book, text):
    """[(start, numbers, flag)] for every report number printed in the text. flag: for al-Bukhārī, a
    second report under the same number «(م)»; for Muslim, the running number that opens a report."""
    out = []
    for m in (_K_MARK if book == "K" else _M_MARK).finditer(text):
        after = _TASHKIL.sub("", text[m.end():m.end() + 160]).lstrip(" \t-–ـ\n")
        if book == "K":
            g = m.group(0)
            found = re.findall(r"[٠-٩]+", g)
            if len(found) < 2 and not re.search(r"[-–ـم]", g):
                continue
            nums = [int(x) for x in found]
            if len(nums) == 1 and nums[0] <= 200 and (not after or after.startswith(("باب", "كتاب"))):
                out.append((m.start(), [], False))     # a chapter's number: ends a report, opens none
                continue
            flag = "م" in g
        else:
            nums = [int(x) for x in m.groups()[1:] if x]
            flag = bool(m.group(1))
            if after.startswith(("باب", "كتاب", "النهي ")):
                nums = []                               # «(٤) باب …» numbers a chapter
        out.append((m.start(), _fix_numbers(book, nums, after), flag))
    return out


def _clean(fragment):
    """Paragraph HTML → text. Some files carry tags escaped as text (&lt;a href…&gt;, <hadeeth-230>)."""
    txt = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    if re.fullmatch(r"\s*<hr\s*/?>\s*", txt):
        return "<hr>"
    return re.sub(r"[ \t]+", " ", re.sub(r"</?[a-zA-Z][^<>]*>", " ", txt)).strip()


# A chain of transmission after Muslim's editor's commentary is the author's text again.
_CHAIN = re.compile(r"(?:[٠-٩]+\s*(?:م\s*)?-.{0,12}\(|و?حدثنا|و?حدثني|و?حدثناه|و?حدثنيه|و?[أا]خبرنا)")


def page_paragraphs(book, data):
    """[(is editors' note, text, tag)] of one EPUB file. Notes are marked class="hamesh", or (al-Iṣābah, Muslim)
    follow a paragraph holding only an escaped <hr>."""
    out, foot = [], False
    for m in re.finditer(r"<(p|h\d)([^>]*)>(.*?)</\1>", data, re.S):
        txt = _clean(m.group(3))
        if txt == "<hr>":
            foot = True
            continue
        if not txt or PAGE_RE.search(txt) or txt.startswith("كتاب سبل الهدى"):
            continue
        if foot and book == "M" and _CHAIN.match(_TASHKIL.sub("", txt)):
            foot = False
        hamesh = "hamesh" in m.group(2)
        if hamesh and book == "K" and re.match(r"[٠-٩]+\s*-\s*\[", txt):
            hamesh = False                      # a report in brackets (some narrations only), not a note
        out.append((foot or hamesh, txt, m.group(1)))
    return out
BROAD_RANGE = 12          # a citation spanning more pages than this is not content-checked
NEAR = 3                  # how far either side of a citation to look for a "found at" hint

PAGE_RE = re.compile(r"الجزء:\s*(\d+)\s*-\s*الصفحة:\s*(\d+)")


# ════════════════════════════════════════════════════════════════════════════
#  EPUB corpora
# ════════════════════════════════════════════════════════════════════════════

def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


INDEX_FORMAT = 5   # bump to force a rebuild of .index_cache.json when the index layout changes


def _file_order(fname):
    """Sort key putting Shamela's page_<part>_<seq>.xhtml files in reading order."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", fname)]


def build_epub_index(epub_path, name, book=None):
    if not os.path.isfile(epub_path):
        print(f"Warning: {epub_path} not found. Skipping {name} index.")
        return {}
    print(f"Indexing {name} from {os.path.basename(epub_path)}...")
    index, vol_max, ordered = {}, {}, []
    with zipfile.ZipFile(epub_path) as z:
        # Shamela often splits one printed page over several files (in the Ṣaḥīḥayn, roughly one per
        # report or heading), each carrying the same page marker. Keep every file, in reading order.
        names = sorted((n for n in z.namelist() if n.startswith("OEBPS/text/")), key=_file_order)
        for fname in names:
            data = z.read(fname).decode("utf-8", errors="ignore")
            m = PAGE_RE.search(data)
            if m:
                v, p = int(m.group(1)), int(m.group(2))
                index.setdefault(f"{v}:{p}", []).append(fname)
                vol_max[v] = max(vol_max.get(v, 0), p)
                ordered.append((v, p, data))
    out = {"pages": index, "max_pages": vol_max, "mtime": _mtime(epub_path), "format": INDEX_FORMAT}
    if book in HADITH_START:
        # ḥadīth number → the pages it occupies (from its first page to the page before the next number)
        rx = HADITH_START[book]
        hadith, current = {}, []
        for v, p, data in sorted(ordered, key=lambda x: (x[0], x[1])):
            key = f"{v}:{p}"
            for n in current:
                if key not in hadith[n] and len(hadith[n]) < 6:
                    hadith[n].append(key)
            for note, t, tag in page_paragraphs(book, data):
                if note or tag != "p":
                    continue
                if book == "K":
                    groups = [nums for _, nums, _ in report_markers(book, t)]
                else:
                    hm = rx.match(t)
                    if hm and _TASHKIL.sub("", t[hm.end():]).lstrip(" -–").startswith(("باب", "كتاب")):
                        hm = None                     # «(٤) باب …» numbers a chapter, not a report
                    after = _TASHKIL.sub("", t[hm.end():hm.end() + 160]).lstrip(" \t-–ـ\n") if hm else ""
                    groups = [_fix_numbers(book, [int(x) for x in hm.groups() if x], after)] if hm else []
                for nums in filter(None, groups):
                    current = [str(n) for n in nums]
                    for n in current:
                        pages = hadith.setdefault(n, [key])
                        if key not in pages:          # a sub-report of the same number further on (Muslim)
                            pages.append(key)
        out["hadith"] = hadith
    return out


def load_or_build_indices(force=False):
    cache = {}
    if os.path.isfile(CACHE_FILE) and not force:
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}
    updated = False
    for code, src in SOURCES.items():
        key, path = src["key"], os.path.join(SOURCES_DIR, src["file"])
        c = cache.get(key, {})
        if not (c.get("mtime") == _mtime(path) and c.get("pages") and c.get("format") == INDEX_FORMAT):
            cache[key] = build_epub_index(path, src["label"], code)
            updated = True
    if updated:
        try:
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cache, f)
        except Exception as e:
            print(f"Warning: could not save index cache: {e}")
    return {code: cache.get(src["key"], {}) for code, src in SOURCES.items()}


def make_corpora(indices):
    corp = {}
    for code, src in SOURCES.items():
        corp[code] = Corpus(code, os.path.join(SOURCES_DIR, src["file"]), indices.get(code, {}))
        HADITH_INDEX[code] = corp[code].hadith
    return corp


class Corpus:
    """Lazy page reader for one EPUB. Splits each page into matn and taḥqīq (hamesh)."""

    def __init__(self, book, epub_path, index):
        self.book = book
        self.path = epub_path
        self.pages = index.get("pages", {})
        self.hadith = index.get("hadith", {})
        self._zip = None
        self._raw = {}
        self._norm = {}

    def has(self, vol, page):
        return f"{vol}:{page}" in self.pages

    def paragraphs(self, vol, page):
        """[(is editors' note, text)] of a printed page, in reading order, or None."""
        fnames = self.pages.get(f"{vol}:{page}")
        if not fnames:
            return None
        if isinstance(fnames, str):
            fnames = [fnames]
        if self._zip is None:
            self._zip = zipfile.ZipFile(self.path)
        out = []
        for f in fnames:
            out += page_paragraphs(self.book, self._zip.read(f).decode("utf-8", errors="ignore"))
        return out

    def raw(self, vol, page):
        """(matn, tahqiq) as readable text, or None."""
        key = f"{vol}:{page}"
        if key not in self._raw:
            paras = self.paragraphs(vol, page)
            self._raw[key] = None if paras is None else (
                "\n".join(t for note, t, _ in paras if not note), "\n".join(t for note, t, _ in paras if note))
        return self._raw[key]

    def report(self, number):
        """One ḥadīth: (page keys, its text or None, the editor's notes printed with it, the number it
        continues if it starts inside another report's paragraph)."""
        keys = self.hadith.get(str(number)) or []
        lines = []
        for k in keys:
            for note, t, _ in self.paragraphs(*map(int, k.split(":"))) or []:
                lines += [(_NOTE_MARK if note else "") + x for x in t.split("\n")]
        text = "\n".join(lines)
        rep_ = extract_report(self.book, number, text)
        if rep_ is None:
            return keys, None, "", None
        body = [l for l in rep_.split("\n") if not l.startswith(_NOTE_MARK)]
        notes = [l[1:] for l in rep_.split("\n") if l.startswith(_NOTE_MARK)]
        return keys, "\n".join(body).strip(), "\n".join(notes), report_continues(self.book, number, text)

    def norm(self, vol, page):
        """(matn, tahqiq) normalised for skeleton matching, plus number sets."""
        key = f"{vol}:{page}"
        if key not in self._norm:
            r = self.raw(vol, page)
            if r is None:
                self._norm[key] = None
            else:
                self._norm[key] = {
                    "matn": ar_skeleton(r[0]), "tahqiq": ar_skeleton(r[1]),
                    "matn_words": ar_words(r[0]), "tahqiq_words": ar_words(r[1]),
                    "nums": arabic_numbers(r[0] + "\n" + r[1]),
                    "quotable": quote_letters(r[0] + "\n" + r[1]),
                }
        return self._norm[key]


# ════════════════════════════════════════════════════════════════════════════
#  Arabic normalisation, numbers, transliteration → skeleton
# ════════════════════════════════════════════════════════════════════════════

_TASHKIL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def ar_norm_word(s):
    s = _TASHKIL.sub("", s)
    s = re.sub("[أإآٱ]", "ا", s)
    s = s.replace("ؤ", "و").replace("ئ", "ي").replace("ء", "").replace("ى", "ي").replace("ة", "ه")
    return s


def ar_skeleton(text):
    """Arabic letters only, no spaces, doubled letters collapsed."""
    s = ar_norm_word(text)
    s = re.sub(r"[^ء-ي]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)


# Formulas of blessing, which a quotation may carry or drop as the edition does or not.
_HONORIFICS = re.compile(
    r"صلي الله (?:تعالي )?عليه(?: و ?اله)?(?: وصحبه)? ?وسلم|رضي الله (?:تعالي )?عن(?:هما|هم|هن|ها|ه)|"
    r"عليه(?:ما)? (?:الصلاه و)?السلام|رحمه الله(?: تعالي)?")


def quote_letters(text):
    """Letters of a text for matching a quotation: vocalisation, punctuation, digits, spacing and honorific
    formulas apart. Doubled letters are kept (لله is not له)."""
    words = " ".join(re.findall(r"[ء-ي]+", ar_norm_word(text)))
    return _HONORIFICS.sub("", words).replace(" ", "")


def _in_order(parts, hay):
    pos = 0
    for q in parts:
        pos = hay.find(q, pos)
        if pos < 0:
            return False
        pos += len(q)
    return True


def ar_words(text):
    return [re.sub(r"(.)\1+", r"\1", w) for w in re.findall(r"[ء-ي]+", ar_norm_word(text))]


_AR_NUM = {}
for _v, _ws in {
    1: "واحد واحده احد احدي حادي اول اولي", 2: "اثنان اثنين اثنا اثني اثنتان اثنتين اثنتا اثنتي ثاني ثانيه",
    3: "ثلاث ثلاثه ثالث ثالثه ثلث", 4: "اربع اربعه رابع رابعه", 5: "خمس خمسه خامس خامسه",   # ثلث = "a third"
    6: "ست سته سادس سادسه", 7: "سبع سبعه سابع سابعه", 8: "ثمان ثماني ثمانيه ثامن ثامنه",
    9: "تسع تسعه تاسع تاسعه", 10: "عشر عشره عاشر عاشره",
    20: "عشرون عشرين", 30: "ثلاثون ثلاثين", 40: "اربعون اربعين", 50: "خمسون خمسين",
    60: "ستون ستين", 70: "سبعون سبعين", 80: "ثمانون ثمانين", 90: "تسعون تسعين",
    100: "مايه ميه", 200: "مايتان مايتين مايتي مايتا ميتان ميتين",
    300: "ثلاثمايه ثلثمايه", 400: "اربعمايه", 500: "خمسمايه", 600: "ستمايه", 700: "سبعمايه",
    800: "ثمانمايه ثمانيمايه", 900: "تسعمايه", 1000: "الف الفا الاف الوف", 2000: "الفان الفين الفي",
}.items():
    for _w in _ws.split():
        _AR_NUM[_w] = _v
# The accusative «ثلاثا»، «أربعا»، «ثانيا»: the same number with an alif. (Not «أحدا», which is "anyone".)
for _w in "ثلاث اربع خمس ست سبع تسع عشر ثلث ثاني ثالث رابع خامس سادس سابع ثامن تاسع عاشر".split():
    _AR_NUM[_w + "ا"] = _AR_NUM[_w]
_AR_NUM["ثمانيا"] = 8
_AR_NUM["واحدا"] = 1
_AR_PREFIXES = ("وال", "بال", "فال", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def _ar_num_value(w):
    if w in _AR_NUM:
        return _AR_NUM[w]
    for p in _AR_PREFIXES:
        if w.startswith(p) and w[len(p):] in _AR_NUM:
            return _AR_NUM[w[len(p):]]
    return None


# Numbers that are not part of the text: footnote marks [(١)], page breaks ⦗٥٤⦘, report numbers.
_MARKS_NOT_NUMBERS = re.compile(
    r"\[?\(\s*\^?[0-9]{1,4}(?:\s*/\s*[0-9]+)?\s*\)\]?|⦗\s*[0-9]+\s*⦘|(?m:^\s*[0-9]+(?:\s*م)?\s*-(?:\s*م\s*-?)?)")


def arabic_numbers(text):
    """Every number expressible from the page: digits, number words, and compounds. Words join into one
    number only as Arabic builds it (اثنا عشر، أربع وخمسين، ألف وأربعمائة، ستون وثلاثمائة), so a list stays a list."""
    out = set()
    t = _MARKS_NOT_NUMBERS.sub(" ", text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
    for d in re.findall(r"\d+", t):
        out.add(int(d))
    words = re.findall(r"[ء-ي]+", ar_norm_word(t))
    total = hundred = small = 0
    last = None                                   # what the number so far ends in
    for w in words:
        waw = w.startswith("و") and len(w) > 2 and _ar_num_value(w[1:]) is not None
        v = _ar_num_value(w[1:] if waw else w)
        if v is None:
            total = hundred = small = 0
            last = None
            continue
        out.add(v)
        after_big = waw and last in ("hundred", "thousand")
        if v >= 1000:
            if waw and last in ("unit", "teen", "tens", "hundred") and not total:
                total = v                             # smallest first: خمس وعشرون وألف
            else:
                total += max(hundred + small, 1) * 1000 if v == 1000 else v
                hundred = small = 0
            last = "thousand"
        elif v == 100 and last in ("unit", "teen") and not waw:
            hundred, small, last = small * 100, 0, "hundred"            # ثلاث مائة، أربع عشرة مائة
        else:
            if v >= 100:
                # after a thousand, or smallest first: ستون وثلاثمائة، خمس وعشرون ومائة
                joins, kind = last is None or (waw and last != "hundred" and not hundred), "hundred"
            elif v == 10:
                joins = last is None or after_big or (last == "unit" and not waw)      # اثنا عشر
                kind = "teen"
            elif v >= 20:
                joins, kind = last is None or after_big or (last == "unit" and waw), "tens"
            else:
                joins, kind = last is None or after_big or (last == "tens" and waw), "unit"
            if not joins:
                total = hundred = small = 0
            if kind == "hundred":
                hundred = v
            else:
                small += v
            last = kind
        out.add(total + hundred + small)
    return out


_EN_NUM = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
_EN_NUM.update({"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
                "seventy": 70, "eighty": 80, "ninety": 90})
_EN_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
           "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12}

_STRIP_FOR_NUMBERS = [
    re.compile(r"\d+\s*:\s*\d+(?:\s*[–-]\s*\d+)?"),                     # Qurʾān / vol:page refs
    re.compile(r"\b(?:no|n|entry|vol|vols|pp?|āyah|ayah|āyāt|verses?)\.?\s*\d+(?:\s*[–-]\s*\d+)?", re.I),
    re.compile(r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|"
               r"November|December)\b"),                                # Gregorian day-month: exempt
    re.compile(r"[~c.]*\d{3,4}\s*(?:–\s*\d{3,4}\s*)?(?:CE|BCE|AD)\b"),   # Gregorian: exempt
    re.compile(r"\b\d{3,4}/\d{3,4}\b"),                                 # 1414/1993
    re.compile(r"\[\[[^\]]*\]\]"),
]


def english_numbers(text):
    """Numbers asserted in an English claim (value 1 is ignored: too common to be informative)."""
    t = text
    for rx in _STRIP_FOR_NUMBERS:
        t = rx.sub(" ", t)
    t = re.sub(r"(?m)^[\s>*\-]*\d+\.\s", " ", t)          # list numbering
    found = set()
    for m in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d+)(?:st|nd|rd|th)?\b", t):
        found.add(int(m.group(1).replace(",", "")))
    toks = re.findall(r"[a-z]+|[^\sa-z]", t.lower().replace("-", " "))   # punctuation breaks a number
    total = cur = 0
    in_seq = False
    for w in toks + ["."]:
        if w in _EN_NUM:
            cur += _EN_NUM[w]; in_seq = True
        elif w in _EN_ORD:
            found.add(_EN_ORD[w])
        elif w == "hundred" and in_seq:
            cur = (cur or 1) * 100
        elif w == "thousand" and in_seq:
            total += (cur or 1) * 1000; cur = 0
        elif w == "and" and in_seq and cur % 100 == 0 and cur:
            continue                                     # "two hundred and five"
        else:
            # "two" is left out: Arabic says it with the dual noun (ركعتين), which carries no number word
            if in_seq and total + cur != 2:
                found.add(total + cur)
            total = cur = 0; in_seq = False
    found.discard(0); found.discard(1)
    return found


# — transliteration —

_DIACRITICS = set("āīūḥṣḍṭẓĀĪŪḤṢḌṬẒʿʾʻ")
_AYN = "ʿʻ‘"
_HAMZA = "ʾ’'"
_LETTERS = {
    "th": "ث", "kh": "خ", "dh": "ذ", "sh": "ش", "gh": "غ",
    "b": "ب", "t": "ت", "j": "ج", "ḥ": "ح", "d": "د", "r": "ر", "z": "ز", "s": "س", "ṣ": "ص",
    "ḍ": "ض", "ṭ": "ط", "ẓ": "ظ", "f": "ف", "q": "ق", "k": "ك", "l": "ل", "m": "م", "n": "ن",
    "h": "ه", "w": "و", "y": "ي", "ī": "ي", "ū": "و", "g": "ج", "v": "ف", "p": "ب", "x": "كس",
}
_SUN_ARTICLE = r"(?:l|t|th|d|dh|r|z|s|sh|ṣ|ḍ|ṭ|ẓ|n)"
EXONYMS = {
    "medina": "مدينه|يثرب", "mecca": "مكه", "syria": "شام", "levant": "شام", "abyssinia": "حبش",
    "abyssinian": "حبش", "yemen": "يمن", "jerusalem": "مقدس|ايليا", "iraq": "عراق", "egypt": "مصر",
    "persia": "فارس|فرس", "persian": "فارس|فرس", "persians": "فارس|فرس", "byzantine": "روم",
    "byzantines": "روم", "roman": "روم", "romans": "روم", "rome": "روم", "heraclius": "هرقل",
    "negus": "نجاشي", "jews": "يهود", "jewish": "يهود", "christian": "نصار|نصران",
    "christians": "نصار|نصران", "magians": "مجوس", "zoroastrian": "مجوس", "ethiopia": "حبش",
    "jordan": "اردن", "antioch": "انطاكي", "constantinople": "قسطنطيني", "damascus": "دمشق",
    "homs": "حمص", "kaaba": "كعبه", "yarmouk": "يرموك", "persians'": "فارس|فرس",
}
# Vocabulary used editorially in English prose; never checked as a claimed source term.
GENERIC = set("""
hudā iṣābah ṣāliḥī ḥajar ṣaḥābah ṣaḥābī ṣaḥābiyyah tamyīz ʿasqalānī qurʾān qurʾānic ṣaḥīḥ ṣaḥīḥayn
rashād sīrah sīrat sūrat sūrah imām bāb kitāb ʿilmiyyah ḥāfiẓ ʿibād muʿawwaḍ mawjūd ʿādil jāhiliyyah
maghāzī ḥadīth aḥādīth nuzūl asbāb faḍāʾil taḥqīq matn ʿalayhi raḍiya salām ṣallā sunnī shāfiʿī
ḥijrī hijrī dīn khilāfah ummah sharīʿah fiqh ʿulamāʾ tafsīr āyah āyāt isnād sanad ghazwah ghazwat
ghazawāt sariyyah sariyyat sarāyā jihād shahīd shuhadāʾ allāh allāh's ﷺ khayr iṣṭilāḥ tanbīh
tanbīhāt muqaddimah sharḥ ʿilm madhhab mujtahid muḥaddith muḥaddithūn amīr khalīfah tarjamah prophet prophet's prophets messenger rasūl rasūlillāh islam islamic muslim muslims quran hijrah hijrī nubuwwah risālah
""".split())
# Epithets that distinguish a title in English but are routinely absent from the page that narrates it.
TOLERATED = set("""
al-kubrā al-ṣughrā al-ʿuẓmā al-ūlā al-thāniyah al-thālithah al-munawwarah al-mukarramah al-nabawī
al-ḥarām al-sharīf al-ṣiddīq al-fārūq al-zahrāʾ al-ṭayyār
""".split())
WEAK = set("""
abū abī abā umm banū banī b. b bint ibn bin dhū dhī dhā dhāt ʿabd al wa fī ilā ʿalā min ʿan yawm
bayʿat jabal wādī biʾr dār ahl ʿām wafd masjid
""".split())
EN_STOP = set("""
the of and to a an in is was that his her he she it you we they with for on by from as at this be are
not who which or o my your our their them him me us i what when if then so but no will shall have has had
""".split())


def translit_regex(word, vocalized=False):
    """IJMES word → regex over the Arabic skeleton (None if too short to be informative). An English
    plural of a transliterated word (rakʿahs, ḥadīths) matches its singular too."""
    bare = word.strip("*_.,;:()\"“”[]!?«»")
    if len(bare) > 4 and re.search(r"[hbdfjklmnqrt]s$", bare) and any(c in _DIACRITICS for c in bare):
        one = _translit_one(bare[:-1], vocalized)
        if one is None:
            return None
        whole = _translit_one(word, vocalized)
        return f"(?:{whole}|{one})" if whole else one
    return _translit_one(word, vocalized)


def _translit_one(word, vocalized):
    w = word.lower().strip("*_.,;:()\"“”[]!?«»")
    w = re.sub(r"(?:'|’)s$", "", w)
    if not w or w in GENERIC:
        return None
    if w in EXONYMS:
        return "(?:" + EXONYMS[w] + ")"
    if w in ("b.", "ibn", "bin", "b"):
        return "ا?بن"
    pre = ""
    m = re.match(r"^wa" + _SUN_ARTICLE + r"-", w)
    if m:
        pre, w = "و(?:ال)?", w[m.end():]
    else:
        m = re.match(r"^(?:a|e)" + _SUN_ARTICLE + r"-", w)
        if m:
            pre, w = "(?:ال)?", w[m.end():]
        else:
            m = re.match(r"^(bi|li|wa|fa|bil|lil)-", w)
            if m:
                pre = {"bi": "ب", "li": "ل", "wa": "و", "fa": "ف", "bil": "بال", "lil": "ل"}[m.group(1)]
                w = w[m.end():]
    if w in GENERIC:
        return None
    w = w.replace("-", "")
    if vocalized:                                  # i‘rāb endings in a transliterated Arabic phrase
        w = re.sub(r"(?<=[^aiuāīū])an$", "ā", w)
        w = re.sub(r"(?<=[^aiuāīū])[ui]n$", "", w)
    w = re.sub(r"^miʾat", "māʾt", w)               # مائة / مائتي: orthographic alif
    plural = bool(re.search(r"(?<=[^aiuāīū])(?:ūn|īn)$", w)) and len(w) > 5
    if plural:                                     # sound plural: -ūn / -īn by case
        w = w[:-2]
    suffix = ""
    m = re.search(r"[aiu]?llāh$", w)
    if m:
        w, suffix = w[:m.start()], "اله"
        if not w:
            return pre + suffix
    units = []          # list of (literal_letter or None, regex)
    i, start = 0, True
    while i < len(w):
        two = w[i:i + 2]
        ch = w[i]
        last = i == len(w) - 1
        if two in _LETTERS and len(two) == 2:
            units.append((_LETTERS[two], _LETTERS[two])); i += 2; start = False; continue
        if ch in _AYN:
            units.append(("ع", "ع"))
        elif ch in _HAMZA:
            units.append((None, "[اوي]?"))      # hamza seat: أ / ؤ / ئ normalise to ا / و / ي
        elif ch == "ā":
            # «يحيى»: ي ي collapse in the skeleton, so the final letter may be gone
            after_y = bool(units) and units[-1][0] == "ي"
            units.append((None, "ا" if start else ("[اي]" + ("?" if after_y else "") if last else "ا?")))
        elif ch in "aiueo":
            if start:
                units.append(("ا", "ا"))
            elif last and ch == "a":
                units.append((None, "[اه]?"))
        elif ch == "t" and last:
            units.append((None, "[ته]"))
        elif ch in _LETTERS:
            units.append((_LETTERS[ch], _LETTERS[ch]))
        else:
            return None
        start = False
        i += 1
    rx, prev, core = [], None, 0
    for lit, r in units:
        if lit is not None and lit == prev:
            continue
        rx.append(r)
        prev = lit
        if lit is not None or r in ("[ته]",):
            core += 1
    core += 2 if suffix else 0
    if plural:
        rx.append("[وي]ن")
    if core < 2 or (core == 2 and len(rx) < 3):
        return None
    return pre + "".join(rx) + suffix


def is_arabicish(tok, name_words):
    low = tok.lower().strip("*_.,;:()\"“”[]!?")
    if any(c in _DIACRITICS for c in tok):
        return True
    if re.match(r"^(?:wa)?(?:a|e)" + _SUN_ARTICLE + r"-\w", low):
        return True
    if low in EXONYMS:
        return True
    return tok[:1].isupper() and low in name_words


# ════════════════════════════════════════════════════════════════════════════
#  Citation parsing
# ════════════════════════════════════════════════════════════════════════════

ANCHOR_RE = re.compile(r"Subul al-Hud[āa]|al-I[ṣs][āa]bah|al-Bid[āa]yah|Ṣaḥīḥ al-Bukhārī|Ṣaḥīḥ Muslim|\(vol\.", re.I)
OTHER_WORK_RE = re.compile(
    r"Qurʾān|Qur'an|\bQ\.\s*\d|Sūra[th]?\b|Ṣaḥīḥ(?! al-Bukhārī| Muslim)|Sunan|Musnad|Tārīkh|Ṭabaqāt|Ibn Hishām|Rawḍ al-Unuf|"
    r"Dalāʾil|Mustadrak|Muwaṭṭaʾ|Jāmiʿ|Fatḥ al-Bārī|Usd al-Ghābah|Istīʿāb|ʿUyūn al-Athar|Maghāzī|"
    r"Zād al-Maʿād|Sharḥ|Muṣannaf|Tafsīr")
_T_VP = re.compile(r"(\d+)\s*:\s*(\d+)(?:\s*[–-]\s*(\d+))?")
_T_VOL = re.compile(r"\bvol(?:ume)?s?\.?\s*(\d+)\b", re.I)
_T_PP = re.compile(r"\bpp?\.\s*((?:\d+(?:\s*[–-]\s*\d+)?)(?:\s*,\s*\d+(?:\s*[–-]\s*\d+)?(?!\s*:))*)", re.I)
_T_NO = re.compile(r"\b(?:entr(?:y|ies)\s*(?:nos?\.?)?|nos?\.?)\s*(\d+)(?:\s*(?:,|and|&)\s*\d+(?!\s*:))*", re.I)
_T_NOTE = re.compile(r"\bn\.\s*(\d+)|taḥqīq", re.I)
_T_HADITH = re.compile(r"[\s*,:]*(?:ḥadīth\s+)?(?:nos?\.?\s*)?(\d+(?:\s*(?:,|and|&)\s*\d+)*)", re.I)
_T_CONT = re.compile(r",\s*(\d+)(?:\s*[–-]\s*(\d+))?(?=\s*(?:[,;)\]|.\"]|$|\(|n\.|\*))")


HADITH_INDEX = {}   # book → {ḥadīth number: [vol:page, …]}; filled when the corpora are loaded


class Citation:
    __slots__ = ("book", "refs", "start", "end", "tahqiq", "entries", "text", "numbers")

    def __init__(self, book, start):
        self.book, self.start = book, start
        self.refs = []          # (vol, first, last)
        self.tahqiq = False
        self.entries = []
        self.numbers = []       # ḥadīth numbers, for the Ṣaḥīḥayn
        self.end = start
        self.text = ""

    def pages(self):
        if self.numbers:
            out = []
            for n in self.numbers:
                for key in HADITH_INDEX.get(self.book, {}).get(str(n), []):
                    v, p = key.split(":")
                    out.append((int(v), int(p)))
            return out
        out = []
        for v, a, b in self.refs:
            if b - a <= BROAD_RANGE:
                out.extend((v, p) for p in range(a, b + 1))
        return out

    def broad(self):
        return any(b - a > BROAD_RANGE for _, a, b in self.refs)

    def label(self):
        if self.numbers:
            return (f"{BOOK_LABEL[self.book]} no. " + ", ".join(map(str, self.numbers))
                    + (" (taḥqīq)" if self.tahqiq else ""))
        parts = []
        for v, a, b in self.refs:
            parts.append(f"{v}:{a}" + (f"–{b}" if b != a else ""))
        return f"{BOOK_LABEL[self.book]} " + ", ".join(parts) + (" (taḥqīq)" if self.tahqiq else "")


def parse_citations(line):
    """All canonical citations in one line, in order, with their character spans."""
    cites = []
    anchors = []
    for a in ANCHOR_RE.finditer(line):
        # "(vol." directly after a named book belongs to that book, not to the bare Subul shorthand
        if a.group(0).lower().startswith("(vol") and anchors:
            gap = line[anchors[-1].end():a.start()]
            if len(gap) < 80 and "(" not in gap and ")" not in gap:
                continue
        anchors.append(a)
    for k, a in enumerate(anchors):
        s = a.group(0).lower()
        book = ("S" if (s.startswith("subul") or s.startswith("(vol")) else "I" if "bah" in s and "id" not in s[:6]
                else "B" if "bid" in s else "K" if "bukh" in s else "M")
        start = a.start()
        if s.startswith("(vol"):
            tail_start = a.start() + 1
        else:
            tail_start = a.end()
            # extend the span back over "(*", "[[", "*" so the claim text stays clean
            j = start
            while j > 0 and line[j - 1] in "*[ (":
                j -= 1
                if line[j] == "(":
                    break
            start = j
        limit = anchors[k + 1].start() if k + 1 < len(anchors) else len(line)
        limit = min(limit, tail_start + 700)   # long enough for an expanded footnote
        # tail stops at an unbalanced ")", a quote, a table pipe, or another work
        depth, end = 0, limit
        for i in range(tail_start, limit):
            c = line[i]
            if c == "(":
                depth += 1
            elif c == ")":
                if depth == 0:
                    end = i
                    break
                depth -= 1
            elif c in "|\"":
                end = i
                break
        tail = line[tail_start:end]
        ow = OTHER_WORK_RE.search(tail)
        if ow:
            tail = tail[:ow.start()]
            end = tail_start + ow.start()
        c = Citation(book, start)
        if SOURCES[book]["kind"] == "hadith":
            hm = _T_HADITH.match(tail)
            if hm:
                c.numbers = [int(x) for x in re.findall(r"\d+", hm.group(1))]
                c.tahqiq = bool(_T_NOTE.search(tail)) and "taḥqīq" in tail
                c.end = end + (1 if end < len(line) and line[end] == ")" and "(" in line[start:tail_start + 1] else 0)
                c.text = line[c.start:c.end]
                cites.append(c)
            continue
        vol = None
        pos, last_was_page = 0, False
        while pos < len(tail):
            for rx, kind in ((_T_VP, "vp"), (_T_VOL, "vol"), (_T_PP, "pp"), (_T_NO, "no"),
                             (_T_NOTE, "note"), (_T_CONT, "cont")):
                m = rx.match(tail, pos)
                if not m:
                    continue
                if kind == "vp":
                    vol = int(m.group(1)); a = int(m.group(2)); b = int(m.group(3) or a)
                    c.refs.append((vol, a, max(a, b))); last_was_page = True
                elif kind == "vol":
                    vol = int(m.group(1)); last_was_page = False
                elif kind == "pp":
                    if vol is None:          # "pp." with no volume known: not resolvable, skip it
                        pos = m.end()
                        break
                    for piece in re.split(r"\s*,\s*", m.group(1)):
                        ab = re.split(r"\s*[–-]\s*", piece)
                        a = int(ab[0]); b = int(ab[-1])
                        c.refs.append((vol, a, max(a, b)))
                    last_was_page = True
                elif kind == "no":
                    c.entries.append(int(m.group(1))); last_was_page = False
                elif kind == "note":
                    c.tahqiq = True
                elif kind == "cont":
                    if not (last_was_page and vol is not None):
                        pos += 1             # a bare ", N" not following a page: not a citation
                        break
                    a = int(m.group(1)); b = int(m.group(2) or a)
                    c.refs.append((vol, a, max(a, b)))
                pos = m.end()
                break
            else:
                pos += 1
                continue
        if c.refs or c.entries:
            # include a closing ")" in the span if the citation opened one
            c.end = end + (1 if end < len(line) and line[end] == ")" and "(" in line[start:tail_start + 1] else 0)
            c.text = line[c.start:c.end]
            cites.append(c)
    return cites


# ════════════════════════════════════════════════════════════════════════════
#  Notes
# ════════════════════════════════════════════════════════════════════════════

def parse_frontmatter(content):
    fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    if not fm_match:
        return None, content
    data, cur = {}, None
    for line in fm_match.group(1).splitlines():
        lm = re.match(r"^\s*-\s+(.+)$", line)
        if lm and cur:
            data.setdefault(cur, []).append(lm.group(1).strip().strip("\"'"))
            continue
        kv = re.match(r"^([a-zA-Z0-9_]+):\s*(.*)$", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip()
            if not val:
                cur = key; data[key] = []
            else:
                cur = None
                if val.startswith("[") and val.endswith("]"):
                    data[key] = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
                else:
                    data[key] = val.strip("\"'")
        else:
            cur = None
    return data, content[fm_match.end():]


def load_notes():
    notes, aliases = {}, {}
    for fpath in sorted(glob.glob(os.path.join(VAULT_DIR, "*.md"))):
        if os.path.basename(fpath) in NON_NOTES:
            continue
        b = os.path.splitext(os.path.basename(fpath))[0]
        with open(fpath, encoding="utf-8") as f:
            raw = f.read()
        fm, body = parse_frontmatter(raw)
        notes[b] = {"path": fpath, "fm": fm or {}, "body": body, "raw": raw}
        aliases[b] = b
        al = (fm or {}).get("aliases", [])
        for a in (al if isinstance(al, list) else [al]):
            if a:
                aliases[a.strip()] = b
    return notes, aliases


# ── names, slugs and alias collisions (shared with site_search.py) ─────────────────────────────

def slugify(name):
    """The URL slug Quartz gives a title or an alias — a Python copy of slugifyPath/slugifyAlias
    in patch-quartz.mjs. Keep the two in step."""
    import unicodedata
    s = unicodedata.normalize("NFD", name)
    s = re.sub(r"[\u0300-\u036f]", "", s)
    s = re.sub(r"[ʿʻʾʽ`\u02BF\u02BE\u2018\u2019]", "", s)
    s = re.sub(r"[\u0600-\u06FF]", "", s)
    parts = []
    for seg in s.split("/"):
        seg = re.sub(r"\s+", "-", seg).replace("&", "-and-").replace("%", "-percent")
        seg = re.sub(r'[?#<>:"|*]', "", seg)
        parts.append(seg.lower())
    return re.sub(r"/$", "", "/".join(parts))


def load_search_config():
    """site_search.json: {"extra": {note: [names]}, "primary": {name: note}, "ambiguous": [names],
    "expect": {query: note}}. A missing file is an empty configuration."""
    cfg = {"extra": {}, "primary": {}, "ambiguous": [], "expect": {}}
    if os.path.exists(SEARCH_CFG):
        with open(SEARCH_CFG, encoding="utf-8") as f:
            cfg.update({k: v for k, v in json.load(f).items() if k in cfg})
    return cfg


def note_aliases(note):
    al = note["fm"].get("aliases", [])
    return [a.strip() for a in (al if isinstance(al, list) else [al]) if a and a.strip()]


def name_claims(notes, cfg):
    """slug → {note: the name as written}, for every alias and every extra search name. A slug with
    no Latin letter or digit (an Arabic-script alias) makes no usable URL and is left out."""
    claims = defaultdict(dict)
    for b, n in notes.items():
        for name in note_aliases(n) + list(cfg["extra"].get(b, [])):
            sl = slugify(name)
            if re.search(r"[a-z0-9]", sl) and "/" not in sl and sl != slugify(b):
                claims[sl].setdefault(b, name)
    return claims


def alias_report(notes, cfg):
    """(collisions, errors). A collision is a name claimed by several notes, or by a note other than
    the one whose title it is, that site_search.json does not settle. Errors are mistakes in
    site_search.json itself (a note that does not exist, a ruling that names a non-claimant)."""
    title_slug = {slugify(b): b for b in notes}
    claims = name_claims(notes, cfg)
    primary = {slugify(k): v for k, v in cfg["primary"].items()}
    ambiguous = {slugify(k) for k in cfg["ambiguous"]}
    collisions, errors = [], []
    for sl, owners in sorted(claims.items()):
        if sl in title_slug:
            collisions.append((sl, f"is the title of [[{title_slug[sl]}]] but also a name of "
                               + ", ".join(f"[[{o}]]" for o in owners)))
        elif len(owners) > 1 and sl not in ambiguous and primary.get(sl) not in owners:
            collisions.append((sl, f"“{next(iter(owners.values()))}” is claimed by "
                               + ", ".join(f"[[{o}]]" for o in sorted(owners))))
    for key in ("extra",):
        for b in cfg[key]:
            if b not in notes:
                errors.append(f'"{key}" names a note that does not exist: {b!r}')
    for name, b in cfg["primary"].items():
        if b not in notes:
            errors.append(f'"primary" sends {name!r} to a note that does not exist: {b!r}')
        elif b not in claims.get(slugify(name), {}):
            errors.append(f'"primary" sends {name!r} to [[{b}]], which has no such alias or extra name')
    for q, b in cfg["expect"].items():
        if b not in notes:
            errors.append(f'"expect" maps {q!r} to a note that does not exist: {b!r}')
    return collisions, errors


def build_name_words(notes, aliases):
    """Capitalised words from titles/aliases that never occur lower-case in prose: proper names."""
    lower_seen = set()
    for n in notes.values():
        lower_seen.update(re.findall(r"\b[a-z][a-zāīūḥṣḍṭẓ]+\b", n["body"]))
    words = set()
    for name in aliases:
        if any(w.lower() in EN_STOP for w in re.findall(r"[A-Za-z]+", name)):
            continue                              # an English alias ("The Cow", "Battle of Badr")
        for t in re.findall(r"[A-Za-zĀ-ſḀ-ỿʿʾʻ’'.\-]+", name):
            low = t.lower().strip(".")
            if t[:1].isupper() and low not in lower_seen and low not in EN_STOP and len(low) > 2:
                words.add(low)
    return words


_PROPHET = re.compile(r"\[\[Muḥammad b\. ʻAbdullah(?:\|[^\]]*)?\]\]|Muḥammad b\. ʿAbdull[āa]h(?= ﷺ)")
# Another work given with its own page or number in a footnote that is not the editors' apparatus.
_DIRECT = re.compile(r"\d+\s*:\s*\d+|\bno\.\s*\d")


def footnote_findings(bname, raw):
    """Finding('other-work') for a definition that cites a book outside the five by page or number."""
    out = []
    for i, line in enumerate(raw.split("\n"), 1):
        m = FOOTDEF_RE.match(line)
        if not m or "taḥqīq" in m.group(2) or _citations_only(m.group(2)) == m.group(2):
            continue                                  # (a definition kept whole is checked in the line itself)
        d = m.group(2)
        if re.search(r"apud|as cited|cited (?:by|in)|quoted|via|transmitted", d, re.I):
            continue
        for om in OTHER_WORK_RE.finditer(d):
            if om.group(0).startswith(("Qur", "Q.", "Sūra", "Ṣaḥīḥ")):
                continue
            if _DIRECT.match(d[om.end():].lstrip("*, ")):
                out.append(Finding(bname, i, "other-work", f"{om.group(0)} cited by its own page in a footnote", d))
                break
    return out


def plain(text):
    """Strip markdown, keep wikilink display text."""
    t = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\$\$.*?\$\$", " ", t)
    return t


# ════════════════════════════════════════════════════════════════════════════
#  Content triage
# ════════════════════════════════════════════════════════════════════════════

class Finding:
    __slots__ = ("note", "line", "kind", "detail", "claim", "cites", "hint")

    def __init__(self, note, line, kind, detail, claim="", cites="", hint=""):
        self.note, self.line, self.kind, self.detail = note, line, kind, detail
        self.claim, self.cites, self.hint = claim, cites, hint

    def fmt(self):
        s = f"  L{self.line:<4} [{self.kind}] {self.detail}"
        if self.cites:
            s += f"  ← {self.cites}"
        if self.hint:
            s += f"  ({self.hint})"
        if self.claim:
            c = re.sub(r"\s+", " ", self.claim).strip()
            s += f"\n          “{c[:160]}{'…' if len(c) > 160 else ''}”"
        return s


def _term_phrases(text, name_words):
    """Runs of transliterated words; italic Arabic phrases separately."""
    phrases = []
    for m in re.finditer(r"(?<![*\w])\*([^*\n]{2,80})\*(?!\*)", text):
        inner = m.group(1)
        words = re.findall(r"[\w’'ʿʾʻ.\-]+", inner)
        if len(words) == 1 and not words[0][:1].isupper():
            continue                      # a one-word Arabic gloss of an English term: not a source claim
        def arabic_word(w):
            lw = w.lower()
            return (any(c in _DIACRITICS for c in w) or re.match(r"^(?:wa|bi|li|fa)?-?a?l?-", lw)
                    or (len(lw) <= 5 and lw.isalpha() and lw not in EN_STOP))
        if (any(c in _DIACRITICS for c in inner) and not any(w.lower() in EN_STOP for w in words)
                and all(arabic_word(w) for w in words)):
            phrases.append(("italic", words))
    t = re.sub(r"(?<![*\w])\*([^*\n]{2,80})\*(?!\*)", " ", text)
    t = re.sub(r"[*_]", "", plain(t))
    run = []
    for tok in re.findall(r"[A-Za-zĀ-ſḀ-ỿʿʾʻ’'.\-]+|[^\sA-Za-zĀ-ſḀ-ỿʿʾʻ’'.\-]+", t):
        low = tok.lower().strip(".,;:")
        if is_arabicish(tok, name_words) or (run and low in WEAK):
            run.append(tok)
        elif tok.strip() == "":
            continue
        else:
            if run:
                phrases.append(("name", run))
            run = []
    if run:
        phrases.append(("name", run))
    return phrases


class Auditor:
    def __init__(self, indices, notes, aliases):
        self.corp = make_corpora(indices)
        self.notes = notes
        self.name_words = build_name_words(notes, aliases)
        self._rx_cache = {}

    def _rx(self, word, vocalized=False):
        key = (word, vocalized)
        if key not in self._rx_cache:
            r = translit_regex(word, vocalized)
            self._rx_cache[key] = re.compile(r) if r else None
        return self._rx_cache[key]

    def _pool(self, cites):
        pool = []
        for c in cites:
            for v, p in c.pages():
                n = self.corp[c.book].norm(v, p)
                if n:
                    pool.append((c.book, v, p, n))
        return pool

    def _near(self, cites, test):
        """Look a few pages either side of each citation, nearest first, for something test() accepts."""
        for d in range(1, NEAR + 1):
            for c in cites:
                for v, a, b in c.refs:
                    if b - a > BROAD_RANGE:
                        continue
                    for p in (a - d, b + d):
                        n = self.corp[c.book].norm(v, p)
                        if n and test(n):
                            return f"found at {BOOK_LABEL[c.book]} {v}:{p}"
        return ""

    def check_claim(self, note, lineno, claim, cites, out):
        pool = self._pool(cites)
        if not pool:
            return
        label = "; ".join(c.label() for c in cites)
        tahqiq_cited = any(c.tahqiq for c in cites)
        for c in cites:
            if c.book == "B" and any((v, a) < BIDAYAH_FROM for v, a, _ in c.refs):
                out.append(Finding(note, lineno, "scope", "al-Bidāyah cited for the period before the Prophet's ﷺ "
                                   "death; use Subul al-Hudā, al-Iṣābah or the Ṣaḥīḥayn there", claim, label))
        # numbers
        page_nums = set().union(*(n["nums"] for *_, n in pool))
        for num in sorted(english_numbers(plain(claim))):
            if num not in page_nums:
                hint = self._near(cites, lambda n, num=num: num in n["nums"])
                out.append(Finding(note, lineno, "number", str(num), claim, label, hint))
        # transliterated terms
        reported = set()
        for kind, words in _term_phrases(_PROPHET.sub("the Prophet", claim), self.name_words):
            checks = []
            for w in words:
                low = w.lower().strip(".,;:")
                if low in WEAK or low in TOLERATED:
                    continue
                rx = self._rx(w, vocalized=(kind == "italic"))
                if rx:
                    checks.append((w, rx))
            if not checks:
                continue
            missing, only_tahqiq = [], []
            for w, rx in checks:
                in_matn = any(rx.search(n["matn"]) for *_, n in pool)
                in_tq = any(rx.search(n["tahqiq"]) for *_, n in pool)
                if not in_matn and not in_tq:
                    missing.append((w, rx))
                elif not in_matn and in_tq and not tahqiq_cited:
                    only_tahqiq.append(w)
            phrase = " ".join(words)
            missing = [(w, rx) for w, rx in missing if w.lower() not in reported]
            # "X b. Y": the page often gives only the ism. Stay strict for nasab chains (2+ b./bint),
            # otherwise accept the name when its first distinctive word is on the page.
            links = sum(1 for w in words if w.lower().strip(".") in ("b", "bint", "ibn"))
            if kind == "name" and links < 2 and len(checks) > 1 and missing and checks[0] not in missing:
                missing = []
            if missing:
                reported.update(w.lower() for w, _ in missing)
                hint = self._near(cites, lambda n, ms=missing: all(rx.search(n["matn"] + n["tahqiq"]) for _, rx in ms))
                miss = ", ".join(w for w, _ in missing)
                detail = f"{phrase}" if len(checks) == 1 else f"{phrase}  [missing: {miss}]"
                out.append(Finding(note, lineno, "term" if kind == "name" else "phrase", detail, claim, label, hint))
            elif only_tahqiq and len(only_tahqiq) == len(checks):
                out.append(Finding(note, lineno, "apparatus", phrase, claim, label,
                                   "occurs only in the editors' footnotes; cite as n. X (taḥqīq)"))

    def _streams(self, pool):
        """The cited text as unbroken runs: matn and taḥqīq apart, consecutive pages of a book joined."""
        runs, prev = [], None
        for book, v, p in sorted({(b, v, p) for b, v, p, _ in pool}):
            r = self.corp[book].raw(v, p)
            if prev != (book, v, p - 1):
                runs.append(([], []))
            runs[-1][0].append(r[0])
            runs[-1][1].append(r[1])
            prev = (book, v, p)
        return [s for run in runs for s in (quote_letters("\n".join(run[0])), quote_letters("\n".join(run[1]))) if s]

    def check_quote(self, note, lineno, quote, cites, out):
        """Every part of a «…» quotation (split at …) must stand unbroken, and in order, in one run of
        the cited text."""
        pool = self._pool(cites)
        if not pool:
            return
        parts = [(seg.strip(), quote_letters(seg)) for seg in re.split(r"…|\.{2,}", quote)]
        parts = [(seg, q) for seg, q in parts if q]
        if sum(len(q) for _, q in parts) < 8:
            return
        streams = self._streams(pool)
        if any(_in_order([q for _, q in parts], hay) for hay in streams):
            return
        missing = next(((seg, q) for seg, q in parts if not any(q in hay for hay in streams)), None)
        if missing:
            detail = f"not on the cited pages: «{missing[0][:70]}»"
            hint = self._near(cites, lambda n, q=missing[1]: q in n["quotable"])
        else:
            detail = f"its parts are on the cited pages, but not together in this order: «{quote.strip()[:70]}»"
            hint = ""
        out.append(Finding(note, lineno, "quote", detail, "", "; ".join(c.label() for c in cites), hint))

    def audit_note(self, bname):
        note = self.notes[bname]
        out = []
        lines = expand_footnotes(note["raw"])
        in_fm = lines[0].strip() == "---"
        in_refs = False
        pending_quotes = []          # (lineno, quote) waiting for a citation on a following line
        for i, line in enumerate(lines, 1):
            if i > 1 and in_fm and line.strip() == "---":
                in_fm = False
                continue
            if in_fm and not ANCHOR_RE.search(line):
                continue
            if in_fm and re.match(r"^\s*primary_source:", line):
                continue
            if re.match(r"^#{1,6}\s", line):
                in_refs = bool(re.search(r"references|bibliograph|sources", line, re.I))
                pending_quotes = []
                continue
            stripped = line.strip()
            if not stripped:
                pending_quotes = []
                continue
            cites = parse_citations(line)
            # other works cited as sources
            if in_refs:
                if (stripped[:1].isdigit() or stripped.startswith(("-", "*"))) and not ANCHOR_RE.search(line):
                    # a sub-item giving pages ("- Vol. 1, pp. 455–456, entry no. 736") continues its parent
                    titled = re.search(r"\*[^*]{3,}\*", line) and not re.search(r"\b(?:vol|entry)\b", line, re.I)
                    if OTHER_WORK_RE.search(line) or titled:
                        out.append(Finding(bname, i, "other-work", "References entry outside the two canonical books",
                                           stripped))
                continue
            for pm in re.finditer(r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)", line):
                inner = pm.group(1)
                om = OTHER_WORK_RE.search(inner)
                if om and not om.group(0).startswith(("Qur", "Q.", "Sūra")) and len(inner) < 220:
                    framed = re.search(r"apud|as cited|cited (?:by|in)|quoted (?:by|in)|via|transmitted", inner, re.I)
                    if not framed:
                        kind = "cited alongside" if ANCHOR_RE.search(inner) else "cited directly"
                        out.append(Finding(bname, i, "other-work", f"{om.group(0)} {kind}", inner))
            # Arabic quotations
            quotes = re.findall(r"«([^»]+)»", line)
            if quotes and "$$" not in line:
                if cites:
                    for q in quotes:
                        self.check_quote(bname, i, q, cites, out)
                else:
                    pending_quotes.extend((i, q) for q in quotes)
            if cites and pending_quotes:
                for qi, q in pending_quotes:
                    self.check_quote(bname, qi, q, cites, out)
                pending_quotes = []
            # claims
            if not cites:
                body = plain(re.sub(r"«[^»]*»", "", line))
                body = re.sub(r"^[>\s\-*\d.|]+", "", body)
                if (len(re.findall(r"[A-Za-z]", body)) > 90 and not stripped.startswith(("> [!", "|", "$$"))
                        and not re.match(r"^\|?\s*-{3,}", stripped) and not in_fm):
                    out.append(Finding(bname, i, "uncited", "substantive line with no citation to either book", body))
                continue
            # group citations separated only by punctuation into one claim
            groups, cur = [], [cites[0]]
            for c in cites[1:]:
                if re.fullmatch(r"[\s;,.*()\[\]]*", line[cur[-1].end:c.start]):
                    cur.append(c)
                else:
                    groups.append(cur); cur = [c]
            groups.append(cur)
            prev = 0
            for g in groups:
                claim = line[prev:g[0].start]
                if in_fm:
                    claim = re.sub(r"^\s*[\w_]+:\s*", "", claim)
                if any(c.broad() for c in g) and not any(c.pages() for c in g):
                    prev = g[-1].end
                    continue
                if re.search(r"[A-Za-z0-9]", claim):
                    self.check_claim(bname, i, claim, g, out)
                prev = g[-1].end
            trailing = plain(line[prev:])
            if len(re.findall(r"[A-Za-z]", trailing)) > 90 and not in_fm:
                out.append(Finding(bname, i, "uncited", "text after the last citation on this line", trailing))
        out.extend(footnote_findings(bname, note["raw"]))
        out.extend(spelling_findings(bname, note["raw"]))
        out.extend(voice_findings(bname, note["raw"]))
        return out


# ════════════════════════════════════════════════════════════════════════════
#  Source sheets
# ════════════════════════════════════════════════════════════════════════════

FOOTDEF_RE = re.compile(r"^\[\^([^\]]+)\]:\s?(.*)$")

# Narrator voice: prose that tells the reader which book says a thing ("Ibn Ḥajar gives…", "according to
# *Subul al-Hudā*…", "the source does not say…") instead of stating it and leaving the attribution to the
# footnote. Allowed under a heading about disputes or variants, where naming the sides is the point.
_VOICE_WHO = r"(?:al-Ṣāliḥī|Al-Ṣāliḥī|(?:al-Ḥāfiẓ )?Ibn Ḥajar|Ibn Kathīr|\*?Subul al-Hudā\*?|\*?al-Iṣābah\*?|\*?al-Bidāyah\*?)"
_VOICE_RES = [
    re.compile(_VOICE_WHO + r"(?:\s+\w+){0,3}?\s+(?:says?|said|gives?|relates?|reports?|records?|adds?|notes?|"
               r"mentions?|treats?|quotes?|cites?|calls?|names?|states?|explains?|describes?|lists?|counts?|"
               r"identifies|places?|likewise|also|then|himself)\b"),
    re.compile(r"\b(?:[Aa]ccording to|[Ii]n the words of|[Ff]ollowing|as (?:given|reported|related) by)\s+" + _VOICE_WHO),
    re.compile(r"\b[Tt]he (?:source|sources|text|page|chapter|entry|book)s?\b(?:\s+\w+){0,4}?\s+(?:do(?:es)? not|gives?|says?|"
               r"names?|dates?|adds?|records?|mentions?|has|have|is silent)\b"),
]
_VOICE_OK_HEADING = re.compile(r"disput|variant|differ|khilāf|reference|notes?$|sources?$|bibliograph", re.I)


# The owner's ruling (ledger/GLOSSARY.md): Madīnah, Makkah and Allāh in every note. «God-fearing» is an English word.
_SPELLING = re.compile(r"\b(?:Medina|Madinah|Medinah|(?:Medinan|Madinan|Meccan)s?|Mecca|Allah)\b|(?<!\bhis )\bGod\b(?!-)")


def spelling_findings(bname, raw):
    """Finding('spelling') for each line with another form of these names; aliases and tags are left out,
    since people search for those forms."""
    out, fm, key = [], False, ""
    for i, line in enumerate(raw.split("\n"), 1):
        if line.strip() == "---" and (i == 1 or fm):
            fm = i == 1
            continue
        if fm:
            k = re.match(r"([A-Za-z_]+):", line)
            key = k.group(1) if k else key
            if key in ("aliases", "tags"):
                continue
        found = sorted({m.group(0) for m in _SPELLING.finditer(re.sub(r"\[\^[^\]]+\]|https?://\S+", "", line))})
        if found:
            out.append(Finding(bname, i, "spelling", ", ".join(found) + " — write Madīnah (Madīnan), Makkah (Makkan), Allāh", plain(line)))
    return out


def voice_findings(bname, raw):
    """Finding('voice') for each body line that narrates its source. Only for notes already in the
    footnoted form; older notes are rewritten anyway."""
    if "[^" not in raw:
        return []
    out, in_fm, allowed = [], False, False
    for i, line in enumerate(raw.split("\n"), 1):
        if i == 1 and line.strip() == "---":
            in_fm = True
            continue
        if in_fm:
            in_fm = line.strip() != "---"
            continue
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            allowed = bool(_VOICE_OK_HEADING.search(m.group(1)))
            continue
        if allowed or FOOTDEF_RE.match(line) or line.lstrip().startswith(">") or not line.strip():
            continue
        hits = []
        for rx in _VOICE_RES:
            hits += [h.group(0) for h in rx.finditer(line)]
        if hits:
            out.append(Finding(bname, i, "voice", "narrates the source instead of stating the fact: "
                               + "; ".join(f"“{h}”" for h in hits[:4]), plain(line)[:220]))
    return out
FOOTREF_RE = re.compile(r"\[\^([^\]]+)\](?!:)")


def _citations_only(definition):
    """A footnote definition cut down to its citations, so that its own wording is not checked as part of
    the sentence it is attached to. Kept whole if it holds no citation that resolves to pages."""
    cites = parse_citations(definition)
    if not cites or any(not (c.refs or c.numbers) for c in cites):
        return definition
    return "; ".join(c.label() for c in cites)


def expand_footnotes(raw):
    """Lines of a note with each footnote reference replaced by "(its citations)", and the definition
    lines themselves blanked — so a claim is checked against the pages its footnote cites."""
    lines = raw.split("\n")
    defs = {}
    for l in lines:
        m = FOOTDEF_RE.match(l)
        if m:
            d = m.group(2).strip().replace('"', "'")                   # a quote would end the citation span
            defs[m.group(1)] = _citations_only(d)
    if not defs:
        return lines
    out = []
    for l in lines:
        if FOOTDEF_RE.match(l):
            out.append("")
            continue
        out.append(FOOTREF_RE.sub(lambda m: f" ({defs[m.group(1)]})" if m.group(1) in defs else m.group(0), l))
    return out


QUESTIONS_PATH = os.path.join(VAULT_DIR, "ledger", "QUESTIONS.md")


def load_questions():
    """{section name: [question blocks]} from ledger/QUESTIONS.md — a block is a '- [ ]' / '- [x]' item
    with its indented continuation lines."""
    out, sec = {}, None
    if not os.path.exists(QUESTIONS_PATH):
        return out
    for line in open(QUESTIONS_PATH, encoding="utf-8").read().split("\n"):
        if line.startswith("## "):
            sec = line[3:].strip()
            out[sec] = []
        elif sec and re.match(r"- \[[ xX]\] ", line):
            out[sec].append(line)
        elif sec and out[sec] and line.startswith("  ") and line.strip():
            out[sec][-1] += "\n" + line
    return out


def print_questions(notes):
    qs = load_questions()
    is_open = lambda q: q.startswith("- [ ]")
    total = 0
    for sec, items in qs.items():
        n = sum(map(is_open, items))
        if not n:
            continue
        total += n
        missing = "" if sec == "General" or sec in notes else "   (no note of this name)"
        print(f"{n:3d} open   {sec}{missing}")
    print(f"\n{total} open question(s) in ledger/QUESTIONS.md. "
          "See one note's with:  python3 audit.py --sheet \"<note>\"")
    return 0


def write_sheet(auditor, bname, findings):
    note = auditor.notes[bname]
    os.makedirs(REVIEW_DIR, exist_ok=True)
    path = os.path.join(REVIEW_DIR, f"{bname}.sheet.md")
    by_line = defaultdict(list)
    for f in findings:
        by_line[f.line].append(f)
    cited = []
    seen = set()
    out = [f"# Source sheet — {bname}", "",
           "Generated by `audit.py --sheet`. Left: each cited line of the note with the audit's flags.",
           "Below: the full text of every page the note cites, matn and taḥqīq separated. A flag is a",
           "prompt to look, not a verdict; an unflagged line is not thereby verified.", "",
           ]
    qs = load_questions()
    mine = [q for q in qs.get(bname, []) if q.startswith("- [ ]")]
    if mine:
        out += ["## Open questions for you", "",
                "From `ledger/QUESTIONS.md` — rule on them there (`- [x]` and the ruling after `→`).", ""]
        out += mine
        general = [q for q in qs.get("General", []) if q.startswith("- [ ]")]
        if general and any("See General" in q for q in mine):
            out += ["", "General questions these refer to:", ""] + general
        out.append("")
    out += ["## Claims", ""]
    for i, line in enumerate(expand_footnotes(note["raw"]), 1):
        cites = parse_citations(line)
        if not cites and i not in by_line:
            continue
        txt = re.sub(r"\s+", " ", plain(line)).strip()
        out.append(f"**L{i}** — {txt}")
        labels = []
        for c in cites:
            if c.label() not in labels:
                labels.append(c.label())
        if labels:
            out.append("- cites: " + "; ".join(labels))
        for c in cites:
            for v, p in c.pages():
                if (c.book, v, p) not in seen:
                    seen.add((c.book, v, p)); cited.append((c.book, v, p))
            if c.broad():
                out.append("  - (range too broad for automatic checking)")
        for f in by_line.get(i, []):
            out.append(f"- ⚠ **{f.kind}**: {f.detail}" + (f" — {f.hint}" if f.hint else ""))
        out.append("")
    out += ["## Cited pages", ""]
    for book, v, p in sorted(cited):
        r = auditor.corp[book].raw(v, p)
        out.append(f"### {BOOK_LABEL[book]} {v}:{p}")
        if r is None:
            out += ["", "*Page not present in the EPUB.*", ""]
            continue
        out += ["", '<div dir="rtl">', "", r[0].replace("\n", "\n\n"), "", "</div>", ""]
        if r[1]:
            out += ["**Taḥqīq (editors' apparatus)**", "", '<div dir="rtl">', "",
                    r[1].replace("\n", "\n\n"), "", "</div>", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path


# ════════════════════════════════════════════════════════════════════════════
#  Main
# ════════════════════════════════════════════════════════════════════════════

def resolve_note(notes, name):
    if name in notes:
        return name
    name = name[:-3] if name.endswith(".md") else name
    if name in notes:
        return name
    hits = [n for n in notes if name.lower() in n.lower()]
    if len(hits) == 1:
        return hits[0]
    close = difflib.get_close_matches(name, list(notes), n=5, cutoff=0.5)
    sys.exit(f"No unique note matches {name!r}." + (f" Candidates: {hits[:8] or close}" if hits or close else ""))


_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_NOTE_MARK = "\x01"       # opens a line that is an editor's note, in the text Corpus.report cuts reports from


def _text_markers(book, text):
    """report_markers, leaving out numbers that stand in editors' notes."""
    return [(at, nums, flag) for at, nums, flag in report_markers(book, text)
            if not text.startswith(_NOTE_MARK, text.rfind("\n", 0, at + 1) + 1)]


def report_continues(book, number, text):
    """The number of the report before, when al-Bukhārī's report `number` starts inside its paragraph."""
    if book != "K":
        return None
    marks = _text_markers(book, text)
    for i, (at, nums, _) in enumerate(marks):
        if number in nums:
            mid = text[text.rfind("\n", 0, at) + 1:at].strip()
            before = [ns[-1] for _, ns, _ in marks[:i] if ns]
            return before[-1] if before and mid else None
    return None


def extract_report(book, number, text):
    """The text of one ḥadīth cut out of the pages it is on — for Muslim, every sub-report carrying the
    same bracketed number, joined with "…" where other reports come between them — or None."""
    number = int(number)
    marks = _text_markers(book, text)
    segments, pos = [], 0
    for i, (at, nums, flag) in enumerate(marks):
        if number not in nums or at < pos or (book == "K" and segments and not flag):
            continue
        end = len(text)
        for later, others, opens in marks[i + 1:]:
            if number not in others and (book == "K" or opens):
                end = later
                break
        pos = end
        lines = text[at:end].rstrip().split("\n")
        body = [i for i, l in enumerate(lines) if not l.startswith(_NOTE_MARK)]
        while len(body) > 1 and re.match(r"\s*(?:[٠-٩]+\s*-\s*)?(?:باب|كتاب)",
                                         re.sub(r"[\u064B-\u0652\u0670]", "", lines[body[-1]])):
            del lines[body.pop()]                     # a chapter heading belonging to the next report
        segments.append("\n".join(lines).strip())
    return "\n…\n".join(segments) if segments else None


_AR_LETTERS_ONLY = re.compile(r"[^\u0621-\u063A\u0641-\u064A]")
_LEDGER_ID = re.compile(r"^### ([SIBKM])(\d+)(?:\.(\d+))?\.(\d+) · (matn|taḥqīq) · (\S+)\s*$")
LEDGER_KINDS = {"plain", "qīla", "khilāf", "verdict", "hedge", "via", "gloss"}


def check_ledgers(corpora):
    """Every Arabic snippet in ledger/*.md must be verbatim on the page its id names (letters only:
    vocalisation, punctuation and spacing are ignored; a run-over onto the next page is allowed).
    Returns (entries checked, [problems])."""
    letters = lambda t: _AR_LETTERS_ONLY.sub("", _TASHKIL.sub("", t))
    n, bad = 0, []
    for fpath in sorted(glob.glob(os.path.join(VAULT_DIR, "ledger", "*.md"))):
        fname = os.path.basename(fpath)
        if fname == "README.md":
            continue
        lines = open(fpath, encoding="utf-8").read().split("\n")
        for i, line in enumerate(lines):
            if not line.startswith("### "):
                continue
            m = _LEDGER_ID.match(line)
            where = f"{fname}:{i + 1}"
            if not m:
                bad.append(f"{where}  heading not in the form '### S4.174.07 · matn · plain'")
                continue
            book, a, b, _, tier, kind = m.groups()
            n += 1
            if kind not in LEDGER_KINDS:
                bad.append(f"{where}  unknown kind {kind!r}")
            j, quoted = i + 1, []
            while j < len(lines) and lines[j].startswith(">"):
                quoted.append(lines[j][1:].strip())
                j += 1
            snippet = " ".join(quoted)
            if not snippet:
                bad.append(f"{where}  no Arabic snippet")
                continue
            corp = corpora[book]
            if SOURCES[book]["kind"] == "hadith":
                keys = corp.hadith.get(str(int(a))) or []
                pages = [tuple(map(int, k.split(":"))) for k in keys]
            else:
                pages = [(int(a), int(b or 0)), (int(a), int(b or 0) + 1)]
            raws = [corp.raw(v, p) for v, p in pages]
            if not raws or raws[0] is None:
                bad.append(f"{where}  {line[4:].split(' ')[0]}: page or report not in the EPUB")
                continue
            if SOURCES[book]["kind"] == "hadith":       # either tier: older ledgers label editors' notes matn
                text = letters("\n".join(r[0] + "\n" + r[1] for r in raws if r))
            else:
                text = letters("\n".join(r[0 if tier == "matn" else 1] for r in raws if r))
            pos = 0
            for seg in snippet.split("…"):
                seg = letters(seg)
                if not seg:
                    continue
                at = text.find(seg, pos)
                if at < 0:
                    bad.append(f"{where}  {line[4:].split(' ')[0]}: not verbatim in the {tier} — «{seg[:40]}…»")
                    break
                pos = at + len(seg)
    return n, bad


# ════════════════════════════════════════════════════════════════════════════
#  Packet (everything a rewrite starts by looking for, in one file) and ledger renumbering
# ════════════════════════════════════════════════════════════════════════════

LEDGER_DIR = os.path.join(VAULT_DIR, "ledger")
_LEDGER_HEAD = re.compile(r"^### ([SIBKM])(\d+)(?:\.(\d+))?\.(\S+)( · .*)$")
_WIKILINK = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")
_SPAN = re.compile(r"\b([SIBKM]) ?(\d+)(?::(\d+)(?:\s*[–-]\s*(\d+))?)?")


def _letters(t):
    return re.sub(r"[^\u0621-\u063A\u0641-\u064A]", "", _TASHKIL.sub("", t or ""))


def _wrap(text, width=1500):
    """Break very long lines (Arabic paragraphs) so a file reader that truncates long lines sees them whole."""
    out = []
    for line in text.split("\n"):
        while len(line) > width:
            cut = line.rfind(" ", 0, width)
            cut = cut if cut > width // 2 else width
            out.append(line[:cut])
            line = line[cut:].lstrip()
        out.append(line)
    return "\n".join(out)


def read_ledgers():
    """[(file name, header text, [(entry id, entry text)], {(book, vol): set(pages)} covered, feeds)]"""
    out = []
    for fpath in sorted(glob.glob(os.path.join(LEDGER_DIR, "*.md"))):
        name = os.path.basename(fpath)
        if not re.match(r"[SIBKM] \d", name):
            continue
        text = open(fpath, encoding="utf-8").read()
        head, _, body = text.partition("\n### ")
        body = "### " + body if body else ""
        entries = []
        for chunk in re.split(r"(?m)^(?=### )", body):
            if chunk.startswith("### "):
                entries.append((chunk.split()[1], chunk.rstrip()))
        cover = defaultdict(set)
        for eid, _ in entries:
            m = re.match(r"([SIB])(\d+)\.(\d+)\.", eid) or re.match(r"([KM])(\d+)\.", eid)
            if m:
                cover[(m.group(1), int(m.group(2)))].add(int(m.group(3)) if m.group(1) in "SIB" else 0)
        for line in head.split("\n"):
            if line.startswith("- pages read:"):
                for b, v, a, z in _SPAN.findall(line):
                    if a:
                        cover[(b, int(v))].update(range(int(a), int(z or a) + 1))
                    else:
                        cover[(b, int(v))].add(0)          # a ḥadīth number
        m = re.match(r"([SIBKM]) (\d+)\.(\d+)", name)
        if m:
            cover[(m.group(1), int(m.group(2)))].add(int(m.group(3)))
        fm = re.search(r"(?m)^- feeds:\s*(.*)$", head)
        feeds = [f.strip() for f in re.split(r"[;,]", fm.group(1))] if fm else []
        out.append((name, head.strip(), entries, cover, feeds))
    return out


def infobox_fields(ntype):
    import ast
    src = open(os.path.join(VAULT_DIR, "site_nav.py"), encoding="utf-8").read()
    m = re.search(r"^FIELDS = (\{.*?^\})", src, re.S | re.M)
    try:
        fields = ast.literal_eval(m.group(1)) if m else {}
    except Exception:
        return "(could not read FIELDS from site_nav.py)"
    rows = fields.get(ntype, [])
    return "\n".join(f"- {' / '.join(keys)} → {label}" for keys, label in rows) or f"(no infobox fields for type {ntype!r})"


def names_bare(etext, bare):
    """Whether a ledger entry names the person by a short name (chapters.bare_names)."""
    import chapters
    ar = chapters.fold(" ".join(l for l in etext.split("\n") if l.startswith(">")))
    return any(rx.search(ar if arabic else etext) for arabic, rx in bare)


_DISPUTE_KINDS = ("khilāf", "verdict")
# «الأول:», «الثاني:» … start a new numbered remark (tanbīh), so one disagreement never runs past one.
_TANBIH_OPEN = re.compile(r"^>\s*ال(?:[أا]ول|ثاني|ثانى|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر|حادي|حادى)(?:\s+عشر)?\s*:", re.M)


def _entry_kind(etext):
    m = _LEDGER_ID.match(etext.split("\n", 1)[0])
    return m.group(6) if m else None


def ledger_mentions(ledgers, keys, bare=()):
    """Entries in these ledgers that name the note, as (ledger, entry, named), in ledger order.
    When a named entry is part of a disagreement, the disputed entries right next to it come too (named False),
    even though they do not name the note, so a rewrite does not see only one side."""
    out = []
    for lname, head, entries, cover, feeds in ledgers:
        take = {}
        for i, (eid, etext) in enumerate(entries):
            low, let = etext.lower(), _letters(etext)
            if not (any((k in let) if re.match(r"[\u0621-\u064A]", k) else (k in low) for k in keys)
                    or (bare and names_bare(etext, bare))):
                continue
            take[i] = True
            if _entry_kind(etext) not in _DISPUTE_KINDS:
                continue
            j = i
            while j > 0 and not _TANBIH_OPEN.search(entries[j][1]) and _entry_kind(entries[j - 1][1]) in _DISPUTE_KINDS:
                j -= 1
            # A verdict on something further back would mislead on its own, so the added run never starts with one.
            while j < i and _entry_kind(entries[j][1]) == "verdict" and not _TANBIH_OPEN.search(entries[j][1]):
                j += 1
            k = i
            while (k + 1 < len(entries) and _entry_kind(entries[k + 1][1]) in _DISPUTE_KINDS
                   and not _TANBIH_OPEN.search(entries[k + 1][1])):
                k += 1
            for x in range(j, k + 1):
                take.setdefault(x, False)
        out += [(lname, entries[i][1], take[i]) for i in sorted(take)]
    return out


# ── Parts of a long note (for a verify that reads all of it), Ṣaḥīḥayn leads, readability ──────────────

def _entry_page(eid):
    m = re.match(r"([SIB])(\d+)\.(\d+)\.", eid)
    if m:
        return (m.group(1), int(m.group(2)), int(m.group(3)))
    m = re.match(r"([KM])(\d+)\.", eid)
    return (m.group(1), int(m.group(2)), 0) if m else None


def _cited_pages(text, defs):
    """{(book, vol, page)} (page 0 = a ḥadīth number) cited by the footnotes used in this text."""
    out = set()
    for key in set(FOOTREF_RE.findall(text)):
        for c in parse_citations(defs.get(key, "")):
            for n in c.numbers:
                out.add((c.book, int(n), 0))
            for v, a, b in c.refs:
                if b - a <= 60:
                    out.update((c.book, v, x) for x in range(a, b + 1))
    return out


def note_sections(raw):
    """(footnote definitions, [(title, text)]): the frontmatter and lead first, then each `##` section
    except References."""
    defs, body = {}, []
    for l in raw.split("\n"):
        m = FOOTDEF_RE.match(l)
        if m:
            defs[m.group(1)] = m.group(2)
        else:
            body.append(l)
    secs, title, cur = [], "Frontmatter, epithet line and lead", []
    for l in body:
        m = re.match(r"^## +(.*)", l)
        if m:
            secs.append((title, "\n".join(cur)))
            title, cur = m.group(1).strip(), []
        else:
            cur.append(l)
    secs.append((title, "\n".join(cur)))
    return defs, [(ti, tx) for ti, tx in secs if ti.lower() != "references"]


PART_BYTES = 110_000      # ledger text one verify session can read in full, beside the note
MAX_PARTS = 6


def note_parts(raw, own):
    """Split a note's sections into consecutive groups, so that the ledger entries behind each group
    fit in one session. Returns (defs, sections, [[section index…]…])."""
    defs, secs = note_sections(raw)
    size = {}
    for _, _, entries, _, _ in own:
        for eid, etext in entries:
            pg = _entry_page(eid)
            if pg:
                size[pg] = size.get(pg, 0) + len(etext.encode("utf-8"))
    pages = [_cited_pages(tx, defs) for _, tx in secs]
    total = sum(size.get(pg, 0) for pg in set().union(*pages)) if pages else 0
    n = max(1, min(MAX_PARTS, len(secs), -(-total // PART_BYTES)))
    weights = [sum(size.get(pg, 0) for pg in pp) for pp in pages]
    target, groups, cur, acc = sum(weights) / n, [], [], 0
    for i, w in enumerate(weights):
        left_secs, left_groups = len(secs) - i, n - len(groups)
        if cur and len(groups) < n - 1 and (acc + w / 2 > target or left_secs <= left_groups - 1):
            groups.append(cur)
            cur, acc = [], 0
        cur.append(i)
        acc += w
    groups.append(cur)
    return defs, secs, groups


def is_own_ledger(name, ntype, ledger, primary):
    """Whether a ledger is the note's own source. A person's are the al-Iṣābah entry and the chapters about
    them (a ledger file named for the note); chapters they only appear in are "mentions"."""
    lname, _, _, cover, feeds = ledger
    if ntype == "person":
        return (lname.removesuffix(".md").split(" ", 2)[-1] == name
                or any(cover.get(k, set()) & pp for k, pp in primary.items() if k[0] == "I")
                or (name in feeds and all(k[0] == "I" for k in cover)))
    return name in feeds or any(cover.get(k, set()) & pp for k, pp in primary.items() if k[0] == "S")


def split_ledgers(name, ntype, ledgers, primary):
    """(own, other) ledgers of a note. Ledgers made for other notes that only touch its chapter are not its
    own: unless one is named for the note or feeds it, together they must cover half of its Subul pages."""
    own = [L for L in ledgers if is_own_ledger(name, ntype, L, primary)]
    if ntype != "person" and not any(name in L[4] or L[0].removesuffix(".md").split(" ", 2)[-1] == name for L in own):
        pages = {(k, p) for k, pp in primary.items() if k[0] == "S" for p in pp}
        read = {(k, p) for L in own for k, pp in L[3].items() for p in pp} & pages
        if 2 * len(read) < len(pages):
            own = []
    names = {L[0] for L in own}
    return own, [L for L in ledgers if L[0] not in names]


def own_ledgers(name, notes):
    """The ledgers that are this note's own, by the same rule as the packet."""
    note = notes[name]
    fm, ntype = note["fm"], note["fm"].get("type", "?")
    primary = defaultdict(set)
    for c in parse_citations(str(fm.get("primary_source", ""))):
        for v, a, b in c.refs:
            if b - a <= 400:
                primary[(c.book, v)].update(range(a, b + 1))
    return split_ledgers(name, ntype, read_ledgers(), primary)[0]


def person_chapters(name, notes):
    """The chapters of Subul al-Hudā and the Ṣaḥīḥayn about this person (chapters.py); [] for other notes, and
    for the Prophet ﷺ, whose life is the whole of Subul and of the event notes."""
    import chapters
    fm = notes[name]["fm"]
    if fm.get("type") != "person" or "prophet" in [str(t) for t in (fm.get("tags") or [])]:
        return []
    src = {b: os.path.join(SOURCES_DIR, SOURCES[b]["file"]) for b in "SKM"}
    return chapters.find(name, fm.get("arabic", ""), src, PAGE_RE, HADITH_START, _file_order)


def print_where(name, notes, corpora):
    """The pages of Subul al-Hudā, and of al-Bidāyah from 8:79 on, that name a person, by chapter heading."""
    import chapters
    fm = notes[name]["fm"]
    full, _ = chapters.name_keys(fm.get("arabic", ""), chapters.settings(name)[0])
    bare = [rx for arabic, rx in chapters.bare_names(name) if arabic]
    full_rx = re.compile("|".join(r"(?<![\u0621-\u064a])[وفبل]?" + re.escape(k) + r"(?![\u0621-\u064a])" for k in full) or r"(?!)")
    cover = defaultdict(set)
    for L in read_ledgers():
        for k, pp in L[3].items():
            cover[k] |= pp
    total = 0
    for b in "SB":
        starts = chapters.heading_pages(corpora[b].path, corpora[b].pages)
        hits = {}
        for key in sorted(corpora[b].pages, key=lambda k: tuple(map(int, k.split(":")))):
            v, p = map(int, key.split(":"))
            # Only where a life is told: Subul's narrative (2–6), its chapters on persons and the last illness
            # (11–12); al-Bidāyah to the year 60 or so. Not the Prophet's ﷺ traits, rulings and miracles.
            if (b == "S" and v not in (2, 3, 4, 5, 6, 11, 12)) or (b == "B" and not (BIDAYAH_FROM <= (v, p) and v <= 11)):
                continue
            text = chapters.fold((corpora[b].raw(v, p) or ("", ""))[0])
            n = len(full_rx.findall(text)) + sum(len(rx.findall(text)) for rx in bare)
            if n:
                hits.setdefault(chapters.heading_at(starts, v, p), []).append((v, p, n))
        # A chapter whose pages are all ledgered reaches the packet through its ledger.
        hits = {h: pp for h, pp in hits.items() if any(p not in cover.get((b, v), ()) for v, p, _ in pp)}
        rows = sorted(hits.items(), key=lambda kv: -sum(n for _, _, n in kv[1]))
        top = 90 if b == "S" else 25
        keep = {h for h, _ in rows[:top]}
        print(f"═══ {BOOK_LABEL[b]}: {len(rows)} chapters name this person on pages not ledgered"
              + (f", the {top} with most mentions shown" if len(rows) > top else "") + " (* = page ledgered) ═══")
        for h, pp in hits.items():
            if h in keep:
                print(f"- {h[:110]}: " + ", ".join(f"{v}:{p}" + ("*" if p in cover.get((b, v), ()) else "") for v, p, _ in pp[:14])
                      + (f" … ({len(pp)} pages)" if len(pp) > 14 else ""))
        total += len(hits)
    print(f"CHAPTERS {total}")
    return 0


def print_headings(words, corpora):
    """Headings of the five books that contain these Arabic words, with the page each stands on."""
    import chapters
    want = chapters.fold(" ".join(words))
    n = 0
    for b in "KMSIB":
        for (v, p), h in chapters.heading_pages(corpora[b].path, corpora[b].pages):
            if want in chapters.fold(h) and not (b == "B" and (v, p) < BIDAYAH_FROM):
                n += 1
                if n <= 60:
                    print(f"{b} {v}:{p} — {h[:130]}")
    print("no heading has these words" if not n else f"{n} heading(s)" + (", the first 60 shown — add words" if n > 60 else ""))
    return 0


def chapter_owed(found):
    """The Subul chapters among these that no ledger has read yet: fewer than half their pages hold an entry."""
    cover = defaultdict(set)
    for L in read_ledgers():
        for k, pp in L[3].items():
            cover[k] |= pp
    out = []
    for c in found:
        if c["book"] == "S":
            pp = set(range(c["first"], c["last"] + 1))
            if 2 * len(pp & cover.get(("S", c["vol"]), set())) < len(pp):
                out.append(c)
    return out


def chapter_lines(found, owed=None):
    """One line per chapter, its own divisions under it. With `owed`, says which are not ledgered."""
    if not found:
        return ["(no chapter of these books is about this person alone)"]
    rows = []
    for c in found:
        where = f"{c['book']} {c['vol']}:{c['first']}" + (f"-{c['last']}" if c["last"] != c["first"] else "")
        rows.append(f"- {where} — {c['heading']}" + (f" — nos. {', '.join(map(str, c['numbers']))}" if c["numbers"] else "")
                    + (" — NOT YET LEDGERED" if owed and c in owed else ""))
        rows += [f"    - {h}" for h in c["sections"]]
    return rows


def coverage_checklist(ntype, prophet=False):
    """What a reader expects of a note of this type: its section of docs/coverage.md, after the general part."""
    path = os.path.join(VAULT_DIR, "docs", "coverage.md")
    if not os.path.isfile(path):
        return "(docs/coverage.md is missing)"
    parts = re.split(r"(?m)^## ", open(path, encoding="utf-8").read())
    want = "prophet" if prophet else ntype
    hit = next((p for p in parts[1:] if p.split("\n", 1)[0].strip() == want), None)
    return hit.split("\n", 1)[1].strip() if hit else f"(docs/coverage.md has no section for type {want!r})"


_HADITH_OTHERS = re.compile(r"مسلم|[أا]حمد|البيهقي|النسا[ئي]ي|الترمذي|[أا]بو داود|ابن ماج[ةه]|الدارمي|الحاكم|الطبراني|ابن حبان|مالك")
_NOT_THE_SAHIH = re.compile(r"\s*في\s+(?:التاريخ|ال[أا]دب|خلق|القراءة|رفع|الضعفاء)")


def sahihayn_leads(text, corpora):
    """{'K': {n…}, 'M': {n…}}: ḥadīth numbers the editors' notes give for al-Bukhārī («البخاري … (٤١٩٦)») and
    Muslim («مسلم … (١٢٣/ ١٨٠٢)»), kept only when that number exists in the corpus."""
    lat = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    out = {"K": set(), "M": set()}
    for m in re.finditer("البخاري", text):
        seg = text[m.end():m.end() + 110]
        if _NOT_THE_SAHIH.match(seg):
            continue
        cut = _HADITH_OTHERS.search(seg)
        seg = seg[:cut.start()] if cut else seg
        for grp in re.findall(r"\(([٠-٩0-9،, ]+)\)", seg):
            out["K"].update(int(x) for x in re.findall(r"\d+", grp.translate(lat)))
    for m in re.finditer("مسلم", text):
        seg = text[m.end():m.end() + 60]
        for num in re.findall(r"\(\s*[٠-٩0-9]+\s*/\s*([٠-٩0-9]+)\s*\)", seg):
            out["M"].add(int(num.translate(lat)))
    return {b: {n for n in ns if str(n) in corpora[b].hadith} for b, ns in out.items()}


def print_sahihayn(name, notes, corpora):
    """What the note's own ledgers owe the Ṣaḥīḥayn: the reports the chapter's pages name, against the
    K/M entries the ledgers hold. Last line: `MISSING K n… M n…`, or `MISSING none`."""
    own = own_ledgers(name, notes)
    if not own:
        print("no own ledger yet\nMISSING none")
        return 0
    pages, have, named = set(), {"K": set(), "M": set()}, 0
    for _, _, entries, cover, _ in own:
        for (b, v), pp in cover.items():
            if b in "KM":
                have[b].add(v)
            elif b == "S":
                pages.update((v, p) for p in pp)
    leads = {"K": set(), "M": set()}
    for v, p in sorted(pages):
        r = corpora["S"].raw(v, p)
        if not r:
            continue
        named += len(re.findall("البخاري|مسلم|الشيخان", r[0]))
        got = sahihayn_leads(r[1], corpora)
        for b in "KM":
            leads[b] |= got[b]
    for c in person_chapters(name, notes):      # a Companion's own chapter in either book
        if c["book"] in "KM":
            leads[c["book"]].update(c["numbers"])
    miss = {b: sorted(leads[b] - have[b]) for b in "KM"}
    fmt = lambda d: "; ".join(f"{b} " + ", ".join(map(str, sorted(d[b]))) for b in "KM" if d[b]) or "none"
    print(f"own ledgers: {len(own)}; Subul pages: {len(pages)}; the matn names al-Bukhārī, Muslim or the two Shaykhs {named} times")
    print(f"numbers the editors' notes and the books' own chapters on the person give: {fmt(leads)}")
    print(f"already ledgered: {fmt(have)}")
    print("MISSING " + (" ".join(f"{b} " + " ".join(map(str, miss[b])) for b in "KM" if miss[b]) or "none"))
    return 0


def find_report(words, corpora):
    """Ḥadīth numbers in al-Bukhārī and Muslim whose text contains these Arabic words, in this order."""
    want = ar_skeleton(" ".join(words))
    if len(want) < 6:
        print("give a few distinctive Arabic words")
        return 1
    hits = 0
    for b in "KM":
        corp = corpora[b]
        for num, keys in sorted(corp.hadith.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
            keys = [keys] if isinstance(keys, str) else keys
            text = "\n".join((corp.raw(*map(int, k.split(":"))) or ("", ""))[0] for k in keys)
            if want not in ar_skeleton(text):
                continue
            rep_ = corp.report(int(num))[1] or ""
            if want not in ar_skeleton(rep_):
                continue
            hits += 1
            print(f"{b} {num}: " + _TASHKIL.sub("", rep_).replace("\n", " ")[:160])
            if hits >= 25:
                print("(more than 25 — add words)")
                return 0
    if not hits:
        print("no report found — try fewer or other words (the wording may differ between the books)")
    return 0


def readability(raw):
    """Counts that show whether a note needs a wording pass, and the verdict."""
    defs, secs = note_sections(raw)
    body = "\n".join(tx for _, tx in secs)
    body = re.sub(r"(?s)\A---\n.*?\n---\n", "", body)
    clean = FOOTREF_RE.sub("", body)
    clean = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", clean)
    clean = re.sub(r"«[^»]*»", "«»", clean)               # an Arabic quotation is not English prose
    paras = [p for p in clean.split("\n") if len(p.split()) > 20 and not p.startswith(("#", "*", ">"))]
    sents = [s for p in paras for s in re.split(r"(?<=[.!?])[\"”’)]*\s+(?=[\"“‘(]*[A-ZʿʾĀĪŪḤṢḌṬẒ])", p)]
    wl = [len(s.split()) for s in sents] or [0]
    out = {"words": len(clean.split()), "mean_sentence": round(sum(wl) / len(wl)),
           "long_sentences": sum(x > 60 for x in wl), "long_paragraphs": sum(len(p.split()) > 250 for p in paras),
           "voice": len(voice_findings("x", raw))}
    out["restyle"] = (out["voice"] > 0 or out["mean_sentence"] > 30 or out["long_sentences"] >= 8
                      or out["long_paragraphs"] >= 3)
    return out


def write_packet(name, notes, aliases, corpora, part=None, lean=False):
    note = notes[name]
    fm, raw = note["fm"], note["raw"]
    ntype = fm.get("type", "?")
    ledgers = read_ledgers()
    cites = []
    for v in [fm.get("primary_source", "")] + raw.split("\n"):
        cites += parse_citations(str(v))
    # pages and reports the note relies on
    want = defaultdict(set)
    for c in cites:
        if c.numbers:
            for n in c.numbers:
                want[(c.book, int(n))].add(0)
        else:
            for v, a, b in c.refs:
                if b - a <= 60:
                    want[(c.book, v)].update(range(a, b + 1))
    primary = defaultdict(set)
    for c in parse_citations(str(fm.get("primary_source", ""))):
        for v, a, b in c.refs:
            if b - a <= 400:
                primary[(c.book, v)].update(range(a, b + 1))
                want[(c.book, v)].update(range(a, b + 1))
        for n in c.numbers:
            primary[(c.book, int(n))].add(0)

    own, related = split_ledgers(name, ntype, ledgers, primary)
    covered = defaultdict(set)
    for _, _, _, cover, _ in own:
        for k, pp in cover.items():
            covered[k] |= pp

    keys = {_letters(fm.get("arabic", ""))} | {name.lower()}
    keys |= {str(a).lower() for a in (fm.get("aliases") or []) if len(str(a)) > 5}
    keys.discard("")
    prophet = "prophet" in [str(t) for t in (fm.get("tags") or [])]
    if ntype == "person":
        import chapters
        mentions = ledger_mentions(related, keys, chapters.bare_names(name))
    else:
        mentions = ledger_mentions(related, keys)
    named = sum(1 for _, _, n in mentions if n)

    sec = []
    S = lambda title, body: sec.append((title, body.rstrip() + "\n"))

    lines = [f"- **Note:** `{name}.md` — type `{ntype}`",
             f"- **Own ledgers:** " + ("; ".join(f"`ledger/{l[0]}`" for l in own) if own else
                                    "every ledger of *Subul al-Hudā* (listed below)" if prophet else "none — build one (ledger skill) from the pages below"),
             f"- **Other ledgers mentioning it:** {named} entries"
             + (f", plus {len(mentions) - named} neighbouring disputed entries" if len(mentions) > named else "")
             + " (below)",
             "- **Branch:** run `git branch --show-current` before committing; it must be `drafts`."]
    part_pages = None
    if part:
        pdefs, psecs, pgroups = note_parts(raw, own)
        frozen = os.path.join(REVIEW_DIR, f"{name}.parts.json")
        if os.path.exists(frozen):
            titles = [ti for ti, _ in psecs]
            saved = json.load(open(frozen, encoding="utf-8"))
            pgroups = [[titles.index(ti) for ti in g if ti in titles] for g in saved]
            extra = [i for i in range(len(titles)) if not any(i in g for g in pgroups)]
            if extra and pgroups:
                pgroups[-1] += extra          # a section added since the split goes to the last part
        k, n = part
        if n != len(pgroups) or not 1 <= k <= n:
            print(f"this note splits into {len(pgroups)} part(s), not {n}: use --parts to see them")
            return 1
        part_pages = set().union(*(_cited_pages(psecs[i][1], pdefs) for i in pgroups[k - 1]))
        lines.insert(0, f"- **PART {k} of {n}.** Verify only these sections: "
                     + "; ".join(f"“{psecs[i][0]}”" for i in pgroups[k - 1])
                     + ". The own ledgers below are cut down to the entries on the pages these sections cite "
                     "(the full ledgers are in `ledger/`); the other sections belong to other parts.")
    if lean:
        lines.insert(0, "- **LEDGER CONTINUATION.** Earlier parts of this chapter are already ledgered: only their "
                     "headers and the last entries of the latest part are shown, for the page reached and the ids.")
    if prophet:
        lines.append("- **The note on the Prophet ﷺ:** a summary of his life, written from the ledgers and the finished "
                     "event notes listed below; it has no *al-Iṣābah* entry and no chapter of its own.")
    elif ntype == "person":
        lines.append("- **Person note:** its sources are its *al-Iṣābah* entry AND the chapters listed under “Chapters "
                     "about this person”; only the entry's pages are printed below. Chapters about something else are "
                     "used through existing ledgers.")
    S("Summary", "\n".join(lines))
    S("What a reader expects of this note (`docs/coverage.md`)", coverage_checklist(ntype, prophet))
    if prophet:
        S("Ledgers of the Sīrah (open the ones a section needs)", "\n".join(f"- `ledger/{l[0]}`" for l in ledgers if l[0][0] in "SKM"))
        done = os.path.join(VAULT_DIR, "docs", "queue-done.txt")
        leads = []
        for n in (open(done, encoding="utf-8").read().split("\n") if os.path.isfile(done) else []):
            if n in notes and notes[n]["fm"].get("type") == "event":
                defs_, secs_ = note_sections(notes[n]["raw"])
                body_ = re.sub(r"(?s)\A---\n.*?\n---\n", "", notes[n]["raw"]).split("\n## ", 1)[0].strip()
                foot = [f"[^{k}]: {defs_[k]}" for k in dict.fromkeys(re.findall(r"\[\^([^\]]+)\]", body_)) if k in defs_]
                leads.append(f"### {n}\n\n" + body_ + "\n\n" + "\n".join(foot))
        S("Leads of the finished event notes, with their footnotes (audited text)", "\n\n".join(leads))
    if ntype == "person" and not prophet:
        found = person_chapters(name, notes)
        S("Chapters about this person", "\n".join(chapter_lines(found, chapter_owed(found))))

    S("The note as it now stands (before a rewrite: unverified leads, not facts)", raw)

    hub = notes.get("The Sīrah")
    if hub:
        hl = [l for l in hub["raw"].split("\n") if re.search(r"\[\[" + re.escape(name) + r"(\]\]|\|)", l)]
        S("Its line(s) in the hub, `The Sīrah.md`", "\n".join(hl) or "(not linked from the hub)")

    targets = []
    for t in _WIKILINK.findall(raw):
        t = t.strip()
        if t and t not in targets and t != name:
            targets.append(t)
    rows = []
    for t in targets:
        hit = aliases.get(t)
        rows.append(f"OK  [[{hit}]]" if hit == t else (f"OK  [[{hit}|{t}]]" if hit else f"--  {t}   (no note: write as plain text)"))
    S("Link targets in the old note", "\n".join(rows) + "\n\nFor names not listed: `python3 audit.py --exists \"Name\" …` (one call for all of them).")

    S(f"Infobox keys for type `{ntype}` (from `site_nav.py`)", infobox_fields(ntype))

    qs = load_questions()
    S("Open questions and rulings (`ledger/QUESTIONS.md`: this note, then General)",
      "\n".join(qs.get(name, [])) + ("\n\n**General:**\n" + "\n".join(qs.get("General", [])) if qs.get("General") else "") or "(none)")

    gl = os.path.join(LEDGER_DIR, "GLOSSARY.md")
    if os.path.exists(gl):
        S("Glossary (`ledger/GLOSSARY.md`)", open(gl, encoding="utf-8").read().split("\n", 1)[1])

    for li, (lname, head, entries, cover, feeds) in enumerate(own):
        shown = entries
        if part_pages is not None:
            shown = [(i, e) for i, e in entries if _entry_page(i) in part_pages]
            if not shown:
                continue
        elif lean:
            shown = entries[-4:] if li == len(own) - 1 else []
        S(f"Own ledger: `ledger/{lname}` ({len(entries)} entries" + (f", {len(shown)} shown" if len(shown) != len(entries) else "") + ")",
          head + "\n\n" + "\n\n".join(e for _, e in shown))

    if mentions:
        # An even share of each ledger, so that a long early chapter does not crowd out the later ones; what is
        # not printed is listed by id. The other sides of a dispute go with the entry they belong to.
        groups = {}
        for m in mentions:
            groups.setdefault(m[0], []).append(m)
        share, left = {}, 120 if ntype == "person" else 80
        for g in sorted(groups, key=lambda g: sum(n for _, _, n in groups[g])):
            share[g] = min(sum(n for _, _, n in groups[g]), max(1, left // (len(groups) - len(share))))
            left -= share[g]
        shown, unshown = [], []
        for g, ms in groups.items():
            seen = 0
            for m in ms:
                seen += m[2]
                (shown if seen <= share[g] else unshown).append(m)
        S("Entries in other ledgers that mention it", "\n\n".join(
            f"*from `ledger/{l}`*" + ("" if n else " — a neighbouring disputed entry (another side, or a verdict on it); it does not name this note")
            + f"\n{e}" for l, e, n in shown))
        if unshown:
            rows = {}
            for l, e, n in unshown:
                if n:
                    rows.setdefault(l, []).append(_LEDGER_ID.match(e.split("\n", 1)[0]).group(0).split(" · ")[0].lstrip("# "))
            S("More entries that mention it, by id (grep the ledger for the ids you need)",
              "\n".join(f"- `ledger/{l}`: {', '.join(ids)}" for l, ids in rows.items()))

    # source pages not yet in a ledger
    if not own or lean:
        README = os.path.join(LEDGER_DIR, "README.md")
        if os.path.exists(README):
            S("Ledger format (`ledger/README.md`)", open(README, encoding="utf-8").read().split("\n", 1)[1])
        ex = os.path.join(LEDGER_DIR, "S 4.015 Ghazwat Buwāṭ.md")
        if os.path.exists(ex):
            S("A finished example ledger (`ledger/S 4.015 Ghazwat Buwāṭ.md`)", open(ex, encoding="utf-8").read())
    pages, big = [], []
    for (b, v), pp in sorted(want.items()):
        if SOURCES[b]["kind"] == "hadith":
            if covered.get((b, v)):
                continue
            pages.append((b, v, None))
            continue
        if ntype == "person" and b != "I":
            continue
        if ntype != "person" and (b, v) not in primary:
            continue
        if ntype != "person":
            pp = pp & primary[(b, v)]
        pp = sorted(p for p in pp if p not in covered.get((b, v), set()))
        if not pp:
            continue
        lo, hi = pp[0], pp[-1]
        if b == "S" and ntype != "person" and (not own or lean):
            lo, hi = max(1, lo - 1), hi + 1        # chapter boundaries: the page before and after
        if hi - lo + 1 > 25:
            big.append((b, v, lo, hi))
            continue
        for p in range(lo, hi + 1):
            pages.append((b, v, p))
    if pages:
        body = []
        for b, v, p in pages:
            corp = corpora[b]
            if p is None:
                keys2, rep_, notes_, before = corp.report(v)
                if not keys2:
                    body.append(f"══════ {BOOK_LABEL[b]} no. {v}: not found ══════\n")
                    continue
                rep_ = rep_ or "\n".join((corp.raw(*map(int, k.split(":"))) or ("", ""))[0] for k in keys2)
                if before:
                    rep_ = f"(printed inside no. {before}: read that too, as its chain may carry over)\n" + rep_
                if notes_:
                    rep_ += "\n── taḥqīq (editors' notes) ──\n" + notes_
                body.append(f"══════ {BOOK_LABEL[b]} no. {v} ══════\n" + _TASHKIL.sub("", rep_) + "\n")
                continue
            r = corp.raw(v, p)
            body.append(f"══════ {BOOK_LABEL[b]} {v}:{p} ══════")
            if r is None:
                body.append("(page not present in the EPUB)\n")
                continue
            body.append("── matn ──\n" + _TASHKIL.sub("", r[0]))
            if r[1]:
                body.append("── taḥqīq (editors' apparatus) ──\n" + _TASHKIL.sub("", r[1]))
            body.append("")
        S(f"Source pages not yet ledgered ({len(pages)}; vocalisation stripped — use `--page … --tashkil` to copy a quotation)",
          _wrap("\n".join(body)))
    if big:
        S("Long chapters — not printed here", "\n".join(
            f"- {BOOK_LABEL[b]} {v}:{lo}–{hi} ({hi - lo + 1} pages). Build its ledger in parts at the chapter's own "
            f"sections (ledger skill), writing each part's pages to a file first: "
            f"`python3 audit.py --page {b} {v}:{lo}-{min(hi, lo + 14)} --out review/src.txt`, then the next range."
            for b, v, lo, hi in big))
    elif not pages and not own:
        S("Source pages", "(none found from the note's citations — locate the chapter with `python3 audit.py --page …`)")

    # assemble with a table of contents giving line numbers, so a reader can open one part with offset/limit
    blocks, line = [], 1
    toc_len = len(sec) + 5
    starts = []
    cur = toc_len + 1
    for title, body in sec:
        starts.append(cur)
        cur += 2 + body.count("\n") + 1
    out = [f"# Packet — {name}", "",
           "Generated by `python3 audit.py --packet`. Read this instead of hunting for files. Sections, each opening "
           "with a ━━━━ line (line numbers, for Read with offset/limit):", ""]
    out += [f"- line {st}: {t}" for st, (t, _) in zip(starts, sec)]
    assert len(out) == toc_len - 1, (len(out), toc_len)
    out.append("")
    for title, body in sec:
        out += [f"━━━━━━━━ {title} ━━━━━━━━", "", body.rstrip("\n"), ""]
    os.makedirs(REVIEW_DIR, exist_ok=True)
    path = os.path.join(REVIEW_DIR, f"{name}.packet.md")
    final = "\n".join(out) + "\n"
    open(path, "w", encoding="utf-8").write(final)
    n = final.count("\n")
    print(f"wrote {os.path.relpath(path, VAULT_DIR)} ({n} lines; own ledgers {len(own)}, "
          f"mentions {len(mentions)}, source pages {len(pages)})")
    return 0


def renumber_ledger(fname):
    """Give every entry whose id is not yet final (a placeholder such as S4.15.t1, or a number already used
    on that page) the next free number on its page, and carry the change into ledger/QUESTIONS.md. Ids that
    are already well-formed and unique are never changed, so references to them stay valid."""
    path = fname if os.path.exists(fname) else os.path.join(LEDGER_DIR, os.path.basename(fname))
    if not os.path.exists(path):
        sys.exit(f"No ledger {fname!r}")
    text = open(path, encoding="utf-8").read()
    lines, mapping = text.split("\n"), {}
    heads = []
    for i, line in enumerate(lines):
        m = _LEDGER_HEAD.match(line)
        if not m:
            if line.startswith("### "):
                print(f"  line {i + 1}: not an entry heading, left alone: {line[:70]}")
            continue
        b, a, pg, old, rest = m.groups()
        heads.append((i, f"{b}{a}" + (f".{pg}" if pg else ""), old, rest))
    used, seen = defaultdict(set), set()
    for i, base, old, rest in heads:
        if re.fullmatch(r"\d{2,3}", old) and (base, old) not in seen:
            used[base].add(int(old))
            seen.add((base, old))
    seen = set()
    for i, base, old, rest in heads:
        if re.fullmatch(r"\d{2,3}", old) and (base, old) not in seen:
            seen.add((base, old))
            continue
        n = 1
        while n in used[base]:
            n += 1
        used[base].add(n)
        new = f"{base}.{n:02d}"
        oldid = f"{base}.{old}"
        if re.fullmatch(r"\d{2,3}", old):
            print(f"  {oldid} occurs more than once; the later one became {new} (check references to it by hand)")
        else:
            mapping[oldid] = new
        lines[i] = f"### {new}{rest}"
    if not mapping and "\n".join(lines) == text:
        print("Nothing to renumber.")
        return 0
    def apply(t):
        ph = {}
        for k, (o, n) in enumerate(sorted(mapping.items(), key=lambda x: -len(x[0]))):
            tok = f"\x00{k}\x00"
            t = re.sub(r"(?<![\w.])" + re.escape(o) + r"(?![\w])", tok, t)
            ph[tok] = n
        for tok, n in ph.items():
            t = t.replace(tok, n)
        return t
    head_end = next((i for i, l in enumerate(lines) if l.startswith("### ")), len(lines))
    new_text = apply("\n".join(lines[:head_end])) + "\n" + "\n".join(
        l if l.startswith("### ") else apply(l) for l in lines[head_end:])
    open(path, "w", encoding="utf-8").write(new_text if head_end else new_text.lstrip("\n"))
    q = os.path.join(LEDGER_DIR, "QUESTIONS.md")
    if os.path.exists(q):
        qt = open(q, encoding="utf-8").read()
        nq = apply(qt)
        if nq != qt:
            open(q, "w", encoding="utf-8").write(nq)
            print("  also updated ledger/QUESTIONS.md")
    for o, n in mapping.items():
        print(f"  {o} → {n}")
    changed = sum(1 for x, y in zip(text.split("\n"), new_text.split("\n")) if x != y and x.startswith("### "))
    print(f"Renumbered {changed} entr{'y' if changed == 1 else 'ies'} in {os.path.relpath(path, VAULT_DIR)}.")
    return 0


def print_pages(args):
    # Vocalisation marks are dropped unless --tashkil is given: they cost a reader-model about a quarter
    # of the Ṣaḥīḥayn's text and carry nothing a claim rests on. Use --tashkil to copy a «…» quotation.
    out = open(args.out, "w", encoding="utf-8") if args.out else None

    def print(*a, **k):                                       # noqa: A001 — local shadow, this function only
        if not args.tashkil:
            a = tuple(_TASHKIL.sub("", x) if isinstance(x, str) else x for x in a)
        builtins.print(*a, **({**k, "file": out} if out else k))
    corpora = make_corpora(load_or_build_indices(force=args.reindex))
    book = args.page[0].upper()[:1]
    if book not in SOURCES:
        sys.exit("--page takes S (Subul al-Hudā), I (al-Iṣābah), B (al-Bidāyah) then vol:page[-page] …, "
                 "or K (al-Bukhārī) / M (Muslim) then ḥadīth numbers")
    corp = corpora[book]
    for ref in args.page[1:]:
        if SOURCES[book]["kind"] == "hadith":
            keys, report, notes, before = corp.report(int(ref)) if ref.isdigit() else ([], None, "", None)
            if not keys:
                print(f"══════ {BOOK_LABEL[book]} no. {ref}: not found (no report of this number in the EPUB) ══════\n")
                continue
            pages = [tuple(map(int, k.split(":"))) for k in keys]
            if report and not args.whole_pages:
                print(f"══════ {BOOK_LABEL[book]} no. {ref} — {', '.join(keys)} ══════")
                if str(int(ref)).translate(_AR_DIGITS) not in report:
                    print("(this edition does not print this number: it is shared with or misprinted as the one shown)")
                if before:
                    print(f"(printed inside the paragraph of no. {before}: read that too, as its chain may carry over)")
                print(report)
                if notes:
                    print("── taḥqīq (editors' notes) ──\n" + notes)
                print()
                continue
            print(f"══════ {BOOK_LABEL[book]} no. {ref} — on {', '.join(keys)} (other reports may share these pages) ══════")
        else:
            m = re.fullmatch(r"(\d+):(\d+)(?:[-–](\d+))?", ref)
            if not m:
                sys.exit(f"Bad page reference {ref!r}; use vol:page or vol:page-page")
            v, a = int(m.group(1)), int(m.group(2))
            pages = [(v, p) for p in range(a, int(m.group(3) or a) + 1)]
        for v, p in pages:
            r = corp.raw(v, p)
            print(f"══════ {BOOK_LABEL[book]} {v}:{p} ══════")
            if r is None:
                print("(page not present in the EPUB)\n")
                continue
            print("── matn ──\n" + r[0])
            if r[1]:
                print("── taḥqīq (editors' apparatus) ──\n" + r[1])
            print()
    if out:
        out.close()
        builtins.print(f"wrote {args.out} ({sum(1 for _ in open(args.out, encoding='utf-8'))} lines)")
    return 0


def run(args):
    if args.page:
        return print_pages(args)
    if args.exists:
        _, aliases = load_notes()
        for name in args.exists:
            target = aliases.get(name)
            print(("OK  " if target else "--  ") + name + (f"   → [[{target}|{name}]]" if target and target != name else ""))
        return 0
    if args.questions:
        return print_questions(load_notes()[0])
    if args.renumber:
        return renumber_ledger(args.renumber)
    if args.packet:
        notes_, aliases_ = load_notes()
        nm = resolve_note(notes_, args.packet)
        if args.parts:
            # The split is written down, so that every part of one verify sees the same one even after
            # an earlier part has edited the note or a ledger. Delete the file to split afresh.
            _, psecs, pgroups = note_parts(notes_[nm]["raw"], own_ledgers(nm, notes_))
            os.makedirs(REVIEW_DIR, exist_ok=True)
            with open(os.path.join(REVIEW_DIR, f"{nm}.parts.json"), "w", encoding="utf-8") as fh:
                json.dump([[psecs[i][0] for i in g] for g in pgroups], fh, ensure_ascii=False)
            for k, g in enumerate(pgroups, 1):
                print(f"part {k}: " + "; ".join(psecs[i][0] for i in g))
            print(f"PARTS {len(pgroups)}")
            return 0
        part = None
        if args.part:
            pm = re.fullmatch(r"(\d+)/(\d+)", args.part)
            if not pm:
                print("--part takes K/N, e.g. --part 2/3")
                return 1
            part = (int(pm.group(1)), int(pm.group(2)))
        return write_packet(nm, notes_, aliases_, make_corpora(load_or_build_indices(force=args.reindex)),
                            part=part, lean=args.lean)
    if args.sahihayn:
        notes_, _ = load_notes()
        return print_sahihayn(resolve_note(notes_, args.sahihayn), notes_,
                              make_corpora(load_or_build_indices(force=args.reindex)))
    if args.where:
        notes_, _ = load_notes()
        return print_where(resolve_note(notes_, args.where), notes_, make_corpora(load_or_build_indices(force=args.reindex)))
    if args.headings:
        return print_headings(args.headings, make_corpora(load_or_build_indices(force=args.reindex)))
    if args.chapters or args.owed:
        notes_, _ = load_notes()
        nm = resolve_note(notes_, args.chapters or args.owed)
        found = person_chapters(nm, notes_)
        if args.owed:            # for rewrite-queue.sh: one Subul chapter per line, then OWED <n>
            owed = chapter_owed(found)
            for c in owed:
                print(f"S {c['vol']}:{c['first']}-{c['last']}\t{c['heading']}")
            print(f"OWED {len(owed)}")
            return 0
        fm_ = notes_[nm]["fm"]
        print("\n".join(chapter_lines(found)) + "\n\nWhat a reader expects (docs/coverage.md):\n"
              + coverage_checklist(fm_.get("type", "?"), "prophet" in [str(t) for t in (fm_.get("tags") or [])]))
        return 0
    if args.find_report:
        return find_report(args.find_report, make_corpora(load_or_build_indices(force=args.reindex)))
    if args.readability:
        notes_, _ = load_notes()
        r = readability(notes_[resolve_note(notes_, args.readability)]["raw"])
        print(" · ".join(f"{k.replace('_', ' ')} {v}" for k, v in r.items() if k != "restyle"))
        print("RESTYLE " + ("yes" if r["restyle"] else "no"))
        return 0
    if args.voice:
        for b, n in sorted(load_notes()[0].items()):
            if voice_findings(b, n["raw"]):
                print(b)
        return 0
    if args.ledger:
        n, bad = check_ledgers(make_corpora(load_or_build_indices(force=args.reindex)))
        for line in bad:
            print("  " + line)
        print(f"Ledger snippets: {n} checked, {len(bad)} problem(s)")
        return 1 if bad else 0
    print("=== Nabiwiki Knowledge Graph & Citation Audit ===\n")
    indices = load_or_build_indices(force=args.reindex)
    notes, aliases = load_notes()
    auditor = Auditor(indices, notes, aliases)

    only = resolve_note(notes, args.note or args.sheet) if (args.note or args.sheet) else None

    # ── structural ────────────────────────────────────────────────────────
    hub_orphans = []
    hub = notes.get("The Sīrah")
    if hub:
        hub_links = set(re.findall(r"\[\[([^\|\]#]+)(?:#[^\|\]]+)?(?:\|[^\]]+)?\]\]", hub["raw"]))
        hub_orphans = [b for b in notes if b != "The Sīrah" and b not in hub_links]

    total_links, unresolved, multiline = 0, defaultdict(list), []
    cite_total = Counter()
    out_of_bounds = []
    missing_fm, missing_fields, missing_ps, bad_yaml = [], [], [], []
    try:
        import yaml   # Quartz parses frontmatter as strict YAML; parse_frontmatter above is lenient
        loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)      # libyaml where built: ten times faster
    except ImportError:
        yaml = None
    for b, n in notes.items():
        raw = n["raw"]
        for bad in re.findall(r"\[\[[^\]]*\n[^\]]*\]\]", raw):
            multiline.append((b, bad.replace("\n", "\\n")))
        for t in re.findall(r"\[\[([^\|\]#\n]+)(?:#[^\|\]]+)?(?:\|[^\]]+)?\]\]", raw):
            total_links += 1
            if t.strip() not in aliases:
                unresolved[t.strip()].append(b)
        for ln, line in enumerate(raw.split("\n"), 1):
            for c in parse_citations(line):
                for hn in c.numbers:
                    cite_total[c.book] += 1
                    if str(hn) not in auditor.corp[c.book].hadith:
                        out_of_bounds.append((b, ln, f"{BOOK_LABEL[c.book]} no. {hn}", c.text.strip()))
                for v, a, bb in c.refs:
                    cite_total[c.book] += 1
                    for p in sorted({a, bb}):
                        if not auditor.corp[c.book].has(v, p):
                            out_of_bounds.append((b, ln, f"{BOOK_LABEL[c.book]} {v}:{p}", c.text.strip()))
        fm = n["fm"]
        if not fm:
            missing_fm.append(b); continue
        if yaml:
            fm_text = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL).group(1)
            try:
                yaml.load(fm_text, Loader=loader)
            except yaml.YAMLError as e:
                mark = getattr(e, "problem_mark", None)
                where = f"line {mark.line + 2}" if mark else "?"
                bad_yaml.append((b, where, getattr(e, "problem", None) or str(e).splitlines()[0]))
        for req in ("title", "arabic", "type", "tags"):
            if req not in fm:
                missing_fields.append((b, req))
        if fm.get("type") not in ("index", "source") and "primary_source" not in fm:
            missing_ps.append(b)

    alias_collisions, search_cfg_errors = alias_report(notes, load_search_config())

    # ── content triage ───────────────────────────────────────────────────
    findings = {}
    if not args.no_content:
        targets = [only] if only else list(notes)
        for k, b in enumerate(targets):
            findings[b] = auditor.audit_note(b)
            if not only and sys.stderr.isatty():
                print(f"\r  content triage {k + 1}/{len(targets)}", end="", file=sys.stderr)
        if not only and sys.stderr.isatty():
            print("\r" + " " * 40 + "\r", end="", file=sys.stderr)

    kinds = Counter(f.kind for fs in findings.values() for f in fs)

    # ── report ───────────────────────────────────────────────────────────
    print(f"Content notes: {len(notes)}   sources: " + ", ".join(
        f"{BOOK_LABEL[k]} ({len(c.hadith) or len(c.pages)} {'ḥadīths' if c.hadith else 'pages'})"
        for k, c in auditor.corp.items()) + "\n")
    print("-" * 64)
    print("STRUCTURE")
    print(f"  Hub completeness       {'PASS' if not hub_orphans else f'FAIL ({len(hub_orphans)} orphans)'}")
    print(f"  Wrapped links          {'PASS' if not multiline else f'FAIL ({len(multiline)})'}")
    print(f"  Citation bounds        " + ", ".join(f"{BOOK_LABEL[k]} {cite_total[k]}" for k in SOURCES)
          + f" refs; out of bounds {len(out_of_bounds)}")
    print(f"  Wikilinks              {total_links} total, {len(unresolved)} unresolved targets (by design)")
    print(f"  Frontmatter            missing FM {len(missing_fm)}, missing fields {len(missing_fields)}, "
          f"missing primary_source {len(missing_ps)}")
    print(f"  Frontmatter YAML       " + ("not checked (PyYAML missing)" if yaml is None else
                                         "PASS" if not bad_yaml else f"FAIL ({len(bad_yaml)})"))
    alias_bad = len(alias_collisions) + len(search_cfg_errors)
    print(f"  Alias collisions       {'PASS' if not alias_bad else f'FAIL ({len(alias_collisions)} unsettled, {len(search_cfg_errors)} errors in site_search.json)'}")
    if findings:
        print("CONTENT TRIAGE  (prompts for a human reader, not verdicts)")
        for k in ("number", "term", "phrase", "quote", "apparatus", "uncited", "other-work", "scope", "voice", "spelling"):
            print(f"  {k:<11} {kinds.get(k, 0)}")
        hinted = sum(1 for fs in findings.values() for f in fs if f.hint.startswith("found at"))
        print(f"  …of which the missing item occurs within {NEAR} pages of the citation: {hinted}")
    print("-" * 64 + "\n")

    if bad_yaml:
        print(f"Invalid frontmatter YAML — Quartz will refuse to build ({len(bad_yaml)}). "
              "Quote a value that contains ': ' or starts with a special character:")
        for b, where, prob in bad_yaml:
            print(f"  - {b} ({where}): {prob}")
        print()
    if hub_orphans:
        print(f"Orphaned notes not linked from The Sīrah.md ({len(hub_orphans)}):")
        for o in sorted(hub_orphans):
            print(f"  - [[{o}]]")
        print()
    if multiline:
        print(f"Wrapped links ({len(multiline)}):")
        for b, s in multiline:
            print(f"  - {b}: {s}")
        print()
    if out_of_bounds:
        print(f"Out-of-bounds citations ({len(out_of_bounds)}):")
        for b, ln, key, txt in (out_of_bounds if args.citations else out_of_bounds[:15]):
            print(f"  - {b} L{ln}: {key} not in EPUB   [{txt[:70]}]")
        if len(out_of_bounds) > 15 and not args.citations:
            print(f"  … {len(out_of_bounds) - 15} more (--citations for all)")
        print()
    if alias_collisions or search_cfg_errors:
        print(f"Alias collisions ({len(alias_collisions)}) — give the name to one note, or settle it in "
              f"site_search.json (\"primary\": one note owns the redirect; \"ambiguous\": a disambiguation page):")
        for sl, msg in alias_collisions:
            print(f"  - /{sl}: {msg}")
        for e in search_cfg_errors:
            print(f"  - site_search.json: {e}")
        print()
    if missing_fields or missing_ps:
        for b, f in missing_fields[:10]:
            print(f"  missing {f}: {b}")
        for b in missing_ps[:10]:
            print(f"  missing primary_source: {b}")
        print()
    if args.links:
        pool = list(notes) + list(aliases)
        print(f"Unresolved wikilink targets ({len(unresolved)}):")
        for t, src in sorted(unresolved.items(), key=lambda x: -len(x[1])):
            close = difflib.get_close_matches(t, pool, n=2, cutoff=0.7)
            print(f"  - [[{t}]] ×{len(src)} ({', '.join(src[:2])}{'…' if len(src) > 2 else ''})"
                  + (f" → did you mean {close}?" if close else ""))
        print()

    if findings:
        if only or args.content:
            for b in ([only] if only else sorted(findings, key=lambda x: -len(findings[x]))):
                fs = findings[b]
                if not fs:
                    continue
                print(f"── {b} ({len(fs)} findings)")
                for f in fs:
                    print(f.fmt())
                for ln, line in enumerate(expand_footnotes(notes[b]["raw"]), 1):
                    if not re.match(r"\s*primary_source:", line) and any(c.broad() for c in parse_citations(line)):
                        print(f"  L{ln:<4} not content-checked: a cited range is over {BROAD_RANGE} pages")
                print()
        else:
            ranked = sorted(findings.items(), key=lambda x: -len(x[1]))[:15]
            print("Notes with the most content findings (use --note NAME for detail):")
            for b, fs in ranked:
                c = Counter(f.kind for f in fs)
                print(f"  {len(fs):>4}  {b}   " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
            print()

    if args.report and findings:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as f:
            f.write("# Content triage\n\nGenerated by `audit.py --report`. Each item is a prompt for a human "
                    "reader to check against the cited page; none is a verdict.\n\n")
            for b in sorted(findings, key=lambda x: -len(findings[x])):
                fs = findings[b]
                if not fs:
                    continue
                f.write(f"## {b} ({len(fs)})\n\n```\n" + "\n".join(x.fmt() for x in fs) + "\n```\n\n")
        print(f"Wrote triage report → {args.report}")

    if args.sheet:
        path = write_sheet(auditor, only, findings.get(only, []))
        print(f"Wrote source sheet → {os.path.relpath(path, VAULT_DIR)}")

    return 1 if (bad_yaml or hub_orphans or multiline or out_of_bounds or alias_collisions or search_cfg_errors) else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Audit nabiwiki citations, links and claims against the two canonical EPUBs.")
    ap.add_argument("--reindex", action="store_true", help="rebuild the EPUB page index cache")
    ap.add_argument("--links", action="store_true", help="list every unresolved wikilink target")
    ap.add_argument("--citations", action="store_true", help="list every out-of-bounds citation")
    ap.add_argument("--note", metavar="NAME", help="full content findings for one note")
    ap.add_argument("--content", action="store_true", help="full content findings for every note")
    ap.add_argument("--no-content", action="store_true", help="structural checks only (fast)")
    ap.add_argument("--report", metavar="PATH", help="write the full content triage as Markdown")
    ap.add_argument("--sheet", metavar="NAME", help="write review/<NAME>.sheet.md for a human verifier")
    ap.add_argument("--page", nargs="+", metavar="REF", help="print pages: S|I|B vol:page[-page] … (e.g. S 6:77-78), "
                    "or K|M ḥadīth numbers (prints the report itself)")
    ap.add_argument("--out", metavar="PATH", help="with --page, write the pages to PATH instead of printing them")
    ap.add_argument("--exists", nargs="+", metavar="NAME", help="say which names (titles or aliases) have a note, for linking")
    ap.add_argument("--packet", metavar="NAME", help="write review/<NAME>.packet.md: everything a rewrite needs, in one file")
    ap.add_argument("--parts", action="store_true", help="with --packet, only say into how many parts a long note splits for verify")
    ap.add_argument("--part", metavar="K/N", help="with --packet, the packet for part K of N: its sections, and only the ledger entries on their pages")
    ap.add_argument("--lean", action="store_true", help="with --packet, for continuing a long chapter's ledger: earlier parts as headers only")
    ap.add_argument("--sahihayn", metavar="NAME", help="the Bukhārī and Muslim reports a note's chapter names, against the K/M entries its ledgers hold")
    ap.add_argument("--chapters", metavar="NAME", help="the chapters Subul al-Hudā and the Ṣaḥīḥayn give to a person, and what a reader expects of the note (docs/coverage.md)")
    ap.add_argument("--where", metavar="NAME", help="the pages of Subul al-Hudā and (from 8:79) al-Bidāyah that name a person, by chapter")
    ap.add_argument("--headings", nargs="+", metavar="WORD", help="find a chapter or section heading in the five books by Arabic words")
    ap.add_argument("--owed", metavar="NAME", help="the Subul chapters about a person that no ledger has read yet (for rewrite-queue.sh)")
    ap.add_argument("--find-report", nargs="+", metavar="WORD", help="find a ḥadīth number in al-Bukhārī or Muslim by a few Arabic words of its text")
    ap.add_argument("--readability", metavar="NAME", help="sentence and paragraph lengths of a note, and whether it needs the restyle pass")
    ap.add_argument("--renumber", metavar="LEDGER", help="renumber a ledger's entry ids (and their mentions in QUESTIONS.md) in one step")
    ap.add_argument("--voice", action="store_true", help="list rewritten notes whose prose narrates its sources (for the restyle-note skill)")
    ap.add_argument("--questions", action="store_true", help="list the notes with open questions in ledger/QUESTIONS.md")
    ap.add_argument("--ledger", action="store_true", help="check that every Arabic snippet in ledger/*.md is verbatim on its page")
    ap.add_argument("--tashkil", action="store_true", help="with --page, keep the vocalisation marks (dropped by default)")
    ap.add_argument("--whole-pages", action="store_true", help="with --page K|M, print the whole pages, not just the report")
    sys.exit(run(ap.parse_args()))
