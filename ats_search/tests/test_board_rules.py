import unittest

from claude_scout.core.contracts import Document
from claude_scout.policy.decide import decide


def d(title, location, text, source="djinni", workplace="remote"):
    got = decide(Document("u", title, "c", location, text, "job", source, {"workplace": workplace} if workplace else {}, 200))
    return got.reason_codes[0]


class BoardRules(unittest.TestCase):
    def test_country_list_outside_europe_wins_over_global_company(self):
        text = "Manual testing of web apps. We have a global presence in Asia, EMEA and the Americas."
        for where in ("India", "United States"):
            self.assertEqual(d("Senior QA Engineer", where, text, "remotive"), "rejected:location_lock", where)
        self.assertTrue(d("Senior QA Engineer", "India, Poland", text, "remotive").startswith("accepted"))
        self.assertTrue(d("Senior QA Engineer", "Worldwide", "Remote worldwide. Manual testing of web apps.", "remotive").startswith("accepted"))

    def test_remote_not_available(self):
        self.assertEqual(d("Manual QA Engineer (Moldova Office Only)", "Кишинів (Молдова)",
                           "Manual testing of web apps. Remote work is not available."), "rejected:onsite_outside_pl")
        self.assertEqual(d("Senior QA Engineer", "Львів", "Тестування web. Гнучкий графік та до 10 днів remote на рік. Manual testing."),
                         "rejected:onsite_outside_pl")

    def test_us_hours_and_title_language(self):
        self.assertEqual(d("Manual QA Engineer (US working hours)", "Worldwide", "Manual testing of web apps."), "rejected:location_lock")
        self.assertEqual(d("Tester with Slovenian Language", "Poland", "Manual testing of apps.", "djinni"), "rejected:language_required")
