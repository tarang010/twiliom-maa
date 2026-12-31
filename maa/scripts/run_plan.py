"""python -m scripts.run_plan examples/calculator/plan.json"""
import sys
import time

from agents.workers.calculator import CalculatorWorker
from agents.workers.docs import DocsWorker
from engines.documentation import write_report
from engines.orchestrator import ControlService
from engines.planner import Planner, execute
from engines.registry import AgentRegistry
from engines.runtime import AgentRuntime

if len(sys.argv) != 2:
    sys.exit("usage: python -m scripts.run_plan <plan.json>")

control = ControlService()
control.register_agent("TWA_QA", "validator")
registry = AgentRegistry(control)
registry.register("TWA_BUILD", "0.1", CalculatorWorker())
registry.register("TWA_DOCS", "0.1", DocsWorker())

plan = Planner(control, registry).load(sys.argv[1])
run_id = f"R{int(time.time())}"
results = execute(plan, AgentRuntime(control, registry), "TWA_QA", run_id)
for task_id, status in results.items():
    print(f"{task_id}: {status}")
print("report:", write_report(control, run_id, results))