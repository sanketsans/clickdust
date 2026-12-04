"""Renderers turn a Day into an SVG string.

To add a style, write `def draw(canvas, day)` in styles.py and register it in STYLES.
"""

from ..store import Day
from .canvas import Canvas
from .styles import STYLES


def render(day: Day, style: str = "dots", caption: bool = True) -> str:
    canvas = Canvas(day)
    STYLES[style](canvas, day)
    return canvas.svg(caption=caption)
