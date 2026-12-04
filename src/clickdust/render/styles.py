"""Art styles. Each draws one Day onto a Canvas. All are deterministic."""

import math
from collections import Counter

from . import palette

DRAG_DISTANCE = 6.0


def _dragged(click) -> bool:
    return math.hypot(click.x2 - click.x, click.y2 - click.y) >= DRAG_DISTANCE


def dots(canvas, day):
    """The plain record: one dot per click, coloured by hour. Rings are right clicks, lines are drags."""
    for c in day.clicks:
        colour = palette.at_time(c.ts)
        if _dragged(c):
            canvas.line(c.x, c.y, c.x2, c.y2, colour, 0.45, 1.5)
        if c.button == "right":
            canvas.circle(c.x, c.y, 6, stroke=colour, opacity=0.9, width=1.5)
        else:
            canvas.circle(c.x, c.y, 4, fill=colour, opacity=0.75)


def constellation(canvas, day):
    """Clicks made in quick succession are joined. Places you return to burn brighter."""
    canvas.show_screens = False
    cell = 40 * canvas.unit
    density = Counter((int(c.x // cell), int(c.y // cell)) for c in day.clicks)

    for a, b in zip(day.clicks, day.clicks[1:]):
        gap = b.ts - a.ts
        near = math.hypot(b.x - a.x, b.y - a.y) < 420 * canvas.unit
        if gap < 20 and near:
            canvas.line(a.x, a.y, b.x, b.y, palette.at_time(a.ts), 0.35 * (1 - gap / 20) + 0.08, 0.8)

    glows = {}
    for c in day.clicks:
        colour = palette.at_time(c.ts - c.ts % 3600 + 1800)  # one gradient per hour
        if colour not in glows:
            glows[colour] = f"glow{len(glows)}"
            canvas.defs.append(
                f'<radialGradient id="{glows[colour]}"><stop offset="0" stop-color="{colour}" stop-opacity="0.55"/>'
                f'<stop offset="1" stop-color="{colour}" stop-opacity="0"/></radialGradient>'
            )
        weight = math.sqrt(density[(int(c.x // cell), int(c.y // cell))])
        canvas.circle(c.x, c.y, 5 + 2.2 * weight, fill=f"url(#{glows[colour]})", opacity=0.8)
        canvas.circle(c.x, c.y, 0.9 + 0.22 * weight, fill="#ffffff", opacity=0.9)


def ripples(canvas, day):
    """Rain on a pond: the longer a button was held, the wider the rings spread."""
    canvas.show_screens = False
    for c in day.clicks:
        colour = palette.at_time(c.ts)
        rings = 2 + min(5, int(c.held * 5))
        for i in range(1, rings + 1):
            canvas.circle(c.x, c.y, 3 + i * i * 2.4, stroke=colour, opacity=0.5 / i, width=1.1)
        canvas.circle(c.x, c.y, 1.8, fill=colour, opacity=0.9)


def trails(canvas, day):
    """Long exposure: the cursor's whole path as light, with clicks as sparks."""
    canvas.show_screens = False
    stride = max(1, len(day.moves) // 60000)  # keeps very busy days openable
    moves = day.moves[::stride]

    segment = []
    for move in moves:
        broke = segment and (
            move.ts - segment[-1].ts > 0.6 * stride
            or math.hypot(move.x - segment[-1].x, move.y - segment[-1].y) > 400 * canvas.unit
        )
        if broke or len(segment) >= 40:
            _stroke(canvas, segment)
            segment = [] if broke else segment[-1:]  # overlap one point so long paths stay joined
        segment.append(move)
    _stroke(canvas, segment)

    for c in day.clicks:
        canvas.circle(c.x, c.y, 7, fill=palette.at_time(c.ts), opacity=0.18)
        canvas.circle(c.x, c.y, 1.6, fill="#ffffff", opacity=0.85)


def _stroke(canvas, segment):
    if len(segment) > 1:
        canvas.path([(m.x, m.y) for m in segment], palette.at_time(segment[0].ts), 0.28, 0.9)


STYLES = {"dots": dots, "constellation": constellation, "ripples": ripples, "trails": trails}
