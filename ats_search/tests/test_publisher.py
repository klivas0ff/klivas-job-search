import unittest

from claude_scout.policy.publisher import publisher_excluded


class Publisher(unittest.TestCase):
    def test_named_authors_and_lahore_page_are_excluded(self):
        for name in ("Mohit kumar", "Sirajudeen Abdullah olalekan", "Sriram Kukkadapu .Mr", "Lahore & Remote QA Jobs", "Dipanshu Agarwal", "Muhammad Ahmed"):
            self.assertTrue(publisher_excluded(name), name)

    def test_european_author_and_company_stay(self):
        for name in ("Kornelia Chrzanowska", "Katarzyna Olejniczak", "Andersen People", "LeoVegas"):
            self.assertFalse(publisher_excluded(name), name)
