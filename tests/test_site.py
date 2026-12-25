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
import site_nav       # noqa: E402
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

    def test_honorific_before_a_number_is_isolated(self):
        iso = lambda s: site_arabic.isolate_honorifics(s)[0]
        note = '<sup><a href="#fn">3</a></sup>'
        self.assertEqual(iso(f"<p>of Allāh ﷺ.{note} It</p>"), f"<p>of Allāh <bdi>ﷺ</bdi>.{note} It</p>")
        self.assertEqual(iso("<li><em>the Prophet ﷺ</em>, 4:192.</li>"),
                         "<li><em>the Prophet <bdi>ﷺ</bdi></em>, 4:192.</li>")
        for s in ("<p>the Prophet ﷺ said 3</p>", f"<p>ʿUmar ﵁.{note}</p>", "<p>him ﷺ</p><p>3</p>",
                  "<title>ﷺ 3</title>", f"<p><bdi>ﷺ</bdi>.{note}</p>"):
            self.assertEqual(iso(s), s)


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


class PlainTextLinks(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        for name in ("badr.html", os.path.join("tags", "index.html")):
            path = os.path.join(self.dir.name, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
        self.built = site_nav.page_exists(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def link(self, slug, text="x"):
        return f'<a href="./{slug}" class="internal" data-slug="{slug}">{text}</a>'

    def test_three_kinds(self):
        page = self.link("badr#place") + self.link("karbala", "Karbalāʾ") + self.link("jibril", "<em>Jibrīl</em>") + self.link("tags")
        out, unpublished, missing = site_nav.unlink_unpublished(page, {"karbala"}, self.built)
        self.assertEqual((unpublished, missing), (1, 1))
        self.assertEqual(out, self.link("badr#place") + '<span class="nw-unpublished" title="Not yet published">Karbalāʾ</span>'
                         '<span class="nw-unpublished" title="No entry yet"><em>Jibrīl</em></span>' + self.link("tags"))

    def test_links_outside_the_site_stay(self):
        page = '<a href="https://example.org/" class="external">x</a><a href="#ref" data-slug="">y</a>'
        self.assertEqual(site_nav.unlink_unpublished(page, set(), self.built), (page, 0, 0))


class EnglishNames(unittest.TestCase):
    def test_every_name_belongs_to_a_note(self):
        notes, _ = site_nav.load_notes()
        self.assertGreater(len(site_nav.load_english(notes)), 100)

    def test_unknown_note_stops_the_build(self):
        with self.assertRaises(SystemExit):
            site_nav.load_english({"Badr": {}})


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
