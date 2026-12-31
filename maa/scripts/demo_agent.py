"""A registered worker completes a task, using feedback to fix its mistake."""
import time

from agents.workers.calculator import CalculatorWorker
from engines.orchestrator import ControlService
from engines.registry import AgentRegistry
from engines.runtime import AgentRuntime

TEST = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""

control = ControlService()
control.register_agent("TWA_QA", "validator")
registry = AgentRegistry(control)
registry.register("TWA_BUILD", "0.1", CalculatorWorker())

task = f"TASK-{int(time.time())}"
status = AgentRuntime(control, registry).run(
    task, "write add(a, b)", "TWA_BUILD", "TWA_QA", {"acceptance_calc.py": TEST}
)
print("final status:", status.value)