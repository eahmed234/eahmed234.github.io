#!/usr/bin/env python3
"""chapters.py — the chapters the books give to one person, found from the books' own tables of contents.

Used by `python3 audit.py --chapters "<note>"`. No model, no guess at content: a heading shows only WHERE a
person is treated; the page still has to be read (CLAUDE.md, "Sources").

A Companion's al-Iṣābah entry can be very short on what everyone knows (no. 5752, ʿUmar, stops at his
conversion), while Subul al-Hudā vol. 11 has a chapter on each of the Ten, the Mothers of the Believers and the
Prophet's ﷺ family, and both Ṣaḥīḥs have chapters on many Companions. Those chapters are the person's own
sources as much as the entry is.

chapter_names.json, for what the headings do not show by themselves:
  "names"     {"<note>": ["Arabic name as a heading prints it", …]}   another name than the note's `arabic:`
              (Saʿd b. Abī Waqqāṣ is «سعد بن مالك» at Subul 11:315)
  "headings"  {"<note>": ["words of a heading", …]}   a chapter that is about the person without naming them
              in the usual way («حديث الإفك» for ʿĀʾishah)
  "bare"      {"<note>": ["short name", …]}   short names, Arabic and English, that mean this person in these
              books; without them a search by full name misses most of what the books and ledgers say
"""
import html
import json
import os
import re
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
_MARKS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})
# Words that open a chapter about a person's life or merits (folded spelling).
_ABOUT = ("مناقب", "منقبه", "فضايل", "فضائل", "فضل", "ترجمه", "اسلام", "وفاه", "مولد", "خصائص", "مختصا")
_TITLES = {"سيدنا", "السيده", "بعض", "امير المؤمنين", "ام المؤمنين", "ترجمان القران"}
# First names too common to mean one person when a heading joins them to another's.
_COMMON = {"عبد الله", "عبد الرحمن", "زيد", "سعد", "سعيد", "كعب", "مالك", "عمرو", "انس", "حارثه", "الحارث", "محمد", "ابي", "علي", "موسي"}
_NAMES_FILE = os.path.join(HERE, "chapter_names.json")


def fold(text):
    """Letters only, spelling variants levelled, one space between words; abū/abī/abā alike."""
    t = _MARKS.sub("", html.unescape(re.sub(r"<[^>]+>", "", text))).replace("ﷺ", " ").translate(_FOLD)
    t = " ".join(re.findall(r"[ء-ي]+", t))
    t = re.sub(r"\bابن\b", "بن", re.sub(r"\b([وفبل]?)(?:ابي|ابا)\b", r"\1ابو", t))
    return re.sub(r"\bابو بن\b", "ابي بن", t)          # «أبي بن كعب» is Ubayy, not a kunyah


def _unit(words, i):
    """End of the single name that starts at words[i]: «عبد الله», «ابو بكر», «ام سلمه» are one name."""
    return min(len(words), i + (2 if words[i] in ("عبد", "ابو", "ام", "عبيد") and i + 1 < len(words) else 1))


def name_keys(arabic, extra=()):
    """(full, short): folded names that identify the person — «عمر بن الخطاب» — and the bare first name,
    which counts only right after a word like «فضل»."""
    full, short = [], []
    for src in [re.sub(r"\([^)]*\)", " ", str(arabic or ""))] + list(extra):
        w = fold(src).split()
        if w[:2] == ["ام", "المؤمنين"]:
            w = w[2:]
        if not w or w[0] == "بن":                          # an authority known by his father's name
            continue
        i = _unit(w, 0)
        short.append(" ".join(w[:i]))
        if i + 1 < len(w) and w[i] in ("بن", "بنت"):
            full.append(" ".join(w[:_unit(w, i + 1)]))
        elif i < len(w):
            full.append(" ".join(w[:i + 1]))
    return list(dict.fromkeys(full)), list(dict.fromkeys(short))


def about(heading, full, short, joint=False):
    """True if the heading opens a chapter on this person: an «about» word, then titles, then the name.
    «حفصة بنت عمر بن الخطاب» is not about ʿUmar, and «فضائل أبي بكر وعمر» is a joint chapter, not either's own.
    joint (the Ṣaḥīḥayn, where each report is judged by itself): «باب ذكر طلحة» counts, and so does each person of
    «فضائل طلحة والزبير»."""
    w = fold(heading).split()
    if joint:
        for i, x in enumerate(w):
            if x in _ABOUT or (x == "ذكر" and i and w[i - 1] == "باب"):
                rest = " " + " ".join(w[i + 1:]) + " "
                if any(rest.startswith(f" {k} ") or f" و{k} " in rest for k in full):
                    return True
                if any(re.match(rf" {re.escape(k)} (?!بن |بنت )", rest) or re.search(rf" و{re.escape(k)} (?!بن |بنت )", rest)
                       for k in short if k not in _COMMON):
                    return True
    prophet = heading.rstrip().endswith("ﷺ")            # «فضائل موسى ﷺ»: the prophet, not a namesake
    for i, x in enumerate(w):
        if x not in _ABOUT:
            continue
        j = i + 1
        while j < len(w):
            rest = " ".join(w[j:]) + " "
            if any(rest.startswith(k + " ") for k in full):
                return True
            for k in short:
                if rest.startswith(k + " "):
                    nxt = w[j + len(k.split())] if j + len(k.split()) < len(w) else ""
                    if nxt not in ("بن", "بنت") and not (nxt.startswith("و") and len(nxt) > 2) and (nxt or not prophet):
                        return True
            # a kunyah before the name: «امير المؤمنين ابو الحسن علي بن ابي طالب»
            if w[j] in _TITLES:
                j += 1
            elif " ".join(w[j:j + 2]) in _TITLES:
                j += 2
            elif w[j] == "ابو" and j + 1 < len(w):
                j += 2
            else:
                break
    return False


def read_toc(path):
    """[(depth, heading, file)] in reading order, from the EPUB's nav.xhtml."""
    with zipfile.ZipFile(path) as z:
        nav = z.read("OEBPS/nav.xhtml").decode("utf-8", errors="ignore")
    out, depth = [], 0
    for m in re.finditer(r'<ol[^>]*>|</ol>|<a[^>]*href="([^"#]+)[^"]*"[^>]*>(.*?)</a>', nav, re.S):
        if m.group(0).startswith("<ol"):
            depth += 1
        elif m.group(0) == "</ol>":
            depth -= 1
        else:
            out.append((depth, html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(), m.group(1)))
    return out


def bare_names(note):
    """Compiled patterns for the short names that mean this person («عائشة», "ʿĀʾishah"), from
    chapter_names.json "bare": [(is_arabic, pattern)]. A short name inside someone else's lineage does not count
    («عبد الله بن عمر», "Muḥammad b. ʿUmar"), nor one that a lineage follows («عمر بن عبد العزيز»)."""
    if not os.path.isfile(_NAMES_FILE):
        return []
    out = []
    for n in json.load(open(_NAMES_FILE, encoding="utf-8")).get("bare", {}).get(note, []):
        if re.match("[\u0621-\u064a]", n):
            out.append((True, re.compile(r"(?<!\bبن )(?<!\bبنت )(?<!\bابو )(?<!\bام )(?<![\u0621-\u064a])[وفبل]?" + re.escape(fold(n))
                                         + r"(?![\u0621-\u064a])(?! بن\b)(?! بنت\b)")))
        else:
            out.append((False, re.compile(r"(?<!\bb\. )(?<!\bbint )(?<!Abū )(?<!Umm )(?<!Abī )(?<![\w\-ʿʾ])" + re.escape(n)
                                          + r"(?![\w\-ʿʾ])(?! b\. )(?! bint )")))
    return out


def settings(note):
    """(extra names, headings) that chapter_names.json gives this note."""
    if not os.path.isfile(_NAMES_FILE):
        return [], []
    cfg = json.load(open(_NAMES_FILE, encoding="utf-8"))
    return cfg.get("names", {}).get(note, []), [fold(h) for h in cfg.get("headings", {}).get(note, [])]


def heading_pages(path, pages):
    """[((vol, page), heading)] in page order. pages: the index {"vol:page": [file, …]} of audit.py."""
    at = {}
    for key, files in pages.items():
        for f in [files] if isinstance(files, str) else files:
            at[f] = tuple(map(int, key.split(":")))
    out = [(at["OEBPS/" + f], " ".join(_MARKS.sub("", h).split())) for _, h, f in read_toc(path) if "OEBPS/" + f in at]
    return sorted(out, key=lambda x: x[0])


def heading_at(starts, vol, page):
    """The last heading that opens on or before this page of the same volume, preferring a chapter's («الباب …»)."""
    best = chapter = None
    for (v, p), h in starts:
        if (v, p) > (vol, page):
            break
        if v == vol:
            best = h
            if fold(h).startswith(("الباب", "جماع", "ذكر", "فصل", "سنه", "خلافه")):
                chapter = h
    return chapter or best or f"(vol. {vol}, before its first heading)"


def find(note, arabic, sources, page_re, hadith_start, file_order):
    """[{book, heading, vol, first, last, sections, numbers}] for S, K and M: the chapters about this person.
    sources: {book: EPUB path}. numbers: the ḥadīths a K/M chapter holds."""
    extra, heads = settings(note)
    full, short = name_keys(arabic, extra)
    digits = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    found = []
    for book in "SKM":
        path = sources.get(book)
        if not path or not os.path.isfile(path) or not (full or short):
            continue
        toc = read_toc(path)
        hits = [i for i, (_, h, _) in enumerate(toc) if about(h, full, short, joint=book in "KM")
                or any(x in fold(h) for x in heads)]
        if not hits:
            continue
        with zipfile.ZipFile(path) as z:
            files = sorted((n for n in z.namelist() if n.startswith("OEBPS/text/")), key=file_order)
            at = {f: i for i, f in enumerate(files)}

            def page(f):
                m = page_re.search(z.read(f).decode("utf-8", errors="ignore"))
                return (int(m.group(1)), int(m.group(2))) if m else None
            done = -1
            for i in hits:
                if i <= done:                 # a sub-heading of a chapter already taken
                    continue
                depth, head, f = toc[i]
                j = i + 1
                while j < len(toc) and toc[j][0] > depth:
                    j += 1
                done = j - 1
                a = at.get("OEBPS/" + f)
                b = at.get("OEBPS/" + toc[j][2]) if j < len(toc) else len(files) - 1
                if a is None or b is None or page(files[a]) is None:
                    continue
                first, last = page(files[a]), page(files[max(a, b)]) or page(files[a])
                if last[0] != first[0]:       # the next chapter opens another volume
                    last = first
                numbers = []
                if book in hadith_start:
                    for f2 in files[a:max(b, a + 1)]:
                        data = z.read(f2).decode("utf-8", errors="ignore")
                        for para in re.findall(r"<p(?![^>]*hamesh)[^>]*>(.*?)</p>", data, re.S):
                            t = html.unescape(re.sub(r"<[^>]+>", "", para)).strip()
                            m = hadith_start[book].match(t)
                            if m:
                                numbers.append(int(m.group(1).translate(digits)))
                found.append({"book": book, "heading": " ".join(_MARKS.sub("", head).split()), "vol": first[0], "first": first[1],
                              "last": last[1], "sections": [" ".join(_MARKS.sub("", h).split()) for _, h, _ in toc[i + 1:j]],
                              "numbers": sorted(set(numbers))})
    return found
