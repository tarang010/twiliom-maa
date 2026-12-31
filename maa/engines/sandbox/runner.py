"""Runs approved tools inside a task workspace, on Windows and Linux.

This limits how a tool is started. It is NOT full isolation: the tool can
still reach other files and the network.
"""
import os
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from engines.kernel.gate import authorize
from packages.contracts import ActionRequest

WINDOWS = os.name == "nt"
OUTPUT_LIMIT = 20_000  # bytes kept from the end of the output


@dataclass(frozen=True)
class RunResult:
    status: str  # ok, failed, timeout, stopped or denied
    output: str = ""


def _kill_tree(process):
    if WINDOWS:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # already gone
    process.wait()


class SandboxRunner:
    def __init__(self, tools, workspaces, policy, ledger, stop):
        self._tools = tools  # name -> fixed command; agents cannot add arguments
        self._workspaces = Path(workspaces)
        self._policy = policy
        self._ledger = ledger
        self._stop = stop

    def run(self, agent_id, role, task_id, tool, timeout=60) -> RunResult:
        request = ActionRequest(agent_id, role, task_id, "tool.run", tool)
        if self._stop.engaged():
            return RunResult("stopped", "emergency stop is on")
        decision = authorize(self._policy, self._ledger, request)
        if not decision.allowed or tool not in self._tools:
            return RunResult("denied", decision.reason)

        workspace = self._workspaces / task_id
        workspace.mkdir(parents=True, exist_ok=True)

        # Pass almost nothing from our environment, so secrets don't leak
        env = {k: os.environ[k] for k in ("SYSTEMROOT",) if k in os.environ}
        env.update({k: str(workspace.resolve()) for k in ("TEMP", "TMP", "TMPDIR")})

        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(
                self._tools[tool],
                cwd=workspace,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=not WINDOWS,
            )
            deadline = time.monotonic() + timeout
            status = None
            try:
                while process.poll() is None:
                    if self._stop.engaged():
                        status = "stopped"
                    elif time.monotonic() > deadline:
                        status = "timeout"
                    if status:
                        break
                    time.sleep(0.05)
            finally:
                _kill_tree(process)  # also cleans up after Ctrl+C

            log.seek(max(0, log.seek(0, os.SEEK_END) - OUTPUT_LIMIT))
            output = log.read().decode("utf-8", errors="replace")

        if status is None:
            status = "ok" if process.returncode == 0 else "failed"
        return RunResult(status, output)