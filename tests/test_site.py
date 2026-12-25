"""Tests for the plain functions of the site_*.py steps; no Quartz build needed.
Run from the vault root: python3 -m unittest discover -s tests"""

import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import link_notes     # noqa: E402
import site_arabic    # noqa: E402
import site_feed      # noqa: E402
import site_nav       # noqa: E402
import site_publish   # noqa: E402
import site_search    # noqa: E402
import site_web       # noqa: E402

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

class Connections(unittest.TestCase):
    """site_web.py: the connections section and the map."""
    def setUp(self):
        kinds = {"badr": "event", "uhud": "event", "ali": "person", "saul": "source", "makkah": "place"}
        kinds.update({f"p{i}": "person" for i in range(9)})
        self.index = {s: {"links": []} for s in kinds}
        self.index["badr"]["links"] = ["ali", "uhud", "unpublished", "badr"] + [f"p{i}" for i in range(9)]
        self.index["ali"]["links"] = ["badr", "saul"]
        self.index["p8"]["links"] = ["badr", "ali"]
        self.index["makkah"]["links"] = ["badr"]
        self.kinds, self.web = kinds, site_web.web_of(self.index, kinds)

    def html(self, slug):
        order = {"uhud": 0}
        return site_web.connections_html(slug, self.web, self.kinds, str.upper, lambda s: "Mount" if s == "uhud" else "", lambda s: (order.get(s, 1), s))

    def test_links_run_both_ways(self):
        self.assertEqual(self.web["badr"]["ali"], True)
        self.assertEqual(self.web["makkah"], {"badr": False})
        self.assertIn("makkah", self.web["badr"])
        self.assertNotIn("unpublished", self.web["badr"])
        self.assertNotIn("badr", self.web["badr"])

    def test_groups_and_closest_first(self):
        s = self.html("badr")
        self.assertLess(s.index("<h3>Events <span>1</span>"), s.index("<h3>People <span>10</span>"))
        self.assertIn("Show all 10…", s)
        self.assertEqual(s.count('class="sn-far"'), 10 - site_web.SHOWN)
        for near in ("ali", "p8"):                       # linked both ways: always shown
            self.assertIn(f'<li><a href="./{near}"', s)
        self.assertIn('UHUD<span class="sn-en">Mount</span>', s)

    def test_a_group_just_over_the_limit_is_shown_whole(self):
        self.assertNotIn("Show all", self.html("ali"))

    def test_no_connections_no_section(self):
        self.web["makkah"] = {}
        self.assertEqual(self.html("makkah"), "")

    def test_scholars_are_not_sent_to_the_map(self):
        self.assertIn("#ali", self.html("ali"))
        self.assertNotIn("on the map", self.html("saul"))

    def test_kind_of_note(self):
        g = site_web.group_of
        self.assertEqual([g({"type": t}) for t in ("person", "text", "topic", "source", "index")],
                         ["person", "theme", "theme", "source", None])
        self.assertEqual(g({"type": "person"}, book=True), "source")
        self.assertEqual(g({"type": "person", "tags": ["scholar"]}), "person")     # Ibn ʿAbbās is a Companion

    def test_placed_before_the_references_once(self):
        page = ('<ul><li class="depth-1"><a href="#references" data-for="references">References</a></li></ul>'
                '<article><p>x</p><h2 id="references">References</h2></article>')
        s = self.html("ali")
        new = site_web.add_connections(page, s)
        self.assertLess(new.index('<h2 id="connections">'), new.index('<h2 id="references">'))
        self.assertLess(new.index('href="#connections"'), new.index('href="#references"'))
        self.assertEqual(site_web.add_connections(new, s), new)

    def test_every_entry_gets_a_place_and_always_the_same(self):
        for s in self.index:
            self.index[s]["otherNames"] = "Other; بدر"
        runs = [site_web.map_data(self.index, self.web, self.kinds, str.upper, lambda s: "") for _ in range(2)]
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(len(runs[0]["n"]), len(self.kinds) - 1)
        self.assertNotIn("saul", [n[4] for n in runs[0]["n"]])
        self.assertEqual(runs[0]["n"][0][6], "Other")
        self.assertEqual(len({tuple(n[2:4]) for n in runs[0]["n"]}), len(runs[0]["n"]))


class LinkNotes(unittest.TestCase):
    """link_notes.py: which words become a link."""
    TITLES = {"Ahl Badr", "Ghazwat Badr al-Kubrā", "ʿUmar b. al-Khaṭṭāb", "ʿAbdullāh b. ʿUmar", "Bilāl b. Rabāḥ"}
    CFG = {"names": {}, "honorific": {"ʿUmar": "ʿUmar b. al-Khaṭṭāb"}, "never": ["Badr"], "skip": {},
           "patterns": [["\\b(people of Badr)", "Ahl Badr"], ["\\bof (Badr)\\b", "Ghazwat Badr al-Kubrā"]]}

    def link(self, text, **cfg):
        return link_notes.apply(text, link_notes.proposals("X", text, self.TITLES, {**self.CFG, **cfg}))

    def test_wider_phrase_wins_and_the_other_waits(self):
        self.assertEqual(self.link("The people of Badr came. On the day of Badr it rained."),
                         "The [[Ahl Badr|people of Badr]] came. On the day of [[Ghazwat Badr al-Kubrā|Badr]] it rained.")

    def test_only_the_first_mention(self):
        self.assertEqual(self.link("Bilāl b. Rabāḥ and Bilāl b. Rabāḥ"), "[[Bilāl b. Rabāḥ]] and Bilāl b. Rabāḥ")

    def test_another_mans_name_is_left_alone(self):
        self.assertEqual(self.link("ʿAbdullāh b. ʿUmar ﵄ and ʿUmar ﵁"), "[[ʿAbdullāh b. ʿUmar]] ﵄ and [[ʿUmar b. al-Khaṭṭāb|ʿUmar]] ﵁")

    def test_no_italics_inside_a_link(self):
        """The site shows the asterisks of [[note|*word*]]; it must be *[[note|word]]*."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        bad = []
        for name in os.listdir(root):
            if name.endswith(".md"):
                with open(os.path.join(root, name), encoding="utf-8") as f:
                    bad += [f"{name}: {m}" for m in re.findall(r"\[\[[^\]|\n]*\|[^\]\n]*\*[^\]\n]*\]\]", f.read())]
        self.assertEqual(bad, [])

    def test_skip(self):
        s = "The people of Badr came."
        self.assertEqual(self.link(s, skip={"X": ["people of Badr"]}), s)


if __name__ == "__main__":
    unittest.main()
