"""A short live test: what can clickdust see on this machine? Nothing is saved."""

import sys
import time
from collections import Counter

from . import backends, doctor


class Tally:
    def __init__(self):
        self.keys, self.clicks, self.moves = Counter(), Counter(), Counter()

    def on_key(self, device):
        self.keys[device] += 1

    def on_click(self, x, y, button, pressed, device):
        if pressed:
            self.clicks[device] += 1

    def on_move(self, x, y, device="unknown"):
        self.moves[device] += 1


LABELS = (("int", "built-in"), ("ext", "external"), ("unknown", "unknown"))


def report(tally: Tally) -> str:
    lines = [f"  {'':10}{'keys':>8}{'clicks':>8}{'moves':>8}"]
    lines += [f"  {label:10}{tally.keys[d]:>8}{tally.clicks[d]:>8}{tally.moves[d]:>8}" for d, label in LABELS]
    return "\n".join(lines)


def live_line(tally: Tally, left: float) -> str:
    parts = [
        f"{name} {counts['int']}+{counts['ext']}+{counts['unknown']}"
        for name, counts in (("keys", tally.keys), ("clicks", tally.clicks), ("moves", tally.moves))
    ]
    return f"  {left:3.0f}s  " + "   ".join(parts) + "   (built-in+external+unknown)"


def diagnose(tally: Tally, permitted: bool, secure_holder) -> list:
    """What is missing, and the most likely reason. An empty list means all was seen."""
    keys, pointer = sum(tally.keys.values()), sum(tally.clicks.values()) + sum(tally.moves.values())
    found = []
    if not keys:
        if not permitted:
            found.append(
                "No keys: this terminal does not have Input Monitoring (the mouse works without it).\n"
                + doctor.PERMISSION_HINT
            )
        elif secure_holder:
            found.append(f"No keys: Secure Input is switched on by {secure_holder}. Close or lock that app and retry.")
        else:
            found.append(
                "No keys, although permission is granted. If you did type:\n"
                "  1. quit the terminal app completely, reopen it, and probe again\n"
                "  2. still nothing inside tmux? `tmux kill-server` restarts it (this closes ALL tmux sessions)"
            )
    if not pointer:
        found.append("No pointer events at all. Run `clickdust doctor`.")
    for device, label in LABELS[:2]:
        if keys and not tally.keys[device]:
            found.append(f"No keys from the {label} keyboard (fine if you did not type on it).")
        if pointer and not tally.clicks[device] + tally.moves[device]:
            found.append(f"Nothing from the {label} pointer (fine if you did not use it).")
    return found


def run(seconds: float = 30) -> int:
    permitted = not doctor.permission_missing()
    secure_holder = doctor.secure_input_holder()
    print(f"Input Monitoring: {'granted' if permitted else 'NOT granted'}")
    print(f"Secure Input    : {'on, held by ' + secure_holder if secure_holder else 'off'}")
    tally = Tally()
    try:
        backend = backends.open_backend(tally, keys=True)
    except backends.BackendError as error:
        print(error)
        return 1
    for note in backend.notes:
        print(f"Note: {note}")
    print(f"\nListening for {seconds:.0f} seconds. Nothing is saved; which keys you press is never read.")
    print("  1. type on the built-in keyboard, then move and click with the trackpad (tap and press)")
    print("  2. type on the external keyboard, then move and click with the external mouse")
    live = sys.stdout.isatty()
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end and backend.alive():
            backend.pump(0.25)
            if live:
                print("\r" + live_line(tally, max(0, end - time.monotonic())), end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        backend.close()
    print("\n\n" + report(tally))
    problems = diagnose(tally, permitted, secure_holder)
    for problem in problems:
        print(f"\n{problem}")
    if not problems:
        print("\nKeys and pointer events arrived from both built-in and external devices.")
    return 0 if sum(tally.keys.values()) and sum(tally.clicks.values()) + sum(tally.moves.values()) else 1
