# Site build, navigation and search

Read this before changing `build.sh`, `quartz.config.yaml`, `patch-quartz.mjs`, `custom.scss`, the `site_*.py`
scripts or `site_search.json`. It is not needed for writing or rewriting notes; the rules for those are in
`CLAUDE.md` / `GEMINI.md`.

## Build and deployment

Pushing to `main` runs `.github/workflows/deploy.yml`, which runs `build.sh`. `build.sh` begins with
`python3 audit.py --no-content` under `set -e`: **a citation to a page that does not exist, an orphaned
note, or a wrapped link fails the build, so nothing is deployed** and the live site stays as it was . It then fetches Quartz into `.quartz/` **at the commit pinned as `QUARTZ_REF` in `build.sh`**, copies in
`quartz.config.yaml` and `custom.scss`, adds the notes in `docs/unpublished.txt` to `ignorePatterns` in that copy
(see **Unpublished notes**), runs `patch-quartz.mjs` (folds IJMES diacritics and Arabic script
into ASCII URL slugs — without it the CDN produces redirect loops and 404s — and makes search fold
diacritics and loads the index on first use; see **Search and names**), builds into `public/`, and
runs `site_notice.py` over `public/` (every entry gets a slim notice saying how far it has been checked — see **Verification notices**; the hub and start page get a site-wide version), then runs `site_nav.py`, `site_search.py` and `site_web.py` over `public/`, and copies `start-here.html` to `index.html`, so the short start page
is the homepage and the hub stays at `/the-sirah`; then the workflow uploads `public/` as a GitHub Pages artifact and deploys it (Settings → Pages → Source must be "GitHub Actions"; the repo is `eahmed234/eahmed234.github.io`, so the site is served from the root). The notice lives only in the built HTML — notes are
never edited for it — so it changes on the next build when a note's tag or the audited list changes.
The build runs locally without network access once `.quartz/` and its `node_modules` exist (`bash build.sh`,
about two minutes; output in `public/`, which is git-ignored).
**Site navigation is driven by the hub and frontmatter** (`site_nav.py`; Quartz's Explorer and
Properties plugins are disabled in its favour). The left sidebar mirrors `The Sīrah.md` — its `##`
sections, `###` subsections and the first wikilink of each bullet, in hub order — so reordering or
regrouping the hub reorders the sidebar. Every typed note gets an infobox built from its frontmatter
(fields per `type` are listed in `FIELDS` in `site_nav.py`; a key not listed there is simply not shown) with
role tags (`badri`, `ansari`, `ghazwah`, …) as chips linking to tag pages. Event notes listed under the hub's
*Chronological Master Index* get previous/next links in that order. A note named under `english` in
`site_search.json` ("The Battle of Badr") shows that name under its title, in the browser tab, in the sidebar
and on the previous/next cards; it is a plain rendering of the title, never a claim, and **a new event, sūrah
or place note should get one** (a name for a note that does not exist fails the build). Like the notice, all of this exists only
in the built HTML.
Anything that must not be published goes in `ignorePatterns` in `quartz.config.yaml` (`sources`,
`review`, `audit.py`, the agent docs, …) — except notes, which go in `docs/unpublished.txt` (below).

## Checks and post-build steps

After `site_search.py`, `build.sh` runs:

- **`site_feed.py`** — Quartz's feed is built from every page, tag pages included, so `rssLimit` in
  `quartz.config.yaml` is set high and this step keeps the 20 most recently changed notes (no tag, index or
  unpublished pages).
- **`site_arabic.py`** — wraps runs of Arabic inside English text in `<span class="nw-ar" lang="ar" dir="rtl">`
  for screen readers. Only tags are added. `custom.scss` gives `span.nw-ar` the surrounding font, so inline
  words keep KILF Naskh's Latin line metrics. Where a phrase is split over elements or at an unpaired bracket
  the pieces get no `dir`, which would reorder the words.
  A second pass puts `<bdi>` round an ﷺ that is followed by a footnote number: ﷺ is a right-to-left letter to
  the browser (﵁ and the rest are not), and without isolation it pulled the full stop and the number to its left.
- **Page descriptions** (search engines, link previews, the feed) — `patch-quartz.mjs`, section 7, makes Quartz's
  description plugin take the lead paragraph instead of the page's text from the title on, leave out footnote
  numbers, and not end a sentence at "b." or "no.". A first sentence under 80 characters takes the next one too.
- **`site_publish.py`** (last) — fails the build if `public/` holds a file from the repository that is not
  meant to be public (scripts, settings, agent files, `docs/`, `ledger/` …). Quartz publishes whatever
  `ignorePatterns` does not name, so **a new file in the vault root that is not a note must be added there**.

The plain functions of these steps are tested without a build: `python3 -m unittest discover -s tests`.

**The search index is fetched on first use.** `static/contentIndex.json` holds the text of every note, so
`patch-quartz.mjs` (section 6) fetches it only when search is opened or typed into, and `prefetch: false` in
`quartz.config.yaml` turns off Quartz's link prefetching, which read it on every page. Anything new that uses
`fetchData` on page load would undo this.

**Fonts** come from one Google Fonts stylesheet, Quartz's own; `quartz-fonts` is set to `fontOrigin: local`
so that it does not add a second. A weight or style not listed under `typography` is not loaded. The `latex`
plugin is off (no note has mathematics).

## Verification notices

`site_notice.py` gives each entry one of three notices, from the note's tag and one tracked list:

| State | Condition | Notice |
| --- | --- | --- |
| not yet checked | tagged `unverified`, not in `docs/queue-done.audit-note.txt` | amber: "Not yet checked against the sources." |
| audited | tagged `unverified`, listed in `docs/queue-done.audit-note.txt` (rewritten, then passed the blind audit) | neutral: "Checked by AI, not yet by a person." |
| spot-checked | tagged `verified` (set by the owner only: a human checked a random sample of the batch's claims against the Arabic and the batch passed) | accent tint: "Spot-checked by a person." |

A missing audited list counts as empty; if a note somehow carries both tags, `unverified` wins. A page whose
note has neither tag (none today) gets no notice; the hub and start page keep the site-wide "Work in
progress" notice. The wording is in `NOTICES` in `site_notice.py`, the colours in `custom.scss`
(`.nw-notice-audited`, `.nw-notice-checked`). Every notice ends with a link to **`/how-entries-are-checked`**,
a short page explaining the three states (and that the post-prophetic event entries are unpublished),
which `site_notice.py` writes into `public/` at build time in the hub page's frame (`EXPLAINER_BODY`); it is
not a note and makes no claim about the Sīrah. To see a state without changing a note, run the step on a
copy of a built `public/` in a scratch directory:
`python3 site_notice.py <copy> --audited <list> --notes <dir>`, where `<dir>` holds a copy of a note with
its tag changed (its frontmatter is read in place of the vault's); then `site_nav.py` and `site_search.py`.

## Unpublished notes

`docs/unpublished.txt` lists notes that stay in the vault — unedited, and still linked from the hub, so
`audit.py --no-content` is unaffected — but are not built. At present it holds the event notes of the hub's
chronological section 5 (the era of the Rightly Guided Caliphs), out of scope until rewritten; biographies,
groups, places and Qurʾān notes are never listed. Deleting a line republishes the note on the next build; a
line naming no note fails the build. How it works:

- **Build** — `build.sh` (step 3a) calls `site_nav.ignore_unpublished()`, which adds each name (glob
  characters escaped) to `ignorePatterns` in `.quartz/quartz.config.yaml`, the copy only. Quartz then emits
  no page, alias redirect, tag-page entry, RSS or sitemap entry for them. `site_nav.py` fails the build if
  one was built anyway.
- **Links** — a link to an unpublished note on any published page (hub, notes, start page) is turned into
  its plain text (`<span class="nw-unpublished" title="Not yet published">`), the way the sidebar already
  shows a hub entry that has no page. So the hub still lists the titles, without links. A link to a subject
  that has no note yet gets the same treatment (`title="No entry yet"`): the vault keeps those wikilinks on
  purpose, and the text becomes a link by itself on the first build after the note is written.
- **Sidebar and before/after** — `site_nav.py` leaves unpublished entries out of the Contents sidebar (a
  sub-section left empty disappears) and out of the chronology, so before/after cards skip to the nearest
  published event; infobox values naming one are plain text already.
- **Search** — the notes are not in `contentIndex.json`; `site_search.py` also strips them from the index's
  `links`, writes no redirect for their names (a name shared with a published note goes to that note or to
  a disambiguation page listing only published notes), and skips an `expect` query whose note is
  unpublished.

## Connections and the map

`site_web.py` (after `site_search.py`) replaces Quartz's Backlinks and Graph plugins, both disabled. It reads the
links Quartz recorded in `static/contentIndex.json`, so it follows the notes on every build; it edits no note.

- **Connections** — a section on every entry, before its References and in "On this page": the entries that link
  to it or that it links to, as events (in the hub's order), people, tribes and groups, places, sūrahs and themes,
  scholars and books (whatever the hub lists under *Books and their authors*). A long group shows the six closest
  entries — those linked both ways first, then those that share most connections — and a "Show all N…" button.
- **`/connections`, the map** — one dot per entry (scholars and books left out), larger the more it is connected.
  `site_web_layout.mjs` (Node) places them during the build, always the same way for the same links;
  `site_web_page.mjs` is the page's script and `custom.scss` its styles. The data is inside the page (about 240 KB),
  so nothing else loads it and no other page is heavier for it. `/connections#<page address>` opens the map on one
  entry. A plain scroll moves the page; Ctrl or ⌘ with it, a pinch or the buttons zoom. The page uses the frame of
  *How entries are checked*, and is linked from the Contents sidebar, the start page and every Connections section.

Quartz's own Graph was not turned on because it fetches the whole search index on every page (see above) and
draws tags among the entries.

## Editing from the site

Every note's page ends with **Edit this page on GitHub** (`site_nav.py`, `EDIT_URL`): the note's file in
GitHub's web editor, **on the `drafts` branch**, so a fix made in the browser is committed to `drafts` and
does not deploy until `drafts` is pushed to `main`. Pull before working locally afterwards (obsidian-git's
pull-before-push does this). The audit still runs on the next build, so a broken citation made in the web
editor fails the deploy rather than reaching the site.

## Search and names

A reader types "Abu Bakr", "Omar" or "Battle of Uhud", not IJMES. Three pieces make that work, none of
which touches a note:

- **`patch-quartz.mjs`, section 5** rewrites Quartz's search script: diacritics, ʿayn and hamzah are
  folded and punctuation splits words ("khattab" finds *al-Khaṭṭāb*), in the index, the query and the
  result snippet alike; and a third field, `names`, is searched and ranked with the title. Each edit must
  match Quartz's built file exactly, and **the build fails if one does not** — which is why Quartz is
  pinned. To upgrade Quartz: raise `QUARTZ_REF`, delete `.quartz/`, build, and try the search.
- **`site_search.py`** (after the build) writes each note's other names into the search index as
  `otherNames`: its frontmatter `aliases` and `arabic`, the names under `extra` in `site_search.json`,
  rule-made English forms (*Ghazwat/Sariyyat X* → "Expedition of X", *Sūrat* → "Surah", *Jabal* → "Mount",
  *Banū* → "Bani / Tribe of") and common spellings of the title (ibn/bin, Zaid, Saad, Waleed). It drops
  tag pages and `.base` files from the index, orders notes by inbound links, writes a redirect for every
  extra name, and settles shared names (below). It also deletes the redirect Quartz writes at a note's
  unfolded name when that differs from the page only in letter case (`Badr.html` → `badr`,
  `Start-Here.html` → `start-here`): a case-insensitive host or file system answers such a redirect for the page itself and the browser loops for ever. GitHub Pages is case-sensitive, so the deletion is a precaution. It then checks every query under `expect` and exits
  non-zero — failing the build — if one no longer matches its note.
- **`site_search.json`** is the only hand-kept part: `extra` (note → names a reader may type), `primary`
  (shared name → the one note its URL opens), `ambiguous` (shared names that become a disambiguation
  page), `expect` (query → note). Its names are finding aids, not content: they appear in no note, so the
  sourcing rules do not govern them — keep them to standard English names and spellings, and add no
  claims. Copy note titles from the file names.

**Shared names.** A kunyah or title often belongs to several people (*Abū ʿAbdillāh* is on fifteen notes).
Quartz would send `/abu-abdillah` to whichever it met first — `/abu-bakr` used to open ʿAbdullāh b.
al-Zubayr. `audit.py` therefore **fails when a name (alias or extra name) is claimed by two notes, or is
another note's title, unless `site_search.json` settles it**. When that happens, do not delete the alias:
add the name to `ambiguous`, or to `primary` if one bearer is plainly the one meant.

## Visual design

The look is specified in `docs/design/README.md`, with reference HTML beside it. Colours and fonts are Quartz
theme keys in `quartz.config.yaml` (Source Serif 4 for text; Inter, which Quartz only loads in its "code" slot,
for the interface; Noto Naskh Arabic is added by Quartz). Honorific ligatures (ﷺ ﵁ …) and Arabic words inside
English text come from two self-hosted fallbacks in `fonts/`, **KILF Honorifics** and **KILF Naskh** (from the
`kilf-honorifics` repo, OFL; WOFF2, ~60 KB together): `build.sh` copies them to `/static/fonts`, and `custom.scss`
declares them with a `unicode-range` and lists them after Source Serif 4 and Inter, so they draw only what those
lack. Arabic blocks (`dir="rtl"`, `lang="ar"`) keep Noto Naskh Arabic. To update them, rebuild in that repo and
convert its `dist/*.ttf` to WOFF2 (fontTools, `flavor = "woff2"`) into `fonts/`. Everything else is `custom.scss`; the only hex colours in it
are the two variable blocks at the top (light, `:root[saved-theme="dark"]`). The `content-meta`, `tag-list` and
`reader-mode` plugins are disabled. `custom.scss` dissolves Quartz's left sidebar into the page grid (title and
search become the header row, the Contents nav the left column); on a phone a menu button (added by `site_nav.py`)
opens the nav.

`site_nav.py` also rebuilds the header of each note page: breadcrumb (The Sīrah › hub section), the title with the
Arabic name from the note's own `# Title (Arabic)` heading beside it, the epithet (the first italic paragraph),
then the notice; that heading and paragraph are removed from the body, and "Table of Contents" becomes "On this
page". The homepage keeps its own heading. The infobox sits before the lead paragraph (floated right); on a phone
CSS reorders it after the lead. The Contents sidebar opens only the section holding the current page, shows the
page (bordered pill) and three neighbours either side, and a "Show all N…" button reveals the rest. Before/after
cards replace the old chronology line.
