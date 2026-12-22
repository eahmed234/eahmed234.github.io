---
name: verify-note
description: Independently verify a rewritten nabiwiki (Sīrah vault) note against its claim ledgers and fix what is wrong. Use after rewrite-note, or when asked to check or verify a note's sourcing.
---

# Verify a nabiwiki note

Argument: the note's name.

You are the second reader, in a session that did not write the note. Assume nothing in the note or its
ledgers is right until you have checked it. `CLAUDE.md` holds the sourcing rules; `ledger/README.md` the
ledger format. You never change the `unverified`/`verified` tags: `verified` is set only by the owner,
after a human spot-check of a batch, and a clean verify never implies it.

## 1. Mechanical checks

```bash
python3 audit.py --packet "<name>"   # the note, its ledgers, questions, glossary — Read this, not the files
python3 audit.py --ledger
python3 audit.py --note "<name>"
```

In QUEUE MODE the prompt says the packet and the audit's output (`review/<name>.audit.txt`) are already
written: read those two files and run none of the three commands above; run no git command at all.

**PART MODE** (the prompt says so; the queue script splits a long note, so that every part is read in
full instead of the whole being sampled). The packet's Summary names your sections, and its own ledgers
are cut down to the entries on the pages those sections cite. Verify **only those sections**, clause by
clause, every one of them — "spot-checked" is not a valid result for a part. Edit only those sections of
the note (and the ledgers); the frontmatter, epithet line and lead belong to part 1. An entry you need
that is not in the packet is in the full ledger in `ledger/`: grep for its id or its page, do not read the
whole file. Write your report to `review/<name>.verify.<k>.md` (the script joins the parts), in the format
of section 5, with a real count on the `Supported` line.

The packet's "old note" section is the note as it now stands. **Collect every fix first, then apply them
all at once** — one Write of the whole note (or one short script), and one per ledger — not a chain of
single Edits: every Edit is a turn that re-sends the whole session.

## 2. Check the ledger entries the note uses

For each entry behind a sentence of the note, read the Arabic snippet, then its English:

- does the English say exactly what the Arabic says — no more, no less?
- is the kind right? Look for *qīla / ruwiya / yuqālu / zuʿima*, a second count or name, a verdict, a
  hedge (*mā ʿalimtu, laʿalla, aẓunnu*) that the entry marks as `plain`;
- is the tier right (`matn` vs `taḥqīq`)?
- direction and idiom: who did what to whom, before/after, passives, «لاثنتي عشرة ليلة خلت».

The snippet is guaranteed to be on the page; whether it was cut so as to change its sense is not. If a
snippet starts or ends oddly, open the page.

## 3. Check the note against the entries

For each sentence or clause — **including the italic epithet line, the lead paragraph, every frontmatter
value and any sentence without a footnote**:

- **supported** — an entry says this, at this strength;
- **overstated** — the entry says less: a `qīla` as fact, one side of a `khilāf`, a dropped verdict, an
  added adjective, timing, motive or connective;
- **misattributed** — right content, wrong page, report or person;
- **unsupported** — no entry says it. Open the cited page once (`python3 audit.py --page …`). If the page
  does say it, the ledger was incomplete: add the entry. If not, the sentence goes.

Also:

- «…» quotations match a snippet word for word;
- small additions: "first", "then", "on the way back", "of Madinah", "himself" — is each in a snippet?
- nothing from a ledger `- note:` appears as a claim or an interpretation;
- a disputed point in the frontmatter shows both sides; a reconciliation is not stated as fact;
- **year tag** (`2-ah`) meets the rule in `CLAUDE.md` (an entry states the year, or dates the event by
  months from the hijrah and/or a named month with nothing in the note pointing elsewhere; months 1–10 →
  year 1, 11–22 → 2, 23–34 → 3…; a rival date the page itself rejects as an error, weak or not the sound view does not count,
  one it merely reports does); if not, correct or remove it. **Aliases**: a substantively different
  name with no entry goes; spelling variants and English renderings of the note's name stay;
- **links** — each wikilink points to the person, tribe, place or event the sentence means, not a namesake
  (Abū Dharr al-Harawī the transmitter is not Abū Dharr al-Ghifārī; "Ibn ʿUmar" beside Ibn Isḥāq and Ibn Saʿd
  may be al-Wāqidī). `link_notes.py` adds links by name, so unlinking a wrong one is not enough: also add the
  phrase to `"skip"` under this note in `link_names.json`, or it comes back. A person or event with a note,
  mentioned and never linked, gets its link;
- names are as the ledger prints them, and recurring phrases follow `ledger/GLOSSARY.md`;
- **attribution scope** — for each `via` entry, re-read the Arabic: do the authority's words really run to
  the end of the snippet, or does the author's own narrative resume? If it can be read both ways, take the
  narrower attribution and defer it (section 4);
- **voice** — `audit.py --note` must show `voice 0`: restate any sentence that narrates its source
  ("Ibn Ḥajar gives…", "according to *Subul*…", "the source does not say…") as the fact itself, moving a
  transmitter's name into the footnote definition, per **Voice** in the rewrite-note skill. Keep `qīla`,
  `khilāf`, `hedge` and `verdict` marked as such;
- **readability** — glosses standing as one-sentence paragraphs, the same dispute told twice, a footnote
  after every sentence of a paragraph that rests on one page: tidy these (see "Write for a reader" in the
  rewrite-note skill). This changes wording only, never content.
- **missing dispute** — a `khilāf`, `verdict` or `qīla` entry about the subject that the note leaves out;
- **coverage** (in PART MODE, part 1 does this) — go down the packet's "What a reader expects of this note"
  with `review/<name>.coverage.md` beside it. A topic with an entry and no sentence in the note is a missing
  topic: add it, footnoted, in proportion. A topic marked `silent` or absent from that file, which a reader
  would surely look for (the major battles, what the person is known for, the death): check the claim once
  with `python3 audit.py --where "<name>"` or `--headings`, and if a page has it, ledger the passage and add
  it. Never from general knowledge. List what you added, and what the books do not say, under **Coverage**
  in your report;
- **completeness of the ledger** — read in full the page with the *tanbīhāt* (or, for a Companion, the
  whole entry if it is two pages or less) and confirm no sentence lacks an entry.

## 4. Fix

Apply the fixes yourself; do not wait to be asked.

1. Correct the **ledger** first (rendering, kind, missing entry).
2. Then the **note**, with targeted edits. Missing disputes are sourced content: add them, footnoted.
3. Then any other note on that ledger's `feeds:` line that repeats the same error.
4. Re-run the audit once, as one command:
   `python3 audit.py --note "<name>"; python3 audit.py --ledger | tail -15; python3 audit.py --no-content | tail -25`

**What you cannot settle** — a likely misprint, an Arabic sentence that can be read two ways, a conflict
between two of the five books — first look for a ruling in `ledger/GLOSSARY.md` and `ledger/QUESTIONS.md`
(`- [x]` … `→ ruling`): a ruling is binding, so apply it to the ledger and note. With none, make the note
take the cautious reading (say less, keep the qualifier, as printed, the narrower attribution, no speaker
named), and append one line to `docs/deferred.md` under `## <name>` (add the section at the end if missing;
`## General` for a point that is not about this note):
`- <YYYY-MM-DD> · verify · <entry id or page> — <the point>; reading taken: <what the note says>`.
Do not repeat a line already there; an `unsettled:` item of the note's ledgers that bears on the note and
is not logged yet (older ledgers) is logged now. Do not add to `ledger/QUESTIONS.md`: the owner does not answer points one by one, and only one that recurs
across notes is raised to him, by the session running the queue. List what you deferred under **For you**.

## 5. Report and commit

Write `review/<name>.verify.md` (git-ignored):

```
# Verification: <name>
Ledgers: …            Pages opened: …
Supported N · Overstated N · Misattributed N · Unsupported N · Missing disputes N · Ledger corrections N

| Where | Claim (short) | Verdict | Arabic | Fix applied |

## Coverage

## For you
```

List every non-supported item with the Arabic that shows it. Supported claims are summarised by section.
If a finding is a kind of error the rewrite-note or ledger self-check lists do not name, say so on a last
line, so the lists can be extended.

In QUEUE MODE skip the commit — the script commits. Otherwise commit the note, ledgers and
`docs/deferred.md` following **Git** in `CLAUDE.md` (branch `drafts`, never push). End
with the summary line and the **For you** items. A clean result is a valid result: say so plainly.
