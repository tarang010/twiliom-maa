import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from engines.audit import AuditLedger
from engines.kernel import PolicyEngine
from engines.kernel.gate import authorize
from packages.contracts import ActionRequest


class AuditTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "audit.db"
        self.ledger = AuditLedger(self.db)
        policy = PolicyEngine.from_file("policies/rbac.json")
        for resource in ("engines/kernel/policy.py", "workspaces/TASK-1/a.py"):
            request = ActionRequest("TWA", "coder", "TASK-1", "file.write", resource)
            authorize(policy, self.ledger, request)

    def run_sql(self, sql):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(sql).fetchall()

    def test_both_decisions_are_recorded(self):
        self.assertEqual(self.run_sql("SELECT COUNT(*) FROM events"), [(2,)])
        self.assertTrue(self.ledger.verify())

    def test_editing_a_record_is_detected(self):
        self.run_sql("UPDATE events SET body = replace(body, 'false', 'true')")
        self.assertFalse(self.ledger.verify())

    def test_removing_an_earlier_record_is_detected(self):
        self.run_sql("DELETE FROM events WHERE id = 1")
        self.assertFalse(self.ledger.verify())