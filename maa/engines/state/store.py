"""Authoritative task state. Only this module changes a task's status."""
import sqlite3
from contextlib import closing

from packages.contracts.task import TRANSITIONS, Status


class StateError(Exception):
    pass


class TaskStore:
    def __init__(self, path):
        self._path = str(path)
        with closing(self._connect()) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS tasks ("
                "id TEXT PRIMARY KEY, goal TEXT NOT NULL, agent TEXT NOT NULL, "
                "status TEXT NOT NULL, retries INTEGER NOT NULL, "
                "retry_limit INTEGER NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS history ("
                "id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, "
                "status TEXT NOT NULL, actor TEXT NOT NULL, evidence TEXT, "
                "time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )

    def _connect(self):
        return sqlite3.connect(self._path, isolation_level=None)

    def _log(self, db, task_id, status, actor, evidence=None):
        db.execute(
            "INSERT INTO history (task_id, status, actor, evidence) VALUES (?, ?, ?, ?)",
            (task_id, status.value, actor, evidence),
        )

    def create(self, task_id, goal, agent, retry_limit=2):
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO tasks VALUES (?, ?, ?, ?, 0, ?)",
                (task_id, goal, agent, Status.CREATED.value, retry_limit),
            )
            self._log(db, task_id, Status.CREATED, "system")
            db.execute("COMMIT")

    def status(self, task_id) -> Status:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        if row is None:
            raise StateError(f"unknown task {task_id}")
        return Status(row[0])

    def move(self, task_id, to: Status, actor, evidence=None) -> Status:
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")  # closing without COMMIT rolls back
            row = db.execute(
                "SELECT status, agent, retries, retry_limit FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                raise StateError(f"unknown task {task_id}")
            current, agent, retries, limit = Status(row[0]), row[1], row[2], row[3]

            if to not in TRANSITIONS[current]:
                raise StateError(f"{current.value} -> {to.value} is not allowed")
            if to is Status.COMPLETED:
                if actor == agent:
                    raise StateError("an agent cannot approve its own work")
                if not evidence:
                    raise StateError("completion needs evidence")

            # Sending work back for revision uses up a retry
            if current is Status.VALIDATING and to is Status.READY:
                if retries >= limit:
                    to = Status.BLOCKED
                else:
                    retries += 1

            db.execute(
                "UPDATE tasks SET status = ?, retries = ? WHERE id = ?",
                (to.value, retries, task_id),
            )
            self._log(db, task_id, to, actor, evidence)
            db.execute("COMMIT")
        return to