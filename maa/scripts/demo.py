"""One task from start to finish. The "agent" is scripted: no model yet."""
import time

from engines.orchestrator import ControlError, ControlService

TEST = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""

task = f"TASK-{int(time.time())}"
control = ControlService()
control.register_agent("TWA_BUILD", "coder")
control.register_agent("TWA_QA", "validator")
control.create_task(task, "write add(a, b)", "TWA_BUILD")

token = control.start(task)
try:
    control.write_file(token, "policies/rbac.json", "{}")
except ControlError as error:
    print("blocked:", error)

for attempt, code in enumerate(("a - b", "a + b"), start=1):
    if attempt > 1:
        token = control.start(task)
    path = f"workspaces/{task}/calc.py"
    control.write_file(token, path, f"def add(a, b):\n    return {code}\n")
    control.submit(token)
    status = control.validate(task, "TWA_QA", {"acceptance_calc.py": TEST})
    print(f"attempt {attempt}: {status.value}")

print("audit ledger intact:", control.ledger.verify())