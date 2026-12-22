#!/usr/bin/env python3
"""
site_publish.py — last step of build.sh: refuse to deploy if public/ holds something from the repository
that is not meant to be public. Quartz publishes every file in the vault that ignorePatterns (in
quartz.config.yaml) does not name, so a new script or settings file is published unless listed there.

Usage: python3 site_publish.py [public_dir]      (default: public)
"""

import os
import sys

FORBIDDEN = (".py", ".pyc", ".sh", ".yaml", ".yml", ".scss", ".mjs", ".tsv", ".epub", ".base", ".canvas",
             ".md", ".json")
ALLOWED = {"static/contentIndex.json"}
AGENT_PAGES = {"claude.html", "gemini.html", "agents.html", "readme.html"}
PRIVATE_DIRS = {"docs", "ledger", "review", "sources", "tests", ".claude", ".agents", ".github"}


def private_files(public):
    """Paths under public/ that should not be there."""
    bad = []
    for root, _, files in os.walk(public):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), public).replace(os.sep, "/")
            low = rel.lower()
            stem = low[:-5] if low.endswith(".html") else low
            if rel in ALLOWED:
                continue
            if (low.endswith(FORBIDDEN) or stem.endswith(FORBIDDEN) or low in AGENT_PAGES
                    or low.split("/")[0] in PRIVATE_DIRS):
                bad.append(rel)
    return sorted(bad)


def main(public):
    bad = private_files(public)
    if bad:
        print(f"Publish check FAILED: {len(bad)} file(s) in public/ must not be published:")
        for rel in bad[:20]:
            print(f"  - {rel}")
        print("Add them to ignorePatterns in quartz.config.yaml.")
        return 1
    print("Publish check passed: no repository files in public/.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "public"))
