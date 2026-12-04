"""Run the tracker in the background."""

import subprocess
import sys
import time

from . import paths
from .lock import InstanceLock

STARTED = "clickdust is recording"


def is_running() -> bool:
    return InstanceLock(paths.lock_file()).is_held()


def start(trail: bool = True, keys: bool = True, sessions: bool = True) -> int:
    if is_running():
        print("clickdust is already running.")
        return 0
    command = [sys.executable, "-m", "clickdust", "run"]
    command += ([] if trail else ["--no-trail"]) + ([] if keys else ["--no-keys"])
    command += [] if sessions else ["--no-claude"]
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True  # survives closing the terminal
    log = paths.log_file()
    with open(log, "w") as out:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=out, **options)

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and process.poll() is None:
        if STARTED in log.read_text(errors="replace"):
            for line in log.read_text(errors="replace").splitlines():
                if line.startswith("Note:"):
                    print(line)
            print(f"Recording in the background (pid {process.pid}). Stop with: clickdust stop")
            return 0
        time.sleep(0.2)
    print(f"The tracker did not start. Log ({log}):\n{log.read_text(errors='replace')}", file=sys.stderr)
    return 1


def stop() -> int:
    if not is_running():
        print("clickdust is not running.")
        return 0
    paths.stop_file().touch()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not is_running():
            print("Stopped.")
            return 0
        time.sleep(0.2)
    print(f"The tracker did not stop in time. See {paths.log_file()}", file=sys.stderr)
    return 1
