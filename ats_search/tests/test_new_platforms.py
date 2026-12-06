import html
import json
import unittest

from claude_scout.channels import ats
from claude_scout.fetch.http import Response


class Site:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url, limit=0, headers=None, data=None):
        body = self.pages.get(url)
        if body is None:
            return Response(url, 404, "", "http 404")
        return Response(url, 200, body if isinstance(body, str) else json.dumps(body))


class NewPlatforms(unittest.TestCase):
    def test_addresses_name_the_board(self):
        text = ("https://acme.zohorecruit.eu/jobs/Careers https://beta.applytojob.com/apply https://www.careers-page.com/gamma/job/1 "
                "https://www.comeet.com/jobs/delta/E5.00E/qa/1 https://eps.wd5.myworkdayjobs.com/en-US/EpsCareers/job/x")
        self.assertEqual(ats.boards_in(text), {("zoho", "acme.eu"), ("jazzhr", "beta"), ("manatal", "gamma"),
                                               ("comeet", "delta/E5.00E"), ("workday", "eps.wd5/EpsCareers")})

    def test_zoho_list_is_inside_the_page(self):
        value = json.dumps([{"id": "7", "Posting_Title": "QA", "City": "Warsaw", "Country": "Poland", "Remote_Job": True,
                             "Job_Description": "<p>Test.</p>"}])
        page = f'<input type="hidden" id="jobs" value="{html.escape(value)}">'
        out, err = ats.zoho(Site({"https://acme.zohorecruit.eu/jobs/Careers": page}), "acme.eu")
        self.assertEqual((err, out[0].location, out[0].workplace, out[0].text), ("", "Warsaw, Poland", "remote", "Test."))

    def test_comeet_and_jazzhr(self):
        page = ('var COMPANY_POSITIONS_DATA = [{"uid": "1", "name": "QA", "url_comeet_hosted_page": "https://c/1", '
                '"location": {"city": "Haifa"}, "custom_fields": {"details": [{"name": "D", "value": "<p>x</p>"}]}}];')
        out, _ = ats.comeet(Site({"https://www.comeet.com/jobs/delta/E5.00E": page}), "delta/E5.00E")
        self.assertEqual((out[0].location, out[0].text), ("Haifa", "D\nx"))
        listing = '<a href="https://beta.applytojob.com/apply/aB1/QA">QA Lead</a>'
        detail = '<div id="job-description"><p>Lead testing.</p></div><div id="job-application-form-container"></div>'
        out, _ = ats.jazzhr(Site({"https://beta.applytojob.com/apply": listing, "https://beta.applytojob.com/apply/aB1/QA": detail}), "beta")
        self.assertEqual((out[0].title, out[0].text.strip()), ("QA Lead", "Lead testing."))

    def test_workday_is_searched_and_read(self):
        api = "https://eps.wd5.myworkdayjobs.com/wday/cxs/eps/Careers"
        pages = {f"{api}/jobs": {"total": 1, "jobPostings": [{"title": "QA", "externalPath": "/job/a"}]},
                 f"{api}/job/a": {"jobPostingInfo": {"jobDescription": "<p>t</p>", "location": "Gdansk"}}}
        out, err = ats.workday(Site(pages), "eps.wd5/Careers")
        self.assertEqual((err, len(out), out[0].location, out[0].text), ("", 1, "Gdansk", "t"))


if __name__ == "__main__":
    unittest.main()
