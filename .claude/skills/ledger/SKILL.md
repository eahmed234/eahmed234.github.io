---
name: ledger
description: Read one source chapter or entry of the nabiwiki (Sīrah vault) corpus once and record it as a claim ledger in ledger/. Use before rewriting a note whose source has no ledger, or when asked to "ledger" a chapter, entry or note.
---

# Build a claim ledger

Argument: a note name (`Ghazwat al-Suwayq`), or a source range (`S 4:174-175`, `I 7:99-100`, `K 3039`).

`CLAUDE.md` holds the sourcing rules; `ledger/README.md` holds the ledger format; `ledger/GLOSSARY.md` holds
standing renderings and rulings. When a note is named, start with `python3 audit.py --packet "<note>"`: it
holds the README, the glossary, a finished example ledger and the source pages, so none of them needs
opening separately. Otherwise read `ledger/README.md` and `ledger/GLOSSARY.md`. This skill is the procedure.

A ledger is the only time the chapter is read. Everything a note may later say has to be in it, and nothing
may be in it that the page does not say.

## 1. Find the source and its limits

- The packet says whether a ledger already covers these pages ("Own ledgers"); without a packet, `ls ledger/`.
  If one does, stop and say so.
- Given a note name, take its `primary_source` and citations as **leads only**.
- **Events (*Subul al-Hudā*).** Write a generous range to a file and find the chapter:
  ```bash
  python3 audit.py --page S 4:170-180 --out review/src.txt
  grep -n "══════\|^الباب\|تنبيه\|شرح غريب\|بيان غريب" review/src.txt
  ```
  The chapter runs from its `الباب` heading to the next. It has a narrative, then *tanbīhāt* (dating,
  disputes, reconciliations, verdicts), then *gharīb*. Look at the first page of the next chapter too: a
  transition back is sometimes there.
- **Ṣaḥābah (*al-Iṣābah*).** The entry runs from its numbered heading to the next numbered heading. Confirm
  the name in the heading is this person, not a namesake.
- **Ṣaḥīḥayn.** For each report the matn names («رواه البخاري») or the taḥqīq numbers, and that the chapter
  relies on: `python3 audit.py --page K 3039 --out review/k3039.txt`. Its entries go in the same ledger,
  under a `## Ṣaḥīḥayn` heading, with ids `K3039.01`, `M1779.01`. Ledger only the reports that bear on
  this chapter's subject. **Commentary printed with a report is not the report**: in the Muslim EPUB the
  editor's notes (often opening «ش» or «قال القاضي…», «قال النووي…») follow the text; an entry taken from
  them is tier `taḥqīq`, and a note cites it as `[^musl1671b]: *Ṣaḥīḥ Muslim*, no. 1671, editor's note
  (taḥqīq)`.
- The packet prints chapters up to 25 pages. For a longer one, or without a packet, print with `--out` and
  read the file with the Read tool. Never print the same pages twice.
- **QUEUE MODE** (the prompt says so): the queue script commits for you — run no git command at all. The
  ledger is the only thing to produce: do not touch the note. Completeness matters more than speed: every
  sentence of the chapter or entry gets an entry, because the note may later say only what is here.
- **Write the ledger in one Write**, or one Write per part of a long chapter. Number the entries as you
  go; if ids come out wrong, fix them all with `python3 audit.py --renumber "<ledger file>"`, never with
  single edits.

## 2. Read and record

Read every page to its last line (pages often open with the tail of the previous section). Write the
ledger as you go, in page order, under plain `##` headings that follow the chapter's own divisions.

- Every sentence of the narrative and of the *tanbīhāt* gets an entry. Do not summarise. The chapter or
  entry heading is the first entry (it often carries a second name: «وهي بدر الأولى»).
- **A snippet stands alone**: it includes its subject, and a gloss includes the word being glossed
  («سفوان … واد معروف», not «واد معروف»).
- **Where a quotation ends.** After «قال فلان:» decide where his words stop and the author's narrative
  resumes. If the sequel reads like the author's usual narrative (the opening formula of a chapter,
  «خرج رسول الله … في شهر كذا»), or would contradict what the same page reports of that authority, make
  it a separate entry, and if you cannot tell, say so under `unsettled:`. Never extend an attribution
  to be safe.
- **Names as printed.** Do not normalise a name to the form you know. If the
  print looks wrong, check `ledger/GLOSSARY.md` for a ruling first (e.g. «الخزاز» at *Subul* 6:15 is
  al-Kharrār; «أبو عمرو» beside Ibn Ḥazm is Abū ʿUmar) and follow it; with none, keep the print, add a `- note:` and treat it as unsettled (below).
- **Copy the Arabic from the file; do not retype it from memory.** Keep each snippet as short as carries the
  claim; mark words left out in the middle with ` … `.
- Give each entry its tier (`matn` / `taḥqīq`) and its kind (`plain`, `qīla`, `khilāf`, `verdict`, `hedge`,
  `via`, `gloss`). A *khilāf* entry holds every side. A verdict names whose it is: the author's own, or
  the one he quotes.
- *Gharīb*: keep only definitions of places, peoples and things. Leave out vocalisation notes.
- Long poetry and bare isnāds may be skipped; say so in the header (`skipped:`).
- Anything you cannot settle (a likely misprint, an unclear referent) goes in a `- note:` and in the
  header's `unsettled:` line. Do not resolve it by guessing. A ruling in `ledger/GLOSSARY.md` or
  `ledger/QUESTIONS.md` (`- [x]` … `→ ruling`) is binding. With none, the English takes the cautious
  reading (as printed, the narrower attribution, no speaker named), and you append one line to
  `docs/deferred.md` under `## <note>` (the note the ledger feeds; `## General` if none; add the section
  at the end if it is missing):
  `- <YYYY-MM-DD> · ledger · <entry id> — <the point>; reading taken: <what the entry says>`.
  Do not add to `ledger/QUESTIONS.md`: the owner has no time to answer points one by one, and only one
  that recurs across notes is raised to him, by the session running the queue.
- **Long chapters** (more than about 25 pages): split at the chapter's own sections into parts
  (`S 4.363a …`, `S 4.363b …`), one file each. Finish and save one part before reading the next.

## 3. Check the English against the Arabic

Re-read each entry: snippet, then rendering. The rendering says what the snippet says and no more.

- a hedge kept as a hedge: «ما علمت أن أحدا…» is "he knew of no one…", not "no one…";
- a passive kept passive: «وجُمع» is "they have been reconciled", with no reconciler named;
- who did what to whom; who asked and who answered;
- "before"/"after" and what follows "because" the right way round;
- date idiom: «لاثنتي عشرة ليلة خلت» is "when twelve nights had passed", not "the twelfth night";
- no adjective, timing ("that morning", "immediately") or motive the snippet lacks;
- an unnamed person stays unnamed; a name the page gives without kunyah or nasab gets none;
- numbers exactly as given, including "about" and "or so";
- recurring phrases as `ledger/GLOSSARY.md` renders them.

## 4. Verify and commit

```bash
python3 audit.py --ledger        # every snippet verbatim on its page — must pass
```

Fill in the header (`pages read`, `taḥqīq`, `feeds`, `skipped`, `unsettled`). In QUEUE MODE skip the
commit — the script commits. Otherwise commit the ledger file (and `docs/deferred.md` if you added to
it) only, following **Git** in `CLAUDE.md`
(branch `drafts`, never push).

## 5. Report

Three lines: the file, the number of entries by kind, and the `unsettled` items (each also in
`docs/deferred.md`).
