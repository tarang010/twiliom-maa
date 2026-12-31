import json
import tempfile
import unittest
from pathlib import Path

from agents.base import Worker
from agents.workers.calculator import CalculatorWorker
from agents.workers.docs import DocsWorker
from engines.orchestrator import ControlService
from engines.planner import Planner, execute
from engines.registry import AgentRegistry, RegistryError
from engines.runtime import AgentRuntime
from engines.scheduler import PlanError

EXAMPLE = Path("examples/calculator/plan.json").resolve()


class Broken(Worker):
    def work(self, job):
        raise RuntimeError("boom")


class PlannerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.control = ControlService(folder.name)
        self.control.register_agent("TWA_QA", "validator")
        self.registry = AgentRegistry(self.control)
        self.planner = Planner(self.control, self.registry)

    def register(self, builder):
        self.registry.register("TWA_BUILD", "0.1", builder)
        self.registry.register("TWA_DOCS", "0.1", DocsWorker())

    def run_example(self):
        plan = self.planner.load(EXAMPLE)
        return execute(plan, AgentRuntime(self.control, self.registry), "TWA_QA", "R1")

    def load(self, **changes):
        task = {"id": "a", "goal": "g", "agent": "TWA_BUILD",
                "depends_on": [], "acceptance": ["acceptance_a.py"], **changes}
        (self.folder / "acceptance_a.py").write_text("")
        (self.folder / "plan.json").write_text(json.dumps({"tasks": [task]}))
        return self.planner.load(self.folder / "plan.json")

    def test_whole_plan_completes(self):
        self.register(CalculatorWorker())
        self.assertEqual(self.run_example(), {"add": "COMPLETED", "docs": "COMPLETED"})

    def test_later_task_is_skipped_after_a_failure(self):
        self.register(Broken())
        self.assertEqual(self.run_example(), {"add": "FAILED", "docs": "SKIPPED"})

    def test_bad_plans_are_refused(self):
        self.register(CalculatorWorker())
        for changes in (
            {"depends_on": ["a"]},
            {"depends_on": ["missing"]},
            {"acceptance": []},
            {"acceptance": ["../acceptance_a.py"]},
            {"id": "../a"},
            {"extra": 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(PlanError):
                self.load(**changes)

    def test_unknown_agent_is_refused(self):
        self.register(CalculatorWorker())
        with self.assertRaises(RegistryError):
            self.load(agent="GHOST")