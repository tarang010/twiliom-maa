import unittest
from pathlib import Path


class Accept(unittest.TestCase):
    def test_add_is_documented(self):
        self.assertIn("- add", Path("README.md").read_text())