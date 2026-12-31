import tempfile
import unittest

from engines.identity import IdentityError
from engines.orchestrator import ControlError, ControlService
from packages.contracts.task import Status

TEST = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""
FILE = "workspaces/TASK-1/calc.py"


class ControlTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.control = ControlService(folder.name)
        self.control.register_agent("TWA_BUILD", "coder")
        self.control.register_agent("TWA_QA", "validator")
        self.control.create_task("TASK-1", "write add", "TWA_BUILD")
        self.token = self.control.start("TASK-1")

    def finish(self, expression):
        code = f"def add(a, b):\n    return {expression}\n"
        self.control.write_file(self.token, FILE, code)
        self.control.submit(self.token)
        return self.control.validate("TASK-1", "TWA_QA", {"acceptance_calc.py": TEST})

    def test_good_work_is_completed(self):
        self.assertIs(self.finish("a + b"), Status.COMPLETED)

    def test_bad_work_goes_back_for_revision(self):
        self.assertIs(self.finish("a - b"), Status.READY)

    def test_write_outside_own_workspace_is_denied(self):
        with self.assertRaises(ControlError):
            self.control.write_file(self.token, "policies/rbac.json", "{}")

    def test_token_stops_working_after_submit(self):
        self.control.submit(self.token)
        with self.assertRaises(IdentityError):
            self.control.write_file(self.token, FILE, "late change")

    def test_emergency_stop_blocks_writes(self):
        self.control.stop.engage()
        with self.assertRaises(ControlError):
            self.control.write_file(self.token, FILE, "x = 1")