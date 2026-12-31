"""Scripted worker: lists the functions found in earlier tasks' Python files."""
import ast

from agents.base import Job, Worker


class DocsWorker(Worker):
    def work(self, job: Job) -> dict:
        names = [
            node.name
            for path, text in sorted(job.inputs.items())
            if path.endswith(".py")
            for node in ast.parse(text).body
            if isinstance(node, ast.FunctionDef)
        ]
        lines = "".join(f"- {name}\n" for name in names)
        return {"README.md": f"# Functions\n\n{lines}"}