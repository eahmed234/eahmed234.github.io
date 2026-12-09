---
name: restyle-note
description: Reword an already-rewritten nabiwiki (Sīrah vault) note so its prose reads as plain English, states facts and leaves attribution to the footnotes, without changing any claim. Use when asked to restyle a note, fix its voice or make it more readable.
---

# Restyle a nabiwiki note

Argument: the note's name. For notes that are already footnoted; a note still in the old form needs
`rewrite-note` instead.

This is a **wording pass only**. No claim is added, removed, strengthened or weakened; no footnote changes
the page it cites; frontmatter, links, tags and Arabic quotations are untouched. Do not read source pages.

1. Read `.agents/skills/rewrite-note/SKILL.md`, sections **Voice** and "Write for a reader". Those are the
   rules.
2. `python3 audit.py --note "<name>"` — the `voice` lines are the sentences to restate. Read the whole note
   too: the check only sees the two authors and their books, not "Muḥammad b. ʿUmar says", "in one report…
   in another report" for details that do not conflict, or "the report adds".
3. If the note has ledgers (`grep -l "<name>" ledger/*.md`), look up the kind of each entry behind a
   sentence you change. `plain` and `via` become plain statements. `qīla`, `khilāf`, `hedge` and `verdict`
   keep their marking: restating a weak report as fact is the one way this pass can do harm.
4. **Decide every change first, then apply them all at once.** Read the whole note once, work out the
   new text of each paragraph that changes (steps 4 and 5 together), and write them in a single pass:
   one `write_file` of the whole note, or one short Python script via `run_command` that replaces each old paragraph with its new
   text. Never one `edit_file` per sentence or paragraph: every `edit_file` is a turn that re-sends the whole session,
   and a long note needs seventy of them. Check once afterwards (step 6), and if something must be put
   right, again in one pass. What to change:
   - make the event or person the subject of the sentence;
   - move a transmitter's name into the footnote definition, after the page reference;
   - merge sentences that repeated the same fact from two books into one sentence with both footnotes;
   - leave the disputes section's naming of the sides alone, but there too prefer the authority the book
     cites ("Ibn Isḥāq", "al-Wāqidī") over the book ("al-Ṣāliḥī says").
5. **Readability** (`python3 audit.py --readability "<name>"` gives the counts; the queue runs this pass
   when the mean sentence is over 30 words, or 8 sentences are over 60 words, or 3 paragraphs over 250):
   - **Sentences.** Break any sentence over about 40 words at its semicolons or its "and … and" joints
     into sentences of one fact each. Every new sentence keeps the footnote of the clause it came from:
     if you split "A; B; C.[^k]" into three, each ends with `[^k]`, unless they stay in one paragraph that
     rests wholly on that page, where one footnote at the end of the run is enough.
   - **Paragraphs.** Break a paragraph over about 200 words where its subject changes (the event, then
     its date, then a dispute). One subject per paragraph.
   - **Order inside a section.** The main account first; variant reports, chain criticism and side
     questions after it, in their own paragraph. Move whole sentences with their footnotes; never move
     a sentence to another section, and never change which report a sentence belongs to ("in another
     report", "it is said" travel with it).
   - **English.** Replace Arabic word order and calques with what an English writer would say, keeping
     the meaning exactly: "the first thing with which he was begun of revelation" → "revelation first
     came to him as"; "this troubles X's saying" → "this is hard to square with X's statement". A
     technical term keeps its italic transliteration; a quotation inside "…" or «…» is not reworded.
   - **Telegraphic lists.** A run of fragments joined by semicolons becomes sentences, or a sentence
     with a clear subject and verb for each item.
   - Do not cut content to make the note shorter, and do not add a connective that asserts cause or
     sequence ("so", "therefore", "then", "after this") the sentence did not have.
6. `python3 audit.py --note "<name>"` again: `voice 0`, and no new flag of any other kind. Then
   `python3 audit.py --no-content`.
7. In QUEUE MODE (the prompt says so) run no git command — the orchestrator commits, and it discards the whole
   pass if a footnote reference, a footnote definition, a heading, a link target, an Arabic quotation or
   the frontmatter has changed. Otherwise commit the note following **Git** in `GEMINI.md` / `CLAUDE.md` (on the current working branch — `drafts` or a collaborator branch such as `agy-rewrites`, never `main`, never push unless asked). Report in two
   lines: how many sentences changed, and any sentence you left because restating it would have changed
   its strength.
