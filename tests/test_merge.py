"""queue_merge.py: the files that notes finished side by side both touch."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def merge(path, base, ours, theirs):
    """Run the driver as git does; returns (exit code, merged text)."""
    with tempfile.TemporaryDirectory() as tmp:
        files = [os.path.join(tmp, n) for n in ("base", "ours", "theirs")]
        for name, text in zip(files, (base, ours, theirs)):
            with open(name, "w", encoding="utf-8") as fh:
                fh.write(text)
        rc = subprocess.run([sys.executable, os.path.join(ROOT, "queue_merge.py"), *files, path]).returncode
        with open(files[1], encoding="utf-8") as fh:
            return rc, fh.read()


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


BASE = {"names": {"Abū Bakr": "Abū Bakr al-Ṣiddīq"}, "never": ["the Trench"], "skip": {"Badr": ["Umar", "Zayd"]}}


def changed(**edits):
    value = json.loads(json.dumps(BASE))
    for key, edit in edits.items():
        value[key].update(edit) if isinstance(edit, dict) else value[key].extend(edit)
    return value


class LinkNames(unittest.TestCase):
    def names(self, ours, theirs):
        rc, text = merge("link_names.json", dump(BASE), dump(ours), dump(theirs))
        return rc, json.loads(text), text

    def test_both_add_a_note(self):
        rc, out, text = self.names(changed(skip={"A": ["x"]}), changed(skip={"B": ["y"]}))
        self.assertEqual((rc, out), (0, changed(skip={"A": ["x"], "B": ["y"]})))
        self.assertEqual(text, dump(out))   # the file keeps its layout

    def test_no_final_newline_is_kept(self):
        rc, text = merge("link_names.json", dump(BASE)[:-1], dump(BASE)[:-1], dump(changed(never=["p"]))[:-1])
        self.assertEqual((rc, text), (0, dump(changed(never=["p"]))[:-1]))

    def test_both_extend_one_list(self):
        rc, out, _ = self.names(changed(skip={"Badr": ["Umar", "Zayd", "x"]}, never=["p"]),
                                changed(skip={"Badr": ["Umar", "Zayd", "y"]}, never=["q", "p"]))
        self.assertEqual(rc, 0)
        self.assertEqual(out["skip"]["Badr"], ["Umar", "Zayd", "x", "y"])
        self.assertEqual(out["never"], ["the Trench", "p", "q"])

    def test_a_removal_is_kept(self):
        rc, out, _ = self.names(changed(skip={"Badr": ["Umar"]}), changed(skip={"Badr": ["Umar", "Zayd", "y"]}))
        self.assertEqual((rc, out["skip"]["Badr"]), (0, ["Umar", "y"]))
        gone = changed(names={"X": "Y"})
        del gone["skip"]["Badr"]
        rc, out, _ = self.names(gone, changed(never=["p"]))
        self.assertEqual((rc, out["skip"], out["names"]["X"], out["never"]), (0, {}, "Y", ["the Trench", "p"]))

    def test_two_meanings_conflict(self):
        ours = changed(names={"Zayd": "Zayd b. Thābit"})
        rc, out, _ = self.names(ours, changed(names={"Zayd": "Zayd b. Ḥārithah"}))
        self.assertEqual((rc, out), (1, ours))

    def test_broken_json_conflicts(self):
        self.assertEqual(merge("link_names.json", dump(BASE), dump(BASE)[:-3], dump(changed(never=["p"])))[0], 1)


class Notes(unittest.TestCase):
    HUB = "# Hub\n\nIntro.\n\n- [[A]] — *one*\n- [[B]] — *two*\n- [[C]] — *three*\n"

    def hub(self, ours, theirs):
        return merge("The Sīrah.md", self.HUB, ours, theirs)

    def test_neighbouring_entries(self):
        a, b = self.HUB.replace("one", "ONE"), self.HUB.replace("two", "TWO")
        both = self.HUB.replace("one", "ONE").replace("two", "TWO")
        self.assertEqual(self.hub(a, b), (0, both))
        self.assertEqual(self.hub(b, a), (0, both))

    def test_both_add_an_entry(self):
        rc, text = self.hub(self.HUB + "- [[D]]\n", self.HUB + "- [[E]]\n")
        self.assertEqual((rc, text), (0, self.HUB + "- [[D]]\n- [[E]]\n"))

    def test_an_entry_removed_beside_a_change(self):
        rc, text = self.hub(self.HUB.replace("- [[A]] — *one*\n", ""), self.HUB.replace("two", "TWO"))
        self.assertEqual((rc, text), (0, self.HUB.replace("- [[A]] — *one*\n", "").replace("two", "TWO")))

    def test_one_entry_changed_twice_conflicts(self):
        ours = self.HUB.replace("two", "TWO")
        self.assertEqual(self.hub(ours, self.HUB.replace("two", "2")), (1, ours))

    def test_prose_conflicts(self):
        base = "One.\nTwo.\n"
        self.assertEqual(merge("N.md", base, "ONE.\nTwo.\n", "One.\nTWO.\n")[0], 1)

    def test_changes_far_apart(self):
        base = "# N\n\nOne.\n\nTwo.\n\nThree.\n"
        self.assertEqual(merge("N.md", base, base.replace("One", "1"), base.replace("Three", "3")),
                         (0, base.replace("One", "1").replace("Three", "3")))


class SiteSearch(unittest.TestCase):
    BASE = '{\n  "ambiguous": [\n    "Abū Bishr",\n    "Abū Khālid"\n  ]\n}\n'

    def test_both_add_a_name(self):
        ours, theirs = (self.BASE.replace('    "Abū B', '    "%s",\n    "Abū B' % x) for x in ("al-Fāḍiḥah", "al-Umm"))
        rc, text = merge("site_search.json", self.BASE, ours, theirs)
        self.assertEqual((rc, json.loads(text)["ambiguous"]), (0, ["al-Fāḍiḥah", "al-Umm", "Abū Bishr", "Abū Khālid"]))

    def test_never_leaves_broken_json(self):
        ours, theirs = (self.BASE.replace('Khālid"', 'Khālid",\n    "%s"' % x) for x in ("A", "B"))
        self.assertEqual(merge("site_search.json", self.BASE, ours, theirs), (1, ours))


class Logs(unittest.TestCase):
    def test_both_append(self):
        self.assertEqual(merge("docs/queue-done.txt", "a\n", "a\nb\n", "a\nc\n"), (0, "a\nb\nc\n"))

    def test_feeds_line_lists_both(self):
        text = "# T\n\n- feeds: A%s\n\n### S1.1.01\n"
        self.assertEqual(merge("ledger/S 1.1 T.md", text % "", text % ", B", text % ", C"), (0, text % ", B, C"))


if __name__ == "__main__":
    unittest.main()
