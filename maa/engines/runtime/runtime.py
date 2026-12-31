"""Drives a worker through a task until it is completed, blocked or failed.

Workers run inside this process, so register only code you trust.
"""
from agents.base import Job
from packages.contracts.task import Status


class AgentRuntime:
    def __init__(self, control, registry):
        self._control = control
        self._registry = registry

    def _inputs(self, task_id) -> dict:
        folder = self._control.root / "workspaces" / task_id / "inputs"
        return {
            file.relative_to(folder).as_posix(): file.read_text(encoding="utf-8")
            for file in folder.rglob("*")
            if file.is_file()
        }

    def run(self, task_id, goal, agent_id, validator_id, tests, inputs=()) -> Status:
        entry = self._registry.active(agent_id)
        control = self._control
        control.create_task(task_id, goal, agent_id, inputs=inputs)
        feedback = ""

        while control.store.status(task_id) is Status.READY:
            self._registry.active(agent_id)  # it may have been paused
            token = control.start(task_id)
            try:
                files = entry.worker.work(Job(goal, self._inputs(task_id), feedback))
                for name, text in files.items():
                    control.write_file(token, f"workspaces/{task_id}/{name}", text)
                control.submit(token)
            except Exception as error:
                control.identity.revoke(agent_id)
                control.store.move(task_id, Status.FAILED, "control", repr(error))
                return Status.FAILED

            if control.validate(task_id, validator_id, tests) is not Status.COMPLETED:
                report = control.reports / f"{task_id}.txt"
                feedback = report.read_text(encoding="utf-8")

        return control.store.status(task_id)