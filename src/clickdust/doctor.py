"""Check the things that usually stop a mouse tracker from seeing anything."""

import os
import re
import subprocess
import sys

from . import claude, daemon, paths, screens


PERMISSION_HINT = (
    "System Settings > Privacy & Security > Input Monitoring: enable your terminal app, "
    "then quit and reopen it. `clickdust doctor --request` shows the prompt."
)


def permission_missing() -> bool:
    """True only when macOS says this app may not watch input."""
    if sys.platform != "darwin":
        return False
    try:
        import Quartz

        return not Quartz.CGPreflightListenEventAccess()
    except Exception:
        return False


def request_permission() -> bool:
    """Show macOS's own Input Monitoring prompt. True if access is already granted."""
    if sys.platform != "darwin":
        return True
    try:
        import Quartz

        return bool(Quartz.CGRequestListenEventAccess())
    except Exception:
        return False


ASK_NOTE = (
    "clickdust needs your OK to count key presses and pointer movement (it never reads what you type).\n"
    "A macOS prompt should be open now: click Allow, or enable your terminal app in\n"
    "System Settings > Privacy & Security > Input Monitoring. Then quit and reopen the terminal and run:\n"
    "  clickdust stop && clickdust start\n"
    "Until then only your Claude Code sessions are recorded."
)


def secure_input_holder():
    """The app that has switched on macOS Secure Input (which hides all key presses), or None."""
    if sys.platform != "darwin":
        return None
    try:
        listing = subprocess.run(
            ["ioreg", "-l", "-w", "0"], capture_output=True, text=True, errors="replace", timeout=15
        ).stdout  # the registry holds raw bytes that are not valid UTF-8
        found = re.search(r'"kCGSSessionSecureInputPID"\s*=\s*(\d+)', listing)
        if not found:
            return None
        name = subprocess.run(["ps", "-o", "comm=", "-p", found.group(1)], capture_output=True, text=True, timeout=5)
        return f"{name.stdout.strip() or 'an unknown app'} (pid {found.group(1)})"
    except (OSError, subprocess.SubprocessError):
        return None


def run(request: bool = False) -> int:
    ok = True

    def report(passed, label, hint=""):
        nonlocal ok
        ok = ok and passed
        print(f"  {'ok  ' if passed else 'FAIL'}  {label}")
        if not passed and hint:
            print(f"        {hint}")

    print(f"clickdust doctor ({sys.platform}, Python {sys.version.split()[0]})")
    try:
        if sys.platform == "darwin":
            from .backends import macos  # noqa: F401
        else:
            from pynput import keyboard, mouse  # noqa: F401
        report(True, "input library loads")
    except Exception as error:
        report(False, "input library loads", str(error))

    found = screens.current()
    report(bool(found), f"screens found: {len(found)}", "Renders will be framed by your data instead.")

    if sys.platform == "darwin":
        try:
            import Quartz

            if request:
                Quartz.CGRequestListenEventAccess()
            report(
                bool(Quartz.CGPreflightListenEventAccess()),
                "macOS Input Monitoring permission",
                PERMISSION_HINT,
            )
        except Exception as error:
            report(False, "macOS permission check", str(error))
        holder = secure_input_holder()
        report(holder is None, "Secure Input is off", f"On, held by {holder}. No key presses can be seen until it is off.")
        try:
            from .backends.hid import DeviceTracker

            labels = {"int": "built-in", "ext": "external"}
            found_devices = DeviceTracker().devices()
            report(bool(found_devices), f"keyboards and pointers found: {len(found_devices)}")
            for name, kind in found_devices:
                print(f"        {labels.get(kind, kind):9} {name}")
        except Exception as error:
            report(False, "device detection", str(error))
    elif sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        report(False, "X11 session", "Wayland does not let apps watch the mouse globally.")

    logs = claude.logs_root()
    count = sum(1 for _ in logs.rglob("*.jsonl")) if logs.is_dir() else 0
    print(f"  Claude Code session logs: {count} files" if count else "  no Claude Code session logs: no trees yet")
    print(f"  data  {paths.db()}")
    print(f"  tracker {'running' if daemon.is_running() else 'not running'}")
    return 0 if ok else 1
