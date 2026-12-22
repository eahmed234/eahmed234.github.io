"""Tests for the plain functions of the site_*.py steps; no Quartz build needed.
Run from the vault root: python3 -m unittest discover -s tests"""

import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import site_arabic    # noqa: E402
import site_feed      # noqa: E402
import site_publish   # noqa: E402
import site_search    # noqa: E402

AR = '<span class="nw-ar" lang="ar" dir="rtl">'
NODIR = '<span class="nw-ar" lang="ar">'


def mark(s):
    return site_arabic.mark_page(s)[0]


def text_of(s):
    return re.sub(r"<[^>]*>", "", s)


class Arabic(unittest.TestCase):
    def test_punctuation_stays_outside(self):
        self.assertEqual(mark("<p>He said «ما خلأت القصواء … ولكن».</p>"),
                         f"<p>He said «{AR}ما خلأت القصواء … ولكن</span>».</p>")
        self.assertEqual(mark("<p>Badr (بدر) ﵁</p>"), f"<p>Badr ({AR}بدر</span>) ﵁</p>")

    def test_mixed_line_and_marks(self):
        self.assertEqual(mark("<li>أُحُدٌ and مكة</li>"), f"<li>{AR}أُحُدٌ</span> and {AR}مكة</span></li>")

    def test_skipped(self):
        for s in ('<p lang="ar">بدر</p>', '<div dir="rtl" lang="ar"><b>بدر</b></div>', "<code>بدر</code>",
                  "<title>بدر</title>", "<script>var a='بدر'</script>", '<meta content="بدر">',
                  '<a title="بدر">x</a>', "<p>the Prophet ﷺ and Abū Bakr ﵁, ﷲ</p>"):
            self.assertEqual(mark(s), s)

    def test_split_phrase_is_not_isolated(self):
        out = mark('<p>x «قال <a href="#">عمر</a> نعم» y</p>')
        self.assertEqual(out.count(NODIR), 3)
        self.assertNotIn("dir=", out)

    def test_blocks_are_separate(self):
        self.assertEqual(mark("<ul><li>بدر</li><li>مكة</li></ul>").count(AR), 2)

    def test_unpaired_bracket_splits_without_isolation(self):
        out = mark("<p>أ) ب</p>")
        self.assertNotIn("dir=", out)
        self.assertEqual(out.count(NODIR), 2)

    def test_text_unchanged_and_idempotent_on_entities(self):
        s = "<p>&quot;قال&quot; &amp; بدر<br/>مكة</p>"
        self.assertEqual(text_of(mark(s)), text_of(s))


def item(slug):
    return f"<item><title>{slug}</title><link>https://example.org/{slug}</link></item>"


class Feed(unittest.TestCase):
    XML = ('<?xml version="1.0" encoding="UTF-8" ?><rss version="2.0"><channel><title>n</title>'
           "<description>Last 9 notes</description>\n<generator>Q</generator>"
           + item("tags/place") + item("untitled.base") + item("badr") + item("u%E1%B8%A5ud") + item("uhud")
           + "</channel></rss>")

    def test_filter_and_limit(self):
        out, kept = site_feed.filter_feed(self.XML, {"badr", "uḥud", "uhud"}, size=2)
        ET.fromstring(out.encode())
        self.assertEqual(kept, 2)
        self.assertEqual(re.findall(r"<title>(.*?)</title>", out), ["n", "badr", "u%E1%B8%A5ud"])
        self.assertIn("The 2 most recently changed notes", out)


class SharedNameMeta(unittest.TestCase):
    def test_tags_replaced(self):
        page = ('<meta property="og:title" content="Not Found"/><meta name="twitter:title" content="Not Found"/>'
                '<meta name="description" content="Not Found"/><meta property="og:description" content="Not Found"/>'
                '<meta property="og:url" content="https://example.org/"/><meta name="viewport" content="w"/>')
        out = site_search.page_meta(page, 'A "B" | nabiwiki', "Shared by 2.", "a-b")
        self.assertNotIn("Not Found", out)
        self.assertIn('content="A &quot;B&quot; | nabiwiki"', out)
        self.assertIn('content="https://example.org/a-b"', out)
        self.assertIn('name="viewport" content="w"', out)


class Publish(unittest.TestCase):
    def test_private_files(self):
        with tempfile.TemporaryDirectory() as d:
            good = ["index.html", "badr.html", "index.xml", "static/contentIndex.json", "static/fonts/OFL.txt",
                    "tags/place.html", "static/a.js"]
            bad = ["spot_check.py", "quartz.config.yaml", "tests/x.py", "claude.html", "docs/site.html",
                   "untitled.base.html", "link_names.json", "rewrite-queue.sh", "ledger/a.html"]
            for rel in good + bad:
                os.makedirs(os.path.join(d, os.path.dirname(rel)), exist_ok=True)
                open(os.path.join(d, rel), "w").close()
            self.assertEqual(site_publish.private_files(d), sorted(bad))


if __name__ == "__main__":
    unittest.main()
