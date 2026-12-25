"""Regression tests for audit.py against the real EPUBs in sources/.

    python3 -m unittest discover tests
"""
import argparse
import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit

PRINTED_NOWHERE = {7123, 7125}          # Bukhārī numbers whose text the EPUB does not have

INDEX = audit.load_or_build_indices()
AUDITOR = audit.Auditor(INDEX, *audit.load_notes())


def printed(book, ref):
    """What --page prints."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        audit.print_pages(argparse.Namespace(page=[book, str(ref)], out=None, tashkil=False, reindex=False, whole_pages=False))
    return out.getvalue()


class Hadith(unittest.TestCase):
    def test_every_bukhari_number_resolves(self):
        found = {int(n) for n in audit.make_corpora(INDEX)["K"].hadith}
        self.assertEqual(set(range(1, 7564)) - found, PRINTED_NOWHERE)

    def test_a_neighbour_is_not_served_under_a_number(self):
        self.assertNotIn("٣٠٠ -", printed("K", 299))
        self.assertIn("٣٠٠ -", printed("K", 300))

    def test_misprinted_muslim_numbers(self):
        """A report printed under a wrong number is found under its own, and the number keeps its own report."""
        for right, words in ((162, "شق"), (822, "المفصل"), (961, "سهل بن حنيف"), (1683, "غرة"),
                             (2495, "حاطب"), (2620, "العز إزاره"), (2780, "ثنية المرار")):
            self.assertIn(words, printed("M", right), right)
        for wrong, words in ((722, "المفصل"), (960, "سهل بن حنيف"), (1689, "غرة"), (2195, "حاطب"),
                             (2880, "ثنية المرار")):
            self.assertNotIn(words, printed("M", wrong), wrong)

    def test_editors_notes_are_tahqiq(self):
        text = printed("M", 1779)
        matn, mark, notes = text.partition("── taḥqīq")
        self.assertTrue(mark)
        self.assertIn("هذا مصرع فلان", matn)
        self.assertNotIn("قال العلماء", matn)
        self.assertIn("قال العلماء", notes)

    def test_isabah_footnotes_are_tahqiq(self):
        matn, _, notes = printed("I", "1:173").partition("── taḥqīq")
        self.assertNotIn("أسد الغابة ت ١٧", matn)
        self.assertIn("أسد الغابة ت ١٧", notes)


class Quotes(unittest.TestCase):
    CITES = "*Ṣaḥīḥ Muslim*, no. 1779."

    def findings(self, quote):
        out = []
        AUDITOR.check_quote("test", 1, quote, audit.parse_citations(self.CITES), out)
        return out

    def test_verbatim_quote_passes(self):
        self.assertEqual(self.findings("لو أمرتنا أن نخيضها البحر لأخضناها"), [])
        self.assertEqual(self.findings("لو أمرتنا أن نخيضها البحر … إلى برك الغماد لفعلنا"), [])

    def test_altered_quote_is_flagged(self):
        self.assertTrue(self.findings("لو أمرتنا أن لا نخيضها البحر لأخضناها"))

    def test_spliced_quote_is_flagged(self):
        self.assertTrue(self.findings("لو أمرتنا أن نخيضها البحر لفعلنا"))


class Matching(unittest.TestCase):
    def test_numbers_in_a_list_stay_apart(self):
        got = audit.arabic_numbers("سبعة وتسعة واثنا عشر")
        self.assertTrue({7, 9, 12} <= got, got)

    def test_number_written_smallest_first(self):
        for text, number in {"ستون وثلاثمائة نصب": 360, "خمس وعشرون ومائة": 125, "ألف وأربعمائة": 1400,
                             "ثلاثة آلاف": 3000, "ثلاثة آلاف ومائتين وخمسين": 3250, "ثلاثمائة وستون": 360,
                             "سبعمائة وخمسون": 750, "اثني عشر ألفا": 12000, "ثلاثمائة وبضعة عشر": 300}.items():
            self.assertIn(number, audit.arabic_numbers(text), text)

    def test_accusative_number(self):
        self.assertIn(58, audit.arabic_numbers("توفي وهو ابن ثمانيا وخمسين"))

    def test_yahya(self):
        rx = audit.translit_regex("Yaḥyā")
        self.assertRegex(audit.ar_skeleton("ويحيى بن زكريا"), rx)

    def test_definition_commentary_is_not_a_claim(self):
        raw = ("He came from Yemen.[^s4.319][^s4.320]\n\n"
               "[^s4.319]: *Subul al-Hudā*, 4:319; the report of Zubayr is from Mālik.\n"
               "[^s4.320]: *Subul al-Hudā*, 4:320.\n")
        first = audit.expand_footnotes(raw)[0]
        self.assertNotIn("Zubayr", first)
        self.assertIn("4:320", first)


class Spelling(unittest.TestCase):
    def test_house_spelling(self):
        raw = ("---\ntitle: x\naliases:\n  - Medina\nlocation: Medina\n---\n"
               "By God, the God-fearing left Madinah.\nThere is no god but Allāh, in Madīnah.\nThe Meccans.\n")
        self.assertEqual([f.line for f in audit.spelling_findings("x", raw)], [5, 7, 9])

    def test_every_note_keeps_it(self):
        bad = [(n, f.line) for n, x in audit.load_notes()[0].items() for f in audit.spelling_findings(n, x["raw"])]
        self.assertEqual(bad, [])


class OwnLedgers(unittest.TestCase):
    def own(self, name, ledger, pages, feeds=()):
        L = (ledger, "", [], {("S", 5): set(pages)}, list(feeds))
        return audit.split_ledgers(name, "event", [L], {("S", 5): set(range(382, 409))})[0]

    def test_a_ledger_that_touches_one_page_is_not_the_notes_own(self):
        self.assertFalse(self.own("Ghazwat X", "S 4.345 Umm Y.md", [397]))

    def test_a_ledger_of_most_of_the_chapter_is(self):
        self.assertTrue(self.own("Ghazwat X", "S 5.389b Ghazwat Z.md", range(389, 408)))

    def test_a_ledger_named_for_the_note_or_feeding_it_is(self):
        self.assertTrue(self.own("Ghazwat X", "S 5.382a Ghazwat X.md", [382]))
        self.assertTrue(self.own("Ghazwat X", "S 4.345 Umm Y.md", [397], ["Ghazwat X"]))


class SpotCheckSheet(unittest.TestCase):
    def test_editors_notes_reach_the_sheet_apart(self):
        import spot_check
        cites = audit.parse_citations("*Ṣaḥīḥ Muslim*, no. 1779, editor's note (taḥqīq)")
        (_, matn, notes), = spot_check.page_blocks(audit.make_corpora(INDEX), cites)
        self.assertNotIn("قال العلماء", matn)
        self.assertIn("قال العلماء", notes)


if __name__ == "__main__":
    unittest.main()
