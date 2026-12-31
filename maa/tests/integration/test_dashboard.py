import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from apps.maa_dashboard.server import Dashboard, make_server


class DashboardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        server = make_server(Dashboard(folder.name), "secret", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        self.url = self.base + "/api/state"

    def opener(self):
        # ignore any system proxy for local requests
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get(self, **headers):
        request = urllib.request.Request(self.url, headers=headers)
        with self.opener().open(request, timeout=10) as response:
            return response.status

    def post(self, path, body):
        data = json.dumps(body).encode()
        request = urllib.request.Request(
            self.base + path, data=data,
            headers={"X-MAA-Token": "secret", "Content-Type": "application/json"},
        )
        with self.opener().open(request, timeout=10) as response:
            return response.status, json.loads(response.read())

    def state(self):
        request = urllib.request.Request(self.url, headers={"X-MAA-Token": "secret"})
        with self.opener().open(request, timeout=10) as response:
            return json.loads(response.read())

    def test_token_gives_access(self):
        self.assertEqual(self.get(**{"X-MAA-Token": "secret"}), 200)

    def test_missing_token_or_foreign_host_is_refused(self):
        for headers in ({}, {"X-MAA-Token": "secret", "Host": "evil.example"}):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(**headers)
            caught.exception.close()
            self.assertEqual(caught.exception.code, 403)

    def test_quickstart_runs_a_plan_from_just_an_idea(self):
        status, body = self.post("/api/quickstart", {"idea": "a small calculator"})
        self.assertEqual((status, body), (200, {"ok": True}))

        deadline = time.monotonic() + 30
        state = self.state()
        while state["busy"] and time.monotonic() < deadline:
            time.sleep(0.2)
            state = self.state()

        self.assertFalse(state["busy"])
        self.assertIn("COMPLETED", state["report"])
        self.assertIn("idea received", state["log"])