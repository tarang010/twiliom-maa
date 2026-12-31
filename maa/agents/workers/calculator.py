"""A scripted stand-in for a model: wrong first, then corrected."""
from agents.base import Job, Worker


class CalculatorWorker(Worker):
    def work(self, job: Job) -> dict:
        operator = "+" if job.feedback else "-"
        return {"calc.py": f"def add(a, b):\n    return a {operator} b\n"}