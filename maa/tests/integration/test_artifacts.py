import tempfile
import unittest

from engines.artifacts import ArtifactError
from engines.orchestrator import ControlService
from packages.contracts.task import Status

PASS = """import unittest


class Accept(unittest.TestCase):
    def test_ok(self):
        pass
"""
TAMPER = """import pathlib
import unittest


class Accept(unittest.TestCase):
    def test_ok(self):
        pathlib.Path("out.txt").write_text("swapped")
"""


class ArtifactTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.control = ControlService(folder.name)
        self.control.register_agent("TWA_BUILD", "coder")
        self.control.register_agent("TWA_QA", "validator")

    def finish(self, task_id, test=PASS):
        self.control.create_task(task_id, "goal", "TWA_BUILD")
        token = self.control.start(task_id)
        self.control.write_file(token, f"workspaces/{task_id}/out.txt", "result")
        self.control.submit(token)
        return self.control.validate(task_id, "TWA_QA", {"acceptance_t.py": test})

    def received(self):
        return self.control.root / "workspaces/B/inputs/A/out.txt"

    def test_completed_output_reaches_the_next_task(self):
        self.finish("A")
        self.control.create_task("B", "goal", "TWA_BUILD", inputs=["A"])
        self.assertEqual(self.received().read_text(), "result")

    def test_file_changed_after_submit_is_not_accepted(self):
        self.assertIs(self.finish("A", TAMPER), Status.READY)

    def test_altered_artifact_is_not_delivered(self):
        self.finish("A")
        (self.control.root / "artifacts/A/out.txt").write_text("swapped")
        with self.assertRaises(ArtifactError):
            self.control.create_task("B", "goal", "TWA_BUILD", inputs=["A"])
        self.assertFalse(self.received().exists())