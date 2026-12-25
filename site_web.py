#!/usr/bin/env python3
"""
site_web.py — post-build step for nabiwiki (run by build.sh after site_search.py): how the entries connect.

Works from the links Quartz recorded in static/contentIndex.json (unpublished notes and links to them are
already gone from it), so it follows the notes on every build and edits none of them. It adds:

1. A "Connections" section to every entry, before its References, in place of Quartz's flat "Backlinks" list:
   the entries that link to this one or that it links to, grouped as events (in the hub's order), people,
   tribes and groups, places, sūrahs and themes, and scholars and books. A long group shows the SHOWN entries
   closest to this one (see `closeness`) and a "Show all N…" button.
2. The page /connections: a map of the whole web. Positions come from site_web_layout.mjs (Node, already
   needed by the build), the page's script is site_web_page.mjs, its styles are in custom.scss.

Usage: python3 site_web.py [public_dir]      (default: public)
"""

import html
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from site_nav import CONNECTIONS_SLUG, HOME, Linker, load_unpublished, parse_hub  # noqa: E402
from site_notice import EXPLAINER_SLUG  # noqa: E402

GROUPS = [("event", "Events"), ("person", "People"), ("group", "Tribes and groups"), ("place", "Places"),
          ("theme", "Sūrahs and themes"), ("source", "Scholars and books")]
SOURCES_HEADING = "Books and their authors"      # the hub's section on them
SHOWN = 6                 # entries of a group shown before "Show all N…"
PROPHET_SLUG = "muhammad-b.-abdullah"
SITE = "https://eahmed234.github.io/"        # the start page has to name the map by its full address (it is not a note)
MARK = "data-nabiwiki-connections"
MAP_TITLE = "Map of connections"
ANCHORS = ('<h2 id="references">', '<section data-footnotes', "</article>")
TOC_ANCHOR = '<li class="depth-1"><a href="#references"'


def group_of(fm, book=False):
    """The key in GROUPS for a note's frontmatter; None for the hub and the start page. `book`: the hub lists
    the note under SOURCES_HEADING."""
    if book or fm.get("type") == "source":
        return "source"
    return {"event": "event", "person": "person", "group": "group", "place": "place",
            "text": "theme", "topic": "theme"}.get(fm.get("type"))


def web_of(index, kinds):
    """{slug: {slug: True if each links to the other, else False}} between the entries in `kinds`."""
    out = {s: {t for t in index[s].get("links") or [] if t in kinds and t != s} for s in kinds}
    web = {s: {} for s in kinds}
    for s, targets in out.items():
        for t in targets:
            web[s][t] = web[t][s] = s in out[t]
    return web


def closeness(web, a, b):
    """How near b is to a: entries that link to each other come first, then those sharing most connections."""
    shared = len(web[a].keys() & web[b].keys())
    return (web[a][b], shared / ((len(web[a]) * len(web[b])) ** 0.5))


def connections_html(slug, web, kinds, title_of, english_of, order):
    """The "Connections" section for one entry, or '' if it has none."""
    parts = []
    for key, label in GROUPS:
        near = [t for t in web[slug] if kinds[t] == key]
        if not near:
            continue
        top = set(near) if len(near) <= SHOWN + 1 else set(
            sorted(near, key=lambda t: closeness(web, slug, t), reverse=True)[:SHOWN])
        items = []
        for t in sorted(near, key=order):
            en = f'<span class="sn-en">{html.escape(english_of(t))}</span>' if english_of(t) else ""
            far = "" if t in top else ' class="sn-far"'
            items.append(f'<li{far}><a href="./{t}" class="internal">{html.escape(title_of(t))}{en}</a></li>')
        more = ""
        if len(top) < len(near):
            more = ('<li class="sn-more"><button type="button" class="sn-showall" aria-expanded="false">'
                    f"Show all {len(near)}…</button></li>")
        trim = ' class="sn-trim"' if more else ""
        parts.append(f'<div class="nw-conn-group"><h3>{label} <span>{len(near)}</span></h3><ul{trim}>{"".join(items)}{more}</ul></div>')
    if not parts:
        return ""
    see = "" if kinds[slug] == "source" else f' <a href="./{CONNECTIONS_SLUG}#{slug}">See them on the map</a>'
    return (f'<section class="nw-conn" {MARK}><h2 id="connections">Connections</h2>'
            f'<p>Entries that mention this one, or that it mentions.{see}</p>'
            f'<div class="nw-conn-groups">{"".join(parts)}</div></section>')


def add_connections(page, section):
    """Put the section before the References (or the footnotes, or at the end) and into "On this page"."""
    at = next((page.index(a) for a in ANCHORS if a in page), None)
    if at is None or MARK in page:
        return page
    page = page[:at] + section + page[at:]
    return page.replace(TOC_ANCHOR, '<li class="depth-1"><a href="#connections" data-for="connections">Connections</a></li>' + TOC_ANCHOR, 1)


def map_data(index, web, kinds, title_of, english_of):
    """The entries and links the map draws (scholars and books are left out: they are cited, not part of the story)."""
    slugs = sorted(s for s in kinds if kinds[s] != "source")
    at = {s: i for i, s in enumerate(slugs)}
    links = sorted([at[a], at[b], int(both)] for a in slugs for b, both in web[a].items() if b in at and at[a] < at[b])
    run = subprocess.run(["node", os.path.join(HERE, "site_web_layout.mjs")], text=True, capture_output=True,
                         input=json.dumps({"n": len(slugs), "e": links}))
    if run.returncode:
        sys.exit(f"site_web_layout.mjs failed:\n{run.stderr}")
    nodes = []
    for s, (x, y) in zip(slugs, json.loads(run.stdout)):
        kind = {"person": 0, "event": 1}.get(kinds[s], 2)
        other = "; ".join(n for n in (index[s].get("otherNames") or "").split("; ") if not re.search(r"[\u0600-\u06FF]", n))
        nodes.append([title_of(s), kind, x, y, s, english_of(s), other])
    return {"n": nodes, "e": links}


MAP_BODY = (
    '<article class="popover-hint"><p class="nw-map-intro">Every entry on nabiwiki and the links between them. '
    'Search for a name, or choose a dot, to see the people, events and places it is connected with.</p>'
    '<noscript><p>The map needs JavaScript. Every entry also lists its connections above its references.</p></noscript>'
    '<div class="nw-map"><div class="nw-map-bar">'
    '<div class="nw-map-find"><input type="text" role="combobox" aria-expanded="false" aria-controls="nw-map-found" '
    'aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="Find an entry" aria-label="Find an entry on the map">'
    '<ul class="nw-map-found" id="nw-map-found" role="listbox" aria-label="Entries found" hidden></ul></div>'
    '<div class="nw-map-key" role="group" aria-label="Show on the map">'
    '<button type="button" aria-pressed="true"><i class="k0"></i>People</button>'
    '<button type="button" aria-pressed="true"><i class="k1"></i>Events</button>'
    '<button type="button" aria-pressed="true"><i class="k2"></i>Tribes, places, themes</button></div></div>'
    '<div class="nw-map-view"><canvas aria-hidden="true"></canvas><div class="nw-map-zoom">'
    '<button type="button" class="nw-map-in" aria-label="Zoom in">+</button>'
    '<button type="button" class="nw-map-out" aria-label="Zoom out">−</button>'
    '<button type="button" class="nw-map-all">Show all</button></div></div>'
    '<aside class="nw-map-panel" aria-live="polite" aria-label="Connections"></aside></div>'
    "<script>const DATA=/*DATA*/;\n/*SCRIPT*/</script></article>"
)
HOME_LINK = re.compile(rf'<a href="{re.escape(SITE)}{CONNECTIONS_SLUG}" class="external[^"]*">([^<]*)<svg.*?</svg></a>', re.S)
MAP_ABOUT = "A map of every person, event, tribe and place in nabiwiki's entries on the Sīrah, and how they are connected."


def map_page(frame, data, script):
    """The map's page, in the frame of the "How entries are checked" page (header, Contents, footer)."""
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    body = MAP_BODY.replace("/*DATA*/", blob).replace("/*SCRIPT*/", script)
    page, n = re.subn(r"<article\b.*?</article>", lambda _: body, frame, count=1, flags=re.S)
    page, k = re.subn(r'(<h1 class="article-title"[^>]*>).*?(</h1>)', lambda m: m.group(1) + MAP_TITLE + m.group(2), page, count=1, flags=re.S)
    if not n or not k:
        sys.exit("site_web.py: the page used as the map's frame has no article or title — has the markup changed?")
    page = re.sub(r"<title>.*?</title>", f'<title>{MAP_TITLE} | nabiwiki</title><meta name="description" content="{html.escape(MAP_ABOUT)}"/>', page, count=1, flags=re.S)
    page = re.sub(r'(<body[^>]*data-slug=)"[^"]*"', rf'\1"{CONNECTIONS_SLUG}"', page, count=1)
    return page.replace(f'class="sn-hub" href="./{CONNECTIONS_SLUG}"', f'class="sn-hub sn-active" aria-current="page" href="./{CONNECTIONS_SLUG}"', 1)


def main(public):
    linker = Linker(public)
    with open(os.path.join(public, "static", "contentIndex.json"), encoding="utf-8") as f:
        index = json.load(f)
    name_of = {slug: path[:-3] for path, slug in linker.slug_of_file.items() if path[:-3] in linker.notes}
    sections, chrono = parse_hub(linker, load_unpublished())
    books = {linker.slug(t) for sec in sections if sec["title"] == SOURCES_HEADING for sub in sec["subs"] for t, _ in sub["entries"]}
    if not books:
        sys.exit(f'site_web.py: the hub has no section "{SOURCES_HEADING}" — update SOURCES_HEADING.')
    kinds = {s: group_of(linker.notes[n]["fm"], s in books) for s, n in name_of.items()}
    kinds = {s: k for s, k in kinds.items() if k}
    web = web_of(index, kinds)

    def title_of(s):
        title = str(linker.notes[name_of[s]]["fm"].get("title") or name_of[s])
        return title + " ﷺ" if s == PROPHET_SLUG else title

    def english_of(s):
        return linker.english_of(name_of[s])

    place = {linker.slug(t): i for i, t in enumerate(chrono)}

    def order(s):
        plain = re.sub(r"[^a-z ]", "", s.replace("-", " "))
        return (place.get(s, len(place)), re.sub(r"^al ", "", plain))

    done = 0
    for s in kinds:
        path = os.path.join(public, s + ".html")
        with open(path, encoding="utf-8") as f:
            page = f.read()
        section = connections_html(s, web, kinds, title_of, english_of, order)
        new = add_connections(page, section) if section else page
        done += MARK in new
        if new != page:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
    with open(os.path.join(public, EXPLAINER_SLUG + ".html"), encoding="utf-8") as f:
        frame = f.read()
    with open(os.path.join(HERE, "site_web_page.mjs"), encoding="utf-8") as f:
        script = f.read()
    data = map_data(index, web, kinds, title_of, english_of)
    page = map_page(frame, data, script)
    with open(os.path.join(public, CONNECTIONS_SLUG + ".html"), "w", encoding="utf-8") as f:
        f.write(page)
    home = os.path.join(public, slug_home + ".html") if (slug_home := linker.slug(HOME)) else ""
    if os.path.exists(home):                  # an ordinary link on the site itself, without the "leaves the site" icon
        with open(home, encoding="utf-8") as f:
            page_home = f.read()
        with open(home, "w", encoding="utf-8") as f:
            f.write(HOME_LINK.sub(rf'<a href="./{CONNECTIONS_SLUG}" class="internal">\1</a>', page_home))
    alone = [title_of(s) for s in kinds if not web[s]]
    print(f"Connections: listed on {done} entries; map of {len(data['n'])} entries and {len(data['e'])} links "
          f"({len(page) // 1024} KB)" + (f"; no connection at all: {', '.join(alone)}" if alone else "") + ".")
    if not done:
        sys.exit("site_web.py: no entry got its connections — has the markup changed?")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
