import json
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from claude_scout.channels import boards
from claude_scout.core.contracts import Document
from claude_scout.fetch.http import Response
from claude_scout.policy.decide import decide
from claude_scout.policy.geo import countries_in


class Boards(unittest.TestCase):
    def test_jobtech_encodes_role_queries(self):
        client = mock.Mock()
        client.get.side_effect = lambda url, **kw: Response(url, 200, '{"hits": []}')
        with mock.patch.object(boards.ROLE, 'query', return_value=['delivery manager', 'program manager']):
            boards.jobtech(client)
        urls = [call.args[0] for call in client.get.call_args_list]
        self.assertTrue(all(' ' not in url for url in urls))
        self.assertEqual([parse_qs(urlsplit(url).query)['q'][0] for url in urls], ['delivery manager', 'program manager'])

    def test_broken_adapter_does_not_stop_later_sources(self):
        from claude_scout.runner.run_boards import run
        def broken(client):
            raise ValueError('malformed response')
        next_source = mock.Mock(return_value=boards.Feed('next', [], True, 1, []))
        store = mock.Mock()
        run(store, mock.Mock(), [broken, next_source], 'test', pause=0, log=mock.Mock())
        next_source.assert_called_once()
        self.assertEqual(store.record_task.call_count, 2)

    def test_cyrillic_places(self):
        self.assertEqual(countries_in("Львів, віддалено"), ["Ukraine"])
        self.assertEqual(countries_in("Варшава (Польща)"), ["Poland"])

    def test_djinni_page_gives_format_countries_and_languages(self):
        ld = {"@type": "JobPosting", "title": "Manual QA", "description": "<p>Testing.</p>", "hiringOrganization": {"name": "Acme"}}
        body = (f'<script type="application/ld+json">{json.dumps(ld)}</script><strong class="d-block font-weight-600">Full Remote</strong>'
                '<span class="location-text">Worldwide</span><strong>English C1 - Advanced\n</strong>')
        x = boards.Listing("djinni", "u", "Manual QA", detail="djinni")
        self.assertTrue(boards.parse_detail(x, body))
        self.assertEqual((x.company, x.workplace, x.location), ("Acme", "remote", "Worldwide"))
        self.assertIn("Full Remote, candidates considered: Worldwide", x.text)
        self.assertIn("Language: English C1 - Advanced", x.text)

    def test_list_valued_address(self):
        job = {"jobLocation": {"address": {"addressLocality": ["Kyiv", "Lviv"], "addressCountry": {"name": "Ukraine"}}}}
        self.assertEqual(boards._places(job), "Kyiv, Lviv, Ukraine")

    def test_page_without_full_text_is_reported(self):
        self.assertFalse(boards.parse_detail(boards.Listing("djinni", "u", "t", detail="jsonld"), "<html></html>"))

    def test_swedish_api_listing_and_swedish_text(self):
        hit = {"webpage_url": "https://example.test/1", "headline": "QA Lead", "employer": {"name": "Acme"},
               "workplace_address": {"municipality": "Lund", "country": "Sverige"},
               "workplace_model": {"label": "Distansarbete"},
               "description": {"text": "Vi söker dig som har erfarenhet och att du är med oss. Vi testar web och du arbetar med oss."}}

        class Client:
            def get(self, url, limit=0):
                return Response(url, 200, json.dumps({"hits": [hit]}))

        x = boards.jobtech(Client()).listings[0]
        self.assertEqual((x.location, x.workplace), ("Lund, Sweden", "remote"))
        dec = decide(Document(x.url, x.title, x.company, x.location, x.text, "job", x.source, {"workplace": x.workplace}))
        self.assertEqual(dec.code, "rejected:language_required")

    def test_malformed_remoteyeah_feed_and_paused_sources(self):
        rss = ("<rss><item><title> Remote Senior QA Engineer at A&B </title><company> A&B </company>"
               "<link>https://remoteyeah.com/jobs/x?utm_source=rss&ref=rss</link><location> Poland </location></item></rss>")

        class Client:
            def get(self, url, limit=0):
                return Response(url, 200, rss)

        x = boards.remoteyeah(Client()).listings[0]
        self.assertEqual((x.url, x.title, x.location), ("https://remoteyeah.com/jobs/x", "Senior QA Engineer", "Poland"))

    def test_markdown_ad_keeps_company_and_only_the_employer_text(self):
        x = boards.Listing("trulyremote", "u", "t", detail="md")
        body = "# QA Lead\n\n**Company:** [Acme](u)\n**Location:** Worldwide\n\n## Description\n\n" + "Manual testing. " * 20
        self.assertTrue(boards.parse_detail(x, body))
        self.assertEqual((x.title, x.company, "Worldwide" in x.text), ("QA Lead", "Acme", False))

    def test_trulyremote_links_the_vacancy_page_and_reads_the_text_copy(self):
        class Site:
            def get(self, url, limit=0, headers=None):
                body = ("<loc>https://trulyremotework.com/sitemap-jobs/1.xml</loc>" if url.endswith("sitemap.xml")
                        else "<loc>https://trulyremotework.com/jobs/qa-lead-acme</loc>")
                return Response(url, 200, body)

        x = boards.trulyremote(Site()).listings[0]
        self.assertEqual((x.url, x.extra["read"]), ("https://trulyremotework.com/jobs/qa-lead-acme",
                                                    "https://trulyremotework.com/jobs/qa-lead-acme.md"))

    def test_expired_ad_is_marked(self):
        x = boards.Listing("solidjobs", "u", "t", detail="jsonld")
        page = ('<script type="application/ld+json">{"@type":"JobPosting","title":"QA","description":"Manual testing.",'
                '"validThrough":"2020-01-01T00:00:00Z"}</script>')
        self.assertTrue(boards.parse_detail(x, page))
        self.assertEqual(x.extra["expired"], "2020-01-01")

