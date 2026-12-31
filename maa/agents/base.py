"""What every worker agent looks like."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Job:
    goal: str
    inputs: dict        # "task_id/path" -> text from earlier tasks
    feedback: str = ""  # test report from the previous failed attempt


class Worker:
    def work(self, job: Job) -> dict:
        """Return {filename: text}. A worker never touches the disk itself."""
        raise NotImplementedError