import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]


class RoleFilterPm(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        settings = Path(self.tmp.name) / "settings.json"
        settings.write_text(
            '{"role_id":"pm","levels":["mid","senior","lead","head"],"remote":true,"hybrid":true,"onsite":false}',
            encoding="utf-8",
        )
        self.settings = settings

    def tearDown(self):
        self.tmp.cleanup()

    def _patch(self):
        return mock.patch("scout.role_pack.SETTINGS", self.settings)

    def test_pm_titles(self):
        with self._patch():
            from scout import role_filter

            role_filter.clear_cache()
            self.assertTrue(role_filter.is_role_title("Senior Product Manager"))
            self.assertTrue(role_filter.is_role_title("Project Manager"))
            self.assertTrue(role_filter.is_role_title("Digital Product Manager"))
            self.assertFalse(role_filter.is_role_title("QA Engineer"))
            self.assertFalse(role_filter.is_role_title("Construction Project Manager"))
            self.assertFalse(role_filter.is_qa_mode())
            words = role_filter.linkedin_words()
            self.assertTrue(any("product" in w.lower() or "project" in w.lower() for w in words))

    def test_software_tester_dispatch(self):
        with self._patch():
            from scout import role_filter
            from scout.v2_match import is_software_tester

            role_filter.clear_cache()
            self.assertTrue(is_software_tester("Product Owner"))
            self.assertFalse(is_software_tester("Manual QA Engineer"))

    def test_search_v2_policy_pm(self):
        with self._patch(), mock.patch.dict(os.environ, {"SCOUT_ROLE": "pm"}):
            from scout import role_filter
            from search_v2.policy import decide

            role_filter.clear_cache()
            hit = decide("Senior Product Manager", "Warsaw, Poland", "Fully remote across Europe. Hybrid optional in Warsaw.")
            self.assertEqual(hit["decision"], "accepted", hit)
            miss = decide("QA Engineer", "Warsaw, Poland", "Fully remote across Europe.")
            self.assertEqual(miss["decision"], "rejected", miss)
            self.assertTrue(any(c.startswith("rejected:not_role") for c in miss["reason_codes"]))


    def test_associate_is_entry_level_but_associate_director_is_not(self):
        with self._patch():
            from scout import v2_match
            self.assertTrue(v2_match.dropped("Associate Product Manager"))
            self.assertTrue(v2_match.dropped("Junior Project Manager"))
            self.assertFalse(v2_match.dropped("Associate Director of Product"))
            self.assertFalse(v2_match.dropped("Senior Product Manager"))


if __name__ == "__main__":
    unittest.main()
