"""Policy table tests: rules R2–R12 and known failures KF-1, KF-4.

Run from workspaces/claude:  python3 -I -m unittest discover -s tests -t .
"""

from __future__ import annotations

import unittest

from claude_scout.core.contracts import Document
from claude_scout.policy.decide import decide

SENIOR = "Senior QA Engineer"
BASE = "We are looking for an experienced QA engineer to own manual and exploratory testing of our web and mobile apps. "

CASES = [
    # id, title, location, text, structured, expected code
    ("remote_eu_ok", SENIOR, "Remote, Poland", BASE + "Fully remote role.", {}, "accepted:remote_europe"),
    ("hybrid_warsaw", "Senior Manual QA Engineer", "Warsaw, Poland (Hybrid)", BASE + "Hybrid, 3 days a week in our Warsaw office.", {}, "accepted:hybrid_poland"),
    ("onsite_krakow", SENIOR, "Kraków, Poland", BASE + "This is an on-site position.", {}, "accepted:onsite_poland"),
    ("onsite_berlin", SENIOR, "Berlin, Germany", BASE + "This is an on-site position in our Berlin office.", {}, "rejected:onsite_outside_pl"),
    # R4: office frequency outside Poland
    ("hybrid_berlin_weekly", SENIOR, "Berlin, Germany", BASE + "Hybrid: 2 days per week in the office.", {}, "rejected:office_weekly_outside_pl"),
    ("remote_card_hybrid_inside", SENIOR, "Remote", BASE + "You will work from our Amsterdam office 3 days a week.", {"workplace": "remote"}, "rejected:office_weekly_outside_pl"),
    ("remote_paris_monthly", SENIOR, "Remote, France", BASE + "Remote, with a visit to our Paris office once a month.", {}, "accepted:remote_europe_monthly_visits"),
    ("hybrid_spain_unknown_freq", SENIOR, "Madrid, Spain (Hybrid)", BASE + "Hybrid working model.", {}, "uncertain:office_frequency_unknown"),
    # R2/R3/KF-4: hidden US locks
    ("us_401k", SENIOR, "Remote", BASE + "Remote. Benefits include a 401(k) with company match and medical, dental and vision.", {}, "rejected:location_lock"),
    ("us_reside", SENIOR, "Remote", BASE + "Candidates must reside in the United States.", {}, "rejected:location_lock"),
    ("us_authorized", SENIOR, "Remote - United States", BASE + "You must be authorized to work in the US without sponsorship.", {}, "rejected:work_authorization"),
    ("us_hours", SENIOR, "Remote", BASE + "Remote. You will work Eastern Time hours with the team.", {}, "rejected:location_lock"),
    ("us_device_onsite", SENIOR, "Remote, United States", BASE + "Remote, but you will test devices on-site in our Austin lab twice a month.", {}, "rejected:location_lock"),
    ("us_clearance", SENIOR, "Remote", BASE + "Active security clearance required.", {}, "rejected:work_authorization"),
    ("us_states_list", SENIOR, "Remote", BASE + "We can hire remote employees in the following states: TX, FL, NY.", {}, "rejected:location_lock"),
    ("us_remote_no_proof", SENIOR, "Remote, United States", BASE + "Fully remote team.", {}, "uncertain:no_evidence_international"),
    ("us_company_worldwide", SENIOR, "Remote, United States", BASE + "We are fully remote and hire anywhere in the world; European time zones welcome.", {}, "accepted:remote_international"),
    ("remote_worldwide", SENIOR, "Remote", BASE + "Remote worldwide.", {}, "accepted:remote_international"),
    ("remote_no_region", SENIOR, "Remote", BASE + "Remote position.", {}, "uncertain:no_evidence_international"),
    ("relocation_berlin", SENIOR, "Berlin, Germany", BASE + "Relocation to Berlin is required.", {"workplace": "onsite"}, "rejected:relocation"),
    ("eu_authorization_ok", SENIOR, "Remote, Spain", BASE + "Remote. You must be authorized to work in the EU.", {}, "accepted:remote_europe"),
    # R6 geography
    ("india_remote", SENIOR, "Bengaluru, India", BASE + "Remote.", {}, "rejected:geo_outside_scope"),
    ("turkey_open", SENIOR, "Istanbul, Turkey", BASE + "Remote role.", {"workplace": "remote"}, "uncertain:geo_open_question"),
    ("canary_islands", SENIOR, "Las Palmas, Canary Islands", BASE + "Remote role.", {"workplace": "remote"}, "accepted:remote_europe"),
    ("serbia_added", SENIOR, "Belgrade, Serbia", BASE + "Remote.", {"workplace": "remote"}, "accepted:remote_europe"),
    # R8 language
    ("polish_jd", "Senior QA Tester", "Warszawa", "Szukamy osoby do zespołu. Zakres obowiązków: testy manualne oraz praca z zespołem. Wymagania: doświadczenie w testach, znajomość Jira. Oferujemy umowa B2B i wynagrodzenie. Praca jest zdalna dla osoby, która będziesz rozwijać się.", {}, "rejected:language_polish_jd"),
    ("norwegian_required", SENIOR, "Oslo, Norway", BASE + "Fluent Norwegian is required.", {"workplace": "remote"}, "rejected:language_required"),
    ("team_speaks_polish", SENIOR, "Remote, Poland", BASE + "Our team speaks Polish daily.", {}, "rejected:language_required"),
    ("german_nice", SENIOR, "Remote, Germany", BASE + "German is a plus.", {}, "accepted:remote_europe"),
    ("ukrainian_ok", SENIOR, "Remote, Ukraine", BASE + "Fluent Ukrainian required.", {}, "accepted:remote_europe"),
    # R11 level / automation
    ("staff_kept", "Staff QA Engineer", "Remote, Poland", BASE, {}, "accepted:remote_europe"),
    ("principal_kept", "Principal Quality Assurance Engineer", "Remote, Poland", BASE, {}, "accepted:remote_europe"),
    ("head_kept", "Head of QA", "Remote, Poland", BASE, {}, "accepted:remote_europe"),
    ("middle_rejected", "Middle QA Engineer", "Remote, Poland", BASE, {}, "rejected:level_middle"),
    ("middle_senior_kept", "Middle/Senior QA Engineer", "Remote, Poland", BASE, {}, "accepted:remote_europe"),
    ("junior_rejected", "Junior QA Tester", "Remote, Poland", BASE, {}, "rejected:level_junior"),
    ("entry_in_text", "QA Tester", "Remote, Poland", BASE + "This entry-level role is perfect to start your career.", {}, "rejected:level_junior"),
    ("no_level_kept", "QA Engineer", "Remote, Poland", BASE, {}, "accepted:remote_europe"),
    ("aqa_title", "Senior AQA Engineer", "Remote, Poland", BASE, {}, "rejected:automation_primary"),
    ("automation_required_only", "Senior QA Engineer", "Remote, Poland",
     "You will build test frameworks. Must have 5+ years with Playwright and Cypress. Remote.", {}, "rejected:automation_primary"),
    ("mixed_manual_kept", "Senior QA Engineer (Manual + Automation)", "Remote, Poland",
     BASE + "Strong experience with Selenium is required alongside manual testing.", {}, "accepted:remote_europe"),
    ("industrial_qa", "QA/QC Inspector", "Remote, Poland", BASE, {}, "rejected:not_qa"),
    ("not_qa_title", "Senior Backend Developer", "Remote, Poland", BASE, {}, "rejected:not_qa"),
    # closed / fetch
    ("closed_page", SENIOR, "Remote, Poland", BASE + "No longer accepting applications.", {}, "rejected:closed"),
    ("empty_doc", SENIOR, "Remote, Poland", "", {}, "uncertain:fetch_failed"),
    ("poland_mode_unknown", SENIOR, "Gdańsk, Poland", BASE, {}, "accepted:poland_mode_unknown"),
]


class PolicyTable(unittest.TestCase):
    def test_cases(self):
        for case_id, title, location, text, structured, expected in CASES:
            with self.subTest(case_id):
                d = decide(Document(url=f"https://example.test/{case_id}", title=title, location=location,
                                    text=text, structured=structured))
                self.assertEqual(d.code, expected, f"{case_id}: got {d.code} evidence={d.evidence}")
                self.assertTrue(d.evidence and d.evidence[0].quote, f"{case_id}: no evidence quote")

    def test_quotes_come_from_document(self):
        for case_id, title, location, text, structured, expected in CASES:
            d = decide(Document(url="u", title=title, location=location, text=text, structured=structured))
            quote = d.evidence[0].quote
            haystack = " ".join(f"{title}\n{location}\n{text}".split())
            synthetic = quote.startswith(("structured", "http ", "empty document", "remote, region", "onsite, country",
                                          "workplace not stated")) or "Polish function words" in quote
            if not synthetic:
                with self.subTest(case_id):
                    self.assertIn(quote, haystack, f"{case_id}: quote not verbatim")


if __name__ == "__main__":
    unittest.main()


class PolicyV2Regressions(unittest.TestCase):
    """Cases found in live ATS run ats-20261130T143756Z."""

    def check(self, title, location, text, structured, expected):
        d = decide(Document("u", title, location=location, text=text, structured=structured))
        self.assertEqual(d.code, expected, d.evidence)

    def test_us_state_abbreviation(self):
        self.check("Build and Test Engineer QA", "Hawthorne, CA", BASE, {"workplace": "onsite"}, "rejected:onsite_outside_pl")

    def test_open_application_stub(self):
        self.check("Technical QA – Open Application", "Any", BASE, {"workplace": "onsite"}, "rejected:not_qa")

    def test_talent_pool_stub(self):
        self.check("Expert Talent Pool, Safety Testing", "remote", BASE, {}, "rejected:not_qa")

    def test_hardware_testing_not_qa(self):
        self.check("Graphene Photonics Device Reliability Testing Engineer", "Aachen, Germany", BASE, {"workplace": "hybrid"}, "rejected:not_qa")

    def test_remote_evidence_mentions_workplace(self):
        d = decide(Document("u", "Manual QA Engineer", location="Poland", text=BASE, structured={"workplace": "remote"}))
        self.assertEqual(d.code, "accepted:remote_europe")
        self.assertIn("workplace=remote", d.evidence[0].quote)


class BiweeklyPending(unittest.TestCase):
    """Open question: more often than monthly, less than weekly -> uncertain (aligned with cursor v2)."""

    def test_twice_a_month_remote(self):
        d = decide(Document("u", SENIOR, location="Remote, Germany", text=BASE + "Remote, visiting the Berlin office twice a month."))
        self.assertEqual(d.code, "uncertain:office_frequency_unknown")

    def test_every_two_weeks_hybrid(self):
        d = decide(Document("u", SENIOR, location="Paris, France (Hybrid)", text=BASE + "Office every two weeks."))
        self.assertEqual(d.code, "uncertain:office_frequency_unknown")

    def test_poland_biweekly_ok(self):
        d = decide(Document("u", SENIOR, location="Warsaw, Poland (Hybrid)", text=BASE + "Office every two weeks."))
        self.assertEqual(d.code, "accepted:hybrid_poland")


class PolicyV4Regressions(unittest.TestCase):
    """From full ATS run ats-20261130T144546Z uncertain list."""

    def code(self, title, location, text, structured=None):
        return decide(Document("u", title, location=location, text=text, structured=structured or {})).code

    def test_pharma_quality_not_software(self):
        self.assertEqual(self.code("QA Operations Manager", "Sligo, IE", "Ensure GMP compliance for batch release in our manufacturing site."), "rejected:not_qa")

    def test_electronics_test_engineer(self):
        self.assertEqual(self.code("Electronics Test Engineer (m/f/d)", "Munich, Germany", "Design test benches for PCBs."), "rejected:not_qa")

    def test_iso2_country_after_comma(self):
        self.assertEqual(self.code("Senior QA Engineer", "Heredia, CR", BASE + "Remote."), "rejected:geo_outside_scope")

    def test_french_jd(self):
        text = ("Nous recherchons un ingénieur qualité pour notre équipe. Vos missions : tests des applications avec nous. "
                "Profil : expérience de 5 ans. Organisation de travail hybride avec télétravail. Poste basé à Lille pour vous.")
        # v5: rejected either as non-software quality or as French JD; both are correct refusals
        self.assertIn(self.code("Quality Engineer software", "Lille, France", text), ("rejected:language_required", "rejected:not_qa"))

    def test_software_quality_engineer_kept(self):
        self.assertEqual(self.code("Senior Quality Engineer", "Remote, Poland", "Own regression testing of our web app, write test cases in TestRail."), "accepted:remote_europe")


class PolicyV5Regressions(unittest.TestCase):
    """Regressions from a Poland batch."""

    def code(self, title, location, text):
        return decide(Document("u", title, location=location, text=text)).code

    def test_qa_manager_construction(self):
        self.assertEqual(self.code("Quality Assurance Manager - Europe", "Warsaw, Poland",
                                   "Lead quality assurance on construction projects across our platform of sites."), "rejected:not_qa")

    def test_cosmetics_tester(self):
        self.assertEqual(self.code("TESTER/TESTERKA KOSMETYKÓW", "Gdańsk, Poland", "Testowanie kosmetyków w domu."), "rejected:not_qa")

    def test_qa_auditor_clinical(self):
        self.assertEqual(self.code("Quality Assurance Auditor I", "Warsaw, Poland", "Audit clinical trial data and web portals."), "rejected:not_qa")

    def test_security_tester(self):
        self.assertEqual(self.code("Security Tester", "Warsaw, Poland", "Perform penetration tests of web applications."), "rejected:not_qa")

    def test_software_qa_manager_kept(self):
        self.assertEqual(self.code("QA Manager", "Remote, Poland",
                                   "Lead manual and exploratory testing of our mobile app; own the regression suite in TestRail and Jira."),
                         "accepted:remote_europe")
