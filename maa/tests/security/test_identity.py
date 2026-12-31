import unittest

from engines.identity import IdentityError, IdentityService


class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.identity = IdentityService(clock=lambda: self.now)
        self.identity.register("TWA_BUILD", "coder")
        self.token = self.identity.issue("TWA_BUILD", "TASK-1", ttl=60)

    def ask(self, token):
        return self.identity.request(token, "file.read", "workspaces/TASK-1/a.py")

    def refused(self, token):
        with self.assertRaises(IdentityError):
            self.ask(token)

    def test_identity_comes_from_the_token(self):
        request = self.ask(self.token)
        self.assertEqual(
            (request.agent_id, request.role, request.task_id),
            ("TWA_BUILD", "coder", "TASK-1"),
        )

    def test_forged_token_is_refused(self):
        self.refused("made-up-token")

    def test_expired_token_is_refused(self):
        self.now = 60
        self.refused(self.token)

    def test_revoked_token_is_refused(self):
        self.identity.revoke("TWA_BUILD")
        self.refused(self.token)

    def test_role_cannot_be_changed_by_registering_again(self):
        with self.assertRaises(IdentityError):
            self.identity.register("TWA_BUILD", "auditor")

    def test_unregistered_agent_gets_no_token(self):
        with self.assertRaises(IdentityError):
            self.identity.issue("GHOST", "TASK-1")