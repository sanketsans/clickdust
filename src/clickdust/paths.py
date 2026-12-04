"""Where clickdust keeps its files. Set CLICKDUST_HOME to override."""

import os
import sys
from pathlib import Path


def home() -> Path:
    override = os.environ.get("CLICKDUST_HOME")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "clickdust"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "clickdust"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "clickdust"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    return base


def db() -> Path:
    return home() / "events.db"


def lock_file() -> Path:
    return home() / "tracker.lock"


def stop_file() -> Path:
    return home() / "tracker.stop"


def log_file() -> Path:
    return home() / "tracker.log"
