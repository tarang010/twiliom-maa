import unittest

from engines.kernel import PolicyEngine
from packages.contracts import ActionRequest

engine = PolicyEngine.from_file("policies/rbac.json")


def check(resource, action="file.write", role="coder"):
    return engine.check(ActionRequest("TWA_BUILD", role, "TASK-1", action, resource))


class PolicyTest(unittest.TestCase):
    def test_own_workspace_is_allowed(self):
        self.assertTrue(check("workspaces/TASK-1/main.py").allowed)

    def test_everything_else_is_denied(self):
        for resource in (
            "workspaces/TASK-2/main.py",
            "workspaces/TASK-10/main.py",
            "engines/kernel/policy.py",
            "workspaces/TASK-1/../../policies/rbac.json",
            "/etc/passwd",
            "C:/Windows/win.ini",
            "workspaces\\TASK-1\\main.py",
        ):
            with self.subTest(resource=resource):
                self.assertFalse(check(resource).allowed)

    def test_unknown_role_and_action_are_denied(self):
        self.assertFalse(check("workspaces/TASK-1/a", role="ghost").allowed)
        self.assertFalse(check("workspaces/TASK-1/a", action="net.connect").allowed)

    def test_bad_task_id_is_rejected(self):
        with self.assertRaises(ValueError):
            ActionRequest("a", "coder", "../x", "file.read", "workspaces")


if __name__ == "__main__":
    unittest.main()
