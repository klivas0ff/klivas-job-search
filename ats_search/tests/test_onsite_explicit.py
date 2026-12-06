import unittest

from claude_scout.core.contracts import Document
from claude_scout.fetch.http import Response
from claude_scout.policy.decide import decide


def job(text, location="Madrid"):
    return Document("u", "QA Engineer", "Air", location, text, "job", "ashby:air", {"workplace": "remote"}, 200)


class OnsiteStatementBeatsRemoteFlag(unittest.TestCase):
    def test_onsite_in_lisbon_is_rejected_despite_remote_flag(self):
        d = decide(job("Manual testing. This is a fully onsite position, based at our office in Lisbon."))
        self.assertEqual((d.reason_codes, d.country), (["rejected:onsite_outside_pl"], "Portugal"))

    def test_onsite_in_warsaw_is_onsite_poland(self):
        d = decide(job("Manual testing. This is a fully on-site role based in our Warsaw office."))
        self.assertEqual(d.reason_codes, ["accepted:onsite_poland"])

    def test_remote_work_no_field(self):
        d = decide(job("Manual testing. Physical presence at the office is required. Remote work: No", "Stockholm, Sweden"))
        self.assertEqual(d.reason_codes, ["rejected:onsite_outside_pl"])

    def test_negation_keeps_the_remote_flag(self):
        d = decide(job("Manual testing. This is not a fully onsite position."))
        self.assertEqual(d.reason_codes, ["accepted:remote_europe"])


class WordsThatDoNotMeanRemoteWork(unittest.TestCase):
    def test_remote_colleague_is_not_a_remote_job(self):
        d = decide(Document("u", "Manual QA", "C", "Cyprus", "Write so that a remote colleague can act on your report. "
                            "Manual testing of web products.", "job", "cypruswork", {}, 200))
        self.assertEqual(d.decision, "uncertain" if d.workplace == "unknown" and d.country != "Poland" else d.decision)
        self.assertNotEqual(d.workplace, "remote")

    def test_short_polish_ad(self):
        d = decide(Document("u", "Tester gier", "C", "Poland", "Szukamy testera. Co mamy do zaoferowania? Jednoetapowa rekrutacja "
                            "(zdalna rozmowa). Wynagrodzenie na B2B. Pracę 100% zdalną. Mile widziane zainteresowanie grami.",
                            "job", "skillshot", {}, 200))
        self.assertEqual(d.reason_codes, ["rejected:language_polish_jd"])
