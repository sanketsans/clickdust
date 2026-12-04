"""Monitor layout, in the same coordinate space as the mouse events."""

import sys
from typing import List

from .store import Rect


def current() -> List[Rect]:
    try:
        if sys.platform == "darwin":
            import Quartz

            _, ids, count = Quartz.CGGetActiveDisplayList(16, None, None)
            rects = []
            for display in ids[:count]:
                b = Quartz.CGDisplayBounds(display)
                rects.append((b.origin.x, b.origin.y, b.size.width, b.size.height))
            return rects
        from screeninfo import get_monitors

        return [(m.x, m.y, m.width, m.height) for m in get_monitors()]
    except Exception:  # layout is decoration; never stop tracking because of it
        return []
