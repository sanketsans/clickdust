"""Turn recorded numbers into the structure the forest is drawn from.

    a Claude Code session   -> a tree, planted in the month of its first message
    each message you send   -> a cloud of leaves on that tree (it grows when you come back)
    red leaves  (you)       =  3  +  4 x sqrt(typed / 100)             for each message
    gold leaves (Claude)    =  2 x sqrt(tokens in the answer / 1000)   for each message
    typing per day          -> mountains        clicks per day   -> dry leaves on the ground
    long pointer movements  -> flares on the sun
    a message after midnight -> an owl on that session's tree

`typed` is the key presses counted in the five minutes before a message; where the
tracker saw none, it is the length of the message.
"""

import calendar
import hashlib
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import List, Optional

from ..store import Store, day_bounds

PER_MESSAGE, PER_TYPING, PER_OUTPUT = 3, 4, 2  # the leaf equation
TYPED_UNIT, TOKEN_UNIT = 100, 1000
KEY_WINDOW = 300  # keys this long before a message count toward it
IDLE_CAP = 300  # a longer silence does not count as active time
FOCUS_MINUTES, FOCUS_GAP = 55, 15 * 60  # a bird: this long of messages without a longer pause
NIGHT_ENDS = 5  # an owl: the session had a message between midnight and this hour
MAX_SWEEPS = 170
SWEEP_PAUSE = 0.3  # seconds without movement that end a sweep
SWEEP_MIN = 0.15  # share of the desktop diagonal


def sweeps_of(day) -> List[List[float]]:
    """Long cursor movements as [x1, y1, x2, y2].

    Both axes use one unit (the desktop diagonal / sqrt 2), so angles and lengths are true.
    """
    if not day.moves:
        return []
    rects = day.screens or [(0, 0, 0, 0)]
    xs = [m.x for m in day.moves] + [r[0] for r in day.screens] + [r[0] + r[2] for r in day.screens]
    ys = [m.y for m in day.moves] + [r[1] for r in day.screens] + [r[1] + r[3] for r in rects if day.screens]
    left, top = min(xs), min(ys)
    unit = max(math.hypot(max(xs) - left, max(ys) - top), 1) / math.sqrt(2)

    found = []

    def close(first, last):
        a = ((first.x - left) / unit, (first.y - top) / unit)
        b = ((last.x - left) / unit, (last.y - top) / unit)
        if math.dist(a, b) >= SWEEP_MIN * math.sqrt(2):
            found.append([round(v, 3) for v in (*a, *b)])

    first = last = day.moves[0]
    for move in day.moves[1:]:
        if move.ts - last.ts > SWEEP_PAUSE:
            close(first, last)
            first = move
        last = move
    close(first, last)
    return found


def thin(items: list, limit: int) -> list:
    """At most `limit` items, spread evenly over the list."""
    if len(items) <= limit:
        return items
    return [items[i * len(items) // limit] for i in range(limit)]


def typed_before(messages, slots) -> List[int]:
    """For messages in time order: what was typed for each. A key slot counts once at most."""
    starts = [ts for ts, _ in slots]
    typed, previous = [], float("-inf")
    for _, _, ts, chars in messages:
        first = bisect_left(starts, max(previous, ts - KEY_WINDOW))
        keys = sum(n for _, n in slots[first : bisect_left(starts, ts)])
        typed.append(keys or chars)
        previous = ts
    return typed


def leaves(typed: int, tokens: int):
    """(red, gold) for one message and the answer to it."""
    red = PER_MESSAGE + PER_TYPING * math.sqrt(typed / TYPED_UNIT)
    gold = PER_OUTPUT * math.sqrt(tokens / TOKEN_UNIT)
    return int(red + 0.5), int(gold + 0.5)


def sessions_of(messages, replies, events, slots) -> list:
    """Every session that has a message from you, in order of its first message."""
    by_session = defaultdict(lambda: {"messages": [], "replies": [], "events": []})
    for row, typed in zip(messages, typed_before(messages, slots)):
        by_session[row[1]]["messages"].append((row[2], typed))
    for _, session, ts, tokens in replies:
        by_session[session]["replies"].append((ts, tokens))
    for _, session, ts, kind in events:
        by_session[session]["events"].append(kind)

    found = []
    for session, rows in by_session.items():
        sent = rows["messages"]
        if not sent:
            continue
        times = [ts for ts, _ in sent]
        answered = [0] * len(sent)
        for ts, tokens in rows["replies"]:  # a reply belongs to the message before it
            answered[max(0, bisect_right(times, ts) - 1)] += tokens
        stamps = sorted(times + [ts for ts, _ in rows["replies"]])
        found.append(
            {
                "seed": int(hashlib.sha256(session.encode()).hexdigest()[:8], 16) % 1_000_000,
                "times": times,
                "leaves": [leaves(typed, tokens) for (_, typed), tokens in zip(sent, answered)],
                "facts": {
                    "typed": sum(typed for _, typed in sent),
                    "tokens": sum(answered),
                    "minutes": round(sum(min(b - a, IDLE_CAP) for a, b in zip(stamps, stamps[1:])) / 60),
                    "compactions": rows["events"].count("compact"),
                    "helpers": rows["events"].count("helper"),
                    "late": [f"{datetime.fromtimestamp(ts):%H:%M}" for ts in times if datetime.fromtimestamp(ts).hour < NIGHT_ENDS],
                },
            }
        )
    return sorted(found, key=lambda s: (s["times"][0], s["seed"]))


def focus_days(times: List[float]) -> set:
    found = set()
    if not times:
        return found
    start = last = times[0]
    for ts in times[1:]:
        if ts - last > FOCUS_GAP:
            start = ts
        if ts - start >= FOCUS_MINUTES * 60:
            found.add(date.fromtimestamp(ts))
        last = ts
    return found


def _position(ts: float, first: date, days: int) -> float:
    """Days since the start of the month, with the time of day as the fraction."""
    moment = datetime.fromtimestamp(ts)
    value = (moment.date() - first).days + (moment.hour * 3600 + moment.minute * 60 + moment.second) / 86400
    return round(min(value, days - 0.01), 3)


def build_all(store: Store, today: Optional[date] = None, until: Optional[date] = None) -> List[dict]:
    """One forest per month. Nothing from `until` (a day) onwards is looked at."""
    today = today or date.today()
    end = min(until or date.max, today + timedelta(days=1))
    cutoff = datetime.combine(end, time.min).timestamp()
    messages, replies, events = store.claude_rows(cutoff)
    sessions = sessions_of(messages, replies, events, store.key_slots(cutoff))
    sent = [row[2] for row in messages]
    message_days = {date.fromtimestamp(ts) for ts in sent}
    focused = focus_days(sent)
    tracked = [d for d in store.days_with_data() if d < end]

    months = sorted({(d.year, d.month) for d in [*message_days, *tracked]})
    written = defaultdict(int)  # Claude's output tokens per day
    for _, _, ts, tokens in replies:
        written[date.fromtimestamp(ts)] += tokens
    built = []
    for year, month in months:
        first = date(year, month, 1)
        days = calendar.monthrange(year, month)[1]
        dates = [first + timedelta(days=i) for i in range(days)]
        daily, fallen, sweeps = [0] * days, [0] * days, []
        for i, day in enumerate(dates):
            if day >= end:
                break
            keys = store.key_total(day)
            daily[i] = keys or sum(r[3] for r in messages if day_bounds(day)[0] <= r[2] < day_bounds(day)[1])
            record = store.load_day(day)
            fallen[i] = int(math.sqrt(len(record.clicks)) + 0.5)
            sweeps += sweeps_of(record)

        trees = []
        for session in sessions:
            planted = date.fromtimestamp(session["times"][0])
            if (planted.year, planted.month) != (year, month):
                continue
            trees.append(
                {
                    "seed": session["seed"],
                    "day": planted.day,
                    "msgs": [
                        [red, gold, _position(ts, first, days), (date.fromtimestamp(ts) - planted).days]
                        for ts, (red, gold) in zip(session["times"], session["leaves"])
                    ],
                    "owls": sorted(  # which of the tree's days had a late message
                        {
                            (date.fromtimestamp(ts) - planted).days
                            for ts in session["times"]
                            if datetime.fromtimestamp(ts).hour < NIGHT_ENDS
                        }
                    ),
                    "facts": session["facts"],
                }
            )
        if not trees and not any(daily) and not any(fallen):
            continue

        deer = [
            day.day
            for day in dates
            if day.weekday() == 5
            and message_days
            and day >= min(message_days)
            and day + timedelta(days=1) < min(end, today)  # the weekend is over
            and not {day, day + timedelta(days=1)} & message_days
        ]
        built.append(
            {
                "v": 2,
                "month": f"{year:04d}-{month:02d}",
                "public": False,
                "days": days,
                "through": max(0, min(days, (end - first).days)),
                "trees": trees,
                "daily": daily,
                "claude": [written.get(day, 0) if day < end else 0 for day in dates],
                "fallen": fallen,
                "sweeps": thin(sweeps, MAX_SWEEPS),
                "birds": sorted(d.day for d in focused if (d.year, d.month) == (year, month)),
                "deer": deer,
            }
        )
    return built
