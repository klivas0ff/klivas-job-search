import json
import unittest
from unittest import mock

from claude_scout.channels import ats
from claude_scout.discovery import cc_index
from claude_scout.fetch.http import Response
from claude_scout.runner import check_links
from claude_scout.runner.run_ats import interleave
from claude_scout.web.server import split_ats


class Fake:
    def sleep(self, seconds):
        pass

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def get(self, url, limit=0, headers=None):
        self.asked.append(url)
        body = self.pages.get(url)
        if body is None:
            return Response(url, 404, "", "http 404")
        return Response(url, 200, body if isinstance(body, str) else json.dumps(body))


class MoreBoards(unittest.TestCase):
    def test_personio_without_xml_feed_is_read_from_the_careers_page(self):
        base = "https://acme.jobs.personio.de"
        page = '<script type="application/ld+json">{"description": "<p>Manual testing.</p>"}</script>'
        out, err = ats.personio(Fake({f"{base}/search.json?language=en": [{"id": 5, "name": "QA Engineer", "offices": ["Warsaw"], "description": ""}],
                                      f"{base}/job/5?language=en": page}), "acme")
        self.assertEqual((err, out[0].location, out[0].text), ("", "Warsaw", "Manual testing."))

    def test_encoded_ashby_name_is_not_encoded_twice(self):
        client = Fake({"https://api.ashbyhq.com/posting-api/job-board/acme%20labs": {"jobs": []}})
        self.assertEqual(ats.ashby(client, "acme%20labs"), ([], ""))

    def test_workday_language_folder_is_not_a_site(self):
        found = ats.boards_in("https://acme.wd1.myworkdayjobs.com/es/Careers/job/x https://b.wd3.myworkdayjobs.com/en-US/Ext https://c.wd1.myworkdayjobs.com/es")
        self.assertEqual(found, {("workday", "acme.wd1/Careers"), ("workday", "b.wd3/Ext")})

    def test_personio_reads_xml_and_falls_back_to_com(self):
        xml = ("<workzag-jobs><position><id>7</id><name>Senior QA Engineer</name><office>Warsaw</office>"
               "<jobDescriptions><jobDescription><name>Tasks</name><value><![CDATA[<p>Manual testing.</p>]]></value>"
               "</jobDescription></jobDescriptions></position></workzag-jobs>")
        out, err = ats.personio(Fake({"https://acme.jobs.personio.com/xml?language=en": xml}), "acme")
        self.assertEqual((err, out[0].title, out[0].location, out[0].url),
                         ("", "Senior QA Engineer", "Warsaw", "https://acme.jobs.personio.com/job/7"))
        self.assertIn("Manual testing.", out[0].text)

    def test_bamboohr_fetches_text_only_for_wanted_titles(self):
        base = "https://acme.bamboohr.com/careers"
        client = Fake({f"{base}/list": {"result": [{"id": "1", "jobOpeningName": "QA Lead", "locationType": "1"},
                                                    {"id": "2", "jobOpeningName": "Chef"}]},
                       f"{base}/1/detail": {"result": {"jobOpening": {"description": "<p>Lead testers.</p>"}}}})
        out, err = ats.bamboohr(client, "acme", lambda t: "QA" in t)
        self.assertEqual((err, len(out), out[0].text, out[0].workplace), ("", 2, "Lead testers.", "remote"))
        self.assertNotIn(f"{base}/2/detail", client.asked)

    def test_breezy_takes_text_from_the_job_page(self):
        page = '<script type="application/ld+json">{"@type":"JobPosting","description":"<p>Test games.</p>"}</script>'
        client = Fake({"https://acme.breezy.hr/json": [{"id": "a", "name": "QA Tester", "url": "https://acme.breezy.hr/p/a",
                                                        "location": {"city": "Kyiv", "country": {"name": "Ukraine"}}}],
                       "https://acme.breezy.hr/p/a": page})
        out, _ = ats.breezy(client, "acme")
        self.assertEqual((out[0].text, out[0].location), ("Test games.", "Kyiv, Ukraine"))

    def test_pinpoint_and_teamtailor(self):
        pin, _ = ats.pinpoint(Fake({"https://acme.pinpointhq.com/postings.json": {"data": [
            {"id": "1", "title": "QA", "url": "u", "description": "<p>x</p>", "workplace_type": "remote",
             "location": {"city": "Warsaw"}}]}}), "acme")
        self.assertEqual((pin[0].workplace, pin[0].location, pin[0].text), ("remote", "Warsaw", "x"))
        tt, _ = ats.teamtailor(Fake({"https://acme.teamtailor.com/jobs.json": {"items": [
            {"id": "9", "title": "QA", "url": "u", "content_html": "<p>y</p>",
             "_jobposting": {"jobLocation": [{"address": {"addressLocality": "Riga", "addressCountry": "LV"}}]}}]}}), "acme")
        self.assertEqual((tt[0].location, tt[0].text), ("Riga, LV", "y"))

    def test_new_fingerprints_and_platform_hosts_are_not_employers(self):
        text = ("https://a1.jobs.personio.de/job/1 https://b2.bamboohr.com/careers https://c3.breezy.hr "
                "https://d4.pinpointhq.com https://e5.teamtailor.com https://www.bamboohr.com https://app.breezy.hr")
        self.assertEqual({s for _, s in ats.boards_in(text)}, {"a1", "b2", "c3", "d4", "e5"})

    def test_ats_rows_go_to_their_own_tab(self):
        other, mine = split_ats([{"sources": ["djinni"]}, {"sources": ["ashby"]}])
        self.assertEqual((other, mine), ([{"sources": ["djinni"]}], [{"sources": ["ashby"], "ats": "ashby"}]))

    def test_index_pages_refused_once_are_read_again(self):
        class Flaky:
            def __init__(self):
                self.asked = 0

            def sleep(self, seconds):
                pass

            def get(self, url, limit=0, headers=None):
                if url.endswith("collinfo.json"):
                    return Response(url, 200, '[{"id": "X"}]')
                if "ashbyhq" not in url:
                    return Response(url, 404, "", "http 404")
                if "showNumPages" in url:
                    return Response(url, 200, '{"pages": 1}')
                self.asked += 1
                if self.asked == 1:
                    return Response(url, 503, "", "http 503")
                return Response(url, 200, '{"url": "https://jobs.ashbyhq.com/acme/1"}')

        found, given_up = cc_index.slugs(Flaky(), 1, log=lambda *a, **k: None)
        self.assertEqual((found, [r for r in given_up if "ashbyhq" in r["pattern"]]), ({("ashby", "acme")}, []))

    def test_long_posting_address_is_still_listed_on_the_board(self):
        client = Fake({"https://api.smartrecruiters.com/v1/companies/Acme/postings?limit=100&offset=0":
                       {"totalFound": 1, "content": [{"id": "744000163456048", "name": "QA"}]}})
        url = "https://jobs.smartrecruiters.com/Acme/744000163456048-staff-qa-engineer"
        decisions = [{"url": url, "source": "smartrecruiters:Acme"}]
        with mock.patch.object(check_links, "latest_decisions", lambda: decisions):
            self.assertEqual(check_links.check_boards(client, [{"url": url}])[url]["state"], "ok")

    def test_interleave_alternates_platforms(self):
        seeds = [("a", "1", "s"), ("a", "2", "s"), ("b", "1", "s"), ("a", "1", "s")]
        self.assertEqual([x[0] for x in interleave(seeds)], ["a", "b", "a"])


if __name__ == "__main__":
    unittest.main()
