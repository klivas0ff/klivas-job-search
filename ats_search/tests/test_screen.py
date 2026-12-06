"""Regression table of QA_vacancy_filter_rules v1.0, section 11."""
import unittest

from claude_scout.policy.screen import screen

BASE = ("We build a web application. You will write test cases, run regression and exploratory testing, "
        "log defects in Jira and check the API with Postman. Software quality matters to us.\n")


def run(extra, title="Senior Manual QA Engineer", place="", workplace="", base=BASE):
    return screen(title, place, base + extra, workplace)


def codes(r):
    return [c for c, _ in r["reasons"]]


class Geography(unittest.TestCase):
    def test_canada_hidden_in_benefits(self):
        r = run("Fully remote.\nBenefits\nWork remotely within Canada.", place="Remote")
        self.assertEqual(r["verdict"], "RED")
        self.assertIn("GEO_EXPLICIT_DENY", codes(r))

    def test_closed_state_list(self):
        self.assertIn("GEO_CLOSED_LIST", codes(run("This role is remote only in DC, FL, GA, MD, TX, VA.")))

    def test_residency_and_accommodation(self):
        self.assertIn("GEO_RESIDENCY", codes(run("Candidates must reside in the UK for the last 5 years.")))
        self.assertIn("GEO_RESIDENCY", codes(run("Remote. Accommodation in Istanbul is expected.")))

    def test_global_team_is_not_confirmation(self):
        r = run("We are a global team across 24 countries, fully remote.")
        self.assertIsNone(r["poland"])
        self.assertNotEqual(r["verdict"], "RED")

    def test_anywhere_beats_metadata_and_except_list(self):
        self.assertEqual(run("We are allowing candidates to work from any location while supporting EST business hours.", place="Argentina")["verdict"], "GREEN")
        self.assertEqual(run("Work remotely from anywhere except Russia and Belarus.")["verdict"], "GREEN")

    def test_client_market_is_not_a_lock(self):
        self.assertEqual(run("Our US-based client hires remote candidates in the EU. Experience in Canadian markets helps.")["verdict"], "GREEN")

    def test_office_outside_poland(self):
        self.assertIn("OFFICE_REQUIRED", codes(run("Hybrid: 2 days a week in the office.", place="Brussels, BE", workplace="hybrid")))

    def test_coffee_chat_is_not_office(self):
        self.assertFalse(run("Fully remote from Poland. In-person coffee chat where applicable.")["office"])

    def test_asian_language_posting(self):
        self.assertEqual(run("สมัครโปรดคลิกที่ปุ่ม Apply สมัครโปรดคลิกที่ปุ่ม")["verdict"], "RED")


class Automation(unittest.TestCase):
    def check(self, sentence, categories, red):
        r = run("Remote from Poland.\n" + sentence)
        self.assertIn(r["automation"], categories, sentence)
        self.assertEqual(any(c.startswith("AUTO_") for c in codes(r)), red, (sentence, r["reasons"]))

    def test_optional(self):
        self.check("Your expertise in automation testing will be an added advantage.", ("A1",), False)
        self.check("Nice to have:\nExperience with Selenium and Java.", ("A1",), False)
        self.check("Basic exposure to test automation tools such as Playwright, or willingness to learn.", ("A1", "A4"), False)
        self.check("Automation experience not required.", ("A0",), False)
        self.check("Manual or automation experience in QA.", ("A0",), False)

    def test_coordination_and_running(self):
        self.check("Work closely with automation engineers.", ("A2",), False)
        self.check("Run existing automated regression suite.", ("A3",), False)
        self.check("Write test scripts from functional specifications.", ("A0",), False)
        self.check("Postman, SQL, BrowserStack and CI/CD are required.", ("A0",), False)

    def test_required(self):
        self.check("Strong experience in manual and automation testing methodologies.", ("A5", "A6"), True)
        self.check("Oversee automation initiatives.\nRequirements\nExperience with automation tools such as Selenium, Cypress, Playwright, or UFT.", ("A5",), True)
        self.check("Build a Playwright automation framework from scratch.", ("A6",), True)
        self.check("1 year of hands-on test automation experience is required.", ("A5",), True)
        self.check("Develop and maintain automated test suites (where applicable) and integrate tests into CI/CD pipelines.", ("A6",), True)


class Other(unittest.TestCase):
    def test_language(self):
        self.assertIn("LANGUAGE_REQUIRED", codes(run("German C1 is mandatory.")))
        self.assertNotIn("LANGUAGE_REQUIRED", codes(run("German is nice to have.")))

    def test_domain(self):
        self.assertIn("DOMAIN_MISMATCH", codes(screen("Quality Manager", "", "Perform physical inspections with calipers on the manufacturing line, keep OSHA and CAPA records, GMP audits. " * 3)))
        self.assertNotIn("DOMAIN_MISMATCH", codes(run("Software QA testing of KYC onboarding and AML screens.")))


if __name__ == "__main__":
    unittest.main()


class FoundOnRealRows(unittest.TestCase):
    def test_hybrid_projects_are_not_an_office(self):
        self.assertFalse(run("We specialise in delivering hybrid projects that combine solar and wind.")["office"])

    def test_testing_automations_is_not_automation_coding(self):
        self.assertNotIn("AUTO_HANDS_ON_REQUIRED", codes(run("Experience testing automation, workflow, Power Platform and APIs.")))

    def test_position_based_at_foreign_office(self):
        # Accenture Coimbatore, 2026-12-03: the office was named only under "Additional Information"
        r = run("Additional Information:\nThis position is based at our Bengaluru office.", place="Coimbatore")
        self.assertIn("OFFICE_REQUIRED", codes(r))

    def test_assembly_line_tester_is_not_software_qa(self):
        # Neways Son, 2026-12-03
        r = screen("Tester Module Assembly", "Son, Netherlands", "You perform the actual testing of the assembled products using test procedures. You analyse failures using mechanical drawings and electronic schematics. " * 2, "")
        self.assertIn("DOMAIN_MISMATCH", codes(r))

    def test_german_written_in_german(self):
        # heinekingmedia and valantic, 2026-12-03
        self.assertIn("LANGUAGE_REQUIRED", codes(run("Gutes schriftliches Deutsch für die Erstellung deutschsprachiger Dokumentationen.")))
        self.assertIn("LANGUAGE_REQUIRED", codes(run("Sehr gute Deutsch- und Englischkenntnisse.")))
        self.assertNotIn("LANGUAGE_REQUIRED", codes(run("Gute Deutschkenntnisse sind wünschenswert.")))

    def test_automating_test_cases_is_automation_coding(self):
        # Optasia and Luminance, 2026-12-03
        self.assertIn("AUTO_CODING_REQUIRED", codes(run("Automate test cases, enhancing testing efficiency.")))
        self.assertIn("AUTO_CODING_REQUIRED", codes(run("Writing tests to validate the end-to-end functionality of the product, using tools such as Cucumber, Cypress and Playwright.")))
        self.assertNotIn("AUTO_CODING_REQUIRED", codes(run("Nice to have: ability to automate test cases.")))

    def test_middle_east_is_not_a_mid_level(self):
        self.assertNotIn("OVERQUALIFIED", [c for c, _ in run("We serve markets in Asia and the Middle East.")["notes"]])

    def test_hotel_quality_standards_are_not_software_qa(self):
        # Ella Resorts, 2026-12-03
        text = "Ensure compliance with quality standards at our resorts, run internal audits. Knowledge of ISO 9001,22000,14001 is appreciated. " * 2
        self.assertIn("DOMAIN_MISMATCH", codes(screen("Quality Assurance Coordinator", "Corfu, Greece", text, "")))

    def test_oil_gas_and_aerospace_are_not_software_qa(self):
        # BlackStone eIT and Destinus, 2026-12-03
        oil = "Proven experience in Quality Assurance within the petroleum and gas sectors: quality inspection of construction works in gas networks and storage terminals. " * 2
        air = "Develop test protocols for aerospace systems, propulsion units and UAV payloads. Proficiency in test instrumentation and data acquisition. " * 2
        self.assertIn("DOMAIN_MISMATCH", codes(screen("Specialists - Quality Assurance", "Abu Dhabi", oil, "")))
        self.assertIn("DOMAIN_MISMATCH", codes(screen("Test Engineer", "Born, Netherlands", air, "")))

    def test_polish_required_automation(self):
        # GFT Mobile QA Engineer, 2026-12-03
        self.assertIn("AUTO_CODING_REQUIRED", codes(run("Wymagania\nMinimum 3 lata doświadczenia w automatyzacji testów.")))
        self.assertNotIn("AUTO_CODING_REQUIRED", codes(run("Mile widziane\nDoświadczenie w automatyzacji testów.")))

    def test_recruiter_pitch_is_not_permission_from_poland(self):
        # Pearl Talent Mexico City, 2026-12-03: written by mistake
        r = run("Pearl works with the top 1% of candidates from around the world and connects them with the best startups in the US and EU.", place="Mexico City, Mexico", workplace="remote")
        self.assertNotEqual(r["verdict"], "GREEN")


class AnywhereInOneCountry(unittest.TestCase):
    def test_anywhere_in_a_country_is_a_lock(self):
        r = run("100% Remote Work: work fully remotely from anywhere in Spain.", place="Spain", workplace="remote")
        self.assertIn("GEO_EXPLICIT_DENY", codes(r))

    def test_anywhere_in_the_world_or_europe_stays_open(self):
        for line in ("Work from anywhere in the world.", "Work remotely from anywhere in Europe.", "Work from anywhere in Poland."):
            self.assertEqual(run(line, workplace="remote")["verdict"], "GREEN", line)


class AutomationNotHandsOn(unittest.TestCase):
    """Optional, alternative, familiarity and coordination wording must not be rejected."""

    def verdict(self, line):
        r = run("Fully remote from Poland.\n" + line)
        return r["automation"], [c for c in codes(r) if c.startswith("AUTO")]

    def passes(self, *lines):
        for line in lines:
            with self.subTest(line=line):
                self.assertEqual(self.verdict(line)[1], [])

    def test_optional_headings(self):
        for head in ("The points that make you stand out", "Ways to stand out from the crowd:", "Ideally, you also have experience with:",
                     "It will be considered as a plus if you have:", "Additional preferred skills:", "Будет плюсом:", "Even better if you have"):
            self.passes(head + "\nHands-on experience with Selenium or Playwright automation")

    def test_required_automation_in_ukrainian(self):
        self.assertTrue(self.verdict("Розробляти, підтримувати та розширювати автоматизовані тести для Web і API.")[1])
        self.passes("Буде плюсом: писати автотести.", "Писати тест-кейси та чек-листи.")

    def test_alternative_background(self):
        self.passes("4+ years of experience or equivalent expertise in software testing, test automation or a related field",
                    "Professional experience in quality engineering, software testing, test automation, data science or a related field",
                    "Minimum 2-3 years of experience in testing or test automation;",
                    "3+ years of professional experience in Software Quality Assurance, QA Automation, or related technical roles",
                    "Hands-on experience testing REST APIs using tools such as Postman, Swagger, or existing automated tests",
                    "Experience using AI for test case generation, log investigation, or test automation support")

    def test_familiarity(self):
        self.passes("Familiarity with test design techniques, exploratory testing, and test automation.",
                    "You are familiar with professional software development tools (e.g. version control, build system, automated testing).",
                    "Hands-on Agile experience; proficient in Jira, Postman, SQL; familiar with Playwright/Appium/Selenium.",
                    "Strong experience with manual testing and proven exposure to test automation.",
                    "Basic experience with Python (execute and maintain existing automation scripts)")

    def test_other_automation_and_coordination(self):
        self.passes("Experience applying AI or intelligent automation to software engineering and testing.",
                    "Collaborate with automation engineers to design and implement automated test scripts and frameworks.",
                    "Experience partnering with QA Engineering and Automation teams to identify automation and testing tooling opportunities.",
                    "Automation collaboration: Flag coverage gaps that need deeper automated testing and route them to developers, who own test automation.",
                    "The ideal candidate can help improve the approach and contribute ideas for a practical test-automation strategy.",
                    "We have a knowledge-sharing platform to help you grow your skills in test automation.")

    def test_existing_or_occasional_goes_to_review(self):
        for line in ("You will also help maintain and support existing automated testing flows.",
                     "Where needed, support and maintain your own automated test cases to reduce repetition",
                     "Execute and maintain automated regression suites for assigned areas using existing frameworks.",
                     "Experience building, implementing, or guiding automated testing."):
            with self.subTest(line=line):
                self.assertEqual(self.verdict(line), ("A3", []))

    def test_whole_line_preferred_stays_optional(self):
        self.passes("Experience with test automation preferred", "Test automation experience (preferred)",
                    "Preferably some hands-on Selenium experience")

    def test_hands_on_still_rejected(self):
        for line in ("Strong experience in manual and automation testing methodologies",
                     "Oversee automation initiatives; required Selenium experience",
                     "Maintain and extend existing Cypress automated tests and support migration to Playwright.",
                     "Develop and maintain automated tests using Python and Playwright.",
                     "1 year of mandatory hands-on test automation experience",
                     "Hands-on experience with API testing and test automation using tools such as Playwright or Cypress",
                     "Knowledge of CI and experience building test automation frameworks",
                     "Maintain and enhance existing automation frameworks and test suites.",
                     "Maintain and enhance automated test scripts where required.",
                     "Automation / Scripting skills and experience in Python and Linux Bash",
                     "Strong programming skills, preferably in Python, and experience building test automation frameworks from scratch",
                     "Strong background in test automation (Python preferred)",
                     "Use AI tools to generate test cases and create automation scripts."):
            with self.subTest(line=line):
                self.assertTrue(self.verdict(line)[1], self.verdict(line))


class FirstStage(unittest.TestCase):
    def doc(self, text, title="Senior QA Engineer"):
        from claude_scout.core.contracts import Document
        from claude_scout.policy.decide import decide
        return decide(Document("https://x.example/1", title, "X", "Remote, Poland", BASE.replace("exploratory", "ad hoc") + text, "job", "workable:x",
                               {"workplace": "remote"}))

    def test_nice_to_have_section_is_not_primary_automation(self):
        d = self.doc("Nice to have\n- Hands-on experience with test automation frameworks such as Playwright")
        self.assertNotEqual(d.code, "rejected:automation_primary")

    def test_required_automation_still_rejected(self):
        d = self.doc("Requirements\n- Hands-on experience with test automation frameworks such as Playwright")
        self.assertEqual(d.code, "rejected:automation_primary")

    def test_czech_republic_is_a_place_not_a_language(self):
        d = self.doc("Is able and willing to travel to Prague, Czech Republic when needed.")
        self.assertNotEqual(d.code, "rejected:language_required")

    def test_czech_language_still_required(self):
        d = self.doc("Fluent Czech is required.")
        self.assertEqual(d.code, "rejected:language_required")

    def test_marketing_automation_title(self):
        self.assertNotEqual(self.doc("Test the product.", "QA Engineer, Marketing Automation platform").code, "rejected:automation_primary")
