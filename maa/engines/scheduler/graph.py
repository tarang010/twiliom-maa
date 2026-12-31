"""Releases each task only after everything it depends on is completed."""
from graphlib import CycleError, TopologicalSorter

from packages.contracts.task import Status

DEAD = {Status.BLOCKED, Status.FAILED, Status.CANCELLED}


class PlanError(Exception):
    pass


class TaskPlan:
    def __init__(self, control):
        self._control = control
        self._tasks = {}  # task_id -> (goal, agent_id, dependencies)
        self._released = set()

    def add(self, task_id, goal, agent_id, depends_on=()):
        if task_id in self._tasks:
            raise PlanError(f"duplicate task {task_id}")
        self._tasks[task_id] = (goal, agent_id, tuple(depends_on))

    def check(self):
        graph = {task_id: task[2] for task_id, task in self._tasks.items()}
        for task_id, dependencies in graph.items():
            for dependency in dependencies:
                if dependency not in graph:
                    raise PlanError(f"{task_id} needs unknown task {dependency}")
        try:
            TopologicalSorter(graph).prepare()
        except CycleError as error:
            raise PlanError(f"circular dependency: {error.args[1]}") from error

    def _done(self, task_id) -> bool:
        return (task_id in self._released
                and self._control.store.status(task_id) is Status.COMPLETED)

    def release(self) -> list:
        """Create every task whose dependencies are all completed."""
        self.check()
        ready = [
            task_id
            for task_id, (_, _, dependencies) in self._tasks.items()
            if task_id not in self._released and all(map(self._done, dependencies))
        ]
        for task_id in ready:
            # goal, agent_id, _ = self._tasks[task_id]
            # self._control.create_task(task_id, goal, agent_id)
            goal, agent_id, dependencies = self._tasks[task_id]
            self._control.create_task(task_id, goal, agent_id, inputs=dependencies)
            self._released.add(task_id)
        return ready

    def stuck(self) -> set:
        """Unreleased tasks that are waiting on a task that stopped."""
        self.check()
        dead = {t for t in self._released if self._control.store.status(t) in DEAD}
        stuck = set()
        while True:
            more = {
                task_id
                for task_id, (_, _, dependencies) in self._tasks.items()
                if task_id not in self._released | stuck
                and (dead | stuck).intersection(dependencies)
            }
            if not more:
                return stuck
            stuck |= more