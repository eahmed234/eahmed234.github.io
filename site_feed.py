#!/usr/bin/env python3
"""
site_feed.py — post-build step for nabiwiki (run by build.sh after site_search.py).

Quartz's feed (index.xml) is built from every page, so tag pages, all dated at build time, filled it.
quartz.config.yaml now asks for every page (rssLimit); this step keeps the newest FEED_SIZE notes, in
Quartz's newest-first order, with their title, link, date and description. A note is what the search
index lists (site_search.py has dropped tag pages and .base files from it and unpublished notes are never
built), less the index pages (the hub, the start page).

Usage: python3 site_feed.py [public_dir]      (default: public)
"""

import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from audit import load_notes  # noqa: E402

FEED_SIZE = 20


def filter_feed(xml, slugs, size=FEED_SIZE):
    """The feed with only the items whose page is in `slugs`, at most `size` of them; (xml, kept)."""
    kept = 0

    def sub(m):
        nonlocal kept
        link = re.search(r"<link>https?://[^/<]+/?([^<]*)</link>", m.group(0))
        if not link or urllib.parse.unquote(link.group(1)) not in slugs or kept >= size:
            return ""
        kept += 1
        return m.group(0)
    xml = re.sub(r"<item>.*?</item>", sub, xml, flags=re.S)
    xml = re.sub(r"(</generator>\s*)\n?", r"\1", xml)
    xml = re.sub(r"<description>[^<]*</description>(\s*<generator>)",
                 lambda m: f"<description>The {kept} most recently changed notes on nabiwiki</description>{m.group(1)}",
                 xml, count=1)
    return xml, kept


def main(public):
    notes, _ = load_notes()
    with open(os.path.join(public, "static", "contentIndex.json"), encoding="utf-8") as f:
        index = json.load(f)
    slugs = set()
    for slug, e in index.items():
        name = (e.get("filePath") or "")[:-3]
        if name in notes and notes[name]["fm"].get("type") != "index":
            slugs.add(slug)
    path = os.path.join(public, "index.xml")
    with open(path, encoding="utf-8") as f:
        xml = f.read()
    xml, kept = filter_feed(xml, slugs)
    ET.fromstring(xml.encode("utf-8"))                      # fail the build on a malformed feed
    if not kept:
        sys.exit("Feed: no note left in index.xml — has Quartz's feed changed?")
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"Feed: {kept} newest notes of {len(slugs)}.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
