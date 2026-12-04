"""Tokyo Night Moon, mapped onto the 24 hours of a day."""

from datetime import datetime

BACKGROUND = "#1e2030"
SCREEN = "#222436"
OUTLINE = "#3b4261"
TEXT = "#c8d3f5"
MUTED = "#636da6"

HOURS = [
    (0, "#7a6fd0"),   # deep night
    (5, "#c099ff"),   # before dawn
    (7, "#ff757f"),   # sunrise
    (9, "#ff966c"),
    (12, "#ffc777"),  # noon
    (15, "#c3e88d"),
    (17, "#86e1fc"),
    (20, "#82aaff"),  # dusk
    (24, "#7a6fd0"),
]


def _rgb(value):
    return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5))


def at_hour(hour: float) -> str:
    for (h0, c0), (h1, c1) in zip(HOURS, HOURS[1:]):
        if h0 <= hour <= h1:
            t = (hour - h0) / (h1 - h0)
            return "#" + "".join(f"{round(a + (b - a) * t):02x}" for a, b in zip(_rgb(c0), _rgb(c1)))
    return HOURS[0][1]


def at_time(ts: float) -> str:
    moment = datetime.fromtimestamp(ts)
    return at_hour(moment.hour + moment.minute / 60)
