import tempfile
import unittest

from agents.base import Worker
from agents.workers.calculator import CalculatorWorker
from engines.orchestrator import ControlService
from engines.registry import AgentRegistry, RegistryError
from engines.runtime import AgentRuntime
from packages.contracts.task import Status

TEST = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""


class Fixed(Worker):
    def __init__(self, files):
        self.files = files

    def work(self, job):
        return self.files


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.control = ControlService(folder.name)
        self.control.register_agent("TWA_QA", "validator")
        self.registry = AgentRegistry(self.control)
        self.runtime = AgentRuntime(self.control, self.registry)

    def run_with(self, worker):
        self.registry.register("W", "0.1", worker)
        return self.runtime.run(
            "TASK-1", "add", "W", "TWA_QA", {"acceptance_calc.py": TEST}
        )

    def test_worker_fixes_its_mistake_using_feedback(self):
        self.assertIs(self.run_with(CalculatorWorker()), Status.COMPLETED)

    def test_worker_that_never_passes_is_blocked(self):
        wrong = Fixed({"calc.py": "def add(a, b):\n    return 0\n"})
        self.assertIs(self.run_with(wrong), Status.BLOCKED)

    def test_worker_writing_outside_workspace_fails_the_task(self):
        escape = Fixed({"../../policies/rbac.json": "{}"})
        self.assertIs(self.run_with(escape), Status.FAILED)

    def test_paused_agent_cannot_work(self):
        self.registry.register("W", "0.1", CalculatorWorker())
        self.registry.pause("W")
        with self.assertRaises(RegistryError):
            self.runtime.run("TASK-1", "add", "W", "TWA_QA", {})
