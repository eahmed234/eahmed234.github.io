#!/usr/bin/env python3
"""
site_notice.py — post-build step for nabiwiki (run by build.sh after Quartz).

Puts a short notice at the top of every published entry saying how far it has been checked. There
are three states, read from the note and from one tracked list:

  unchecked   the note is tagged `unverified` and is not in docs/queue-done.audit-note.txt — it has not
              yet been rewritten from its sources and audited, and may hold untraced material;
  audited     tagged `unverified` and listed in docs/queue-done.audit-note.txt — rewritten from the
              sources and passed an independent (AI) audit against the cited pages;
  checked     tagged `verified` — a human reader checked a random sample of its batch's claims
              against the Arabic and the batch passed. Only the owner sets this tag.

The start page and the hub get a site-wide notice instead; a page whose note carries neither tag gets
none. Every notice links to a short page explaining the three states, which this script writes into
public/ (EXPLAINER_SLUG) from the hub's built page. The notes are never touched: the notices exist only
in the built HTML, so a page's notice changes as soon as its tag or the audited list changes and the
site is rebuilt.

Usage: python3 site_notice.py [public_dir] [--audited FILE] [--notes DIR]
  --audited FILE  the audited list to read (default: docs/queue-done.audit-note.txt; missing = empty)
  --notes DIR     read the frontmatter of any note found in DIR instead of the vault's copy — for testing
                  a state without editing a note (put a copy of the note, with the tag changed, in DIR)
"""

import argparse
import glob
import html
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MARK_ATTR = "data-nabiwiki-notice"
AUDITED_FILE = os.path.join(HERE, "docs", "queue-done.audit-note.txt")
EXPLAINER_SLUG = "how-entries-are-checked"
EXPLAINER_LINK = "How entries are checked"
ANCHOR = '<div class="markdown-preview-view markdown-rendered">'
HUB_FILE = "The Sīrah.md"          # its built page is the frame for the explainer page

# (title, text) per state. Plain words for a reader who knows nothing of how the site is made.
NOTICES = {
    "unchecked": (
        "Not yet checked against the sources.",
        "This entry has not yet been rewritten from the books it cites and checked against them. "
        "It may contain statements that are not traced to those books.",
    ),
    "audited": (
        "Checked by AI, not yet by a person.",
        "This entry was written by AI from the pages it cites, then checked against those pages "
        "in a separate review, also by AI. No person has checked it yet.",
    ),
    "checked": (
        "Spot-checked by a person.",
        "This entry was written and checked by AI. A person then checked a random sample of statements, "
        "from this entry and others reviewed with it, against the cited pages, and the sample passed. "
        "Not every statement has been checked by a person.",
    ),
    "hub": (
        "Work in progress.",
        "Entries are being rewritten from the books they cite and checked against them; "
        "the note at the top of each entry says how far it has got.",
    ),
}

# The explainer page (EXPLAINER_SLUG). Notice titles are repeated so a reader can match them up.
EXPLAINER_TITLE = "How entries are checked"
EXPLAINER_BODY = (
    "<p>Every statement on nabiwiki is meant to come from one of five books — <em>Ṣaḥīḥ al-Bukhārī</em>, "
    "<em>Ṣaḥīḥ Muslim</em>, <em>Subul al-Hudā war-Rashād</em>, <em>al-Iṣābah fī Tamyīz al-Ṣaḥābah</em> and "
    "<em>al-Bidāyah wa-l-Nihāyah</em> — and to be checkable on the page or ḥadīth cited for it. The entries "
    "are written by AI, and the site's editor cannot check each one himself, so every entry opens with a "
    "note saying how far it has been checked:</p>"
    "<ul>"
    f"<li><strong>{NOTICES['unchecked'][0]}</strong> An older entry that has not yet been rewritten from "
    "its sources. Some of what it says may not come from the books it cites.</li>"
    f"<li><strong>{NOTICES['audited'][0]}</strong> The entry was rewritten by AI from the pages it cites, "
    "and a second, separate AI review then read it statement by statement against those pages. "
    "No person has checked it.</li>"
    f"<li><strong>{NOTICES['checked'][0]}</strong> As above, and then a person took a random sample of "
    "statements from a group of entries reviewed together, checked them against the Arabic of the cited "
    "pages, and the sample passed. Not every statement has been checked by a person.</li>"
    "</ul>"
    "<p>Entries on events of the era of the Rightly Guided Caliphs, after the Prophet's ﷺ death, are not "
    "published for now. Their titles still appear in the index, without links; each will return once it "
    "has been rewritten and checked.</p>"
)

ICON = ('<svg class="nw-notice-icon" aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" '
        'stroke="currentColor" stroke-width="1.5"><circle cx="8" cy="8" r="6.5"></circle><path d="M8 4.5v4M8 11v.5"></path></svg>')


def nfc(s):
    return unicodedata.normalize("NFC", s)


def callout(state, href):
    """One slim bordered box (styled in custom.scss, coloured by state); site_nav.py moves it under the
    title block."""
    title, text = NOTICES[state]
    link = f' <a class="nw-notice-link" href="{html.escape(href, quote=True)}">{EXPLAINER_LINK}</a>'
    return (f'<div class="nw-notice nw-notice-{state}" role="note" {MARK_ATTR}="{state}">{ICON}'
            f'<span><strong>{title}</strong> {text}{link}</span></div>')


def is_hub(fname):
    base = os.path.basename(fname).lower()
    return base in ("index.html", "start-here.html") or (base.startswith("the-s") and base.endswith("rah.html"))


def read_list(path):
    """Note names, one per line; blank lines and # comments ignored. A missing file is an empty list."""
    if not path or not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {nfc(line.strip()) for line in f if line.strip() and not line.lstrip().startswith("#")}


def load_frontmatter(notes_dir=None):
    """{note name: frontmatter} for the vault, with any note found in notes_dir taking precedence."""
    from audit import load_notes, parse_frontmatter
    notes, _ = load_notes()
    fms = {nfc(name): n["fm"] for name, n in notes.items()}
    if notes_dir:
        for fp in glob.glob(os.path.join(notes_dir, "*.md")):
            with open(fp, encoding="utf-8") as f:
                fm, _ = parse_frontmatter(f.read())
            fms[nfc(os.path.basename(fp)[:-3])] = fm or {}
    return fms


def state_of(fm, audited, name):
    tags = fm.get("tags") or []
    tags = tags if isinstance(tags, list) else [tags]
    if "unverified" in tags:                # the conservative reading wins if a note somehow has both
        return "audited" if name in audited else "unchecked"
    if "verified" in tags:
        return "checked"
    return None


def page_states(public, audited, notes_dir=None):
    """{slug: state} for the pages whose note carries a verification tag (the tags are not on the page)."""
    fms = load_frontmatter(notes_dir)
    with open(os.path.join(public, "static", "contentIndex.json"), encoding="utf-8") as f:
        index = json.load(f)
    out = {}
    for slug, meta in index.items():
        fp = meta.get("filePath") or ""
        name = nfc(fp[:-3]) if fp.endswith(".md") else None
        if name in fms:
            st = state_of(fms[name], audited, name)
            if st:
                out[slug] = st
    return out


def write_explainer(public):
    """Write public/<EXPLAINER_SLUG>.html in the site's page frame, taken from the hub's built page.
    Falls back to the bare 404 frame (as site_search.py's disambiguation pages do)."""
    article = (f'<article class="popover-hint"><div class="markdown-preview-view markdown-rendered">'
               f'{EXPLAINER_BODY}</div></article>')
    with open(os.path.join(public, "static", "contentIndex.json"), encoding="utf-8") as f:
        hub_slug = next((k for k, v in json.load(f).items() if v.get("filePath") == HUB_FILE), None)
    hub = os.path.join(public, hub_slug + ".html") if hub_slug else None
    hub = hub if hub and os.path.exists(hub) else None
    page = None
    if hub:
        with open(hub, encoding="utf-8") as f:
            tpl = f.read()
        art = re.search(r"<article\b.*?</article>", tpl, re.S)
        h1 = re.search(r'(<h1 class="article-title"[^>]*>).*?(</h1>)', tpl, re.S)
        right = re.search(r'(<div class="right sidebar"[^>]*>).*?(</div><footer)', tpl, re.S)
        if art and h1:                      # the hub's own notice is inside its article, replaced below
            page = tpl[:art.start()] + article + tpl[art.end():]
            page = page.replace(h1.group(0), h1.group(1) + EXPLAINER_TITLE + h1.group(2), 1)
            if right:
                page = re.sub(r'(<div class="right sidebar"[^>]*>).*?(</div><footer)', r"\1\2", page, count=1, flags=re.S)
            page = re.sub(r'<nav class="breadcrumb-container".*?</nav>',
                          lambda _: f'<nav class="nw-crumbs" aria-label="Breadcrumb"><a href="./{hub_slug}">The Sīrah</a></nav>',
                          page, count=1, flags=re.S)
            page = re.sub(r'<meta (?:name|property)="(?:description|og:[a-z:]+|twitter:[a-z:]+)"[^>]*>', "", page)
            page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{EXPLAINER_TITLE} | nabiwiki</title>", page, count=1, flags=re.S)
            page = re.sub(r'data-slug="[^"]*"', f'data-slug="{EXPLAINER_SLUG}"', page, count=1)
    if page is None:
        tpl_path = os.path.join(public, "404.html")
        with open(tpl_path, encoding="utf-8") as f:
            tpl = f.read()
        page = re.sub(r"<article\b.*?</article>", lambda _: article.replace(
            '<article class="popover-hint">', f'<article class="popover-hint"><h1>{EXPLAINER_TITLE}</h1>'), tpl, count=1, flags=re.S)
        page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{EXPLAINER_TITLE} | nabiwiki</title>", page, count=1, flags=re.S)
        page = page.replace('data-slug="404"', f'data-slug="{EXPLAINER_SLUG}"', 1)
        print("Warning: explainer page written in the bare 404 frame (the hub's page was not usable).")
    with open(os.path.join(public, EXPLAINER_SLUG + ".html"), "w", encoding="utf-8") as f:
        f.write(page)


def main(public, audited_path=AUDITED_FILE, notes_dir=None):
    audited = read_list(audited_path)
    states = page_states(public, audited, notes_dir)
    counts, skipped = {}, 0
    for root, _, files in os.walk(public):
        for name in files:
            if not name.endswith(".html"):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8") as f:
                page = f.read()
            if MARK_ATTR in page or ANCHOR not in page:
                continue
            rel = os.path.relpath(path, public)
            slug = rel[:-5].replace(os.sep, "/")
            state = "hub" if is_hub(path) else states.get(slug)
            if not state:
                skipped += 1
                continue
            href = "../" * rel.count(os.sep) + EXPLAINER_SLUG if os.sep in rel else "./" + EXPLAINER_SLUG
            page = page.replace(ANCHOR, ANCHOR + callout(state, href), 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(page)
            counts[state] = counts.get(state, 0) + 1
    if not os.path.exists(os.path.join(public, EXPLAINER_SLUG + ".html")):     # once per build
        write_explainer(public)
    print("Notices: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
          + f" ({skipped} pages without a verification tag; {len(audited)} names in the audited list); "
          f"explainer at /{EXPLAINER_SLUG}.")
    if not counts:
        print("Warning: no page received a notice — has the Quartz markup changed?")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("public", nargs="?", default="public")
    ap.add_argument("--audited", default=AUDITED_FILE)
    ap.add_argument("--notes", default=None)
    a = ap.parse_args()
    main(a.public, a.audited, a.notes)
