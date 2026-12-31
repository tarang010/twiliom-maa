"""Append-only, hash-chained record of every permission decision."""
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone

GENESIS = "0" * 64


def _digest(previous: str, body: str) -> str:
    return hashlib.sha256((previous + body).encode("utf-8")).hexdigest()


class AuditLedger:
    def __init__(self, path):
        self._path = str(path)
        with closing(self._connect()) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                "id INTEGER PRIMARY KEY, body TEXT NOT NULL, "
                "previous TEXT NOT NULL, hash TEXT NOT NULL)"
            )

    def _connect(self):
        return sqlite3.connect(self._path, isolation_level=None)

    def record(self, request, decision) -> None:
        body = json.dumps(
            {
                "time": datetime.now(timezone.utc).isoformat(),
                "request": asdict(request),
                "decision": asdict(decision),
            },
            sort_keys=True,
        )
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")  # one writer at a time
            row = db.execute(
                "SELECT hash FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            previous = row[0] if row else GENESIS
            db.execute(
                "INSERT INTO events (body, previous, hash) VALUES (?, ?, ?)",
                (body, previous, _digest(previous, body)),
            )
            db.execute("COMMIT")

    def verify(self) -> bool:
        expected = GENESIS
        with closing(self._connect()) as db:
            rows = db.execute("SELECT body, previous, hash FROM events ORDER BY id")
            for body, previous, stored in rows:
                if previous != expected or stored != _digest(previous, body):
                    return False
                expected = stored
        return True