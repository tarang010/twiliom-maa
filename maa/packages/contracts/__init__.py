"""Shared contracts: the only shapes engines use to talk to each other."""
import re
from dataclasses import dataclass

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


@dataclass(frozen=True)
class ActionRequest:
    agent_id: str
    role: str
    task_id: str
    action: str    # for example "file.write"
    resource: str  # relative path using forward slashes

    def __post_init__(self):
        for name in ("agent_id", "role", "task_id"):
            if not _ID.fullmatch(getattr(self, name)):
                raise ValueError(f"invalid {name}")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
