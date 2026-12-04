"""Made-up sessions, typing and pointer use, fed through the same model as real recordings."""

import random
from datetime import date, datetime, time, timedelta

from ..store import Click, Keys, Move, Store

SCREEN = (0.0, 0.0, 2560.0, 1440.0)


def fill(store: Store, today: date, days: int = 120, seed: int = 7) -> None:
    rng = random.Random(seed)
    first = today - timedelta(days=days - 1)
    store.add_screens(datetime.combine(first, time.min).timestamp(), [SCREEN])
    free = False
    number = 0
    for offset in range(days):
        day = first + timedelta(days=offset)
        base = datetime.combine(day, time.min).timestamp()
        weekend = day.weekday() >= 5
        if day.weekday() == 5:
            free = rng.random() < 0.35
        if weekend and free:
            continue
        count = rng.randint(0, 1) if weekend else rng.randint(1, 4)
        messages, replies, events, keys = [], [], [], []
        hour = rng.uniform(8.4, 10.5)
        if rng.random() < 0.04:
            hour = rng.uniform(0.3, 3)  # a late night
        for _ in range(count):
            number += 1
            session = f"demo-{number}"
            sent = max(1, min(70, int(rng.lognormvariate(1.7, 1.0))))
            ts = base + hour * 3600
            for i in range(sent):
                ts += rng.uniform(40, 520)
                if ts >= base + 86400:
                    break
                length = int(min(1800, rng.lognormvariate(4.7, 0.9)))
                messages.append((f"{session}-m{i}", session, ts, length))
                replies.append((f"{session}-r{i}", session, ts + 20, int(rng.lognormvariate(7.6, 1.2))))
                if rng.random() < 0.03:
                    events.append((f"{session}-c{i}", session, ts + 30, "compact"))
                slot = int(ts // 10 * 10)
                keys += [Keys(slot - 10 * k, "ext", max(1, length // 6)) for k in range(1, 7)]
            hour += rng.uniform(0.8, 3.5)
        store.add_claude(messages, replies, events)

        clicks, moves = [], []
        for _ in range(0 if not count else rng.randint(40, 700)):
            ts = base + rng.uniform(8, 23) * 3600
            at = (rng.uniform(0, 2559), rng.uniform(0, 1439))
            clicks.append(Click(ts, *at, "left", *at, 0.1, "ext"))
        for _ in range(rng.randint(3, 12) if count else 0):
            ts = base + rng.uniform(8, 23) * 3600
            a, b = [(rng.uniform(0, 2559), rng.uniform(0, 1439)) for _ in range(2)]
            moves += [Move(ts + i * 0.05, *(p + (q - p) * i / 8 for p, q in zip(a, b))) for i in range(9)]
        unique = {(k.ts, k.device): k for k in keys}
        store.add(sorted(clicks), sorted(moves), unique.values())
