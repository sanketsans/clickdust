"""The recording loop: input events -> memory -> SQLite every couple of seconds."""

import math
import os
import queue
import signal
import sys
import threading
import time
from collections import Counter

from . import backends, claude, paths, screens
from .lock import InstanceLock
from .store import Click, Keys, Move, Store

KEY_SLOT = 10  # seconds; key presses are only ever counted per slot
MOVE_INTERVAL = 0.05  # at most 20 trail samples per second
MOVE_MIN_DISTANCE = 3.0  # ignore sensor jitter
FLUSH_EVERY = 2.0
SCREEN_CHECK_EVERY = 30.0
HARVEST_EVERY = 15 * 60.0  # Claude Code session logs


class Recorder:
    """Receives backend callbacks. Holds no OS state, so it is easy to test."""

    def __init__(self, trail: bool = True, clock=time.time):
        self.trail = trail
        self.clock = clock
        self.clicks: "queue.SimpleQueue[Click]" = queue.SimpleQueue()
        self.moves: "queue.SimpleQueue[Move]" = queue.SimpleQueue()
        self._down = {}
        self._last_move = None
        self._keys = Counter()
        self._keys_lock = threading.Lock()  # the pynput backend calls from its own thread

    def on_key(self, device="unknown"):
        slot = int(self.clock() // KEY_SLOT * KEY_SLOT)
        with self._keys_lock:
            self._keys[(slot, device)] += 1

    def take_keys(self):
        with self._keys_lock:
            counted, self._keys = self._keys, Counter()
        return [Keys(slot, device, n) for (slot, device), n in sorted(counted.items())]

    def on_move(self, x, y, device="unknown"):  # the trail does not need to know which device
        if not self.trail:
            return
        now = self.clock()
        last = self._last_move
        if last and (now - last.ts < MOVE_INTERVAL or math.hypot(x - last.x, y - last.y) < MOVE_MIN_DISTANCE):
            return
        self._last_move = Move(now, x, y)
        self.moves.put(self._last_move)

    def on_click(self, x, y, button, pressed, device="unknown"):
        name = getattr(button, "name", str(button))
        if pressed:
            self._down[name] = (self.clock(), x, y, device)
            return
        start = self._down.pop(name, None)
        if start:
            ts, x0, y0, device = start
            self.clicks.put(Click(ts, x0, y0, name, x, y, self.clock() - ts, device))

    def release_all(self):
        """Keep buttons that are still held when the tracker stops."""
        for name, (ts, x, y, device) in list(self._down.items()):
            self.clicks.put(Click(ts, x, y, name, x, y, self.clock() - ts, device))
        self._down.clear()

    def flush(self, store: Store):
        store.add(_drain(self.clicks), _drain(self.moves), self.take_keys())


def _drain(q):
    items = []
    while not q.empty():
        items.append(q.get())
    return items


def harvest_until(stopping: threading.Event) -> None:
    """Keep copying session numbers. Runs beside the recording loop with its own connection."""
    while True:
        try:
            store = Store(paths.db())
            try:
                claude.harvest(store)
            finally:
                store.close()
        except Exception as error:  # never take the recorder down
            print(f"Could not read the Claude Code logs: {error}", file=sys.stderr, flush=True)
        if stopping.wait(HARVEST_EVERY):
            return


def run(trail: bool = True, keys: bool = True, sessions: bool = True) -> int:
    """Track until Ctrl+C or `clickdust stop`."""
    lock = InstanceLock(paths.lock_file())
    if not lock.acquire():
        print("clickdust is already running.", file=sys.stderr)
        return 1
    try:
        return _run(trail, keys, sessions)
    finally:
        lock.release()


def _run(trail: bool, keys: bool, sessions: bool) -> int:
    paths.stop_file().unlink(missing_ok=True)
    stopping = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())

    recorder = Recorder(trail=trail)
    try:
        backend = backends.open_backend(recorder, keys)
    except backends.BackendError as error:
        print(error, file=sys.stderr, flush=True)
        return 1
    store = Store(paths.db())
    for note in backend.notes:
        print(f"Note: {note}", file=sys.stderr, flush=True)
    on_off = {True: "on", False: "off"}
    state = f"keys {on_off[keys]}, trail {on_off[trail]}, Claude sessions {on_off[sessions]}"
    print(f"clickdust is recording (pid {os.getpid()}, {state}).", flush=True)
    reader = threading.Thread(target=harvest_until, args=(stopping,), daemon=True)
    if sessions:
        reader.start()

    layout, next_screen_check, next_flush = None, 0.0, time.monotonic() + FLUSH_EVERY
    status = 0
    try:
        while not stopping.is_set():
            backend.pump(0.25)
            now = time.monotonic()
            if paths.stop_file().exists():
                break
            if not backend.alive():
                print("The input listener stopped. Run `clickdust doctor`.", file=sys.stderr, flush=True)
                status = 1
                break
            if now >= next_screen_check:
                seen = screens.current()
                if seen and seen != layout:
                    layout = seen
                    store.add_screens(time.time(), layout)
                next_screen_check = now + SCREEN_CHECK_EVERY
            if now >= next_flush:
                recorder.flush(store)
                next_flush = now + FLUSH_EVERY
    finally:
        stopping.set()
        if reader.is_alive():
            reader.join(timeout=5)
        backend.close()
        recorder.release_all()
        recorder.flush(store)
        store.close()
        paths.stop_file().unlink(missing_ok=True)
    print("clickdust stopped.", flush=True)
    return status
