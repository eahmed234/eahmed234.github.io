# The vault handbook

The full rules and background for this vault. `CLAUDE.md` / `GEMINI.md` carry the short version that every
session loads; this file is read when a task needs the detail — a new kind of note, a citation case the
short version does not settle, the audit flags, or the history behind a rule. Nothing here relaxes the
short version.


## What this repository is

An Obsidian vault, git-backed, containing an English-language scholarly wiki of the *Sīrah* (Prophetic
biography) written from an orthodox Sunni perspective. The deliverable is the Markdown notes and the link
graph between them. The same files are also the source of the public site **nabiwiki**
(https://eahmed234.github.io/), built with Quartz v5.

Layout (repository root):

| Path | What it is |
| --- | --- |
| `*.md` | The notes — **flat in the root, no folders** (~470 as of Nov 2026). `CLAUDE.md`/`GEMINI.md` are not notes. |
| `The Sīrah.md` | The hub (`type: index`) — the full index; every note must be linked from it |
| `Start Here.md` | The homepage (`type: index`): a short start page — the Prophet ﷺ, sixteen main events, the Ten, the Mothers of the Believers — linking on to the hub |
| `sources/1693.epub` | *Subul al-Hudā war-Rashād* — the corpus, tracked in git |
| `sources/9767.epub` | *al-Iṣābah fī Tamyīz al-Ṣaḥābah* — the corpus, tracked in git |
| `audit.py` | Integrity checks and source-verification triage (see **Audit tooling**) |
| `site_notice.py` | Post-build step: puts one of three verification notices on every published entry (not yet checked / checked by AI, not yet by a person / spot-checked by a person), from its tag and `docs/queue-done.audit-note.txt` (`docs/site.md`, **Verification notices**) |
| `site_nav.py` | Post-build step: Contents sidebar built from the hub, frontmatter infoboxes, chronological prev/next links |
| `site_search.py` | Post-build step: other names and spellings in the search index, redirects, disambiguation pages (see `docs/site.md`) |
| `site_search.json` | Hand-kept search names and alias rulings read by `audit.py` and `site_search.py` |
| `link_notes.py`, `link_names.json` | Links the first mention of every name that has a note, without a model (see **Links between notes**); the short names it may link, and the phrases it must not |
| `review/` | Generated source sheets and triage reports — git-ignored, Quartz-ignored |
| `.claude/skills/`, `rewrite-queue.sh` | The ledger / rewrite / verify / blind-audit / fix procedures, and the script that runs them over `review/queue.txt` |
| `docs/queue-done.txt`, `docs/queue-done.<skill>.txt` | Notes the queue has finished (all steps, or one skill run with `ONLY=`); `queue-done.audit-note.txt` lists every note that has passed the blind audit |
| `docs/rewrite-order.txt` | The queue's full list, in order of exposure: notes linked from `Start Here.md` first, then the most-flagged, then people |
| `docs/deferred.md` | Points a session could not settle, one line each with the cautious reading it took (see **Unsettled points**) — tracked, appended by the skills |
| `docs/unpublished.txt` | Post-prophetic notes kept off the public site until they are rewritten |
| `docs/audit-log.tsv`, `docs/queue-held.txt` | One row per blind audit (date, note, pass, claims, major, minor, applied, rejected, deferred, outcome); notes whose major finding survived the re-audit, with the reason |
| `spot_check.py` | The owner's acceptance sampling: draws claims from finished notes onto a sheet for a reader of Arabic and records the verdicts (see **Spot checks**) |
| `docs/spot-checks/` | One JSON record per reviewed batch (the verdicts and the outcome) — tracked; the sheets themselves go to `review/spotcheck/` (git-ignored) |
| `docs/site.md` | How the site is built, navigated and searched — read only when working on the site |
| `ledger/` | Claim ledgers: one file per source chapter or entry, read once and reused (see `ledger/README.md`) — tracked, Quartz-ignored |
| `build.sh`, `quartz.config.yaml`, `patch-quartz.mjs`, `custom.scss`, `.github/` | Site build |
| `.obsidian/` | Obsidian config + `obsidian-git` plugin — git-ignored, each machine has its own |

## Git workflow

Commits are normally made by the Obsidian **obsidian-git** plugin:
- Commit message template `vault backup: {{date}}`, format `YYYY-MM-DD HH:mm:ss`.
- Sync method `merge`, `pullBeforePush` on, auto-intervals disabled (manual trigger inside Obsidian).

When committing from the CLI, follow the same `vault backup: <timestamp>` convention.
`.obsidian/` is git-ignored since 2026-12-15, so its changes no longer show in diffs.

**Branches — work on `drafts`, publish from `main`.** Every push to `main` deploys the site, and each
deploy runs a full build. So the vault is checked out on `drafts` (tracking `origin/drafts`), and
pushes from Obsidian go there without deploying. The user publishes when ready, with
`git push origin drafts:main`.
- Agents commit to `drafts` only. They never push, and never commit or merge to `main`, unless the user
  asks in that conversation.
- If `git branch --show-current` prints `main`, stop and tell the user.
- The device shell has no git identity: commit with
  `git -c user.name="$(git log -1 --format=%an)" -c user.email="$(git log -1 --format=%ae)" commit …`.
- Through the device bridge, git cannot delete its own lock files until deletion is permitted. Request
  it once, before the first git command that writes.
- The procedures are the skills in `.claude/skills/`: `ledger` (read a chapter once into `ledger/`),
  `rewrite-note` (write a note from ledgers), `verify-note` (second reader; fixes what it finds),
  `audit-note` (blind third reader: the note against its pages, without the ledgers; reports only),
  `fix-note` (applies the blind report, re-checking each finding on the page), `check-fix` (reads only what
  the fix changed and repairs a sentence it broke) and `restyle-note`
  (wording-only pass on a rewritten note). `rewrite-queue.sh` runs them over a list of notes, several
  side by side, one session per step: ledger if missing → rewrite → verify → blind audit → fix and a check of it → re-audit → fix of the re-audit's minor findings → checks.
  Four things keep large notes cheap and sound (added 2026-12-08 after an audit of six large notes):
  a long chapter's ledger is built **one part per session** (`review/<note>.ledger-state.txt` records the
  page reached); one further session ledgers the **Bukhārī and Muslim reports** whose numbers the
  editors' notes of the chapter give (`python3 audit.py --sahihayn "<note>"` lists them,
  `--find-report <Arabic words>` finds one by its text; result in `review/<note>.sahihayn.md`;
  `SAHIHAYN=0` skips it); a long note is **verified in parts** (`--packet "<note>" --parts`, then
  `--part K/N`: its sections with only the ledger entries they cite), so every section is read; and a
  note whose prose is heavy (`--readability "<note>"`: mean sentence over 30 words, 8 sentences over 60,
  3 paragraphs over 250, or any voice flag) gets the **restyle** pass before the blind audit
  (`RESTYLE=0` skips it; the script discards the pass if it changed a footnote, heading, link, Arabic
  quotation or the frontmatter).

### The blind audit

Verify-note checks the note against its ledger, so a misreading in the ledger's English passes both the
rewrite and the verify. An independent audit of the first 26 queue notes, by readers who did not see the
ledgers, still found about 3% of claims wrong — mostly frontmatter values, epithet and lead citations one
page off, where a quoted authority's words end, and small translation slips. The queue therefore ends each
note with `audit-note`, which may not open `ledger/`, the packet or earlier reports (the script also
denies its Read tool those paths). If it finds anything, `fix-note` re-reads each finding's page, applies,
rejects or defers it, and corrects the same wording in the ledger (never its Arabic or ids); if it found a
MAJOR error, a fresh blind audit runs once more. A note with a major finding after that is not marked done:
it goes to `docs/queue-held.txt` and the run moves on; held notes are skipped until their line is deleted.
The fixer may remove an alias or a Hijrī year tag, or correct a year tag, where the year-tag and alias
rules (**Sourcing rules**) say so; it never adds an alias, changes any other tag (`unverified`/`verified`
above all) or a title — the script stops if it does, because those move the note in the hub,
search and link graph. A link the fixer adds to a new target is unwrapped to its plain words. It rejects a finding that a ruling in `ledger/GLOSSARY.md` or `ledger/QUESTIONS.md`
already settles: the auditor cannot see the rulings.
`ONLY=audit-note ./rewrite-queue.sh docs/queue-done.txt` brings notes finished before this step up to the
same standard. `docs/queue-done.audit-note.txt` lists the notes that passed the machine audit and
`docs/audit-log.tsv` every audit; neither changes a tag.

### Coverage

Until December 2026 a person's note was written from the *al-Iṣābah* entry and from ledger entries that gave
the person's full name. Both were too narrow. The entry on ʿUmar (4:484–486) stops at his conversion, so his
note had no Badr, caliphate or death; ʿĀʾishah's packet held one entry from other ledgers, because they call
her "ʿĀʾishah". Every clause was right and every audit passed. Four things now prevent it:

1. **The person's own chapters.** `chapters.py` reads the books' tables of contents and finds the chapters about a person
   in *Subul al-Hudā* and the Ṣaḥīḥayn (`audit.py --chapters "<note>"`). The queue ledgers those of *Subul* that no
   ledger has (`--owed`), and the Ṣaḥīḥayn pass takes every report of the person's chapters there.
2. **Short names.** `chapter_names.json` gives the short names that mean a person (`bare`), other names their
   headings use (`names`) and chapters that do not name them (`headings`). Add a line there when a person's
   chapter or mentions are missed. The packet shares its room evenly among the ledgers that mention the person
   and lists by id what it does not print.
3. **The coverage pass.** One session goes down `docs/coverage.md`, looks for what is missing with
   `--where "<note>"` (pages that name the person) and `--headings <Arabic words>`, ledgers only those passages, and
   writes `review/<note>.coverage.md`: have, ledgered, silent or does not apply, topic by topic.
4. **The audit's GAP.** The blind auditor may report that a major topic is missing, only with the page that
   tells it. It counts as MAJOR, so it is filled and the note is audited afresh.

Redo finished notes with `REDO=1 ./rewrite-queue.sh <list>`; their ledgers are kept. `COVERAGE=0` leaves the two
passes out. A person's note is fuller when the great battles have been ledgered first.

### Notes side by side, and the fix

Added after a comparison on 2026-12-15 (five notes by subagents against the script's last four): parallel work
was about three times faster; dropping the verify step raised the errors the blind audit found from 2.3 to
3.8 per 100 claims, so it stays; a Sonnet blind audit missed the one major error Opus found, so the audit stayed on Opus (5.5) then.

**The blind audit moved to Sonnet on 2026-12-22**, when both models went to 5.6. Five long or hard notes were put back
as they stood before their first fix (Ṭalḥah, Maʾsāt Biʾr Maʿūnah, Khaybar, al-Isrāʾ, Wafāt al-Nabī) and audited
blind by each model, without ledgers, reports or git history. Of the 29 errors Opus 5.5 had found there:

| | Majors found (of 5) | Minors found (of 24) | All findings | Cost, five notes |
| --- | --- | --- | --- | --- |
| Opus 5.6 | 4 | 13 | 50 | $6.49 |
| Sonnet 5.6 | 4 | 15 | 66 | $3.88 |

Both missed the same major. Every Arabic quotation in Sonnet's findings is on the page it cites, and three majors it graded
above Opus or found alone were checked on the page and are right. It grades harder and reports more GAPs, so more notes may go to
a re-audit. The fix in a fresh session (`FIX_MODEL`) follows the audit's model; that step was not compared. `AUDIT_MODEL=opus`
brings Opus back; run it on a few notes now and then, since writer and auditor are now the same model.

- **`JOBS`** (default 3; 1 with Copilot) is how many notes are worked on at once. Each has its own checkout (a
  git worktree under `~/.local/state/nabiwiki-queue`, or `QUEUE_WORK`) on a branch `queue/<id>`, and is merged
  into `drafts` when it is finished or held. `queue_merge.py` merges the files every note touches: the done
  lists, the audit log, `docs/deferred.md`, the `feeds:` lines of shared ledgers, and `link_names.json`
  (entry by entry; one name given two meanings is a real conflict), and neighbouring list lines of a note such
  as the hub. A note that still cannot be merged stays on its branch while the others go on; the third stops
  the run. Two notes that would both ledger the same source page wait for each other. `JOBS=1` works in the vault folder.
- **What a commit takes.** Only what the step was for: the note, the ledger files, `link_names.json`,
  `site_search.json` and `docs/deferred.md` as far as they changed since the step began, and the script's own
  lists. Your staged or unsaved work on other files stays as it is. A session may also edit *another* note (its line in the hub, a
  note on a ledger's `feeds:` line): that goes into the commit too, because the session's own log names the
  file. Any other note that changed meanwhile is taken to be yours: it is named (`! left uncommitted …`) and
  left alone, and it is not started until you commit or undo the change. Copilot leaves no such log, so with
  `AGENT=copilot` commit those edits yourself. Do not edit the note being worked on, or ledgers, while a step runs: that cannot be told from
  the session's work. Nothing is committed or merged on a branch other than `drafts` or `queue/*`.
- **A step that did nothing fails:** a rewrite that left the note as it was (except with `REDO=1`), a verify
  that wrote no report, a session whose result is an error.
- **Usage limit.** When a session is cut off by the plan's limit, the queue waits until the reset time the
  session reported, puts the step's files back and runs the step once more. It waits at most `MAX_WAIT`
  (default 5h10m; `0`: never), so a weekly limit normally stops the run.
- **Commit first.** A checkout holds only what is committed, so uncommitted changes to the skills, tools or
  ledgers do not reach the sessions. With any `JOBS`, a note with uncommitted changes is not started. You can
  go on editing other notes meanwhile.
- **When a note fails** no new one is started, the others finish, and its checkout is kept: run the same
  command again and it resumes there. If finished work cannot be merged (someone edited the same lines), it
  stays on its branch; run again to retry, or `git merge queue/<id>` and settle the conflict by hand.
- **The fix resumes the session that verified the note**, which already has its ledgers and pages, for a
  fraction of the price. Only while that session's prompt cache is warm (5 minutes with an API key, an hour
  on a subscription) and not for a note verified in parts; otherwise, or if the resumed fix does not hold, a
  fresh session on `FIX_MODEL` does it. `FIX_RESUME=0` always takes the fresh session.
- **Every fix is checked before it is committed.** `fix_check.py` lists the changed paragraphs and signs of a
  broken splice (a capital after a comma, a lost or undefined footnote, unbalanced quotes); `check-fix`
  (`CHECK_MODEL`, Sonnet, about $0.14) reads them and repairs what broke, in `review/<note>.check.md`.
  `FIX_CHECK=0` leaves out the session, not the script. If the check session itself does not run (limit,
  network, no report), the fix stays uncommitted and the next run resumes at the check.

### Billing and the spend cap

Every Claude Code session the queue runs adds a row to `review/spend.tsv` (scratch, not in git): time, note,
step, model, who was billed (`api` or `subscription`, read from the session itself), cost in USD and outcome.
`./rewrite-queue.sh --spend` prints this month's totals by billing and by step.

```
BUDGET=95 ./rewrite-queue.sh docs/rewrite-order.txt                              # subscription login (usage credits), capped
BILLING=api BUDGET=95 ./rewrite-queue.sh docs/rewrite-order.txt                  # API key: continue the rewrite in order until the budget is used
BILLING=api BUDGET=95 ONLY=audit-note ./rewrite-queue.sh docs/queue-done.txt     # API key: finish the audit backfill
```

- **`BILLING=api`** bills the key in `ANTHROPIC_API_KEY`, which you export in your own shell (fish:
  `set -x ANTHROPIC_API_KEY <key>`); the script never prints, logs or stores it. In `-p` mode Claude Code
  always uses that key when it is present, ahead of the claude.ai login, and bills the Console organization.
  So without `BILLING=api` the run refuses to start while the key is set, and in either mode it stops after
  the first session that was billed to the other side.
- **`BUDGET=<usd>`** caps the sum of this month's rows for the current billing mode. No note is started
  with less than `NOTE_RESERVE` (default 4) left, and the run then ends normally. Every step runs with
  `--max-budget-usd` set to `STEP_CAP` (default 5) or to what is left, if less; a step stopped that way
  (result subtype `error_max_budget_usd`) is an ordinary failed step and may overshoot slightly. With less
  than 0.50 left in the middle of a note the run stops before the step, and the next run resumes there.
  With `JOBS` above 1 a step may draw only on its share (1/`JOBS`) of what is left, so notes running together
  cannot overspend the cap; near the end the run therefore stops a little early (finish with `JOBS=2`).
- Under the subscription login the figure is the API-rate estimate of every session, including what the
  plan's included usage covers, so the cap is conservative.
- The cost is Claude Code's own estimate at list prices, not an invoice. Keep a margin below what you
  really have, and set a spend limit in the Console (or the claude.ai usage settings) as the real backstop.
- With `BILLING=api` and no `BUDGET` the run warns once and only reports the running total. Neither
  variable applies to `AGENT=copilot`.

### Spot checks

The machine audit is still machine-read, and the owner cannot read every note against the books. The human gate is acceptance sampling by a friend who reads Arabic, using `spot_check.py`:

```
python3 spot_check.py make --from docs/queue-done.txt --claims 30   # sheet -> review/spotcheck/<batch>.html
python3 spot_check.py ingest results.json                           # record it, print PASS or FAIL
python3 spot_check.py status [<batch>]                              # list batches, or reprint one report
```

`make` draws a random sample (seeded; the seed is printed) from the notes given, about a third of it frontmatter values, epithets and lead paragraphs, and writes one self-contained HTML sheet. Each item shows the English claim, its citation and the Arabic of the cited page, matn and *taḥqīq* apart. The reviewer marks it Right, Imprecise, Wrong or Can't tell and sends back the exported results file. `ingest` checks it against the sheet's manifest, stores the verdicts in `docs/spot-checks/<batch>.json` and prints the outcome with a fix list of every Wrong and Imprecise item. A batch **passes** with no Wrong and Imprecise at most 5% of the items judged (Can't tell is listed and left out of the count); `--max-wrong` and `--max-imprecise` change the bar. The tool edits no note, ledger or tag: fixes go through `fix-note` or by hand. A PASS is what makes the batch's notes `verified`, but the tag is changed only by the owner, or by an agent he asks in that conversation (see **Verification status**).

## Site build and search — see `docs/site.md`

How the site is built and deployed, how the sidebar, infoboxes and search work, and how shared names are
settled is in `docs/site.md`. **Read it before touching any build or site file; skip it when writing notes.**
What a note-writer needs from it:
- `build.sh` starts with `python3 audit.py --no-content`: a citation to a page that does not exist, an
  orphaned note or a wrapped link fails the build and nothing deploys.
- The sidebar mirrors `The Sīrah.md`; infoboxes come from frontmatter (keys per `type` in `FIELDS` in
  `site_nav.py`). The verification notice (one of three, per page) is added to the built HTML only — notes are never edited for it.
- `audit.py` fails when an alias is claimed by two notes or is another note's title. Do not delete the
  alias: add the name to `ambiguous` or `primary` in `site_search.json`.

## Architecture of the knowledge graph

**The start page.** `Start Here.md` is the site's homepage, for a reader who arrives knowing nothing of the
vault: a few sentences on what the site is, then short lists of links. It makes **no claims of its own** —
links carry a plain English name ("The Battle of Badr") and nothing else, no dates, epithets or
descriptions — and its lists follow the hub (the Ten and the Mothers of the Believers are the hub's own
sections). Keep it to one or two phone screens per section; anything longer belongs in the hub.
`custom.scss` styles its lists as tap targets (`body[data-slug="start-here"]`).

**The hub.** `The Sīrah.md` lists every note, one line each: the chronological master index of events (before the
Hijrah → years 1–5 → years 6–9 → the last years → the era of the Rightly Guided Caliphs), then people, Qurʾān
sūrahs, tribes and clans, places, and the books and their authors. **Every new note must be added to the matching
section of the hub**, or it is an orphan — there is no folder structure to discover it by. `audit.py` fails on orphans.

A hub line is `- [[Note]] ﵁ — what it is, in 6–14 plain words[^key]`; an event has its date in brackets after the
link, with its own footnote. It is held to the same rules as a note: the description and the date come from a cited
clause of the note itself and carry that clause's footnote (each half of the line its own, where two pages carry it), a disputed date is
marked as disputed, and there are no slogans. When a note's date or lead changes, change its hub line too. An event
whose date is disputed stands where the evidence in its note best places it (Dhū Qarad just before Khaybar, as in the
Ṣaḥīḥayn; al-Muraysīʿ before the Trench). The post-prophetic events are listed by title only until they are rewritten.
The heading `Chronological Master Index` is read by `site_nav.py` and linked from `Start Here.md`: do not rename it.

**Note types** (`type:` in frontmatter; counts as of Nov 2026, they drift):

| `type` | Count | Body pattern |
| --- | --- | --- |
| `person` | 268 | Lead paragraph, then plain-titled chronological sections (Name, early life, campaigns…, Death) |
| `event` | 106 | Numbered sections: context, deployment, climax, aftermath, Qurʾānic connection |
| `group` | 39 | Lineage (*nasab*), territory, alliances (*ḥilf*), role in the Sīrah, members |
| `place` | 36 | Topography, events at the place, linked to its `primary_event` |
| `text` | 20 | Qurʾān sūrahs: overview, then an *asbāb al-nuzūl* table (āyah / Arabic / occasion / persons) |
| `topic` | 2 | One side of the Prophet ﷺ (`Ṣifat al-Nabī`, `Khuluq al-Nabī`), from a run of chapters: a section per feature or quality |
| `source` | 2 | `Subul al-Hudā war-Rashād.md`, `al-Iṣābah fī Tamyīz al-Ṣaḥābah.md` |
| `index` | 1 | `The Sīrah.md` |

**Length.** An event note is 2,500 to 6,000 words: the story in front, with the names, exact words, numbers and terms a
student of the Sīrah looks for, and only the real disputes, briefly, at the end. The great events had grown to
6,000–11,000 words and were shortened in December 2026 with the `condense-note` skill, at the owner's word (*"I do want
some detail that scholars can appreciate, but obviously not ikhtilāf slop"*); the model is `Ghazwat Ḥunayn.md`. The long
versions are in git: `git show 41fae893^:"Ghazwat Ḥunayn.md"` for Ḥunayn, `git show 651be5dc:"<note>.md"` for the others.

**Unresolved links are intentional.** Links are written eagerly so the graph connects when a note is
created; ~83 targets currently have no note. **Do not "fix" unresolved links by removing them.** When
creating a note for one, give it the full frontmatter and body skeleton for its type, and add it to the hub.

**Links between notes.** Every person, tribe, place, event and sūrah with a note is linked at its first
mention in the body. The first 41 notes of the rewrite queue lost most of their links, because the rewrite
skill said how to spell a link and never to make one, and nothing counted them (repaired 2026-12-15).
Now the skill asks for them and `rewrite-queue.sh` runs `link_notes.py` on the note at each commit after
the ledger, so the verify session reads the links too. The script wraps words that are already there and
refuses to change the visible text. It uses titles and `link_names.json`, never a note's `aliases:`, which
are search aids and often shared. A wrong link (a namesake) is removed from the note **and** its phrase
added to `"skip"` under that note in `link_names.json`; otherwise the next run restores it. Where two names
overlap the longer one is linked ("the people of Badr" → *Ahl Badr*, not "Badr" → the battle), and the
shorter one waits for its next mention. `"patterns"` holds the phrases that lead to a group, a theme or an
event. Links that depend on the sense of a sentence (a meal → *Ṭaʿām al-Nabī*, a cause or result of a small
expedition) are placed by hand. A new short
name goes in `"names"` only if it means one person throughout the vault, in `"honorific"` if only when
﵁ or ﵂ follows. After editing that file, run `python3 link_notes.py --done --dry` and read the output.

## Verification status — `unverified` / `verified` (human-only)

The owner cannot read every note against the books, so the standard is that agents write and independently
audit every note and humans check samples. `verified` therefore means: **a batch containing the note has
passed a human spot-check**, recorded by `spot_check.py ingest` (PASS in `docs/spot-checks/`). It no longer
means the owner read the note himself. Every other note carries `unverified`.

A reader can be told one of three states:

| State | Where it is recorded |
| --- | --- |
| Not yet rewritten and audited | neither of the two below |
| Machine-audited | `docs/queue-done.audit-note.txt` (the note passed the blind audit) |
| Spot-checked | the `verified` tag |

- Only the owner changes the tag, or an agent he asks to in that conversation. No skill and no script
  changes it, and a clean audit never implies it.
- New notes get `unverified`.
- If you make a substantive change to a note marked `verified`, leave the tag alone and tell the owner
  which notes you changed: the spot-check covered the old text.

## Sourcing rules (absolute)

The vault relies exclusively upon **five canonical sources**, each with a defined role:

| # | Source | Role | Cited by | File |
| --- | --- | --- | --- | --- |
| 1 | ***Ṣaḥīḥ al-Bukhārī*** (d. 256 AH), al-Sulṭāniyyah edition | Highest authority for any report it contains | ḥadīth number | `sources/1681.epub` |
| 2 | ***Ṣaḥīḥ Muslim*** (d. 261 AH), ed. Muḥammad Fuʾād ʿAbd al-Bāqī | Highest authority for any report it contains | ḥadīth number (the bracketed one) | `sources/1727.epub` |
| 3 | ***Subul al-Hudā war-Rashād fī Sīrat Khayr al-ʿIbād***, Imām al-Ṣāliḥī (d. 942 AH). Dār al-Kutub al-ʿIlmiyyah, Beirut, 1414/1993, 12 vols | The narrative, campaign and geographical backbone | vol:page | `sources/1693.epub` |
| 4 | ***al-Iṣābah fī Tamyīz al-Ṣaḥābah***, al-Ḥāfiẓ Ibn Ḥajar (d. 852 AH). Dār al-Kutub al-ʿIlmiyyah, Beirut, 1415/1995, 8 vols, ed. ʿĀdil ʿAbd al-Mawjūd & ʿAlī Muʿawwaḍ | Biographies of the Ṣaḥābah | vol:page (and entry no.) | `sources/9767.epub` |
| 5 | ***al-Bidāyah wa-l-Nihāyah***, Ibn Kathīr (d. 774 AH), ed. ʿAbdullāh b. ʿAbd al-Muḥsin al-Turkī. Dār Hajr, 1417–1419/1997–98, 21 vols | **Only** for what follows the Prophet's ﷺ death — vol. 8, p. 79 onward | vol:page | `sources/4445.epub` |

**Precedence.** Where sources differ, the Ṣaḥīḥayn lead: give their wording and present the other report
as a variant ("in another report…"). Between *Subul al-Hudā* and *al-Iṣābah*, follow the subject — *Subul*
for events, *al-Iṣābah* for a Companion's name, lineage and dates — and report a real disagreement as one.
*al-Bidāyah* is used only where the first four are silent, and only for the period after the Prophet's ﷺ
death; `audit.py` flags any *al-Bidāyah* citation to a page before 8:79.

**Scope — the prophetic era comes first.** The current priority is the Prophet's ﷺ life and the Ṣaḥābah
within it. Do not create new notes on the period after his death, and do not expand the existing ones,
unless the user asks for it. When such a note is rewritten, it is rewritten from these sources and may be
short. This is about notes *on* that period: a Companion's own later life, office and death are part of his
biography, and his note gives them in outline (a paragraph or two for a caliph, a sentence or two for others).

**Coverage.** "Incomplete but sourced is correct" is a rule about what the books do not say, not a licence to
stop at the first page read. `docs/coverage.md` lists, for each type of note, what a reader will look for; where
one of the five books has it, the note has it. See **Coverage** below for how the queue does this.

This is a religious text: **every statement in every note must trace to one of these five books and be
verifiable on the page or ḥadīth cited.** This rule overrides helpfulness, completeness and fluency — an incomplete
note that is fully sourced is correct; a rich note carrying unsourced background is defective, however
accurate that background may be.

**Do not add anything from general knowledge of the sīrah**, however well established. If none of the
books mentions a detail, it does not enter the vault. Where a fact is needed but absent, say so
explicitly ("the sources do not give his death date").

**Read before writing.** A heading, a chapter title or an index entry establishes only *where* a topic is
treated, never the content of a claim. Before writing or editing a claim, read the page and write from
its text:

```bash
python3 audit.py --page S 6:77-78      # Subul al-Hudā, vol. 6, pp. 77–78 (matn, then taḥqīq)
python3 audit.py --page I 7:99-100     # al-Iṣābah, vol. 7, pp. 99–100
python3 audit.py --page B 9:414        # al-Bidāyah, vol. 9, p. 414
python3 audit.py --page K 3039         # Ṣaḥīḥ al-Bukhārī, ḥadīth 3039 — prints the report itself
python3 audit.py --page M 1779         # Ṣaḥīḥ Muslim, ḥadīth 1779 — every sub-report with that number
python3 audit.py --page K 3039 --whole-pages   # the whole page(s) the report is on
python3 audit.py --page K 3039 --tashkil       # with the vocalisation marks (dropped by default to save reading cost)
```

For the Ṣaḥīḥayn, find the report from the citation *Subul al-Hudā* gives ("rawāhu al-Bukhārī…") or by
searching the EPUB text, then confirm its number with `--page` before citing it. Read the whole report:
the wording you quote must be in the report you cite, not in a neighbouring one or a variant elsewhere
(Bukhārī often has a shorter and a longer version of the same report under different numbers).

Never cite a page whose text you have not inspected, and read the **whole** page (see failure modes).

### What may and may not carry a citation

- **Only what the page says.** A citation certifies the whole claim before it. Do not attach a citation
  to framing, context or inference the page does not contain ("following the Khandaq…", "to neutralise
  the confederates of Quraysh…"). If the context is needed and is sourced elsewhere, cite that page; if
  not, leave it out.
- **No editorial analysis presented as sourced.** Sections such as "Strategic Significance", "Lessons" or
  "Legacy" are acceptable only where they report what al-Ṣāliḥī or Ibn Ḥajar themselves say (e.g. the
  *tanbīhāt* and *fawāʾid* in *Subul*). Otherwise omit them.
- **Keep the source's qualifiers — never upgrade them.** A report introduced with *qīla*, *ruwiya*,
  *zuʿima*, *yuqālu* stays "it is said / it is reported". A *khilāf* (two counts, two dates, two names)
  is given as a *khilāf*. The author's own verdict — *al-ṣaḥīḥ*, *al-ashhar*, *laysa bi-shayʾ*, a grading
  he quotes — is reported as his verdict. Example: *al-Iṣābah* 7:100 says *wa-qīla innahu mimman shāraka
  fī qatl Musaylimah*; writing "he struck Musaylimah down" turns a weak report into a fact.
- **Nasab exactly as the book gives it.** Do not extend a lineage beyond what the cited entry states.
- **Other works appear only through the five books.** When al-Ṣāliḥī, Ibn Ḥajar or Ibn Kathīr quotes
  Ibn Isḥāq, al-Wāqidī, Ibn Saʿd, al-Ṭabarī, al-Ṭabarānī, Aḥmad etc., you may name that authority, framed
  as transmitted and cited to the canonical page — `(al-Ṭabarānī, as cited in *Subul al-Hudā*, 4:192)` or
  "al-Ṣāliḥī reports from Ibn Isḥāq that … (*Subul al-Hudā*, 4:192)". Never cite another work's own
  pagination or ḥadīth number, and never list another work in a note's References. (al-Bukhārī and Muslim
  are now sources in their own right: cite them directly by number.) `audit.py` flags other works cited without
  `as cited in` / `apud` / `quoted by` framing.
- **Arabic quotations are verbatim** from the cited page (vocalisation may be added). If you are
  paraphrasing, do not use «…».

### The two tiers, and how to cite them

*Subul al-Hudā* and *al-Iṣābah*, in these editions, each contain two voices (the same holds for
al-Turkī's apparatus to *al-Bidāyah* and ʿAbd al-Bāqī's notes to Muslim). **Both may be cited; they must be told apart.**

| Source & tier | Whose words | Cite as |
| --- | --- | --- |
| *Subul al-Hudā*: matn | Imām al-Ṣāliḥī (d. 942 AH) | `*Subul al-Hudā*, 4:50` |
| *Subul al-Hudā*: taḥqīq | Editors (1414/1993), citing al-Khulāṣah, al-Taqrīb, al-Iṣābah, al-Aʿlām… | `*Subul al-Hudā*, 1:68 n. 5 (taḥqīq)` |
| *al-Iṣābah*: matn | al-Ḥāfiẓ Ibn Ḥajar (d. 852 AH) | `*al-Iṣābah*, 4:145` or `*al-Iṣābah*, no. 4835 (4:145)` |
| *al-Iṣābah*: taḥqīq | Editors (1415/1995), apparatus | `*al-Iṣābah*, 4:145 n. 1 (taḥqīq)` |

In the EPUBs the apparatus is every `<p class="hamesh">` on a page; everything else is matn
(`--page` prints them separately). The apparatus is where transmitters' biographies (death years, gradings,
work titles) live; it is never to be presented as the author's own statement.

**Square brackets inside the matn are not the apparatus** (owner's ruling, Dec 2026). Where the *Subul*
edition explains its brackets, its footnote says the words are missing from one or more manuscripts and
supplied from the others or from the ḥadīth works («ما بين المعكوفين سقط في أ، ب», 11:371; also 11:386,
9:49): a bracket marks a manuscript difference, not the editors' own words. So words printed in square
brackets in the matn, with no editors' footnote explaining them, are cited as the author's text (matn), and
the note says nothing about who supplied them. The editors' footnotes themselves are still cited as
taḥqīq. A blind auditor must not report such words as misattributed.

### Citation format

- **Footnotes** (new and rewritten notes): put `[^key]` after the sentence or clause it supports, and the
  definitions at the end of the note — `[^s4.192]: *Subul al-Hudā*, 4:192–193.` Keys are `s<vol>.<page>`,
  `i<vol>.<page>` or `b<vol>.<page>`, and `bukh<no.>` / `musl<no.>` for the Ṣaḥīḥayn —
  `[^bukh3039]: *Ṣaḥīḥ al-Bukhārī*, no. 3039.` (add a letter for a second footnote on the same page: `i3.146b`); reuse a key for a
  repeated citation. A definition may add a short note after the citation (which report the wording comes
  from, a variant name), and the definition must cite the page for that note too. `audit.py` expands each
  footnote into its claim before checking it.
- Older notes cite inline after each claim — `(*Subul al-Hudā*, 4:192–193)`, `(*al-Iṣābah*, 1:533; 3:461)`
  — which remains valid; convert to footnotes when a note is rewritten.
- `primary_source:` in frontmatter gives the source(s), volume(s) and page range(s).
- The bare shorthand `(vol. N, pp. X–Y)` **always means *Subul al-Hudā***. *al-Iṣābah* pagination must
  always name the book (`*al-Iṣābah*, vol. 3, pp. 460–461, no. 4365`) or it is read — and validated — as
  Subul.
- Longer notes end with a numbered `## References` list in full bibliographic form, **containing only the
  canonical books the note actually cites**.
- Never invent a volume/page. If you cannot find the page, say so rather than fabricating one.

### Gregorian dates — exempt

The books date in Hijrī. **Hijrī→Gregorian conversion is outside the scope of the sourcing rule** — it is
checkable arithmetic, not a claim about the sīrah — so `CE` dates may be given. This is the single
exemption. Ages, troop counts, casualty figures, distances and Hijrī dates are content and fully governed.

### Hijrī year tags

A year tag (`1-ah`, `2-ah` …) is a claim, but its year may be reached by the same kind of arithmetic
(owner's ruling, Dec 2026). A note carries one only when

1. a page it cites states the year, or
2. the page dates the event by a count of months from the hijrah and/or a named month, and nothing the
   note reports would put it in a different year.

For (2) the hijrah is counted from Rabīʿ al-Awwal of year 1, so "at the head of N months" is year 1 for N
up to 10, year 2 for N 11–22, year 3 for N 23–34, and so on. Where the page also names the month, the two
must agree; if they do not, no tag. Views placing the event in different years, or only a relative date
("after Badr"), mean no year tag. A rival date that the cited page itself rejects (the author, or the
authority he quotes, calls it an error, weak, or not the sound view) does not block the tag; a rival the
page merely reports alongside, without rejecting it, still does (owner's refinement, Dec 2026). So
Taḥwīl al-Qiblah is `2-ah` (*Subul* 3:373 calls the middle of Rajab of year 2 the sound view and the
chains of the counts other than sixteen and seventeen months weak), and Ghazwat Badr al-Mawʿid `4-ah` (Ibn Kathīr, quoted at 4:339, calls
Mūsā b. ʿUqbah's year three an error). The blind audit checks year tags against this rule, and the fixer may
remove or correct one.

### Unsettled points — `docs/deferred.md`

Until Dec 2026 the skills wrote every point they could not settle into `ledger/QUESTIONS.md` for the owner,
about three per note; 84 stood open and none had been answered, because he does not have the time. So a
session that cannot settle a point (a likely misprint, Arabic that reads two ways, two books in conflict,
where a quotation ends) now takes the **cautious reading** — says less, keeps the qualifier, writes the name
as printed, names no speaker — appends one line to `docs/deferred.md`, and moves on:

```
## <note name>            (or ## General)
- <YYYY-MM-DD> · <step> · <page or ledger entry> — <the point>; reading taken: <what the note says>
```

No skill adds to `ledger/QUESTIONS.md` any more. It keeps only questions the owner actually has to rule on,
and its rulings (`- [x]` … `→`) and those in `ledger/GLOSSARY.md` are read and obeyed as before. A point
that keeps recurring across notes is the only kind worth his time: the orchestrating session (the one
running or reviewing the queue) reads `docs/deferred.md`, and raises such points to him in batches; his
ruling goes into `ledger/GLOSSARY.md` (or `QUESTIONS.md`), and the notes are brought into line.

### Failure modes seen in this vault

- **Close but wrong.** `4:49` for a martyrdom at `4:45` passes every mechanical check. The Badr audit
  found fourteen of these in one entry. `audit.py` reports "found at V:P" when a missing item is on a
  neighbouring page — treat that as a probable mis-citation and read both pages.
- **A passing mention cited for a narrative.** *Subul al-Hudā* 11:275 is about ʿUmar's death and names
  al-Yarmūk once, in a list of conquests; it was cited for a full account of the battle (Heraclius's
  farewell, al-Wāqūṣah, chained soldiers) that is on no cited page.
- **General knowledge with a nearby citation attached.** Typical signs: long nasab chains, named
  sub-battles or places, dramatic detail ("dozens of wounds"), campaign lists ("Khaybar and Ḥunayn") that
  the cited entry does not mention.
- **Reading the top of a page is not reading the page.** A page often opens with the tail of the previous
  section's glossary. `6:94` opens with a lexical *tanbīh* on weights and zakāt and then carries the whole
  Dūmat al-Jandal expedition. Judging it by its first lines produced a wrong "correction" that had to be
  reverted.
- **The Ṣaḥīḥayn index was blind until Nov 2026.** Shamela splits each printed page of the Ṣaḥīḥayn
  over several files, and `audit.py` used to keep only the last file per page — 86% of al-Bukhārī and 71%
  of Muslim were unreadable, and `--page K|M` showed a neighbouring report. A re-check of every
  Ṣaḥīḥayn citation then found wording attached to the wrong number (e.g. no. 1327 for words that are in
  3877, 4092 for 4091). If a report "isn't in the EPUB", suspect the tool before the book.
- **Known misprints in the Muslim EPUB.** Some thirty ḥadīths carry a wrong bracketed number: Ḥāṭib's
  report is printed «(٢١٩٥)» but is no. 2495, and sub-reports 260–261 (the opening of the Prophet's ﷺ chest
  in childhood) are printed «(١٦١)» but belong to no. 162. `audit.py` corrects each one by its number and
  opening words (`_NUMBER_FIXES`), so `--page M 2495` finds it. Nos. 937, 1065, 1173, 1367 and 1824 are still
  not found under their own numbers. When a number and its neighbours do not run in order, suspect a misprint.
  The editors' introduction to *Subul al-Hudā* (vol. 1, before p. 3) carries no page markers in the EPUB,
  so it cannot be checked by `--page`.
- **A corrected claim can survive elsewhere.** "Christian Arab confederation of Banū Kalb" was removed
  from `Banū Kalb` but still stood in `ʿAbd al-Raḥmān b. ʿAwf`. After fixing a claim, grep the vault.

### Where the books are silent

Some authorities *Subul al-Hudā* cites have no biographical entry in *Subul* or *al-Iṣābah* (e.g. Mūsā
b. ʿUqbah, Ibn Kathīr, al-Ṣāliḥī himself). Their notes record only what is attested — that a book cites
them, which works it names, the verdicts it takes from them — and say plainly that the sources supply no
biography. (*al-Bidāyah*'s obituaries may cover some of them, but they belong to the post-prophetic period
and wait until that work is taken up.) For the period after the Prophet's ﷺ death, use *al-Bidāyah* where
the other four are silent; a note may still be short, or say what is not recorded, rather than be filled
from elsewhere.

### Biographical enrichment for Ṣaḥābah

When creating or updating a Ṣaḥābī's note, read their *al-Iṣābah* entry (and any *Subul al-Hudā*
treatment) in full, and record **what those entries give**: lineage to common progenitors, maternal
lineage, tribe and clan, *ḥilf* and *walāʾ*, marriages, *riḍāʿah*, progeny, order of conversion, trials in
Makkah, the hijrahs, campaigns, death date, age, place and burial. Where an entry is silent on one of
these, the note is silent or says so — the list is what to look for, not what must be filled.

## Note conventions

**Frontmatter.** Every note carries `title`, `arabic` (Arabic-script name), `type`, `tags`, and almost
always `aliases` and `primary_source`. Other keys are deliberately **type- and note-specific**
(`date_hijri`, `location`, `commanders_muslim` / `commanders_enemy`, `strength_muslim`, `casualties_enemy`,
`quranic_reference(s)`, `birth` / `death`, `surah_number` / `total_ayahs`…) — do not normalise them into a
fixed schema. Frontmatter values are claims too: a number in `strength_muslim` needs the same source as
one in the body. **Aliases** are the exception in part: a spelling variant or plain English rendering of the
note's own name ("Ghazwah al-Suwayq", "Expedition of the Barley Meal") is a search aid and needs no source;
a substantively different name (a second name, a kunyah, an epithet) is a claim and stays only if a cited
page gives it. A value containing a wikilink must be quoted (`location: "[[Badr]]"`); multi-valued keys
are YAML lists.

**Transliteration is strict IJMES** (`ʿAlī b. Abī Ṭālib`, `Ghazwat Uḥud`, `Ṣulḥ al-Ḥudaybiyah`) and is
load-bearing: file names, wikilinks and aliases use the same diacritics, so a mistyped `ʿ`/`ʾ` or a
missing macron silently breaks a link. Copy names from existing notes rather than retyping them. One
inconsistency is preserved deliberately: the Prophet's note is `Muḥammad b. ʻAbdullah.md` (curly `ʻ`, no
diacritics on Abdullah), so it is always linked with a display alias —
`[[Muḥammad b. ʻAbdullah|Muḥammad b. ʿAbdullāh]] ﷺ`.

**Writing style — encyclopedic prose.** Write for an educated general reader, in the manner of a good
Wikipedia article; `Abū Dujānah.md` is the model.
- `# Title (Arabic script)`, an italic epithet line, then a **lead paragraph** summarising the subject
  (sourced like everything else), then plain-titled `##` sections (Name, Early life, Badr, Uḥud, Later
  campaigns, Death…), in chronological order.
- **Paragraphs, not bullet lists.** Tell the story in connected sentences. Lists and tables only for
  material that really is a list — rosters, participants, *asbāb al-nuzūl*.
- **State it as fact; the footnote attributes it** — Wikipedia's manner. Never "al-Ṣāliḥī says", "Ibn Ḥajar
  gives", "according to *al-Iṣābah*", "the source does not say" in the narrative.
- **Name people as participants, not as sources.** "al-Zubayr followed him to see what he would do", not
  "al-Ṣāliḥī reports from Isḥāq b. Rāhawayh and al-Bazzār from al-Zubayr that…". The footnote carries the
  attribution. Name an authority in the text only when the reader needs it: a weak report ("according to
  one report", "it is said"), a disagreement ("others credit Thābit b. al-Jidhʿ"), or a verdict ("the
  better-known view is…"). This changes the wording, never the rule: a *qīla* is still marked as one.
- **Arabic sparingly**: quote in `«…»` (blockquote, English beneath) for famous or decisive words; otherwise
  paraphrase in English. Vocalisation notes, chains of transmission and editors' remarks go in footnotes.
- `> [!NOTE]` callouts only for genuine asides a general reader may skip.

**Honorifics** are Unicode ligatures written bare after the name, as the source text does. Gender and
number must agree, so this is never a blind find-and-replace:

| Char | Codepoint | Reading | Use for |
| --- | --- | --- | --- |
| ﷺ | U+FDFA | ṣallā Allāhu ʿalayhi wa-sallam | the Prophet ﷺ |
| ﵁ | U+FD41 | raḍiya Allāhu ʿanhu | one male Companion |
| ﵂ | U+FD42 | raḍiya Allāhu ʿanhā | one female Companion |
| ﵃ | U+FD43 | raḍiya Allāhu ʿanhum | a group of men |
| ﵄ | U+FD44 | raḍiya Allāhu ʿanhumā | two people |
| ﵅ | U+FD45 | raḍiya Allāhu ʿanhunna | a group of women |
| ﵊ | U+FD4A | ʿalayhi al-salām | prophets and angels |
| ﵉ | U+FD49 | ʿalayhimā al-salām | two prophets together |
| ﵍ | U+FD4D | ʿalayhā al-salām | Maryam alone |
| ☠ | — | — | antagonists who died in opposition |

**Tags** repeat `type` first, then era (`makkan_era`), Hijrī year (`2-ah`, under the rule in **Hijrī year
tags**), role (`sahabi`, `badri`,
`ashara_mubashsharah`, `ansari`, `muhajir`, `munafiq`), topic, and the verification tag above. Reuse the
existing vocabulary.

## Audit tooling (`audit.py`)

```bash
python3 audit.py                          # structure + content-triage summary (≈7 s)
python3 audit.py --note "Sariyyat al-Ghamr" # every finding for one note
python3 audit.py --sheet "Sariyyat al-Ghamr" # review/<note>.sheet.md: claims, flags, full cited pages
python3 audit.py --report review/_triage.md  # every finding for every note, as Markdown
python3 audit.py --page S 6:77-78          # print pages (S = Subul al-Hudā, I = al-Iṣābah)
python3 audit.py --exists "Name" "Name"     # which names have a note (and the link to write)
python3 audit.py --page S 4:170-180 --out review/src.txt   # write pages to a file instead of printing
python3 audit.py --chapters "ʿUmar b. al-Khaṭṭāb" # the chapters the books give to a person, and what a reader expects
python3 audit.py --where "ʿUmar b. al-Khaṭṭāb"    # pages of Subul and (from 8:79) al-Bidāyah that name a person
python3 audit.py --headings قصة البيعة      # headings in the five books, by Arabic words
python3 audit.py --questions              # open questions in ledger/QUESTIONS.md (only those the owner must rule on)
python3 review_questions.py               # rule on them in the browser: http://127.0.0.1:8765 (writes QUESTIONS.md)
python3 audit.py --ledger                 # every Arabic snippet in ledger/*.md is verbatim on its page
python3 audit.py --links | --citations | --no-content | --reindex
python3 -m unittest discover tests        # tests of the tool itself, against the real EPUBs
```

**Structural checks** — the exit code is non-zero if any fails:
1. *Citation bounds*: every cited vol:page (every page of a list or range) and every cited ḥadīth number
   exists in its EPUB.
2. *Hub completeness*: every note is linked from `The Sīrah.md`.
3. *Wrapped links*: no wikilink contains a line break.
4. *Frontmatter*: required fields present.
5. *Alias collisions*: no alias or extra search name is claimed by two notes unless `site_search.json`
   lists it under `primary` or `ambiguous`; and `site_search.json` names only notes that exist.
Unresolved wikilinks are counted but are not failures (they are intentional).

**Content triage** — informational. Each line is split at its citations; the text before a citation is
checked against the Arabic of the pages it cites. A citation spanning more than 12 pages is skipped; where a
note has findings, `--note` lists such lines as "not content-checked". A footnote definition counts only as
its citations: the commentary after them is not checked.

| Flag | Meaning |
| --- | --- |
| `number` | a numeral in the claim matches no digit or Arabic number word (incl. compounds) on the pages |
| `term` | a transliterated name's consonantal skeleton is absent from the pages |
| `phrase` | an italic transliterated Arabic phrase is absent from the pages |
| `quote` | a part of a «…» quotation (split at …) does not stand unbroken on the cited pages, or the parts are not in that order; honorific formulas are ignored and a run-over to the next cited page is allowed |
| `apparatus` | a term occurs only in the editors' footnotes but is cited as matn |
| `uncited` | a substantive line with no citation to any of the five books |
| `other-work` | another work cited directly, or listed in References |
| `scope` | *al-Bidāyah* cited for the period before the Prophet's ﷺ death (before vol. 8, p. 79) |
| `voice` | (footnoted notes) a narrative sentence names the book or its author as its subject — "Ibn Ḥajar gives…", "the source does not say…" — instead of stating the fact; allowed under a disputes heading |
| `spelling` | the note says Medina, Madinah, Mecca, Allah or God where the house spelling is Madīnah, Makkah and Allāh (`ledger/GLOSSARY.md`); aliases and tags are not looked at |

"found at V:P" means the missing item does appear within three pages of the citation (the nearest page is named).

The word "two" and the Arabic dual are not matched against each other: only a digit `2` is checked.

**The Ṣaḥīḥayn and the editors' notes.** `--page` and the packet print the editors' notes (after a rule in the
EPUB) under *taḥqīq*, and a citation marked "editor's note (taḥqīq)" or "n. X (taḥqīq)" counts as one. Where
two numbers share a printed report, both resolve to it; a few numbers the EPUB misprints are corrected in
`_NUMBER_FIXES`. Not in the EPUBs at all: Bukhārī 7123 and 7125, and Muslim 299, 822, 937, 961, 1065, 1076,
1173, 1367, 1683, 1824, 2183, 2202, 2483, 2495, 2620, 2780. `--ledger` accepts a Ṣaḥīḥayn snippet from either
tier.

**What a flag means, and what it does not.** The triage is a list of places to look, not a verdict. A
flag may be sound (an English exonym, a spelling variant, an orthographic alif, a Qurʾān quotation in
different script). An *unflagged* claim is **not** thereby verified: the checks see numbers, names and
quotations, not meaning — "fought valiantly", a reversed relationship, a wrong attribution or a *qīla*
turned into a fact all pass silently. A quotation cut so as to drop a leading negation also passes, and a
gloss the page sets inside the quoted words («خلوها- أي ناقته- فإنها…») makes a faithful quotation flag. Only reading the page verifies a claim.

**Workflow.** After writing or editing a note: run `--note` on it and resolve every flag — correct the
claim, correct the citation, or (if the flag is a false positive) leave it with a reason you can state.
Then run the plain audit to confirm no structural failures. To read one note against its pages by hand,
generate a `--sheet`; the owner's acceptance check is `spot_check.py` (**Spot checks**).
