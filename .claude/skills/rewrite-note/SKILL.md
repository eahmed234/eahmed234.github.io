---
name: rewrite-note
description: Rewrite a nabiwiki (Sīrah vault) note as footnoted encyclopedic prose, written from the claim ledgers in ledger/. Use when asked to rewrite, redo or convert a note in the obsidianbackup vault.
---

# Rewrite a nabiwiki note

Argument: the note's name, e.g. `Ghazwat al-Suwayq` (the file is `<name>.md` in the vault root).

`CLAUDE.md` holds the rules (five sources, precedence, scope, citation format, style, honorifics). Model
notes for the finished style: `Ghazwat al-Khandaq.md`, `Ghazwat Uḥud.md` (events), `Abū Dujānah.md` (people).

Rules that override everything here: **every sentence must rest on a ledger entry**; never touch the
`unverified`/`verified` tags; prophetic era first — do not expand post-prophetic notes unless the user asked.

## Working cheaply

Every turn re-sends the whole session, so turns late in a session cost the most. Therefore:
- **Start from the packet** (`python3 audit.py --packet "<name>"`, then Read `review/<name>.packet.md`).
  It already holds the note, its hub line, its link targets, the infobox keys, the open questions, the
  glossary, its ledgers or the source pages, and the entries of other ledgers that mention it. Do not
  `ls`, `grep`, `cat` or `find` for any of these. If the packet is long, Read the sections you need with
  `offset`/`limit` (its first lines give each section's line number).
- **Write the note once, then fix it with at most one more Write.** Every Edit is a turn that re-sends
  the whole session, and the late turns are the largest. Collect every correction from the self-check and
  the audit, then rewrite the file once (or apply them all in one short Python script). Never a chain of
  single Edits.
- **QUEUE MODE** (the prompt says so): the queue script is on `drafts` and commits for you — run no git
  command at all. Run the audit once, as one command (section 4), and once more after your fixes.
- **One command for many changes.** Several replacements in a file → one Write of the whole file or one
  short Python script, never a chain of single Edits. Wrong ledger ids → `python3 audit.py --renumber
  "<ledger>"`. Names to check → one `--exists` call with all of them.
- Do not open a ledger in full when the packet shows its entries; do not reprint pages already printed.

## 1. Gather the ledgers

- `python3 audit.py --packet "<name>"` and Read the packet. The note in it is the old one: treat all of
  it as unverified leads.
- **The note's own source must have a ledger.** For an event, its *Subul al-Hudā* chapter; for a Companion,
  their *al-Iṣābah* entry. If the packet shows none, build it now by following
  `.claude/skills/ledger/SKILL.md` — the pages, the ledger format and an example are already in the packet —
  then run `python3 audit.py --packet "<name>"` again and continue from the new packet.
- **A person's sources are more than the *al-Iṣābah* entry.** They are the entry, every chapter the packet
  lists under "Chapters about this person" (*Subul* vol. 11 has one on each of the Ten, the Prophet's ﷺ
  wives and family; the Ṣaḥīḥayn have theirs), and what the event ledgers say of him ("Entries in other
  ledgers that mention it"; those listed only by id are in the ledger named: grep for the ids a section needs).
- **Know what is owed before you write.** The packet's "What a reader expects" is the list for this type of
  note (`docs/coverage.md`). `review/<name>.coverage.md`, when it exists, says for each topic which entries
  hold it, or that the books were searched and do not say it. Without that file, do the coverage pass of
  `.claude/skills/ledger/SKILL.md` yourself first: ledger any chapter marked NOT YET LEDGERED, then the
  passages for the topics still empty. A reader who looks for a person's Badr, caliphate or death and finds
  nothing is misled as surely as by a wrong date.
- **The note on the Prophet ﷺ** is the outline of his life, in the order `docs/coverage.md` gives. Write each
  stage from the leads of the finished event notes in the packet (their footnotes are the citations; open the
  ledger entry where you need more), one short section with its link to each; where no event note is finished,
  from the ledger, or from the entries the coverage pass made.
- Add this note to the `feeds:` line of every ledger you use.

## 2. Write from the entries

Read the ledgers, not the pages. Open a page (`python3 audit.py --page …`) only to settle something a
ledger leaves unclear — and then correct the ledger first.

- Each sentence states what one or more entries state, at the strength of their kind:
  `qīla` → "it is said / reported"; `khilāf` → both sides; `verdict` → as that person's verdict;
  `hedge` → the hedge kept; `plain` and `via` → stated as fact, the attribution in the footnote
  (see **Voice** below).
- A `- note:` in a ledger is the reader's remark, not the book's. It never becomes a claim: no "this most
  naturally means…", and no section listing what the source does not say. A silence is stated only where a
  reader would expect the fact (the year, a death date), in one clause.
- The italic epithet line, the lead and every frontmatter value are claims like any other: each clause
  needs its entry. ("Reached Buwāṭ without meeting the caravan" is not what «لم يلق كيدا» says.)
- A frontmatter value for a disputed point gives both sides or is left out; a reconciliation the page
  reports in the passive is not stated as fact.
- Names as the ledger has them; names and phrases as `ledger/GLOSSARY.md` rules. Where
  `ledger/QUESTIONS.md` has a ruling (`- [x]` … `→`), follow it; where a question is still open, follow its
  `now:` line.
- **A point you cannot settle** (including a ledger `unsettled:` item that bears on the note): write the cautious
  reading — say less, keep the qualifier, the name as printed, no speaker named — and append one line to
  `docs/deferred.md` under `## <name>` (add the section at the end if missing):
  `- <YYYY-MM-DD> · rewrite · <entry id or page> — <the point>; reading taken: <what the note says>`,
  unless the same point is already there. Do not add to `ledger/QUESTIONS.md`; the owner does not answer points one by one.
- Nothing about the book's own arrangement ("al-Ṣāliḥī treats it after…") unless the reader needs it.
- Every `khilāf` and `verdict` entry about the subject appears in the note, usually in a disputes section.
- Footnotes are the entry's page: `S4.174.12` → `[^s4.174]`, `I7.99.03` → `[^i7.99]`, `K3039.01` →
  `[^bukh3039]`, `M1779.01` → `[^musl1779]`. One per page, reused.
- «…» quotations are copied from a snippet, whole. Otherwise paraphrase without guillemets.
- Ṣaḥīḥayn precedence: where a `K`/`M` entry covers the event, give its wording and present the other as
  "in another report".
- **Link.** The links are the point of a wiki: the first mention in the body of every person, tribe, place,
  event and sūrah that has a note is a wikilink, `[[ʿUmar b. al-Khaṭṭāb|ʿUmar]] ﵁` where the prose uses a
  short name; a frontmatter link does not count as the first mention. Every link target of the old note
  (listed in the packet) that the new prose still mentions stays linked. Prefer the event to the place when
  the event is meant: "the day of [[Ghazwat Badr al-Kubrā|Badr]]". Check names before writing, and copy
  the spelling it prints:
  ```bash
  python3 audit.py --exists "Saʿd b. Muʿādh" "Banū Qurayẓah"
  ```
  Leave names without a note as plain text. Do not link a person the ledger does not identify
  (a bare "Bashīr b. ʿAbd al-Mundhir" is not thereby "Abū Lubābah"). Not in headings, the epithet line,
  «…» or References. After the last Write, `python3 link_notes.py "<name>"` links the full names and safe
  short names you missed (in QUEUE MODE the script runs it for you).
- Frontmatter details: a value containing a wikilink is quoted (`location: "[[Badr]]"`); multi-valued keys
  are YAML lists; tags are `type` first, then era (`makkan_era`), Hijrī year (`2-ah`), role (`sahabi`,
  `badri`, `ansari`, `muhajir`…), topic, and `unverified` — reuse tags already in the vault.
- **Year tag** (rule in `CLAUDE.md`): keep or add one only if an entry states the year, or dates the event
  by months from the hijrah and/or a named month with nothing in the note pointing to another year
  (months 1–10 → year 1, 11–22 → 2, 23–34 → 3…; a named month must agree; a rival date the page itself
  rejects as an error, weak or not the sound view does not count, one it merely reports does). Otherwise
  remove it.
- **Aliases:** keep spelling variants and plain English renderings of the note's name (search aids, no
  source needed); keep a substantively different name only if an entry gives it.
- **Every topic of the coverage list that has an entry is in the note**, in proportion: what the person is
  known for leads, and gets the room. A Companion's note also records what the ledgers give of maternal
  lineage, *ḥilf* and *walāʾ*, marriages, *riḍāʿah* and children. A topic none of the books mentions is left
  out (or, where its absence would puzzle, one clause); it is never filled from general knowledge. An event
  with its own note gets a sentence or two and the link: what this person did there, not the event retold.
- **After the Prophet's ﷺ death**: in outline only — a paragraph or two for a caliph, a sentence or two for
  others — from the Ṣaḥīḥayn, *al-Iṣābah*, *Subul*, then *al-Bidāyah* (8:79 on). Disputes among the
  Companions: what the page says, no more, with no verdict of yours.
- **Leads of chapters of merits**: a chapter of *Subul* vol. 11 collects reports of every grade. Lead with
  those in the Ṣaḥīḥayn; a grading the page gives stays with the report; choose, do not list them all.
- An authority with no entry in the books (Mūsā b. ʿUqbah, Ibn Kathīr…) gets only what is attested: that
  the books cite him, which works, which verdicts; and one clause saying no biography is given.
- Frontmatter: keep the old keys that the entries support, with values corrected from the entries; drop
  values no entry supports. Infobox keys are listed in the packet. Keep the tags (year tag as above),
  `unverified` included.
- Body: `# Title (Arabic)`, an italic epithet line, a sourced lead paragraph, plain `##` sections in
  chronological order, prose paragraphs (lists only for real lists), a disputes section,
  `## References` listing only the canonical books cited, then the footnote definitions.
- **Write for a reader, not as a list of entries.** The note is an encyclopedia article, not the ledger
  in English:
  - connect sentences into paragraphs; weave a gloss into the sentence that needs it ("Safawān, a valley
    on the side of Badr") rather than giving it a sentence of its own; drop glosses the story does not need;
  - when every sentence of a paragraph rests on the same page, footnote the paragraph once, at its end;
  - a dispute is told once: in the narrative where it matters (the date, the deputy), or in the disputes
    section — not both, and no section that only points to another;
  - a one-page chapter makes a short note: a lead and two or three sections. Do not pad it with headings;
  - translate or explain a term on first use (*barīd*, *sawīq*) if the ledger gives the meaning; otherwise
    leave it in italics.
- No analysis, "significance" or "lessons" unless an entry gives them as the author's own.
- Honorific ligatures agree in gender and number (﵁ ﵂ ﵃ ﵄ ﵅ ﵊).

Write the file once with the Write tool. Corrections from the self-check and the audit go into one
further Write (or one script), not a series of Edits.

## Voice — state it; let the footnote attribute it

This is an encyclopedia in Wikipedia's manner. **The prose states what happened. The footnote says where it
is found.** The reader who wants the source follows the number.

- Never make the book or its author the subject of a sentence in the narrative: no "al-Ṣāliḥī says",
  "Ibn Ḥajar gives", "according to *al-Iṣābah*", "*Subul al-Hudā* relates", "the source / the text / the
  entry / the chapter / the sources read for this note".
- A `plain` or `via` entry is written as fact. If the transmitter matters to a scholar (a `via` entry:
  «قال ابن إسحاق», «أخرج الطبراني»), put it in the **footnote definition**, after the page:
  `[^i5.435]: *al-Iṣābah*, no. 7409 (5:435), from Mūsā b. ʿUqbah, Ibn Isḥāq and others; also in al-Bukhārī.`
- Name an authority in the text only where the reader needs it, and then name the authority the book
  cites, not the book:
  - a real disagreement — the sides, once: "Ibn Isḥāq places it in Jumādā al-Ākhirah; al-Wāqidī in Shawwāl";
  - a weak report — "It is said that…", "According to one report…" (no name needed), or, where the entry
    grades it, "in a report with a weak chain";
  - a verdict — whose it is: "Ibn Ḥajar considers this a mistake".
  These belong mostly in the disputes section, where naming is expected.
- A silence is one plain clause, only where a reader would expect the fact: "The year is not recorded."

| Instead of | Write |
| --- | --- |
| Ibn Ḥajar gives his lineage as Kurz b. Jābir b. Ḥisl … | He was Kurz b. Jābir b. Ḥisl … of Quraysh.[^i5.434] |
| Al-Ṣāliḥī relates that Yasār overtook them and fought them. | Yasār overtook them and fought them.[^s6.115] |
| According to Ibn Ḥajar, Mūsā b. ʿUqbah, Ibn Isḥāq and others name Kurz among those martyred on the day of the Conquest. | He was martyred on the day of the Conquest, among the horsemen of Khālid b. al-Walīd.[^i5.435] |
| Ibn Ḥajar adds that the same occurs in al-Bukhārī … | (fold into the sentence above; "also in al-Bukhārī" goes in the footnote) |
| Al-Ṣāliḥī gives the same account: … | (say it once, with both footnotes) |
| The sources read for this note do not give the date of his death beyond the day of the Conquest. | (drop it — the day of the Conquest is the date) |
| In one report … in another report … in Muslim's report … (for details that do not conflict) | one connected account, footnoted to each |

`python3 audit.py --note "<name>"` flags these as `voice`; the count must be 0 outside the disputes section.

## 3. Self-check

Go through the draft sentence by sentence and point to the entry behind each. Remove or fix any sentence
with none. Common slips:

- a `qīla` or `hedge` entry written as fact; one side of a `khilāf`;
- a detail moved to another person or occasion; two entries merged into one story;
- a connective or detail the entries do not give: "so", "because", "then", "first", "on the way back",
  "the next morning", "immediately", "the people *of Madinah*";
- an attribution stretched: a date or detail credited to an authority whose entry does not contain it;
- a flourish: "elite", "fearless", "at full gallop", "catastrophic";
- a year, kunyah, nasab or place identification supplied from general knowledge;
- a topic of the coverage list that has an entry and is not in the note;
- a frontmatter value that merges two descriptions the entries keep apart;
- a framing sentence with no footnote;
- narrator voice: the book or its author as the subject of a narrative sentence (see **Voice**).

## 4. Audit

```bash
python3 audit.py --note "<name>"; python3 audit.py --ledger | tail -15; python3 audit.py --no-content | tail -25
```

One command, as above: `--note` (resolve every flag), `--ledger` (snippets verbatim) and `--no-content`
(structural checks must pass).

For each flag, fix the claim, fix the citation, or state why it is a false positive (known ones:
al-Wāqidī printed as "Muḥammad b. ʿUmar"; English exonyms; small numbers written as words; Qurʾān verse
numbers; a name on the next page of a range). An unflagged line is not thereby verified.

## 5. Sweep the vault

For every claim of the old note you corrected or removed:

```bash
grep -n -i "<distinctive phrase>" *.md | grep -v "^<name>.md"
```

Fix another note only if the ledger settles it and the edit is one line; otherwise list it in the report.

## 6. Commit and report

In QUEUE MODE skip the commit — the script commits. Otherwise commit the note, any ledger you wrote
or changed and `docs/deferred.md` if you added to it, following **Git** in `CLAUDE.md` (branch `drafts`, never push). Then report briefly: what the old note had wrong; what is kept as a dispute;
what you deferred; chapters "not yet ledgered"; problems seen in other notes; and that the note is ready for verify-note.
