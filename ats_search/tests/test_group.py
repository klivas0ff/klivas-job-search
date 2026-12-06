import unittest

from claude_scout.publish.group import apply_r7, merge_copies


class R7(unittest.TestCase):
    def test_poland_only_when_present(self):
        rows = [{"company": "Flosum", "title": f"Manual QA Engineer ({c})", "country": c, "location": c}
                for c in ("Poland", "Belgium", "Serbia")]
        shown = apply_r7(rows)
        self.assertEqual([r["country"] for r in shown], ["Poland"])
        self.assertEqual(shown[0]["group_size"], 3)

    def test_all_countries_without_poland(self):
        rows = [{"company": "A", "title": "QA Engineer", "country": c, "location": c} for c in ("Spain", "Malta")]
        self.assertEqual(len(apply_r7(rows)), 2)

    def test_different_roles_not_merged(self):
        rows = [{"company": "payabl", "title": "QA Engineer (Banking)", "country": "Poland", "location": "Warsaw"},
                {"company": "payabl", "title": "QA Engineer (Fin DB)", "country": "Poland", "location": "Warsaw"},
                {"company": "payabl", "title": "QA Engineer (Banking)", "country": "Poland", "location": "Kraków"}]
        shown = apply_r7(rows)
        self.assertEqual(sorted(r["title"] for r in shown), ["QA Engineer (Banking)", "QA Engineer (Fin DB)"])
        banking = [r for r in shown if "Banking" in r["title"]][0]
        self.assertEqual(banking["poland_locations"], ["Kraków", "Warsaw"])

    def test_copies_of_one_ad_merge_and_the_employer_board_wins(self):
        base = {"title": "Senior QA Engineer", "country": "Poland"}
        rows = [dict(base, company="Acme Ltd", url="agg", sources=["djinni"]),
                dict(base, company="acme", url="own", sources=["ashby"]),
                dict(base, company="Acme", url="de", sources=["djinni"], country="Germany"),
                dict(base, company="", url="a", sources=["x"]), dict(base, company="", url="b", sources=["y"])]
        out = merge_copies(rows, frozenset({"ashby"}))
        self.assertEqual(sorted(r["url"] for r in out), ["a", "b", "de", "own"])
        self.assertEqual([r["sources"] for r in out if r["url"] == "own"], [["ashby", "djinni"]])


if __name__ == "__main__":
    unittest.main()
