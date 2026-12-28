"""Entry point inside the short-lived x86_64 Linux process."""

import json
import os
from pathlib import Path
import platform
import sys


def ask(kind, count=0):
    print("@input " + json.dumps([kind, count]), flush=True)
    line = sys.stdin.buffer.readline(65536)
    if not line.endswith(b"\n"):
        raise EOFError
    value = json.loads(line)
    if kind == "pick":
        if type(value) is not int or not 0 <= value < count:
            raise ValueError
        return value
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError
    return tuple(v.encode("utf-8") for v in value)


def main():
    if (not sys.flags.isolated or sys.platform != "linux" or platform.machine() != "x86_64"
            or sys.version_info[:2] != (3, 13) or len(sys.argv) < 3):
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    role = sys.argv.pop(1)
    if role == "api":
        from live.api_worker import main as start
    elif role == "bars":
        from bars.worker import main as start
    elif role == "reconcile":
        from reconcile.worker import main as start
    elif role == "cli":
        from maclab.worker import main as start
        return start(prompt=ask)
    else:
        return 2
    return start()


if __name__ == "__main__":
    code = 2
    try:
        code = main()
    except KeyboardInterrupt:
        code = 130
    except Exception:
        code = 2
    # Each main() has already left its SDK context managers and closed all handles.
    # Avoid a second global teardown by the Linux interpreter and C++ DSOs under translation.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code if type(code) is int else 2)
