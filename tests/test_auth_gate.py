import unittest

from auth.gate import safe_next, needs_auth, is_public
from auth.config import AuthConfig


class GateTests(unittest.TestCase):
    def test_safe_next(self):
        self.assertEqual(safe_next("/vacancies/"), "/vacancies/")
        self.assertEqual(safe_next("//evil"), "/")
        self.assertEqual(safe_next("https://x"), "/")
        self.assertEqual(safe_next("/\\x"), "/")
        self.assertEqual(safe_next("/app/#x".split("#")[0]), "/app/")

    def test_public(self):
        self.assertTrue(is_public("/login"))
        self.assertTrue(is_public("/privacy"))
        self.assertTrue(is_public("/api/v1/ext/capabilities"))

    def test_needs_auth(self):
        off = AuthConfig(mode="off")
        cloud = AuthConfig(mode="cloud")
        self.assertFalse(needs_auth(off, "/vacancies/"))
        self.assertTrue(needs_auth(cloud, "/vacancies/"))
        self.assertFalse(needs_auth(cloud, "/login"))


if __name__ == "__main__":
    unittest.main()
