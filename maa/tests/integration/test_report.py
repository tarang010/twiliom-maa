import tempfile
import unittest

from agents.workers.calculator import CalculatorWorker
from engines.documentation import write_report
from engines.orchestrator import ControlError, ControlService
from engines.registry import AgentRegistry
from engines.runtime import AgentRuntime

TEST = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""


class ReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.control = ControlService(folder.name)
        self.control.register_agent("TWA_QA", "validator")
        self.registry = AgentRegistry(self.control)
        self.registry.register("W", "0.1", CalculatorWorker())

    def report(self):
        return write_report(self.control, "R1", {"add": "COMPLETED"}).read_text()

    def test_report_shows_attempts_and_file_hashes(self):
        AgentRuntime(self.control, self.registry).run(
            "R1-add", "add", "W", "TWA_QA", {"acceptance_a.py": TEST}
        )
        text = self.report()
        self.assertIn("Attempts: 2", text)
        self.assertIn("`calc.py` sha256", text)
        self.assertIn("None recorded.", text)

    def test_report_lists_refused_actions(self):
        self.control.create_task("R1-add", "add", "W")
        token = self.control.start("R1-add")
        with self.assertRaises(ControlError):
            self.control.write_file(token, "policies/rbac.json", "{}")
        self.assertIn("W file.write `policies/rbac.json`", self.report())