"""One tracker at a time. The OS drops the lock if the process dies, so it never goes stale."""

import sys
from pathlib import Path


class InstanceLock:
    def __init__(self, path: Path):
        self.path = path
        self._file = None

    def acquire(self) -> bool:
        handle = open(self.path, "a+")
        try:
            if sys.platform == "win32":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._file = handle
        return True

    def release(self) -> None:
        if self._file:
            self._file.close()  # closing releases the lock
            self._file = None

    def is_held(self) -> bool:
        """True if some process holds the lock right now."""
        if self.acquire():
            self.release()
            return False
        return True
