import unittest

from claude_scout.discovery.employer import best, name_keys, same_ad, slug_guesses


class FindOnEmployerSite(unittest.TestCase):
    def test_same_role_ignores_place_and_format_words_but_not_level(self):
        self.assertTrue(same_ad("Application Tester (Spain)", "Application Tester - Remote, Spain"))
        self.assertTrue(same_ad("AI Agent Tester, Remote - Contract", "AI Agent Tester"))
        self.assertFalse(same_ad("Senior QA Engineer", "QA Engineer"))
        self.assertFalse(same_ad("QA Testers wanted in Spain", "QA Testers wanted in Croatia!"))
        self.assertFalse(same_ad("QA Testers wanted in UK", "QA Testers wanted in Croatia!"))
        self.assertFalse(same_ad("QA Engineer (Mobile)", "QA Engineer (Web)"))

    def test_best_prefers_the_rows_country(self):
        row = {"title": "Application Tester", "geo": "Spain"}
        postings = [("Application Tester", "https://a.example/ch", "Switzerland"),
                    ("Application Tester", "https://a.example/es", "Madrid, Spain"), ("Chef", "https://a.example/x", "Spain")]
        self.assertEqual(best(row, postings), "https://a.example/es")
        self.assertEqual(best({"title": "Lead"}, postings), "")

    def test_names_and_guesses(self):
        self.assertIn("recruitgo", name_keys("RecruitGo"))
        self.assertEqual(slug_guesses("Xperteez Technology")[:2], ["xperteeztechnology", "xperteez-technology"])


if __name__ == "__main__":
    unittest.main()
