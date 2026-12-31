"""Local project tracker: python -m apps.maa_tracker.server

A checklist of build checkpoints with nested sub-items. A checkpoint that has
sub-items is a "group": its own checked state is computed, not stored, and it
becomes checked automatically once every one of its sub-items is checked.
Only leaf items (no children) can be toggled directly.
"""
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("index.html")

# Model families from the Model Lab blueprint (page 08.2). Each one gets its
# own Data Collection sub-checkbox and its own folder under Model_Wise_data/.
MODEL_FAMILIES = [
    ("language_understanding", "Language understanding / instruction model"),
    ("planning_orchestration", "Planning and orchestration policy"),
    ("code_generation", "Code generation model"),
    ("code_analysis", "Code analysis model"),
    ("optimization", "Optimisation model"),
    ("security_analysis", "Security analysis model"),
    ("retrieval_memory", "Retrieval / memory models"),
]


def _leaf(id_, title, done=False):
    return {"id": id_, "title": title, "done": done}


def _group(id_, title, children):
    return {"id": id_, "title": title, "children": children}


def default_tree():
    """Seed checklist. To add or rename items, edit here and delete
    local_state/tracker_state.json so it gets reseeded on next start."""
    return [
        _group("secure_seed", "Secure seed", [
            _leaf("kernel_policy", "Kernel & policy engine", True),
            _leaf("identity_rbac", "Identity & RBAC", True),
            _leaf("audit_ledger", "Audit ledger", True),
            _leaf("sandbox_estop", "Sandbox & emergency stop", True),
        ]),
        _group("control_plane", "Control plane", [
            _leaf("agent_registry", "Agent registry & lifecycle", True),
            _leaf("task_dag", "Task & DAG engine", True),
            _leaf("communication", "Communication engine", False),
            _leaf("state_recovery", "State & recovery (crash / rollback)", False),
            _leaf("approval_engine", "Approval & human control engine", False),
        ]),
        _group("deterministic_engineering", "Deterministic engineering", [
            _leaf("file_ledger", "Artifact & file ledger", True),
            _leaf("tool_runner", "Sandboxed tool runner", True),
            _leaf("language_toolchains", "Language toolchains", False),
            _leaf("static_checks", "Static analysis / code review engine", False),
            _leaf("documentation_engine", "Documentation engine", False),
        ]),
        _group("data_collection", "Data collection", [
            _leaf(f"data_{fam_id}", f"{label} \u2014 training data", False)
            for fam_id, label in MODEL_FAMILIES
        ]),
        _group("data_validation", "Data validation", [
            _leaf("provenance", "Provenance & licence recorded", False),
            _leaf("dedup_review", "Deduplication & safety review", False),
            _leaf("split", "Train / validation / test / red-team split", False),
            _leaf("leakage_check", "Leakage check between splits", False),
        ]),
        _group("model_making", "Model making (training)", [
            _leaf("random_init", "Random weight initialisation (no pretrained)", False),
            _leaf("pretraining", "Self-supervised pretraining", False),
            _leaf("supervised_training", "Task-specific supervised training", False),
            _leaf("rl_experiments", "Preference / ranking / RL experiments", False),
        ]),
        _group("model_evaluation", "Model evaluation", [
            _leaf("independent_eval", "Independent evaluation", False),
            _leaf("red_team", "Security red-team", False),
            _leaf("registry_promotion", "Signed model registry promotion", False),
        ]),
        _group("autonomous_coding", "Autonomous coding", [
            _leaf("dsa_reasoning", "DSA reasoning curriculum", False),
            _leaf("language_packs", "Language packs", False),
            _leaf("code_gen_model", "Code generation model wired in", False),
            _leaf("code_review_model", "Code review / static analysis model", False),
        ]),
        _group("domain_packs", "Domain packs", [
            _leaf("game_dev_pack", "Game development domain pack", False),
        ]),
    ]


class TrackerState:
    def __init__(self, root="."):
        self.root = Path(root).resolve()
        self.path = self.root / "local_state" / "tracker_state.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data_root = self.root / "Model_Wise_data"
        if self.path.exists():
            self.tree = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.tree = default_tree()
            self._save()

    def _save(self):
        self.path.write_text(json.dumps(self.tree, indent=2), encoding="utf-8")

    def _find(self, nodes, id_):
        for node in nodes:
            if node["id"] == id_:
                return node
            if "children" in node:
                found = self._find(node["children"], id_)
                if found is not None:
                    return found
        return None

    def toggle(self, id_):
        node = self._find(self.tree, id_)
        if node is None:
            raise ValueError(f"unknown checklist item {id_!r}")
        if "children" in node:
            raise ValueError(f"{id_!r} is a group; check its sub-items instead")
        node["done"] = not node["done"]
        self._save()

    @staticmethod
    def _annotate(node):
        if "children" in node:
            children = [TrackerState._annotate(c) for c in node["children"]]
            done = bool(children) and all(c["effective_done"] for c in children)
            return {**node, "children": children, "effective_done": done}
        return {**node, "effective_done": node["done"]}

    @staticmethod
    def _counts(nodes):
        total = done = 0
        stack = list(nodes)
        while stack:
            node = stack.pop()
            if "children" in node:
                stack.extend(node["children"])
            else:
                total += 1
                done += 1 if node["effective_done"] else 0
        return {"total": total, "done": done}

    def _data_file_counts(self):
        counts = {}
        for fam_id, _ in MODEL_FAMILIES:
            folder = self.data_root / fam_id
            if folder.is_dir():
                counts[fam_id] = sum(1 for f in folder.iterdir() if f.is_file()
                                      and f.name != ".gitkeep")
            else:
                counts[fam_id] = 0
        return counts

    def ensure_data_folders(self):
        """Creates Model_Wise_data/<family>/ for every model family."""
        for fam_id, _ in MODEL_FAMILIES:
            folder = self.data_root / fam_id
            folder.mkdir(parents=True, exist_ok=True)
            keep = folder / ".gitkeep"
            if not keep.exists():
                keep.write_text("", encoding="utf-8")

    def view(self):
        annotated = [self._annotate(n) for n in self.tree]
        return {
            "tree": annotated,
            "counts": self._counts(annotated),
            "data_files": self._data_file_counts(),
        }


def make_server(tracker, token, port=8788):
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
                self.send(200, tracker.view())
            else:
                self.send(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return self.send(403, {"error": "not allowed"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 10_000:
                    raise ValueError("request is too large")
                data = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/api/toggle":
                    tracker.toggle(data["id"])
                else:
                    return self.send(404, {"error": "not found"})
                self.send(200, tracker.view())
            except Exception as error:
                self.send(400, {"error": str(error)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    tracker = TrackerState()
    tracker.ensure_data_folders()
    token = secrets.token_urlsafe(24)
    server = make_server(tracker, token)
    url = f"http://127.0.0.1:8788/#{token}"
    print("MAA tracker:", url, "(Ctrl+C to quit)")
    print("Model-wise data folders ready under:", tracker.data_root)
    webbrowser.open(url)
    server.serve_forever()
