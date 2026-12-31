import tempfile
import unittest

from engines.orchestrator import ControlService
from engines.scheduler import PlanError, TaskPlan
from packages.contracts.task import Status


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.control = ControlService(folder.name)
        self.plan = TaskPlan(self.control)

    def add(self, task_id, *needs):
        self.plan.add(task_id, "goal", "TWA_BUILD", needs)

    def go(self, task_id, *statuses):
        for status in statuses:
            self.control.store.move(task_id, status, "TWA_QA", "report")

    def complete(self, task_id):
        self.go(task_id, Status.RUNNING, Status.VALIDATING, Status.COMPLETED)

    def test_task_waits_for_all_dependencies(self):
        self.add("A")
        self.add("B")
        self.add("C", "A", "B")
        self.assertEqual(self.plan.release(), ["A", "B"])
        self.complete("A")
        self.assertEqual(self.plan.release(), [])
        self.complete("B")
        self.assertEqual(self.plan.release(), ["C"])

    def test_circular_dependency_is_refused(self):
        self.add("A", "B")
        self.add("B", "A")
        with self.assertRaises(PlanError):
            self.plan.release()

    def test_unknown_dependency_is_refused(self):
        self.add("A", "missing")
        with self.assertRaises(PlanError):
            self.plan.release()

    def test_duplicate_task_is_refused(self):
        self.add("A")
        with self.assertRaises(PlanError):
            self.add("A")

    def test_blocked_task_holds_back_everything_after_it(self):
        self.add("A")
        self.add("B", "A")
        self.add("C", "B")
        self.plan.release()
        self.go("A", Status.BLOCKED)
        self.assertEqual(self.plan.release(), [])
        self.assertEqual(self.plan.stuck(), {"B", "C"})