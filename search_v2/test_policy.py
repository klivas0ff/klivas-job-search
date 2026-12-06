import unittest

from policy import decide


def codes(title: str, location: str, description: str) -> list[str]:
    return decide(title, location, description)["reason_codes"]


class PolicyTests(unittest.TestCase):
    def test_california_lock_is_rejected_from_the_text(self) -> None:
        result = decide("QA Engineer", "Remote", "Candidates must be located in California. Remote within the state.")
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("rejected:location_lock", result["reason_codes"])
        self.assertIn("California", result["evidence"][0]["quote"])

    def test_card_without_description_is_not_accepted(self) -> None:
        result = decide("Senior QA", "Remote Europe", "")
        self.assertEqual(result["decision"], "uncertain")
        self.assertIn("uncertain:fetch_failed", result["reason_codes"])

    def test_worldwide_with_full_text_is_accepted(self) -> None:
        result = decide("Senior QA", "Remote", "This role is remote worldwide and Europe timezone is welcome.")
        self.assertEqual(result["decision"], "accepted")
        self.assertIn("accepted:remote_international", result["reason_codes"])

    def test_monthly_paris_visit_is_accepted(self) -> None:
        result = decide("Senior QA", "Paris, France", "Remote. Office once a month in Paris.")
        self.assertEqual(result["decision"], "accepted")
        self.assertIn("accepted:remote_europe_monthly_visits", result["reason_codes"])

    def test_weekly_berlin_is_rejected(self) -> None:
        result = decide("Senior QA", "Berlin", "Hybrid 2 days per week in the Berlin office.")
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("rejected:office_weekly_outside_pl", result["reason_codes"])
        self.assertIn("rejected:office_weekly_outside_pl", codes("Senior QA", "Berlin", "Hybrid one day per week in Berlin."))

    def test_between_month_and_week_stays_uncertain(self) -> None:
        result = decide("Senior QA", "Amsterdam", "Remote. The team meets every two weeks in Amsterdam.")
        self.assertEqual(result["decision"], "uncertain")
        self.assertIn("uncertain:office_frequency_unknown", result["reason_codes"])

    def test_warsaw_hybrid_is_accepted(self) -> None:
        result = decide("Senior QA", "Warsaw", "Hybrid, three days in the Warsaw office.")
        self.assertEqual(result["decision"], "accepted")
        self.assertIn("accepted:hybrid_poland", result["reason_codes"])

    def test_level_and_automation_rejects(self) -> None:
        self.assertIn("rejected:level_junior", codes("Junior QA", "Warsaw", "Manual testing in Warsaw."))
        self.assertNotIn("rejected:level_junior", codes("Senior QA", "Remote", "You will mentor junior engineers. This role is remote worldwide."))
        self.assertIn("rejected:level_middle", codes("Mid QA", "Warsaw", "Manual testing in Warsaw."))
        self.assertIn("rejected:automation_primary", codes("QA Automation Engineer", "Warsaw", "Manual and automation in Warsaw."))
        self.assertEqual(decide("Middle/Senior QA", "Warsaw", "Hybrid manual testing in Warsaw.")["decision"], "accepted")
        self.assertEqual(decide("Sr. QA Engineer", "Warsaw", "Hybrid manual testing in Warsaw.")["decision"], "accepted")
        self.assertEqual(decide("Director of Quality Assurance", "Warsaw", "Hybrid manual testing in Warsaw.")["decision"], "accepted")

    def test_language_rules_follow_owner(self) -> None:
        self.assertIn("rejected:language_polish_jd", codes("QA", "Warsaw", "Jesteśmy zespołem, który dba o jakość, współpracę i rozwój testerów."))
        self.assertNotIn("rejected:language_required", codes("QA", "Remote", "Ищем ручного тестировщика. Role is remote worldwide."))
        self.assertNotIn("rejected:language_required", codes("QA", "Oslo", "Norwegian is nice to have. Remote worldwide."))
        self.assertIn("rejected:language_required", codes("QA", "Oslo", "Norwegian is required. Remote worldwide."))

    def test_open_geo_and_us_remote_stay_uncertain(self) -> None:
        self.assertIn("uncertain:geo_open_question", codes("Senior QA", "Istanbul", "Remote role based in Turkey."))
        self.assertIn("uncertain:geo_open_question", codes("Senior QA", "Tbilisi", "Remote role based in Georgia."))
        self.assertIn("uncertain:no_evidence_international", codes("Senior QA", "United States", "Remote position for the United States."))
        self.assertIn("rejected:not_qa", codes("Backend Engineer", "Remote", "This role is remote worldwide."))
        self.assertEqual(decide("Backend Engineer", "Remote", "")["decision"], "uncertain")
        self.assertIn("uncertain:no_evidence_international", codes("Senior QA", "Remote", "Fully remote team."))
        self.assertEqual(
            decide("Senior Manual QA", "Remote", "Fully remote work from any country.")["decision"],
            "accepted",
        )
        self.assertIn("rejected:automation_primary", codes("Senior QA", "Warsaw", "Manual testing remains, but hands-on automation is required."))
        self.assertIn("accepted:hybrid_poland", codes("Senior QA", "Cracow", "Hybrid, three days in the Cracow office."))

    def test_office_city_outside_scope_is_not_remote(self) -> None:
        result = decide(
            "Software Quality Assurance Engineer",
            "Office Based - Beijing, China",
            "Canonical is a growing international software company. The role is based in Beijing.",
        )
        self.assertEqual(result["decision"], "rejected")
        self.assertNotIn("accepted:remote_international", result["reason_codes"])

    def test_est_core_hours_are_a_lock(self) -> None:
        result = decide("Senior QA", "Remote", "Remote worldwide, but EST core hours are required.")
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("rejected:location_lock", result["reason_codes"])


if __name__ == "__main__":
    unittest.main()
