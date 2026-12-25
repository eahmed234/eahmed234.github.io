---
name: condense-note
description: Shorten an over-long, already-audited nabiwiki (Sīrah vault) event note to roughly half its length — the story in front, scholarly detail kept, disputes gathered briefly at the end. Use when asked to shorten, condense or tighten a note, or when an event note runs past about 5,500 words.
---

# Condense a nabiwiki note

Argument: the note's name. For a finished, footnoted note that is too long to read; a note in the old form needs
rewrite-note. The model is `Ghazwat Ḥunayn.md` (11,400 words → 5,000): read it before anything else, for its order,
its pace and **how much detail it keeps**.

The owner's rule: *"make sure too much detail isn't lost, I do want some detail that scholars can appreciate, but
obviously not ikhtilāf slop."* The reader is an ordinary Muslim reading for the story; the test is whether a student of
the Sīrah would also be glad of the page. Aim at **40–55% of the old length, 4,000 to 6,000 words**. A shorter note that
lost its names and ḥadīths is a failure, and so is a long one that weighs every variant.

## What stays

- Every scene that moves the event, and every turning point, in the order it happened.
- **Names:** commanders, banner-bearers, envoys, scouts, the deputy over Madīnah, the full list of the dead on the
  Muslim side when it is short (or its count and best-known names), the men and women who did something.
- **Exact words** of the Prophet ﷺ and the sayings the event is known by; the famous line in Arabic with its English.
- **Numbers and terms:** the make-up of the army, the spoils, the terms of a treaty one by one, a war-cry, a technical
  word (*salab*, *waṭīs*) with its gloss.
- **Reports with a chain's verdict**, a sign or miracle with its grade beside it. A weak report that people know stays
  and is called weak; a weak report nobody would miss goes.
- What was revealed about it, and the rulings the scholars drew from it (one short section, each in a sentence or two).
- A side story with no home of its own (`python3 audit.py --exists`, `grep` the vault). One that has its own note gets a
  sentence and the link.

## What goes

- Back-and-forth between variants that change nothing for the reader: who held the bridle or the stirrup, one
  narrator's wording against another's, three spellings of a minor name, a reconciliation of a reconciliation.
- The same fact told twice from two books; a report that repeats a scene already told; chains and sub-reports.
- Lexical and geographical glosses, unless the word is used in the story.
- A long quotation that a clause can carry.

**Disputes.** One section at the end, "Date, numbers and disputed points": only real ones (date, numbers, who did a
famous thing, whether a famous thing happened). Each is a **bold label** and two to four sentences: the views with who
held them, the verdict if the book gives one. In the story itself follow the reading the note already leads with, with no
argument; a *qīla* keeps its "it is said" in half a clause.

## How

1. `git show HEAD:"<note>.md"` is the old text: read **all** of it. It is audited, so its claims are sound at the
   strength they are worded. List its scenes; mark each keep, one sentence, or cut.
2. **The Ṣaḥīḥayn lead.** Long notes were built from *Subul al-Hudā* and often leave al-Bukhārī and Muslim out. Find
   their chapters (`python3 audit.py --headings <Arabic words>`, `--find-report <Arabic words of the ḥadīth>`, the numbers
   the pages' notes give) and read the reports of the main scenes (`--page K 4317`, `M 1775`; several in one command).
   Where one of them tells a scene, its account and wording lead, and *Subul* fills in round it.
3. Every clause of the new text is either a claim of the old note, at the same strength and with the same footnote, or read
   by you on the page now. Joining two sentences may not add "so", "then" or a motive. Where you reword a claim closely,
   or a name's spelling or vowels look odd, open the page (the glossary at the end of a *Subul* chapter gives vowels:
   that is how Ḥunayn's Muḥallim, Nahīk and Bajād were put right). Nothing from general knowledge.
4. Write it once, in one Write: frontmatter unchanged, except a value that contradicts the page and
   `primary_source`, which names the chapter and the main Ṣaḥīḥayn reports you now lead with; title and epithet line;
   a lead of five to eight sentences that tells the whole event; plain `##` sections; short paragraphs of one subject;
   sentences of 15–20 words. Vary them: no run of clipped sentences. Facts are stated, attribution is in the footnote
   definition ("; from Ibn Isḥāq", "; related by Aḥmad with a sound chain"). A sentence that opens with a linked
   "al-…" name shows a capital: `[[al-Zubayr b. al-ʿAwwām|Al-Zubayr b. al-ʿAwwām]]`. Honorific after the first mention of each
   Companion; none for those not then or ever Muslim. `docs/coverage.md`, "event", is what must be there.
5. Drop footnote definitions no longer used; keep the rest in page order. Every link target of the old note that the new
   text still mentions stays linked.
6. Check, side by side: `python3 link_notes.py "<note>"`, `python3 audit.py --note "<note>"` (resolve each flag on its
   page), `python3 audit.py --readability "<note>"`. Then read the old note's section list once more and ask of each
   section whether a student would miss anything; put back what he would.
7. **No git command, no edit to any other file** — ledgers, the hub, tags, `docs/` — unless the caller says otherwise. The
   details left out stay in git history (and in the ledgers where the chapter has one).

The note must then be blind-audited again: the caller takes its name off `docs/queue-done.audit-note.txt`, commits, and runs
`ONLY=audit-note ./rewrite-queue.sh <list>`.

Report in under 25 lines: words before and after; the Ṣaḥīḥayn reports added; the main things cut; anything on a page that
contradicts the old note or another note (with the page); anything you were unsure of.
