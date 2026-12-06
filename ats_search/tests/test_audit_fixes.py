"""Errors found by reading the rejected and accepted ATS ads, 2026-12-01."""

import unittest

from claude_scout.core.contracts import Document
from claude_scout.policy.decide import decide


def d(title, location, text, workplace=""):
    return decide(Document("u", title, "c", location, text, "job", "greenhouse:x", {"workplace": workplace} if workplace else {})).code


class AuditFixes(unittest.TestCase):
    def test_clearance_for_another_countrys_candidates_does_not_reject(self):
        text = ("Software testing of web apps. UK based candidates must hold active UK security clearance. Hybrid.")
        self.assertNotEqual(d("QA Engineer", "Warsaw, Poland", text, "hybrid"), "rejected:work_authorization")
        self.assertEqual(d("QA Engineer", "London, United Kingdom", text, "hybrid"), "rejected:work_authorization")

    def test_automation_as_one_alternative_does_not_reject(self):
        text = "4+ years of experience in QA Engineering, test automation, or software testing. We test our web apps."
        self.assertNotEqual(d("Senior QA Engineer", "Warsaw, PL", text, "hybrid"), "rejected:automation_primary")
        self.assertEqual(d("Senior QA Engineer", "Warsaw, PL", "5+ years of test automation of web apps.", "hybrid"),
                         "rejected:automation_primary")

    def test_experience_not_limited_to_automation_does_not_reject(self):
        text = "Strong understanding of Unreal from the development side, not limited to automated test work. We test games."
        self.assertNotEqual(d("Senior QA Engineer", "Warsaw, PL", text, "hybrid"), "rejected:automation_primary")

    def test_a_location_of_anywhere_does_not_borrow_a_country_from_the_text(self):
        text = "Our company started in the United States. Fully remote software testing."
        self.assertNotEqual(d("QA Engineer", "Global Anywhere", text), "rejected:geo_outside_scope")

    def test_location_only_is_a_lock(self):
        text = "We have a fully distributed workforce testing software. Location: Singapore (ONLY)"
        self.assertEqual(d("Senior QA Engineer", "Singapore", text, "remote"), "rejected:location_lock")

    def test_a_culture_slogan_is_not_proof_of_international_hiring(self):
        text = "Test our software. Work From Anywhere Culture: make the most of remote work."
        self.assertEqual(d("QA Engineer", "Calgary, Canada", text, "remote"), "uncertain:no_evidence_international")

    def test_global_anywhere_is_not_a_foreign_country(self):
        self.assertNotEqual(d("QA Engineer", "Global Anywhere", "Fully remote software testing.", "remote"),
                            "rejected:geo_outside_scope")


if __name__ == "__main__":
    unittest.main()
