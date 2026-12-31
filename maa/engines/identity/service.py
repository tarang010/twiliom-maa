"""Who is calling? Agents prove it with a short-lived, task-scoped token.

Tokens live only in memory, so a restart revokes all of them.
register() and issue() are for trusted code and are never given to agents.
"""
import hashlib
import secrets
import time

from packages.contracts import ActionRequest


class IdentityError(Exception):
    pass


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class IdentityService:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._roles = {}   # agent_id -> role
        self._tokens = {}  # token fingerprint -> (agent_id, task_id, expires)

    def register(self, agent_id, role):
        if agent_id in self._roles:
            raise IdentityError("agent is already registered")
        self._roles[agent_id] = role

    def issue(self, agent_id, task_id, ttl=300) -> str:
        if agent_id not in self._roles:
            raise IdentityError("unknown agent")
        token = secrets.token_urlsafe(32)
        self._tokens[_fingerprint(token)] = (agent_id, task_id, self._clock() + ttl)
        return token

    def request(self, token, action, resource) -> ActionRequest:
        """Build a request whose identity comes from the token, not the caller."""
        entry = self._tokens.get(_fingerprint(token))
        if entry is None or self._clock() >= entry[2]:
            raise IdentityError("invalid or expired token")
        agent_id, task_id, _ = entry
        return ActionRequest(agent_id, self._roles[agent_id], task_id, action, resource)

    def revoke(self, agent_id):
        self._tokens = {k: v for k, v in self._tokens.items() if v[0] != agent_id}

    def revoke_all(self):
        self._tokens.clear()