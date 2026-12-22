---
name: fix-note
description: Apply a blind audit report (review/<note>.blind.md) to a nabiwiki (Sīrah vault) note — re-check each finding on its page, then fix it, reject it or defer it (cautious reading, logged in docs/deferred.md), correcting the note's ledger where it carries the same error. Use after audit-note, or when asked to apply an audit report.
---

# Apply a blind audit to a nabiwiki note

Argument: the note's name. Input: `review/<name>.blind.md`, written by audit-note, which read the note
against its pages without seeing the ledgers. Output: the corrected note and ledgers, and
`review/<name>.fixes.md`.

`CLAUDE.md` holds the sourcing rules; `ledger/README.md` the ledger format. In QUEUE MODE (the prompt says
so) the packet is already written: read `review/<name>.packet.md` for the note and its ledgers instead of
opening them, and run no git command at all — the script commits. You never change the
`unverified`/`verified` tags. The packet also holds `ledger/GLOSSARY.md` and the questions file: the
auditor could not see them, so their rulings are yours to apply (step 1).

## 1. Re-check each finding on the page

The auditor is a single reader too, and can be wrong: about the Arabic, about where a quotation ends,
about which page a footnote means. So a finding is a lead, not an instruction. For each one, print the
page it names, and the page the note cites, in full — one `--page` command per book for all the findings:

```bash
python3 audit.py --page S 4:16-17 --out review/<name>.fix-S.txt
```

Read what the page says, then decide:

- **Applied** — the page bears the finding out. Make the **smallest change** that makes the sentence say
  what the page says: repoint the footnote if the claim is on another page; restore the qualifier
  ("it is said", both sides of the *khilāf*); correct the word, number or direction; cut the clause if
  no page supports it. Do not rewrite around it, and do not improve what the finding did not touch —
  every extra change is one the auditor never checked.
- **Applied, for a GAP** — the one finding that adds text. Read the page named, whole. Ledger the passage
  first (entries in the note's own ledger for that book, or a new `ledger/<book> <vol>.<page> <name>.md` with
  `- feeds: <name>`), then add one to three sentences where they belong, footnoted, saying only what the
  entries say. For a person or event not already linked in the note write the plain name, without `[[…]]`:
  the script links it afterwards. Reject a GAP the note already covers, or whose page does not say it.
- **Applied, for a link to the wrong person** — unlink it (`[[target|text]]` → `text`) and add the phrase to
  `"skip"` under this note in `link_names.json`, or the link tool puts it back.
- **Rejected** — the page does not bear it out, or the note's wording is a faithful paraphrase, or a
  standing ruling settles it the other way: a name or phrase in `ledger/GLOSSARY.md` (e.g. the place
  printed «الخزاز» at *Subul* 6:15 is al-Kharrār) or a ruled question in `ledger/QUESTIONS.md`
  (`- [x]` … `→`). Check both before applying any finding about a name, a phrase or a reading. Give the
  reason with the Arabic, or the ruling, that shows it.
- **Deferred** — the page does not settle it: the Arabic reads two ways, the print looks wrong and no
  ruling covers it, two of the five books conflict, or the fix would touch something you must not change
  (below). Make the note take the cautious reading (say less, keep the qualifier, as printed, the narrower
  attribution, no speaker named) where that is a small change, and append one line to `docs/deferred.md`
  under `## <name>` (add the section at the end if missing):
  `- <YYYY-MM-DD> · fix · <page or ledger entry> — <the point>; reading taken: <what the note says>`.
  Do not add to `ledger/QUESTIONS.md`: the owner does not answer points one by one.

**Year tags and aliases** follow the rules in `CLAUDE.md`. You may remove a Hijrī year tag (`1-ah`,
`2-ah`…) that no cited page supports, correct it to the year the page supports (a stated year, or the
month-count arithmetic; a rival date the page itself rejects as an error, weak or not the sound view does
not block it), and remove an alias that is a substantively different name no cited page gives.
**Never change:** the `unverified` / `verified` tags, any other tag, note titles and file names, wikilink
targets (`[[target|…]]`; unlinking a namesake is allowed, above); never add an alias or a year tag where there was none. These move the note in
the hub, the site's search and the link graph, which a sentence-level fix cannot see, and the script stops
if you touch them. If the note is tagged `verified`, apply what you would apply and list each change under
**For the owner** so he can re-check it.

## 2. Correct the ledger too

Later notes are written from the ledgers, so an error left there comes back. For each applied finding,
look in the note's ledgers (the packet shows them) for the entry behind the sentence. If its English says
the same wrong thing, correct the English, and the kind or tier in the heading if that was the error
(`plain` → `qīla`, `matn` → `taḥqīq`). **Never change the Arabic snippet or the entry id**: the snippets
are checked verbatim against the pages, and the ids are what notes and `ledger/QUESTIONS.md` refer to. If
the ledger has no entry for the corrected statement (a GAP apart), do not add one: log it in `docs/deferred.md` as above
("ledger has no entry for …").

## 3. Look for the same error elsewhere

For each applied finding, grep the other notes for the wrong statement:

```bash
grep -n -i "<distinctive phrase>" *.md | grep -v "^<name>.md"
```

List what you find under **Elsewhere**, note and line. Do not edit other notes: each will get its own
audit.

## 4. Edit once, then check

Collect every change first, then apply them in one pass per file — one Write of the note (or one short
Python script) and one per ledger, never a chain of single Edits: every Edit is a turn that re-sends the
whole session. Then, as one command:

```bash
python3 audit.py --note "<name>"; python3 audit.py --ledger | tail -15; python3 audit.py --no-content | tail -25
```

`--ledger` and `--no-content` must pass. A new `--note` flag on a sentence you changed is yours to resolve.

## 5. Report

Write `review/<name>.fixes.md`. The queue script reads the first line, so it must be exactly this, and
the three counts add up to the number of findings in the report:

```
FIXES applied=<n> rejected=<n> deferred=<n>
1. APPLIED · MISCITED · MAJOR · Lead — [^i5.434] → [^i5.435]; ledger I5.434.03 English corrected
2. REJECTED · OVERSTATED · MINOR · Death — «…» (I 5:435) says it plainly; no qualifier to restore
3. DEFERRED · MISTRANSLATED · MINOR · Lead — «…» can be read as … or …; note unchanged

## Elsewhere
- <note>: line <n> — "<the same wrong statement>"

## For the owner
- <only changes made to a note tagged `verified`, one per line>
```

One line per finding, numbered as in the blind report; a deferred finding's line says what was logged in
`docs/deferred.md`. **For the owner** lists only changes to a `verified` note (the spot-check covered the
old text); otherwise write `None.` there. End with the FIXES line.
