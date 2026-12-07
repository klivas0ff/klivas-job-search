"""Scout mode: copied posts and copied vacancy cards. Made-up pages, no network."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scout import clip as sc  # noqa: E402
from scout import jobs_clip  # noqa: E402
from scout.clip_history import History, url_key  # noqa: E402

PAGE = """Skip to main content
Posts
Feed post
Test Recruiter A
 • 3rd+
Hiring Manager | Talent Acquisition. Passionate about people
2d • Edited •

Follow
URGENT GLOBAL HIRING ALERT | C2C
We are expanding our global talent network. QA roles.
…more
12
Like
Comment
Repost
Send
Feed post
Test Recruiter B • 2nd
Recruiter at Example
5h •
Follow
We are hiring a Senior Manual QA Engineer.
Fully remote, candidates from Poland and anywhere in Europe are welcome.
You will own regression testing of our web app, write test cases in Jira and check the API.
Nice to have: some exposure to Playwright.
34
3 comments
Like
Comment
Repost
Send
Feed post
Test Seeker
 • 3rd+
QA Engineer
1w •
I am looking for a new QA opportunity, please share. #OpenToWork
Like
Comment
Repost
Send
Example Software
12,345 followers
3d •
Hiring: QA Lead. Hybrid, 3 days a week in our London office.
Location: London, United Kingdom
Like
Comment
Repost
Send
Test Recruiter C
 • 3rd+
HR
4h •
Шукаємо QA інженера в команду, деталі в приват…more
Like
Comment
Repost
Send
"""


class Clip(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)

    def test_split_and_groups(self):
        got = sc.paste(PAGE, self.store, on_board=set())
        rows = {r["author"]: r for r in got["new"]}
        self.assertEqual(got["found"], 5)
        self.assertEqual(set(rows), {"Test Recruiter A", "Test Recruiter B", "Test Seeker", "Example Software", "Test Recruiter C"})
        self.assertEqual({a: r["group"] for a, r in rows.items()},
                         {"Test Recruiter A": "skip", "Test Recruiter B": "take", "Test Seeker": "skip", "Example Software": "skip", "Test Recruiter C": "look"})
        self.assertNotIn("Like", rows["Test Recruiter B"]["text"])
        self.assertNotIn("comments", rows["Test Recruiter B"]["text"])
        self.assertEqual([r["author"] for r in got["open"]], ["Test Recruiter B", "Test Recruiter C"])

    def test_second_paste_reports_nothing_new(self):
        sc.paste(PAGE, self.store, on_board=set())
        again = sc.paste(PAGE, self.store, on_board=set())
        self.assertEqual((len(again["new"]), again["repeated"]), (0, 5))

    def test_take_needs_a_post_link_and_writes_once(self):
        key = sc.paste(PAGE, self.store, on_board=set())["open"][0]["id"]
        sent = []

        def publish(post):
            sent.append(post)
            return "added"

        self.assertFalse(sc.take(key, "https://example.com/x", self.store, publish)["ok"])
        done = sc.take(key, "https://www.linkedin.com/posts/test_qa-activity-1-abcd?utm_source=share", self.store, publish)
        self.assertTrue(done["ok"])
        self.assertEqual(sent[0]["url"], "https://www.linkedin.com/posts/test_qa-activity-1-abcd")
        self.assertNotIn(key, [r["id"] for r in done["open"]])

    def test_noise_from_the_first_real_paste(self):
        def group(text):
            return sc.classify({"text": text})["group"], sc.classify({"text": text})["why"]

        self.assertEqual(group("Fewer lines is not better tests.\nAs a QA engineer I rejected the refactor.")[0], "skip")
        self.assertIn("не тестирование", group("WE ARE HIRING: QA/QC LEAD\nOil & Gas construction projects")[1])
        self.assertIn("ищут не QA", group("We are hiring a Senior .NET Developer\nSkills: C#\nAzure\nSQL\nDocker\nGit\nAgile\nWork with QA testers")[1])
        self.assertIn("офис", group("We're #hiring a new Senior QA Lead in Brussels, Brussels Region. Apply today or share this post with your network.\nSenior QA Lead\nExample Org\nBrussels (Hybrid)\nView job")[1])

    def test_plain_text_gives_nothing(self):
        self.assertEqual(sc.paste("just some words", self.store, on_board=set())["found"], 0)




def job_card(job, title, company, where):
    return (f'<div componentkey="job-card-component-ref-{job}"><span>{title} (Verified job)</span><span>{title}</span>'
            f'<p>{company}</p><p>{where}</p><p>Posted 1 week ago</p></div>')


JOBS_PAGE = (job_card(4000000001, "Senior QA Engineer", "Alpha", "Poland (Remote)") + job_card(4000000002, "QA Lead", "Beta", "Warsaw (Hybrid)")
        + job_card(4000000003, "QA Automation Lead", "Gamma", "Poland (Remote)") + job_card(4000000004, "Senior Engineer, Supplier Quality", "Delta", "Poland (Remote)")
        + job_card(4000000005, "QA Engineer", "Known Co", "Poland (Remote)") + job_card(4000000006, "Test Manager", "Epsilon", "Berlin (Hybrid)"))
EMPTY = History([], {}, {}, [], [{"company": "Known Co", "title": "Developer", "url": "https://x.test/1"}])


class Jobs(unittest.TestCase):
    def run_paste(self, text="", store=None):
        sent = []

        def publish(path):
            sent.append(path.read_text(encoding="utf-8"))
            return {"written": {}}

        return sc.paste_jobs(text, JOBS_PAGE, store=store or Path(tempfile.mkdtemp()), history=EMPTY, publish=publish), sent

    def test_cards_carry_their_own_address(self):
        first = jobs_clip.cards(JOBS_PAGE)[0]
        self.assertEqual((first["title"], first["company"], first["location"], first["workplace"]), ("Senior QA Engineer", "Alpha", "Poland", "remote"))
        self.assertEqual(first["url"], "https://www.linkedin.com/jobs/view/4000000001/")

    def test_only_new_remote_companies_are_written(self):
        result, sent = self.run_paste()
        groups = {r["author"]: r["group"] for r in result["new"]}
        self.assertEqual(groups, {"Alpha": "take", "Beta": "look", "Gamma": "skip", "Delta": "skip", "Known Co": "skip", "Epsilon": "skip"})
        self.assertEqual(result["added"], 1)
        self.assertIn("требования не прочитаны", sent[0])

    def test_engineer_in_test_is_automation(self):
        card_ = {"title": "Senior Software Development Engineer in Test", "company": "Zeta", "location": "Poland", "workplace": "remote", "url": "https://x.test/9"}
        self.assertEqual(jobs_clip.judge(card_, "", EMPTY)[0], "skip")

    def test_second_layout_of_the_open_vacancy(self):
        found = jobs_clip.cards(JOBS_PAGE)
        text = "Company logo for, Alpha.\nAlpha\n\nSenior QA Engineer\n\nWarsaw\nAbout the job\nBody text"
        self.assertEqual(jobs_clip.description(text, found), ("4000000001", "Body text"))

    def test_polish_software_testing_title(self):
        c = {"title": "Starszy Inżynier testowania oprogramowania", "company": "Zeta", "location": "Warsaw", "workplace": "", "url": "https://x.test/8"}
        self.assertEqual(jobs_clip.judge(c, "", EMPTY)[0], "look")

    def test_old_advert_is_not_written_by_itself(self):
        c = {"title": "Tester", "company": "Zeta", "location": "Warsaw", "workplace": "remote", "url": "https://x.test/7", "when": "Posted 1 year ago"}
        self.assertEqual(jobs_clip.judge(c, "", EMPTY)[0], "look")

    def test_compound_titles_are_testing(self):
        for title in ("Softwaretester (m/w/d)", "Testledare", "Testspecialist", "Senior Testare"):
            self.assertTrue(jobs_clip.QA_TITLE.search(title), title)
        self.assertTrue(jobs_clip.AUTOMATION.search("Spezialist für Testautomatisierung"))

    def test_description_with_required_automation_blocks(self):
        text = ("Senior QA Engineer\nAlpha • Poland (Remote)\nAbout the job\nWe test our web app software.\n"
                "Must-have Requirements\nExperience writing comprehensive automated tests\n3+ years in software testing, including at least 1 year in test automation\n")
        result, sent = self.run_paste(text)
        self.assertEqual(result["added"], 0)
        self.assertEqual(sent, [])

    def test_second_paste_adds_nothing(self):
        store = Path(tempfile.mkdtemp())
        self.run_paste(store=store)
        result, sent = self.run_paste(store=store)
        self.assertEqual((result["repeated"], result["added"], sent), (6, 0, []))



class Rules(unittest.TestCase):
    def test_excluded_markets(self):
        base = "We are hiring a QA Engineer for manual testing of our web app.\n"
        for extra in ("Location: Surat", "Location: Madurai", "Work Authorization: GC / USC ONLY"):
            self.assertEqual(sc.classify({"text": base + extra})["group"], "skip", extra)

    def test_search_addresses_stay_different(self):
        base = "https://www.linkedin.com/search/results/content/?keywords="
        self.assertNotEqual(url_key(base + "%22a%22"), url_key(base + "%22b%22"))


if __name__ == "__main__":
    unittest.main()
