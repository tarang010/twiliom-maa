"""Local dashboard: python -m apps.maa_dashboard.server"""
import json
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agents.workers.calculator import CalculatorWorker
from agents.workers.docs import DocsWorker
from engines.documentation import write_report
from engines.orchestrator import ControlService
from engines.planner import Planner, execute
from engines.planner.planner import TASK_ID
from engines.registry import AgentRegistry
from engines.runtime import AgentRuntime

PAGE = Path(__file__).with_name("index.html")
LOG_LIMIT = 200  # lines kept for the live progress panel

# The only goal TWA_BUILD and TWA_DOCS actually know how to do right now.
# "Quick start" runs this fixed plan so the user only has to type an idea;
# it does not read or understand the idea text, because there is no model
# yet to turn free text into a task graph (see README "Known limits").
QUICKSTART_TEST_ADD = """import unittest
from calc import add


class Accept(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
"""
QUICKSTART_TEST_DOCS = """import unittest
from pathlib import Path


class Accept(unittest.TestCase):
    def test_docs(self):
        self.assertIn("- add", Path("README.md").read_text())
"""


class Dashboard:
    def __init__(self, root="."):
        self.root = Path(root).resolve()
        self.policy = Path("policies/rbac.json").resolve()
        self.busy = threading.Lock()  # one run or test session at a time
        self.message = "idle"
        self.log = []
        self.control = ControlService(self.root, self.policy)

    def _note(self, text):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log.append(f"[{stamp}] {text}")
        del self.log[:-LOG_LIMIT]

    def _background(self, label, job):
        if not self.busy.acquire(blocking=False):
            raise ValueError("something is already running")
        self.message = f"{label}..."
        self._note(f"{label} started")

        def work():
            try:
                self.message = job()
                self._note(self.message)
            except Exception as error:
                self.message = f"{label} failed: {error}"
                self._note(self.message)
            finally:
                self.busy.release()

        threading.Thread(target=work, daemon=True).start()

    def _run(self, items, label):
        control = ControlService(self.root, self.policy)
        control.register_agent("TWA_QA", "validator")
        registry = AgentRegistry(control)
        registry.register("TWA_BUILD", "0.1", CalculatorWorker())
        registry.register("TWA_DOCS", "0.1", DocsWorker())

        run_id = f"R{int(time.time() * 1000)}"
        folder = self.root / "user_plans" / run_id
        folder.mkdir(parents=True)
        tasks = []
        for task in items:
            if not TASK_ID.fullmatch(task["id"]):
                raise ValueError("task id: letters, digits, _ or - only")
            test = f"acceptance_{task['id'].replace('-', '_')}.py"
            (folder / test).write_text(task["test"], encoding="utf-8")
            tasks.append({"id": task["id"], "goal": task["goal"],
                          "agent": task["agent"], "depends_on": task["depends_on"],
                          "acceptance": [test]})
        plan_file = folder / "plan.json"
        plan_file.write_text(json.dumps({"tasks": tasks}, indent=2), encoding="utf-8")
        plan = Planner(control, registry).load(plan_file)  # refuses bad plans now

        def on_task(task_id, status):
            if status == "started":
                self._note(f"task '{task_id}': started")
            else:
                self._note(f"task '{task_id}': {status}")

        def job():
            results = execute(plan, AgentRuntime(control, registry), "TWA_QA",
                               run_id, on_task=on_task)
            write_report(control, run_id, results)
            return ", ".join(f"{k}: {v}" for k, v in results.items())

        self._background(label, job)

    def run_plan(self, tasks):
        self._run(tasks, "run")

    def quickstart(self, idea):
        """One text box, no manual tasks or tests: runs the fixed demo plan.

        This does NOT read the idea for planning purposes yet (no model is
        trained). It only records what the user asked for in the log and
        report, then runs the one plan the scripted workers can execute.
        """
        idea = (idea or "").strip()[:500]
        self._note(f"idea received: {idea!r}" if idea else "idea received (empty)")
        self._run(
            [
                {"id": "add", "goal": "write add(a, b)", "agent": "TWA_BUILD",
                 "depends_on": [], "test": QUICKSTART_TEST_ADD},
                {"id": "docs", "goal": "document the functions", "agent": "TWA_DOCS",
                 "depends_on": ["add"], "test": QUICKSTART_TEST_DOCS},
            ],
            "quick start",
        )

    def run_tests(self):
        def job():
            done = subprocess.run(
                [sys.executable, "-m", "unittest", "discover",
                 "-s", "tests", "-t", ".", "-v"],
                capture_output=True, text=True, timeout=600,
            )
            return done.stderr[-8000:]

        self._background("tests", job)

    def stop(self, on):
        if on:
            self.control.stop.engage()
        else:
            self.control.stop.clear()

    def state(self):
        reports = sorted(self.control.reports.glob("*.md"), reverse=True)
        return {
            "message": self.message,
            "busy": self.busy.locked(),
            "stopped": self.control.stop.engaged(),
            "report": reports[0].read_text(encoding="utf-8") if reports else "",
            "intact": self.control.ledger.verify(),
            "log": "\n".join(self.log),
        }


def make_server(dashboard, token, port=8787):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            # Host check blocks DNS rebinding; the token blocks other websites
            port = self.server.server_address[1]
            local = self.headers.get("Host") in (f"127.0.0.1:{port}",
                                                 f"localhost:{port}")
            given = self.headers.get("X-MAA-Token", "")
            return local and secrets.compare_digest(given.encode(), token.encode())

        def do_GET(self):
            if self.path == "/":
                self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif not self.allowed():
                self.send(403, {"error": "not allowed"})
            elif self.path == "/api/state":
                self.send(200, dashboard.state())
            else:
                self.send(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return self.send(403, {"error": "not allowed"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 200_000:
                    raise ValueError("request is too large")
                data = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/api/run":
                    dashboard.run_plan(data["tasks"])
                elif self.path == "/api/quickstart":
                    dashboard.quickstart(data.get("idea", ""))
                elif self.path == "/api/tests":
                    dashboard.run_tests()
                elif self.path == "/api/stop":
                    dashboard.stop(bool(data["on"]))
                else:
                    return self.send(404, {"error": "not found"})
                self.send(200, {"ok": True})
            except Exception as error:
                self.send(400, {"error": str(error)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    token = secrets.token_urlsafe(24)
    server = make_server(Dashboard(), token)
    url = f"http://127.0.0.1:8787/#{token}"
    print("MAA dashboard:", url, "(Ctrl+C to quit)")
    webbrowser.open(url)
    server.serve_forever()