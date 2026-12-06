import unittest

from pipeline import matched_query_ids, publication


class PipelineTests(unittest.TestCase):
    def test_required_queries_match_the_title_only(self) -> None:
        self.assertEqual(matched_query_ids("Senior QA Engineer"), ["Q01", "Q02"])
        self.assertEqual(matched_query_ids("Software Quality Assurance Engineer"), ["Q03"])
        self.assertEqual(matched_query_ids("Backend Engineer"), [])

    def test_publication_gate_holds_review(self) -> None:
        self.assertEqual(publication("accepted"), (1, "accept"))
        self.assertEqual(publication("uncertain"), (0, "review_hold"))
        self.assertEqual(publication("rejected"), (0, "reject"))


if __name__ == "__main__":
    unittest.main()
