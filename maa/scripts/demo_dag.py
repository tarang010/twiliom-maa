"""Four dependent tasks, released in order. Work is simulated."""
import time

from engines.orchestrator import ControlService
from engines.scheduler import TaskPlan

PASS = """import unittest


class Accept(unittest.TestCase):
    def test_output_exists(self):
        open("output.txt").close()
"""

run = int(time.time())
control = ControlService()
control.register_agent("TWA_BUILD", "coder")
control.register_agent("TWA_QA", "validator")

plan = TaskPlan(control)
for name, needs in (("models", []), ("storage", ["models"]),
                    ("docs", ["models"]), ("report", ["storage", "docs"])):
    plan.add(f"{name}-{run}", name, "TWA_BUILD", [f"{n}-{run}" for n in needs])

wave = 1
while ready := plan.release():
    print(f"wave {wave}:", [task.split("-")[0] for task in ready])
    for task in ready:
        inputs = control.root / "workspaces" / task / "inputs"
        received = [file.parent.name.split("-")[0] for file in inputs.glob("*/*")]
        print(f"  {task.split('-')[0]} received from: {sorted(received)}")
        token = control.start(task)
        control.write_file(token, f"workspaces/{task}/output.txt", "done")
        control.submit(token)
        control.validate(task, "TWA_QA", {"acceptance_output.py": PASS})
    wave += 1