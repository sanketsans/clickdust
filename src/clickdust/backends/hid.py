"""Which physical device was used last? (macOS, via IOKit's HID manager.)

The event tap says *what* happened but not on which keyboard or mouse. IOKit does know the
device behind each raw input value, so we remember the most recent one for each kind.

Privacy: for a raw value we read only its usage *page* (is it a key, a button, a pointer?),
never its usage (which key) and never its value (what was typed).
"""

import ctypes
from ctypes import c_char_p, c_int32, c_long, c_uint32, c_void_p

from . import UNKNOWN

GENERIC_DESKTOP, KEYBOARD_PAGE, BUTTON_PAGE, DIGITIZER_PAGE = 0x01, 0x07, 0x09, 0x0D
# (usage page, usage): keyboard, mouse, pointer, touchpad, multitouch surface
WANTED = [(GENERIC_DESKTOP, 6), (GENERIC_DESKTOP, 2), (GENERIC_DESKTOP, 1), (DIGITIZER_PAGE, 5), (DIGITIZER_PAGE, 12)]
BUILT_IN_TRANSPORTS = {"FIFO", "SPI", "SPU"}
_UTF8 = 0x08000100
_SINT32 = 3

_Callback = ctypes.CFUNCTYPE(None, c_void_p, c_int32, c_void_p, c_void_p)


def classify(built_in, transport) -> str:
    if built_in or transport in BUILT_IN_TRANSPORTS:
        return "int"
    if built_in is None and not transport:
        return UNKNOWN
    return "ext"


def kind_of(usage_page: int):
    if usage_page == KEYBOARD_PAGE:
        return "keyboard"
    if usage_page in (GENERIC_DESKTOP, BUTTON_PAGE, DIGITIZER_PAGE):
        return "pointer"
    return None


def _libraries():
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    io = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")

    def declare(lib, name, result, *arguments):
        function = getattr(lib, name)
        function.restype, function.argtypes = result, list(arguments)

    declare(cf, "CFStringCreateWithCString", c_void_p, c_void_p, c_char_p, c_uint32)
    declare(cf, "CFStringGetCString", ctypes.c_bool, c_void_p, c_char_p, c_long, c_uint32)
    declare(cf, "CFGetTypeID", c_long, c_void_p)
    declare(cf, "CFStringGetTypeID", c_long)
    declare(cf, "CFNumberGetTypeID", c_long)
    declare(cf, "CFBooleanGetTypeID", c_long)
    declare(cf, "CFNumberGetValue", ctypes.c_bool, c_void_p, c_long, c_void_p)
    declare(cf, "CFBooleanGetValue", ctypes.c_bool, c_void_p)
    declare(cf, "CFSetGetCount", c_long, c_void_p)
    declare(cf, "CFSetGetValues", None, c_void_p, ctypes.POINTER(c_void_p))
    declare(cf, "CFRunLoopGetCurrent", c_void_p)
    declare(cf, "CFRelease", None, c_void_p)
    declare(io, "IOHIDManagerCreate", c_void_p, c_void_p, c_uint32)
    declare(io, "IOHIDManagerSetDeviceMatchingMultiple", None, c_void_p, c_void_p)
    declare(io, "IOHIDManagerRegisterInputValueCallback", None, c_void_p, _Callback, c_void_p)
    declare(io, "IOHIDManagerScheduleWithRunLoop", None, c_void_p, c_void_p, c_void_p)
    declare(io, "IOHIDManagerUnscheduleFromRunLoop", None, c_void_p, c_void_p, c_void_p)
    declare(io, "IOHIDManagerOpen", c_int32, c_void_p, c_uint32)
    declare(io, "IOHIDManagerClose", c_int32, c_void_p, c_uint32)
    declare(io, "IOHIDManagerCopyDevices", c_void_p, c_void_p)
    declare(io, "IOHIDDeviceGetProperty", c_void_p, c_void_p, c_void_p)
    declare(io, "IOHIDValueGetElement", c_void_p, c_void_p)
    declare(io, "IOHIDElementGetDevice", c_void_p, c_void_p)
    declare(io, "IOHIDElementGetUsagePage", c_uint32, c_void_p)
    return cf, io


class DeviceTracker:
    def __init__(self):
        import objc
        from Foundation import NSArray

        self.cf, self.io = _libraries()
        self.last = {"keyboard": UNKNOWN, "pointer": UNKNOWN}
        self._cache = {}
        self._keys = {name: self._string(name) for name in ("Built-In", "Transport", "Product")}
        # NSArray is toll-free bridged to CFArray; keep a reference for as long as the manager lives
        self._matching = NSArray.arrayWithArray_(
            [{"DeviceUsagePage": page, "DeviceUsage": usage} for page, usage in WANTED]
        )
        self.manager = self.io.IOHIDManagerCreate(None, 0)
        self.io.IOHIDManagerSetDeviceMatchingMultiple(self.manager, objc.pyobjc_id(self._matching))
        self._callback = None
        self._mode = c_void_p.in_dll(self.cf, "kCFRunLoopDefaultMode")

    def _string(self, text):
        return self.cf.CFStringCreateWithCString(None, text.encode(), _UTF8)

    def _property(self, device, name):
        ref = self.io.IOHIDDeviceGetProperty(device, self._keys[name])
        if not ref:
            return None
        kind = self.cf.CFGetTypeID(ref)
        if kind == self.cf.CFBooleanGetTypeID():
            return bool(self.cf.CFBooleanGetValue(ref))
        if kind == self.cf.CFNumberGetTypeID():
            number = c_int32()
            self.cf.CFNumberGetValue(ref, _SINT32, ctypes.byref(number))
            return number.value
        if kind == self.cf.CFStringGetTypeID():
            buffer = ctypes.create_string_buffer(256)
            if self.cf.CFStringGetCString(ref, buffer, len(buffer), _UTF8):
                return buffer.value.decode("utf-8", "replace")
        return None

    def _class_of(self, device) -> str:
        if device not in self._cache:
            self._cache[device] = classify(self._property(device, "Built-In"), self._property(device, "Transport"))
        return self._cache[device]

    def devices(self):
        """Connected keyboards and pointers as (product, class). Reads no input."""
        found = self.io.IOHIDManagerCopyDevices(self.manager)
        if not found:
            return []
        count = self.cf.CFSetGetCount(found)
        values = (c_void_p * count)()
        self.cf.CFSetGetValues(found, values)
        result = sorted({(self._property(d, "Product") or "unnamed", self._class_of(d)) for d in values})
        self._cache.clear()
        self.cf.CFRelease(found)
        return result

    def start(self) -> bool:
        """Listen on the current run loop. False if macOS refuses."""

        def seen(_context, _result, _sender, value):
            element = self.io.IOHIDValueGetElement(value)
            kind = kind_of(self.io.IOHIDElementGetUsagePage(element))
            if kind:
                self.last[kind] = self._class_of(self.io.IOHIDElementGetDevice(element))

        self._callback = _Callback(seen)
        self.io.IOHIDManagerRegisterInputValueCallback(self.manager, self._callback, None)
        self.io.IOHIDManagerScheduleWithRunLoop(self.manager, self.cf.CFRunLoopGetCurrent(), self._mode)
        if self.io.IOHIDManagerOpen(self.manager, 0) != 0:
            self.close()
            return False
        return True

    def close(self):
        if self._callback:
            self.io.IOHIDManagerUnscheduleFromRunLoop(self.manager, self.cf.CFRunLoopGetCurrent(), self._mode)
            self.io.IOHIDManagerClose(self.manager, 0)
            self._callback = None
