"""A made-up but plausible day, so you can see the styles before recording anything."""

import math
import random
from datetime import date, datetime, time

from .store import Click, Day, Move

SCREENS = [(0.0, 0.0, 1512.0, 982.0), (1512.0, -458.0, 2560.0, 1440.0)]

# (x, y, spread_x, spread_y, weight): places a real desktop gets clicked
SPOTS = [
    (756, 950, 260, 10, 2),     # dock
    (1300, 14, 110, 5, 1),      # menu bar
    (420, 420, 190, 160, 3),    # chat window
    (2150, 120, 330, 210, 6),   # editor
    (1640, 210, 60, 260, 3),    # file tree
    (3400, -390, 380, 14, 3),   # browser tabs
    (3350, 330, 300, 300, 4),   # page
]


def make(day: date, seed: int = 7) -> Day:
    rng = random.Random(seed)
    result = Day(day, screens=SCREENS)
    base = datetime.combine(day, time.min).timestamp()
    x, y = 756.0, 500.0
    for start, end, count in [(8.7, 12.4, 330), (13.2, 17.8, 390), (18.4, 19.3, 70), (21.2, 23.4, 150)]:
        stamps = sorted(rng.uniform(start, end) for _ in range(count))
        spot = rng.choices(SPOTS, weights=[s[4] for s in SPOTS])[0]
        for hour in stamps:
            if rng.random() < 0.35:
                spot = rng.choices(SPOTS, weights=[s[4] for s in SPOTS])[0]
            tx = _clamp(rng.gauss(spot[0], spot[2] * 0.6), spot[0] - 2 * spot[2], spot[0] + 2 * spot[2])
            ty = rng.gauss(spot[1], spot[3] * 0.6)
            screen = SCREENS[0] if spot[0] < 1512 else SCREENS[1]
            tx = _clamp(tx, screen[0] + 4, screen[0] + screen[2] - 4)
            ty = _clamp(ty, screen[1] + 4, screen[1] + screen[3] - 4)
            ts = base + hour * 3600

            # curved approach with an ease-in-out, like a hand
            bend = rng.uniform(-0.25, 0.25)
            cx = (x + tx) / 2 - (ty - y) * bend
            cy = (y + ty) / 2 + (tx - x) * bend
            steps = max(5, int(math.hypot(tx - x, ty - y) / 55))
            for i in range(steps + 1):
                t = i / steps
                t = t * t * (3 - 2 * t)
                mx = (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * tx
                my = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ty
                result.moves.append(Move(ts - 0.05 * (steps - i), mx, my))

            button = "right" if rng.random() < 0.06 else "left"
            x2, y2, held = tx, ty, rng.uniform(0.05, 0.16)
            if rng.random() < 0.07:  # drag or long press
                x2, y2, held = tx + rng.uniform(-220, 220), ty + rng.uniform(-50, 50), rng.uniform(0.4, 1.4)
            result.clicks.append(Click(ts, tx, ty, button, x2, y2, held))
            x, y = x2, y2
    result.moves.sort()
    result.clicks.sort()
    return result


def _clamp(value, low, high):
    return max(low, min(high, value))
