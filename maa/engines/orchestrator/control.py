"""The single entry point: agents act only through this service."""
import hashlib
import sys
from pathlib import Path

from engines.artifacts import ArtifactError, ArtifactStore
from engines.audit import AuditLedger
from engines.identity import IdentityService
from engines.kernel import PolicyEngine
from engines.kernel.gate import authorize
from engines.sandbox import EmergencyStop, SandboxRunner
from engines.state import TaskStore
from packages.contracts.task import Status

# -B: don't write .pyc files, so changed code is always re-read
ACCEPT = [sys.executable, "-B", "-m", "unittest", "discover", "-p", "acceptance_*.py"]


class ControlError(Exception):
    pass


class ControlService:
    def __init__(self, root=".", policy_file="policies/rbac.json"):
        self.root = Path(root).resolve()
        state = self.root / "local_state"
        state.mkdir(parents=True, exist_ok=True)
        self.reports = state / "reports"
        self.policy = PolicyEngine.from_file(policy_file)
        self.ledger = AuditLedger(state / "audit.db")
        self.store = TaskStore(state / "tasks.db")
        self.stop = EmergencyStop(state / "STOP")
        self.identity = IdentityService()
        self.artifacts = ArtifactStore(state / "artifacts.db", self.root / "artifacts")
        self.runner = SandboxRunner(
            {"accept": ACCEPT},
            self.root / "workspaces",
            self.policy,
            self.ledger,
            self.stop,
        )
        self._owners = {}  # task_id -> agent_id

    def _ensure_running_allowed(self):
        if self.stop.engaged():
            raise ControlError("emergency stop is on")

    def register_agent(self, agent_id, role):
        self.identity.register(agent_id, role)

    def _workspace(self, task_id):
        return self.root / "workspaces" / task_id

    def create_task(self, task_id, goal, agent_id, inputs=()):
        self.store.create(task_id, goal, agent_id)
        self._owners[task_id] = agent_id
        for dependency in inputs:
            self.artifacts.deliver(dependency, self._workspace(task_id))
        for status in (Status.PLANNED, Status.READY):
            self.store.move(task_id, status, "control")

    def start(self, task_id) -> str:
        """Returns the token the agent uses while working on this task."""
        self._ensure_running_allowed()
        token = self.identity.issue(self._owners[task_id], task_id)
        self.store.move(task_id, Status.RUNNING, "control")
        return token

    def write_file(self, token, resource, text):
        self._ensure_running_allowed()
        request = self.identity.request(token, "file.write", resource)
        decision = authorize(self.policy, self.ledger, request)
        if not decision.allowed:
            raise ControlError(f"denied: {decision.reason}")
        if self.store.status(request.task_id) is not Status.RUNNING:
            raise ControlError("task is not running")
        target = (self.root / resource).resolve()
        if not target.is_relative_to(self.root / "workspaces" / request.task_id):
            raise ControlError("denied: path leaves the workspace")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def submit(self, token):
        request = self.identity.request(token, "task.submit", "task")
        self.store.move(request.task_id, Status.VALIDATING, request.agent_id)
        self.identity.revoke(request.agent_id)
        self.artifacts.snapshot(
            request.task_id, request.agent_id, self._workspace(request.task_id)
        )

    def validate(self, task_id, validator_id, tests: dict) -> Status:
        """Run acceptance tests that the worker did not write."""
        self._ensure_running_allowed()
        if self.store.status(task_id) is not Status.VALIDATING:
            raise ControlError("task has not been submitted")
        if validator_id == self._owners[task_id]:
            raise ControlError("an agent cannot validate its own work")

        workspace = self._workspace(task_id)
        workspace.mkdir(parents=True, exist_ok=True)
        for leftover in workspace.glob("acceptance_*.py"):
            leftover.unlink()  # only the validator's tests may run
        for name, text in tests.items():
            (workspace / name).write_text(text, encoding="utf-8")

        result = self.runner.run(validator_id, "validator", task_id, "accept")
        if result.status in ("denied", "stopped"):
            raise ControlError(f"validation {result.status}: {result.output}")

        status, output = result.status, result.output
        if status == "ok":
            try:
                self.artifacts.promote(task_id, workspace)
            except ArtifactError as error:
                status, output = "failed", str(error)

        self.reports.mkdir(exist_ok=True)
        report = self.reports / f"{task_id}.txt"
        report.write_text(f"{status}\n{output}", encoding="utf-8")
        evidence = f"{report.name} sha256:{hashlib.sha256(report.read_bytes()).hexdigest()}"

        to = Status.COMPLETED if status == "ok" else Status.READY
        return self.store.move(task_id, to, validator_id, evidence)