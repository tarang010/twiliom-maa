import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from apps.maa_tracker.server import MODEL_FAMILIES, TrackerState, make_server


class TrackerStateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.tracker = TrackerState(self.root)

    def data_group(self, view):
        return next(n for n in view["tree"] if n["id"] == "data_collection")

    def test_data_collection_completes_once_every_model_family_is_checked(self):
        for fam_id, _ in MODEL_FAMILIES:
            self.tracker.toggle(f"data_{fam_id}")
        self.assertTrue(self.data_group(self.tracker.view())["effective_done"])

    def test_one_unchecked_item_keeps_the_group_incomplete(self):
        for fam_id, _ in MODEL_FAMILIES[:-1]:
            self.tracker.toggle(f"data_{fam_id}")
        self.assertFalse(self.data_group(self.tracker.view())["effective_done"])

    def test_a_group_cannot_be_toggled_directly(self):
        with self.assertRaises(ValueError):
            self.tracker.toggle("data_collection")

    def test_unknown_item_is_refused(self):
        with self.assertRaises(ValueError):
            self.tracker.toggle("not_a_real_item")

    def test_state_persists_across_instances(self):
        self.tracker.toggle("data_language_understanding")
        reloaded = TrackerState(self.root)
        leaf = next(
            c for n in reloaded.view()["tree"] if n["id"] == "data_collection"
            for c in n["children"] if c["id"] == "data_language_understanding"
        )
        self.assertTrue(leaf["effective_done"])

    def test_ensure_data_folders_creates_one_per_model_family(self):
        self.tracker.ensure_data_folders()
        for fam_id, _ in MODEL_FAMILIES:
            self.assertTrue((self.root / "Model_Wise_data" / fam_id).is_dir())

    def test_already_built_secure_seed_items_start_checked(self):
        group = next(n for n in self.tracker.view()["tree"] if n["id"] == "secure_seed")
        self.assertTrue(group["effective_done"])

    def test_data_file_hint_counts_real_files_but_ignores_gitkeep(self):
        self.tracker.ensure_data_folders()
        folder = self.root / "Model_Wise_data" / "code_generation"
        (folder / "sample.jsonl").write_text("{}", encoding="utf-8")
        self.assertEqual(self.tracker.view()["data_files"]["code_generation"], 1)


class TrackerServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        tracker = TrackerState(folder.name)
        server = make_server(tracker, "secret", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def opener(self):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get_state(self, token="secret"):
        request = urllib.request.Request(self.base + "/api/state",
                                          headers={"X-MAA-Token": token})
        with self.opener().open(request, timeout=10) as response:
            return response.status, json.loads(response.read())

    def post(self, path, body):
        data = json.dumps(body).encode()
        request = urllib.request.Request(
            self.base + path, data=data,
            headers={"X-MAA-Token": "secret", "Content-Type": "application/json"},
        )
        try:
            with self.opener().open(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            body = json.loads(error.read())
            error.close()
            return error.code, body

    def test_token_gives_access(self):
        status, _ = self.get_state()
        self.assertEqual(status, 200)

    def test_missing_token_is_refused(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get_state(token="")
        caught.exception.close()
        self.assertEqual(caught.exception.code, 403)

    def test_toggle_endpoint_updates_state(self):
        status, body = self.post("/api/toggle", {"id": "data_code_generation"})
        self.assertEqual(status, 200)
        leaf = next(
            c for n in body["tree"] if n["id"] == "data_collection"
            for c in n["children"] if c["id"] == "data_code_generation"
        )
        self.assertTrue(leaf["effective_done"])

    def test_toggling_a_group_is_rejected(self):
        status, body = self.post("/api/toggle", {"id": "data_collection"})
        self.assertEqual(status, 400)
        self.assertIn("error", body)
