"""Windows and Linux (X11) through pynput. Devices are not told apart here."""

import time

from . import UNKNOWN, BackendError


class PynputBackend:
    def __init__(self, sink, keys: bool = True):
        try:
            from pynput import keyboard, mouse
        except Exception as error:
            raise BackendError(f"Cannot load the input library: {error}")
        self.notes = ["Built-in and external devices are not told apart on this system."]
        # Held keys stay in memory only, to ignore auto-repeat. Nothing about them is passed on.
        held = set()

        def press(key):
            if key not in held:
                held.add(key)
                sink.on_key(UNKNOWN)

        self._listeners = [
            mouse.Listener(
                on_move=lambda x, y: sink.on_move(x, y),
                on_click=lambda x, y, button, pressed: sink.on_click(
                    x, y, getattr(button, "name", str(button)), pressed, UNKNOWN
                ),
            )
        ]
        if keys:
            self._listeners.append(keyboard.Listener(on_press=press, on_release=held.discard))
        for listener in self._listeners:
            listener.start()
            listener.wait()

    def pump(self, seconds: float) -> None:
        time.sleep(seconds)

    def alive(self) -> bool:
        return all(listener.is_alive() for listener in self._listeners)

    def close(self) -> None:
        for listener in self._listeners:
            listener.stop()
