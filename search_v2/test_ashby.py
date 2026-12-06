import unittest

from ashby import jobs_from_payload


class AshbyParseTest(unittest.TestCase):
    def test_reads_plain_text_and_string_location(self) -> None:
        rows = jobs_from_payload({
            "jobs": [{
                "id": "job-1",
                "title": "Senior QA",
                "location": "Warsaw",
                "workplaceType": "Remote",
                "descriptionPlain": "Manual testing. Remote from Poland.",
                "jobUrl": "https://jobs.ashbyhq.com/acme/job-1",
            }]
        })
        self.assertEqual(rows[0]["location"], "Warsaw")
        self.assertIn("Poland", rows[0]["description"])
        self.assertEqual(rows[0]["workplace"], "Remote")

    def test_reads_location_object_and_skips_a_row_without_id(self) -> None:
        rows = jobs_from_payload({
            "jobs": [
                {"title": "QA", "location": {"locationName": "Berlin"}},
                {"id": "job-2", "title": "QA Engineer", "location": {"name": "Kraków"}},
            ]
        })
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["location"], "Kraków")


if __name__ == "__main__":
    unittest.main()
