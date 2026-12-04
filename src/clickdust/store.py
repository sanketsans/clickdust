"""SQLite storage.

Written to disk: click and cursor positions, button names, device class (built-in or
external), monitor layout, how many keys went down in each ten-second slot, and counts
from Claude Code sessions (see claude.py).
Never written: which keys, their order, message text, window titles, application or
project names.
"""

import json
import sqlite3
import time as clock
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable, List, NamedTuple, Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS clicks (
    ts REAL NOT NULL, x REAL NOT NULL, y REAL NOT NULL, button TEXT NOT NULL,
    x2 REAL NOT NULL, y2 REAL NOT NULL, held REAL NOT NULL, device TEXT NOT NULL DEFAULT 'unknown'
);
CREATE TABLE IF NOT EXISTS keys (
    ts REAL NOT NULL, device TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (ts, device)
);
CREATE TABLE IF NOT EXISTS moves (ts REAL NOT NULL, x REAL NOT NULL, y REAL NOT NULL);
CREATE TABLE IF NOT EXISTS screens (ts REAL NOT NULL, layout TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS clicks_ts ON clicks (ts);
CREATE INDEX IF NOT EXISTS moves_ts ON moves (ts);
CREATE INDEX IF NOT EXISTS screens_ts ON screens (ts);
CREATE TABLE IF NOT EXISTS claude_messages (
    id TEXT PRIMARY KEY, session TEXT NOT NULL, ts REAL NOT NULL, chars INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS claude_replies (
    id TEXT PRIMARY KEY, session TEXT NOT NULL, ts REAL NOT NULL, tokens INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS claude_events (
    id TEXT PRIMARY KEY, session TEXT NOT NULL, ts REAL NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claude_files (id TEXT PRIMARY KEY, size INTEGER NOT NULL, mtime REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value REAL NOT NULL);
"""
CLAUDE_TABLES = ("claude_messages", "claude_replies", "claude_events")

Rect = Tuple[float, float, float, float]  # x, y, width, height


class Click(NamedTuple):
    ts: float  # time the button went down
    x: float
    y: float
    button: str
    x2: float  # position at release (differs from x, y for drags)
    y2: float
    held: float  # seconds
    device: str = "unknown"  # "int", "ext" or "unknown"


class Keys(NamedTuple):
    ts: float  # start of the ten-second slot
    device: str
    n: int  # keys pressed in the slot


class Move(NamedTuple):
    ts: float
    x: float
    y: float


@dataclass
class Day:
    date: date
    clicks: List[Click] = field(default_factory=list)
    moves: List[Move] = field(default_factory=list)
    screens: List[Rect] = field(default_factory=list)
    keys: List[Keys] = field(default_factory=list)


def day_bounds(day: date) -> Tuple[float, float]:
    """Epoch range of a local calendar day (correct across DST changes)."""
    start = datetime.combine(day, time.min)
    end = datetime.combine(day + timedelta(days=1), time.min)
    return start.timestamp(), end.timestamp()


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(str(path), timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")  # render while the tracker writes
        self.db.executescript(SCHEMA)
        columns = [row[1] for row in self.db.execute("PRAGMA table_info(clicks)")]
        if "device" not in columns:  # databases made by version 0.1
            with self.db:
                self.db.execute("ALTER TABLE clicks ADD COLUMN device TEXT NOT NULL DEFAULT 'unknown'")

    def close(self) -> None:
        self.db.close()

    def add(self, clicks: Iterable[Click] = (), moves: Iterable[Move] = (), keys: Iterable[Keys] = ()) -> None:
        with self.db:
            self.db.executemany("INSERT INTO clicks VALUES (?,?,?,?,?,?,?,?)", clicks)
            self.db.executemany("INSERT INTO moves VALUES (?,?,?)", moves)
            self.db.executemany(
                "INSERT INTO keys VALUES (?,?,?) ON CONFLICT (ts, device) DO UPDATE SET n = n + excluded.n", keys
            )

    def add_screens(self, ts: float, screens: List[Rect]) -> None:
        with self.db:
            self.db.execute("INSERT INTO screens VALUES (?,?)", (ts, json.dumps(screens)))

    def load_day(self, day: date) -> Day:
        span = day_bounds(day)
        where = "WHERE ts >= ? AND ts < ? ORDER BY ts"
        clicks = [Click(*r) for r in self.db.execute(f"SELECT * FROM clicks {where}", span)]
        moves = [Move(*r) for r in self.db.execute(f"SELECT * FROM moves {where}", span)]

        # Every layout in effect during the day: the last one before it plus any changes within it.
        rows = self.db.execute(
            "SELECT layout FROM screens WHERE ts < ? ORDER BY ts DESC LIMIT 1", (span[0],)
        ).fetchall()
        rows += self.db.execute(f"SELECT layout FROM screens {where}", span).fetchall()
        screens: List[Rect] = []
        for (layout,) in rows:
            for rect in json.loads(layout):
                if tuple(rect) not in screens:
                    screens.append(tuple(rect))
        keys = [Keys(*r) for r in self.db.execute(f"SELECT * FROM keys {where}", span)]
        return Day(day, clicks, moves, screens, keys)

    def days_with_data(self) -> List[date]:
        query = " UNION ".join(
            f"SELECT date(ts, 'unixepoch', 'localtime') FROM {t}" for t in ("clicks", "moves", "keys")
        )
        return sorted(date.fromisoformat(row[0]) for row in self.db.execute(query))

    def key_total(self, day: date) -> int:
        query = "SELECT COALESCE(SUM(n), 0) FROM keys WHERE ts >= ? AND ts < ?"
        return self.db.execute(query, day_bounds(day)).fetchone()[0]

    # ---------- Claude Code sessions ----------

    def add_claude(self, messages, replies, events, file=None) -> None:
        """Add what one log file held. Anything older than the last purge stays deleted."""
        with self.db:
            row = self.db.execute("SELECT value FROM settings WHERE name = 'purged_before'").fetchone()
            since = row[0] if row else 0
            self.db.executemany(
                "INSERT OR IGNORE INTO claude_messages VALUES (?,?,?,?)", [r for r in messages if r[2] >= since]
            )
            self.db.executemany(  # a reply is logged several times while it grows; keep the largest count
                "INSERT INTO claude_replies VALUES (?,?,?,?) "
                "ON CONFLICT (id) DO UPDATE SET tokens = MAX(tokens, excluded.tokens)",
                [r for r in replies if r[2] >= since],
            )
            self.db.executemany(
                "INSERT OR IGNORE INTO claude_events VALUES (?,?,?,?)", [r for r in events if r[2] >= since]
            )
            if file:
                self.db.execute("INSERT OR REPLACE INTO claude_files VALUES (?,?,?)", file)

    def claude_files(self) -> dict:
        return {key: (size, mtime) for key, size, mtime in self.db.execute("SELECT * FROM claude_files")}

    def claude_totals(self) -> Tuple[int, int]:
        """(sessions with a message from you, messages)"""
        query = "SELECT COUNT(DISTINCT session), COUNT(*) FROM claude_messages"
        return tuple(self.db.execute(query).fetchone())

    def claude_rows(self, until: float) -> Tuple[list, list, list]:
        """Messages, replies and events before `until`, each in time order."""
        return tuple(
            self.db.execute(f"SELECT * FROM {t} WHERE ts < ? ORDER BY ts, id", (until,)).fetchall()
            for t in CLAUDE_TABLES
        )

    def key_slots(self, until: float) -> List[Tuple[float, int]]:
        query = "SELECT ts, SUM(n) FROM keys WHERE ts < ? GROUP BY ts ORDER BY ts"
        return self.db.execute(query, (until,)).fetchall()

    def counts(self, day: date) -> Tuple[int, int]:
        span = day_bounds(day)
        query = "SELECT COUNT(*) FROM {} WHERE ts >= ? AND ts < ?"
        return tuple(self.db.execute(query.format(t), span).fetchone()[0] for t in ("clicks", "moves"))

    def purge(self, before: Optional[date] = None) -> int:
        """Delete events (all of them, or those before a day). Returns rows removed."""
        removed = 0
        cut = day_bounds(before)[0] if before else None
        with self.db:
            for table in ("clicks", "moves", "keys", "screens", *CLAUDE_TABLES):
                if cut is None:
                    cur = self.db.execute(f"DELETE FROM {table}")
                else:
                    cur = self.db.execute(f"DELETE FROM {table} WHERE ts < ?", (cut,))
                removed += cur.rowcount
            # so that reading the Claude logs again does not bring deleted sessions back
            self.db.execute(
                "INSERT INTO settings VALUES ('purged_before', ?) "
                "ON CONFLICT (name) DO UPDATE SET value = MAX(value, excluded.value)",
                (cut if cut is not None else clock.time(),),
            )
        self.db.execute("VACUUM")
        return removed
