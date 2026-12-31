"""Deny-by-default permission check. Protected: agents must never edit this."""
import json
from pathlib import Path, PurePosixPath

from packages.contracts import ActionRequest, Decision


class PolicyEngine:
    def __init__(self, rules: dict):
        self._rules = rules

    @classmethod
    def from_file(cls, path):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def check(self, request: ActionRequest) -> Decision:
        path = PurePosixPath(request.resource)
        if (path.is_absolute() or ".." in path.parts
                or "\\" in request.resource or ":" in request.resource):
            return Decision(False, "unsafe path")

        for grant in self._rules.get(request.role, []):
            if grant["action"] != request.action:
                continue
            root = PurePosixPath(grant["under"].format(task_id=request.task_id))
            if path.is_relative_to(root):
                return Decision(True, f"granted under {root}")

        return Decision(False, "no matching grant")
