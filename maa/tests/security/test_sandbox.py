import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from engines.audit import AuditLedger
from engines.kernel import PolicyEngine
from engines.sandbox import EmergencyStop, SandboxRunner


def python(code):
    return [sys.executable, "-c", code]


SLEEP = "import time; time.sleep(30)"
CHILD = "import time, pathlib; time.sleep(2); pathlib.Path('late.txt').touch()"
SPAWN = (
    "import subprocess, sys, time; "
    f"subprocess.Popen([sys.executable, '-c', {CHILD!r}]); time.sleep(30)"
)


class SandboxTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.stop = EmergencyStop(self.root / "STOP")

    def run_tool(self, code, tool="unittest", timeout=20):
        runner = SandboxRunner(
            {tool: python(code)},
            self.root,
            PolicyEngine.from_file("policies/rbac.json"),
            AuditLedger(self.root / "audit.db"),
            self.stop,
        )
        return runner.run("TWA", "coder", "TASK-1", tool, timeout)

    def test_approved_tool_runs_in_its_workspace(self):
        result = self.run_tool("open('made.txt', 'w').close(); print('done')")
        self.assertEqual(result.status, "ok")
        self.assertIn("done", result.output)
        self.assertTrue((self.root / "TASK-1" / "made.txt").exists())

    def test_unapproved_tool_is_denied(self):
        result = self.run_tool("open('made.txt', 'w').close()", tool="shell")
        self.assertEqual(result.status, "denied")
        self.assertFalse((self.root / "TASK-1").exists())

    def test_secrets_are_not_passed_to_tools(self):
        os.environ["MAA_SECRET"] = "hidden"
        self.addCleanup(os.environ.pop, "MAA_SECRET")
        result = self.run_tool("import os; print('MAA_SECRET' in os.environ)")
        self.assertEqual(result.output.strip(), "False")

    def test_timeout_kills_the_tool_and_its_children(self):
        result = self.run_tool(SPAWN, timeout=1)
        self.assertEqual(result.status, "timeout")
        time.sleep(3)
        self.assertFalse((self.root / "TASK-1" / "late.txt").exists())

    def test_emergency_stop_kills_a_running_tool(self):
        timer = threading.Timer(1, self.stop.engage)
        timer.start()
        self.addCleanup(timer.cancel)
        self.assertEqual(self.run_tool(SLEEP).status, "stopped")

    def test_emergency_stop_blocks_new_runs(self):
        self.stop.engage()
        self.assertEqual(self.run_tool("print(1)").status, "stopped")