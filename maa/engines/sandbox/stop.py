"""Emergency stop: while the stop file exists, nothing may run."""
from pathlib import Path


class EmergencyStop:
    def __init__(self, path="local_state/STOP"):
        self._path = Path(path)

    def engage(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.touch()

    def clear(self):
        self._path.unlink(missing_ok=True)

    def engaged(self) -> bool:
        return self._path.exists()