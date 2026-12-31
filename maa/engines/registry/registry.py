"""Which agents exist, which version they are, and whether they may work."""
from dataclasses import dataclass


class RegistryError(Exception):
    pass


@dataclass
class AgentEntry:
    agent_id: str
    version: str
    worker: object
    paused: bool = False


class AgentRegistry:
    def __init__(self, control):
        self._control = control
        self._agents = {}

    def register(self, agent_id, version, worker):
        """Add a worker. Every registered worker gets the coder role."""
        if agent_id in self._agents:
            raise RegistryError(f"{agent_id} is already registered")
        self._control.register_agent(agent_id, "coder")
        self._agents[agent_id] = AgentEntry(agent_id, version, worker)

    def _entry(self, agent_id) -> AgentEntry:
        if agent_id not in self._agents:
            raise RegistryError(f"unknown agent {agent_id}")
        return self._agents[agent_id]

    def active(self, agent_id) -> AgentEntry:
        entry = self._entry(agent_id)
        if entry.paused:
            raise RegistryError(f"{agent_id} is paused")
        return entry

    def pause(self, agent_id):
        self._entry(agent_id).paused = True
        self._control.identity.revoke(agent_id)

    def resume(self, agent_id):
        self._entry(agent_id).paused = False