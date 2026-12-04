"""Reduce a month to what may be published.

This happens before anything is written: whatever is in a public file can be read.

  kept     each tree's day, its red and gold leaves per message, the order of messages,
           which of its days had a message
           after midnight (the owl), rounded typing per day, leaves on the ground, coarse sun
           flares, bird and deer days
  dropped  clock times, typed counts, token counts, active minutes, compactions, helpers
"""

import math
from collections import Counter

from .model import thin

TYPING_STEP = 500
TOKEN_STEP = 5000
MAX_PUBLIC_SWEEPS = 120
SWEEP_STEPS = 20  # a public movement is rounded to 1/20 of the sweep unit


def _movement(sweep: list) -> list:
    """How far and which way, starting from zero: nothing about where on the screen."""
    x1, y1, x2, y2 = sweep
    return [0, 0, *(round(round(d * SWEEP_STEPS) / SWEEP_STEPS, 2) for d in (x2 - x1, y2 - y1))]


def reduce(month: dict) -> dict:
    # keep the order of messages within a day, and nothing about when in the day
    messages = sorted(
        (m[2], t, i) for t, tree in enumerate(month["trees"]) for i, m in enumerate(tree["msgs"])
    )
    per_day = Counter(math.floor(at) for at, _, _ in messages)
    seen: Counter = Counter()
    order = {}
    for at, t, i in messages:
        day = math.floor(at)
        seen[day] += 1
        order[t, i] = round(day + seen[day] / (per_day[day] + 1), 4)

    trees = [
        {
            "seed": tree["seed"],
            "day": tree["day"],
            "owls": tree["owls"],
            "msgs": [[red, gold, order[t, i], offset] for i, (red, gold, _, offset) in enumerate(tree["msgs"])],
        }
        for t, tree in enumerate(month["trees"])
    ]
    public = {k: month[k] for k in ("v", "month", "days", "through", "fallen", "birds", "deer")}
    public.update(
        public=True,
        trees=trees,
        daily=[int(n / TYPING_STEP + 0.5) * TYPING_STEP for n in month["daily"]],
        claude=[int(n / TOKEN_STEP + 0.5) * TOKEN_STEP for n in month["claude"]],
        sweeps=[_movement(sweep) for sweep in thin(month["sweeps"], MAX_PUBLIC_SWEEPS)],
    )
    return public
