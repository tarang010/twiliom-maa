import unittest
from pathlib import Path


class Accept(unittest.TestCase):
    def test_docs(self):
        self.assertIn("- add", Path("README.md").read_text())
