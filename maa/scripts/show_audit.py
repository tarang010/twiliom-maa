"""Print the latest entries in the audit ledger."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

if not Path("local_state/audit.db").exists():
    raise SystemExit("no ledger yet: run python -m scripts.demo first")

with closing(sqlite3.connect("local_state/audit.db")) as db:
    rows = db.execute("SELECT id, body FROM events ORDER BY id DESC LIMIT 10")
    for number, body in reversed(rows.fetchall()):
        event = json.loads(body)
        request, decision = event["request"], event["decision"]
        verdict = "ALLOW" if decision["allowed"] else "DENY "
        print(number, verdict, request["agent_id"], request["action"],
              request["resource"])