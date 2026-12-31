"""Turns a requirement file into a checked plan, then runs it in order."""
import json
import re
import time
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path

from engines.scheduler import PlanError, TaskPlan
from packages.contracts.task import Status

FIELDS = {"id", "goal", "agent", "depends_on", "acceptance"}
TASK_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
TEST_NAME = re.compile(r"acceptance_[A-Za-z0-9_]+\.py")


@dataclass(frozen=True)
class PlannedTask:
    id: str
    goal: str
    agent: str
    depends_on: tuple
    tests: dict  # filename -> source


@dataclass(frozen=True)
class Plan:
    tasks: dict  # id -> PlannedTask, in file order


class Planner:
    def __init__(self, control, registry):
        self._control = control
        self._registry = registry

    def load(self, path) -> Plan:
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data.get("tasks"):
            raise PlanError("the plan has no tasks")

        check = TaskPlan(self._control)
        tasks = {}
        for item in data["tasks"]:
            if set(item) != FIELDS:
                raise PlanError(f"each task needs exactly: {sorted(FIELDS)}")
            if not TASK_ID.fullmatch(item["id"]):
                raise PlanError(f"invalid task id {item['id']!r}")
            self._registry.active(item["agent"])  # unknown or paused agents fail here
            if not item["acceptance"]:
                raise PlanError(f"{item['id']} has no acceptance test")

            tests = {}
            for name in item["acceptance"]:
                if not TEST_NAME.fullmatch(name):
                    raise PlanError(f"invalid test file name {name!r}")
                file = path.parent / name
                if not file.is_file():
                    raise PlanError(f"missing test file {name}")
                tests[name] = file.read_text(encoding="utf-8")

            check.add(item["id"], item["goal"], item["agent"], item["depends_on"])
            tasks[item["id"]] = PlannedTask(
                item["id"], item["goal"], item["agent"],
                tuple(item["depends_on"]), tests,
            )
        check.check()  # unknown and circular dependencies
        return Plan(tasks)


def execute(plan, runtime, validator_id, run_id=None, on_task=None) -> dict:
    """Run tasks in dependency order. Returns {task id: final status}.

    on_task, if given, is called as on_task(task_id, "started") before a task
    runs and on_task(task_id, status) once it finishes or is skipped. It exists
    so a caller (e.g. the dashboard) can show live progress; it must not raise.
    """
    run_id = run_id or f"R{int(time.time())}"
    graph = {task.id: task.depends_on for task in plan.tasks.values()}
    results = {}
    for task_id in TopologicalSorter(graph).static_order():
        task = plan.tasks[task_id]
        if any(results[d] != Status.COMPLETED.value for d in task.depends_on):
            results[task_id] = "SKIPPED"
            if on_task:
                on_task(task_id, "SKIPPED")
            continue
        if on_task:
            on_task(task_id, "started")
        status = runtime.run(
            f"{run_id}-{task_id}", task.goal, task.agent, validator_id, task.tests,
            inputs=[f"{run_id}-{d}" for d in task.depends_on],
        )
        results[task_id] = status.value
        if on_task:
            on_task(task_id, status.value)
    return results