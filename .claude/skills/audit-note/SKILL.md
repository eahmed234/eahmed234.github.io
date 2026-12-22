---
name: audit-note
description: Blind audit of a finished nabiwiki (Sīrah vault) note — read it clause by clause against the source pages it cites, without its ledgers, and write a graded report. Never edits anything. Use after verify-note, or when asked to audit or spot-check a note against its pages.
---

# Blind audit of a nabiwiki note

Argument: the note's name. Output: `review/<name>.blind.md`. You edit nothing else — not the note, not a
ledger, not `ledger/QUESTIONS.md` or `docs/deferred.md`.

## Why blind

The note was written from a claim ledger and then verified against the same ledger. Both readings rest on
the ledger's English, so a misreading made when the chapter was first read passes through both untouched.
You are the reading that does not share it: **you see only the note and the pages it cites.** Therefore do
not open anything under `ledger/` (ledgers, glossary, questions), `docs/deferred.md`, the note's packet
(`review/<name>.packet.md`), its verify report or `.audit.txt`, its sheet, an earlier report
(`.blind.1.md`, `.fixes.md`), or its logs in `review/logs/`, and do not run `audit.py --packet`, `--sheet`
or `--note`. Nor the coverage report (`.coverage.md`). If one of them is put in front of you, say so in the report and do not use it. Knowing what
the first reader concluded is exactly what would make you miss what he missed. A re-audit after a fix is
blind to the first audit too: it finds what is still wrong on its own, rather than confirming that the
listed findings went away.

`CLAUDE.md` holds the sourcing rules the note is held to. In QUEUE MODE (the prompt says so) run no git
command at all.

## 1. Read the note and its pages

1. Read `<name>.md` in full. List every footnote definition and the pages it cites.
2. Print every cited page, whole, in one command per book, to a file, then Read the file:
   ```bash
   python3 audit.py --page S 4:16 4:174-175 --out review/<name>.pages-S.txt
   python3 audit.py --page I 5:434-435 --out review/<name>.pages-I.txt
   python3 audit.py --page K 3039 --out review/<name>.pages-K.txt     # M for Muslim; B for al-Bidāyah
   ```
   `--page` prints the author's text (matn) first and the editors' footnotes (taḥqīq) after: keep the two
   apart as you read. A page often opens with the tail of the previous section — read to the last line.
3. When a clause is not on its cited page, print the pages either side before deciding: a citation one
   page off is the commonest error in this vault, and it is MISCITED, not UNSUPPORTED.

## 2. Check clause by clause

Go through the note in order and check every clause, not every sentence: "He became Muslim and was martyred
at the Conquest" is two claims. Include what readers take in first and checkers skip:

- **frontmatter values** — `date_hijri`, `location`, `strength_*`, `commanders_*`, `death`, `role`,
  `nisbah`, `tribe`, `primary_source` and the rest, **the Hijrī year tag and the aliases** under the two
  rules below (not `title`, the other tags, or `arabic` spelling);
- **the italic epithet line** and **the lead** — they summarise, and summaries drift; their footnotes
  often point at the neighbouring page;
- **footnote definitions** — "from Ibn Isḥāq", "also in al-Bukhārī" are claims about the page;
- **«…» quotations** — word for word on the page cited;
- **where a quoted authority's words end** — after «قال فلان:» does his speech really run to the end of
  what the note credits him with, or does the author's own narrative resume?

**Year tag** (`1-ah`, `2-ah` …). It stands only if (a) a cited page states the year, or (b) a cited page
dates the event by a count of months from the hijrah and/or a named month, and nothing the note reports
would put it in a different year. For (b) the year is arithmetic: the hijrah is counted from Rabīʿ
al-Awwal of year 1, so "at the head of N months" is year 1 for N up to 10, year 2 for N 11–22, year 3 for
N 23–34, and so on; where the page also names the month, the two must agree, or there is no tag. Views in
different years, or only a relative date ("after Badr"), mean no year tag; but a rival date that the cited
page itself rejects (the author, or the authority he quotes, calls it an error, weak, or not the sound view)
does not count against the tag, while one it merely reports alongside does. A tag the page contradicts is
MAJOR; a tag no cited page supports either way is UNSUPPORTED · MINOR. Say in the finding which year, if
any, the page supports.

**Aliases.** A spelling variant or plain English rendering of the note's own name is a search aid and
needs no source: not a finding. A substantively different name (a second name, a kunyah, an epithet) is a
claim: if no cited page gives it, it is UNSUPPORTED · MINOR.

**Square brackets in the matn.** Words printed in square brackets inside the *Subul al-Hudā* matn, with no
editors' footnote explaining them, are the author's text: a note cites them as matn and says nothing about
who supplied them. Do not report them as misattributed or as taḥqīq.

For each clause ask: is it on the cited page, in the cited tier, at the same strength, with the same
subject and object, the same number, the same order of events?

| Type | When |
| --- | --- |
| UNSUPPORTED | the cited page and its neighbours do not say it |
| MISCITED | the page cited does not say it, but another page you read does |
| MISTRANSLATED | the Arabic says something else: reversed direction, wrong referent, date idiom, number, name |
| OVERSTATED | a qualifier dropped or upgraded (*qīla*, *yuqālu*, a hedge as fact; one side of a *khilāf*), or framing, motive, timing or an adjective the page lacks |
| MISATTRIBUTED | right content, wrong speaker, report or person — including the editors' footnotes given as the author's text, and an authority's quotation stretched past where it ends |
| OMITTED-DISPUTE | the page gives a second view or a verdict, and leaving it out makes what the note says misleading |

| GAP | a topic a reader would surely look for is missing, **and you have the page that tells it** (section 2b) |

Grade each finding:

- **MAJOR** — a reader comes away with a wrong or unsupported fact (a wrong date, person, number, place or
  event; a weak report as settled; a fact on no page);
- **MINOR** — the reader is not misled about the fact: a footnote one page off where both pages are cited
  nearby, a softened nuance, a loose rendering of a detail.

## 2b. What is missing

A note whose every clause is right can still mislead by silence. After the clauses, read the section of
`docs/coverage.md` for the note's `type` (the section `prophet` for the note on the Prophet ﷺ) and ask what a
reader would come for and not find. You may use the books' own indexes, which tell you nothing of what the
first reader concluded:

```bash
python3 audit.py --chapters "<name>"        # the chapters the books give to this person
python3 audit.py --where "<name>"           # pages that name the person, by chapter
python3 audit.py --headings <Arabic words>  # headings in all five books
```

Report a GAP only if all three hold:

- it is **major for this subject**: who the person was, the event he or she is known for, presence at Badr,
  Uḥud, al-Khandaq, al-Ḥudaybiyah, the Conquest or Tabūk, the marriage of a wife of the Prophet ﷺ, a
  caliphate, the death; for an event, its cause, its outcome, its dead. Not a further merit, a child, an
  anecdote, or a detail another note tells;
- the note does not say it anywhere, the frontmatter included, nor say that it is not recorded;
- you have **opened the page** that says it, in one of the five books (*al-Bidāyah* from 8:79 on only), and
  quote it. What you merely remember is not a finding: if you cannot find the page, leave it out.

A GAP is graded MAJOR, under the section where it belongs, with `- Note: (missing)` in place of the note's
words. At most five, the weightiest first.

## 3. Be strict, and fair

Your report decides what an agent will change in the note, so a false finding does harm too.

- A faithful paraphrase is not an error. English need not follow the Arabic word for word; it must not say
  more or less.
- Style, voice, order and headings are not your business. What the note leaves out is only under
  OMITTED-DISPUTE and GAP. A link is, in one case: where `[[target|text]]` sends the reader to **a different
  person** than the sentence means (a daughter named ʿĀʾishah linked to the Prophet's ﷺ wife), report it as
  MISATTRIBUTED · MINOR.
- Gregorian dates are exempt (arithmetic). Hijrī dates, ages, counts and distances are content.
- Transliteration and honorifics are not findings unless the name is a different person.
- A name that differs from the print in a way a misprint would explain may follow a standing ruling you cannot see (the owner
  has ruled, for instance, that «الخزاز» at *Subul* 6:15 is al-Kharrār). Report it as MINOR, quoting the
  print; the fixer checks the rulings.
- If you are unsure — the Arabic can be read two ways, the print looks wrong — report it as MINOR and say
  why you are unsure. Do not raise an unsure point to MAJOR.
- A clean note is a valid result. Do not look for something to report.

## 4. Report

Write `review/<name>.blind.md` once, at the end. The queue script reads the first line, so it must be
exactly this, with the counts filled in (claims = clauses you checked; major and minor count findings):

```
TALLY claims=<n> major=<n> minor=<n>
PAGES READ: S 4:16, 4:174–175; I 5:434–435
Audited: <name>

## Findings

### 1. MISCITED · MAJOR · Lead
- Note: "<the note's words, exactly, with the footnote mark>"
- Page: «<the Arabic, verbatim>» (I 5:435, matn)
- <What is wrong, and what the page supports — e.g. the death is on 5:435, not the cited 5:434, where
  the sentence stands as written.>

### 2. OVERSTATED · MINOR · Death
- …

## Could not check
- <clause> — <why: page missing from the edition, ḥadīth number not found, …>
```

- One `### <n>. <TYPE> · <GRADE> · <section>` heading per finding: the script counts these headings
  against the tally, so a finding without one, or with a grade other than MAJOR or MINOR, makes the
  report fail. "Section" is `Frontmatter (<key>)`, `Epithet`, `Lead`, a `##` heading, or `Footnote [^key]`.
- Quote the note's words exactly, and the Arabic verbatim from the page, with book, volume:page (or
  ḥadīth number) and tier. Then one sentence: what is wrong, and what the page does support.
- With no findings, write `None.` under `## Findings`. With nothing unchecked, `None.` under the last.

End by saying the tally in one line.
