"""Copy numbers out of Claude Code's session logs before Claude Code deletes them.

Claude Code keeps one JSON-lines file per session and removes old ones (30 days by
default). From each file only this is kept:

    your messages   when, and how many characters you typed
    Claude replies  when, and how many output tokens
    events          memory compactions and helper agents

Never stored: message text, session titles, file paths or project names.
"""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import List, NamedTuple, Optional

from .store import Store

PASTE_CAP = 2000  # characters; a longer message is mostly pasted material
HUMAN_SOURCES = ("typed", "queued", "suggestion_accepted")
# blocks the app puts into a message that the person did not type
INJECTED = re.compile(
    r"<(pasted_content|system-reminder|command-[a-z]+|local-command-[a-z]+)\b.*?</\1[^>]*>", re.S
)


class Found(NamedTuple):
    messages: List[tuple]  # id, session, ts, chars
    replies: List[tuple]  # id, session, ts, tokens
    events: List[tuple]  # id, session, ts, kind


def logs_root() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base).expanduser() if base else Path.home() / ".claude") / "projects"


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def _when(record) -> Optional[float]:
    try:
        return datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _typed_by_a_person(record) -> bool:
    if record.get("isSidechain") or record.get("isMeta"):
        return False
    origin = record.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    return kind == "human" or (kind is None and record.get("promptSource") in HUMAN_SOURCES)


def _length(record) -> int:
    if record.get("promptSource") == "suggestion_accepted":
        return 0
    content = (record.get("message") or {}).get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(content, str):
        return 0
    return min(len(INJECTED.sub("", content)), PASTE_CAP)


def parse(lines, session: str, helper: Optional[str] = None) -> Found:
    """Read one log file. `helper` identifies a helper agent's own log."""
    found = Found([], [], [])
    first = None
    for line in lines:
        try:
            record = json.loads(line)
            kind = record.get("type")
        except (ValueError, AttributeError):
            continue  # a line still being written, or not a record
        if kind not in ("user", "assistant", "system"):
            continue
        ts = _when(record)
        if ts is None:
            continue
        first = ts if first is None else min(first, ts)
        if kind == "user" and helper is None and record.get("uuid") and _typed_by_a_person(record):
            found.messages.append((record["uuid"], session, ts, _length(record)))
        elif kind == "assistant":
            message = record.get("message") or {}
            tokens = (message.get("usage") or {}).get("output_tokens")
            if message.get("id") and isinstance(tokens, int):
                found.replies.append((message["id"], session, ts, tokens))
        elif kind == "system" and record.get("subtype") == "compact_boundary" and record.get("uuid"):
            found.events.append((record["uuid"], session, ts, "compact"))
    if helper and first is not None:
        found.events.append((helper, session, first, "helper"))
    return found


def harvest(store: Store, root: Optional[Path] = None) -> int:
    """Read every log that changed since last time. Returns the number of new messages."""
    root = root or logs_root()
    if not root.is_dir():
        return 0
    files = []
    for path in root.rglob("*.jsonl"):
        try:
            info = path.stat()
        except OSError:
            continue
        files.append((info.st_mtime, info.st_size, path))

    before = store.claude_totals()[1]
    known = store.claude_files()
    for mtime, size, path in sorted(files):  # oldest first, so a resumed copy does not claim old messages
        parts = path.relative_to(root).parts
        key = _short_hash("/".join(parts))
        if known.get(key) == (size, mtime):
            continue
        if "subagents" in parts and len(parts) > 2:
            session, helper = parts[1], key
        else:
            session, helper = path.stem, None
        try:
            with open(path, encoding="utf-8", errors="replace") as lines:
                found = parse(lines, _short_hash(session), helper)
        except OSError:
            continue
        store.add_claude(found.messages, found.replies, found.events, (key, size, mtime))
    return store.claude_totals()[1] - before
