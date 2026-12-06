import unittest

from claude_scout.channels.ats import manatal_location
from claude_scout.core.contracts import Document
from claude_scout.policy.decide import decide


def job(title, location, text="Manual testing of a web application. Test cases, Jira."):
    return decide(Document("https://x.test/1", title, "Acme", location, text, "job", "manatal:acme", {}, 200))


class PlaceTests(unittest.TestCase):
    def test_manatal_place_is_under_the_heading(self):
        page = "Senior QA - Acme | Career Page\nSenior QA\nTunis, Tunis, Tunisia\nApply for Position"
        self.assertEqual(manatal_location(page, "Senior QA"), "Tunis, Tunis, Tunisia")
        self.assertEqual(manatal_location("Senior QA - Acme | Career Page\nSenior QA\nApply for Position", "Senior QA"), "")

    def test_places_outside_europe_are_refused(self):
        for where in ("Tunis, Tunis, Tunisia", "Bangkok, Thailand", "Asahi, JP", "Makati (PI)"):
            self.assertEqual(job("Senior QA Engineer", where).code, "rejected:geo_outside_scope", where)

    def test_non_software_titles(self):
        for title in ("Structural QA Engineer", "Electrical Test Engineer", "Manager - QA Investigation and CAPA"):
            self.assertEqual(job(title, "Warsaw, Poland").code, "rejected:not_qa", title)

    def test_defects_seen_on_the_board_2026_12_01(self):
        self.assertEqual(job("Staż – Tester Automatyzujący", "Lodz, Poland").decision, "rejected")
        self.assertEqual(job("NDT Tester", "Brno, Czech").code, "rejected:not_qa")
        self.assertEqual(job("Software Quality Assurance | Talent Community", "Latam").decision, "rejected")
        for title in ("Engineer – QA QC", "QA Document Administrator", "Technicien QA / Calibration",
                      "Compliance Quality Assurance Analyst", "Manager, Supplier Quality Engineering"):
            self.assertEqual(job(title, "Warsaw, Poland").code, "rejected:not_qa", title)


class AiQualityTitles(unittest.TestCase):
    """AI QA / AI tester roles are in, AI trainers, raters and red teams are out."""

    def test_ai_quality_titles(self):
        from claude_scout.policy.signals import NOT_QA_TITLE, QA_TITLE
        for t in ("AI Evaluation Engineer", "LLM Evaluation Analyst", "AI Quality Lead", "Conversational AI Tester", "AI Validation Engineer"):
            self.assertTrue(QA_TITLE.search(t), t)
            self.assertFalse(NOT_QA_TITLE.search(t), t)
        for t in ("QA Manager - AI Trainer", "AI Red Team Tester", "AI Offensive Testing Specialist", "Data Annotation QA Rater"):
            self.assertTrue(NOT_QA_TITLE.search(t), t)


class HardwareTestEngineers(unittest.TestCase):
    def test_helsing_defence_hardware_titles_are_not_qa(self):
        from claude_scout.policy.signals import NOT_QA_TITLE
        for t in ("Test Engineer - Ground", "Optical Sensing Test Engineer"):
            self.assertTrue(NOT_QA_TITLE.search(t), t)


class AiEvaluationDevelopers(unittest.TestCase):
    def test_ai_evaluation_developer_roles_are_not_qa(self):
        from claude_scout.policy.signals import NOT_QA_TITLE
        for t in ("Senior Python Developer (AI Evaluation & Benchmarking)", "Senior Research Software Engineer, Model Evaluations"):
            self.assertTrue(NOT_QA_TITLE.search(t), t)
        self.assertFalse(NOT_QA_TITLE.search("AI Evaluation Engineer"))


class AddressKeys(unittest.TestCase):
    def test_vacancies_that_differ_only_by_job_parameter_stay_apart(self):
        from claude_scout.core.keys import url_key
        a = url_key("https://plata.careers/vacancy/details?id=1&gh_jid=1&utm_source=x")
        b = url_key("https://plata.careers/vacancy/details?id=2&gh_jid=2")
        self.assertNotEqual(a, b)
        self.assertEqual(url_key("https://x.com/job/1?utm_source=a"), url_key("https://www.x.com/job/1/"))
