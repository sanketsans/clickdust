"""macOS: a listen-only event tap on the main run loop, plus HID device attribution.

For a key press the only field read from the event is the auto-repeat flag. The key code
and the characters are never requested.
"""

import ctypes

import Quartz

from . import UNKNOWN, BackendError

BUTTONS = {
    Quartz.kCGEventLeftMouseDown: ("left", True),
    Quartz.kCGEventLeftMouseUp: ("left", False),
    Quartz.kCGEventRightMouseDown: ("right", True),
    Quartz.kCGEventRightMouseUp: ("right", False),
    Quartz.kCGEventOtherMouseDown: ("middle", True),
    Quartz.kCGEventOtherMouseUp: ("middle", False),
}
MOVES = (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDragged, Quartz.kCGEventRightMouseDragged)
DISABLED = (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput)


def secure_input_check():
    """A function that is True while a password field has switched on Secure Input."""
    try:
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        carbon.IsSecureEventInputEnabled.restype = ctypes.c_bool
        return lambda: bool(carbon.IsSecureEventInputEnabled())
    except (OSError, AttributeError):
        return lambda: False


class Dispatcher:
    """Turns one CGEvent into one sink call. Separate from the tap so it can be tested."""

    def __init__(self, sink, devices, secure):
        self.sink, self.devices, self.secure = sink, devices, secure

    def _device(self, kind):
        return self.devices.last[kind] if self.devices else UNKNOWN

    def handle(self, event_type, event):
        if event_type == Quartz.kCGEventKeyDown:
            held = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat)
            if not held and not self.secure():
                self.sink.on_key(self._device("keyboard"))
        elif event_type in BUTTONS:
            button, pressed = BUTTONS[event_type]
            at = Quartz.CGEventGetLocation(event)
            self.sink.on_click(at.x, at.y, button, pressed, self._device("pointer"))
        elif event_type in MOVES:
            at = Quartz.CGEventGetLocation(event)
            self.sink.on_move(at.x, at.y, self._device("pointer"))


class MacBackend:
    def __init__(self, sink, keys: bool = True):
        self.notes = []
        self.devices = None
        try:
            from .hid import DeviceTracker

            tracker = DeviceTracker()
            if tracker.start():
                self.devices = tracker
        except Exception as error:  # attribution is optional; counting still works without it
            self.notes.append(f"Device detection failed: {error}")
        if not self.devices:
            self.notes.append("Cannot tell built-in from external devices; they are recorded as unknown.")

        dispatcher = Dispatcher(sink, self.devices, secure_input_check())
        wanted = list(BUTTONS) + list(MOVES) + ([Quartz.kCGEventKeyDown] if keys else [])
        mask = 0
        for event_type in wanted:
            mask |= Quartz.CGEventMaskBit(event_type)

        def callback(_proxy, event_type, event, _info):
            if event_type in DISABLED:
                Quartz.CGEventTapEnable(self.tap, True)
            else:
                dispatcher.handle(event_type, event)
            return event

        self._callback = callback
        self.tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionListenOnly,  # we can watch but never alter or block input
            mask,
            callback,
            None,
        )
        if self.tap is None:
            self.close()
            raise BackendError("macOS refused to let this app watch input. Run `clickdust doctor`.")
        self._source = Quartz.CFMachPortCreateRunLoopSource(None, self.tap, 0)
        Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetCurrent(), self._source, Quartz.kCFRunLoopDefaultMode)
        Quartz.CGEventTapEnable(self.tap, True)

    def pump(self, seconds: float) -> None:
        Quartz.CFRunLoopRunInMode(Quartz.kCFRunLoopDefaultMode, seconds, False)

    def alive(self) -> bool:
        return self.tap is not None and bool(Quartz.CFMachPortIsValid(self.tap))

    def close(self) -> None:
        tap = getattr(self, "tap", None)
        if tap is not None:
            Quartz.CGEventTapEnable(tap, False)
            Quartz.CFMachPortInvalidate(tap)
            self.tap = None
        if self.devices:
            self.devices.close()
