"""Command line switch: python -m engines.sandbox on|off"""
import sys

from .stop import EmergencyStop

command = sys.argv[1:]
if command == ["on"]:
    EmergencyStop().engage()
elif command == ["off"]:
    EmergencyStop().clear()
else:
    sys.exit("usage: python -m engines.sandbox on|off")
print("emergency stop:", command[0])