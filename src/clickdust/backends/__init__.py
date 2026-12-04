"""Input backends turn operating-system events into calls on a sink.

A sink has three methods:

    on_key(device)                         one key went down (which key is never passed)
    on_click(x, y, button, pressed, device)
    on_move(x, y, device)

`device` is "int" (built into the computer), "ext" (plugged in or wireless) or "unknown".
"""

import sys

UNKNOWN = "unknown"


class BackendError(RuntimeError):
    """The operating system would not let us listen."""


def open_backend(sink, keys: bool = True):
    """Return a started backend with pump(seconds), alive(), close() and a list of `notes`."""
    if sys.platform == "darwin":
        from .macos import MacBackend

        return MacBackend(sink, keys)
    from .generic import PynputBackend

    return PynputBackend(sink, keys)
