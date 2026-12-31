import tempfile
import unittest
from pathlib import Path

from engines.state import StateError, TaskStore
from packages.contracts.task import Status


class StateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = TaskStore(Path(folder.name) / "tasks.db")
        self.store.create("TASK-1", "write a module", "TWA_BUILD", retry_limit=1)

    def go(self, *statuses):
        for status in statuses:
            self.store.move("TASK-1", status, "scheduler")

    def to_validating(self):
        self.go(Status.PLANNED, Status.READY, Status.RUNNING, Status.VALIDATING)

    def test_validator_completes_with_evidence(self):
        self.to_validating()
        self.store.move("TASK-1", Status.COMPLETED, "TWA_QA", "test-report.json")
        self.assertIs(self.store.status("TASK-1"), Status.COMPLETED)

    def test_self_approval_and_missing_evidence_are_refused(self):
        self.to_validating()
        for actor, evidence in (("TWA_BUILD", "report"), ("TWA_QA", None)):
            with self.assertRaises(StateError):
                self.store.move("TASK-1", Status.COMPLETED, actor, evidence)
        self.assertIs(self.store.status("TASK-1"), Status.VALIDATING)

    def test_steps_cannot_be_skipped(self):
        with self.assertRaises(StateError):
            self.go(Status.RUNNING)

    def test_retry_budget_ends_in_blocked(self):
        self.to_validating()
        self.go(Status.READY, Status.RUNNING, Status.VALIDATING, Status.READY)
        self.assertIs(self.store.status("TASK-1"), Status.BLOCKED)