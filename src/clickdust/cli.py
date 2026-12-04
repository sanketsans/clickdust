"""Command line interface."""

import argparse
import shlex
import sys
import webbrowser
from datetime import date, timedelta
from pathlib import Path

from . import __version__, claude, daemon, demo, doctor, paths, probe, tracker
from . import weekly
from .landscape import demo as sample_events
from .landscape import export, model, site
from .render import STYLES, render
from .store import Store


def parse_day(text: str) -> date:
    if text == "today":
        return date.today()
    if text == "yesterday":
        return date.today() - timedelta(days=1)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected today, yesterday or YYYY-MM-DD, got {text!r}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="clickdust", description="Your Claude Code sessions grow an ink forest.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")

    for name, text in (("start", "record in the background"), ("run", "record in this terminal")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--no-trail", action="store_true", help="do not record cursor movement")
        sub.add_argument("--no-keys", action="store_true", help="do not count key presses")
        sub.add_argument("--no-claude", action="store_true", help="do not read Claude Code session logs")
    test = commands.add_parser("probe", help="short live test of what can be seen; saves nothing")
    test.add_argument("--seconds", type=float, default=30)

    scene = commands.add_parser("landscape", help="build your forest page")
    scene.add_argument("--open", action="store_true", help="open it in a browser")
    scene.add_argument("--demo", action="store_true", help="use made-up data")
    scene.add_argument("--out", type=Path, help="output HTML file")

    share = commands.add_parser("publish", help="write finished weeks into a website folder")
    share.add_argument("--site", type=Path, required=True, help="your website's folder, e.g. a GitHub Pages checkout")
    share.add_argument("--folder", default="forest", help="sub-folder to write (default: forest)")
    share.add_argument("--include-this-week", action="store_true",
                       help="also publish the week still in progress, up to today (default: only finished weeks)")
    for sub in (scene, share):
        sub.add_argument("--trees", choices=("season", "maple"), default="season",
                         help="a tree for each season (default), or maple all year")
        sub.add_argument("--south", action="store_true", help="southern hemisphere seasons")
        sub.add_argument("--no-claude", action="store_true", help="do not read Claude Code session logs first")
    weekly.add_commands(commands)
    commands.add_parser("harvest", help="save numbers from Claude Code session logs now")
    commands.add_parser("stop", help="stop recording")
    commands.add_parser("status", help="is it recording, and today's counts")
    check = commands.add_parser("doctor", help="check permissions and setup")
    check.add_argument("--request", action="store_true", help="macOS: ask for the permission")

    draw = commands.add_parser("render", help="draw a day")
    draw.add_argument("--date", type=parse_day, default="today", help="today, yesterday or YYYY-MM-DD")
    draw.add_argument("--style", choices=[*STYLES, "all"], default="dots")
    draw.add_argument("--out", type=Path, default=Path("."), help="output folder")
    draw.add_argument("--bare", action="store_true", help="no caption or colour key")
    draw.add_argument("--open", action="store_true", help="open the result in a browser")

    sample = commands.add_parser("demo", help="draw a made-up day in every style")
    sample.add_argument("--out", type=Path, default=Path("clickdust-demo"))
    sample.add_argument("--open", action="store_true")

    purge = commands.add_parser("purge", help="delete recorded data")
    which = purge.add_mutually_exclusive_group(required=True)
    which.add_argument("--all", action="store_true")
    which.add_argument("--before", type=parse_day, help="delete days before this one")
    purge.add_argument("--yes", action="store_true", help="do not ask")
    return parser


def write(day, styles, folder: Path, caption=True, open_it=False, prefix="clickdust") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for style in styles:
        target = folder / f"{prefix}-{day.date}-{style}.svg"
        target.write_text(render(day, style, caption=caption), encoding="utf-8")
        print(target)
        if open_it:
            webbrowser.open(target.resolve().as_uri())


def gather(store, args) -> None:
    if not args.no_claude:
        claude.harvest(store)


def landscape(args) -> int:
    if args.demo:
        store = Store(Path(":memory:"))
        sample_events.fill(store, date.today())
    else:
        store = Store(paths.db())
    try:
        if not args.demo:
            gather(store, args)
        months = model.build_all(store)
    finally:
        store.close()
    if not months:
        print("Nothing to draw yet.", file=sys.stderr)
        if not args.no_claude:
            print(claude.explain(), file=sys.stderr)
        print("To see what it looks like first: clickdust landscape --demo --open", file=sys.stderr)
        return 1
    default = paths.home() / ("forest-demo.html" if args.demo else "forest.html")
    page = site.write_page(args.out or default, months, south=args.south, trees=args.trees)
    print(page)
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def publish(args) -> int:
    root = args.site.expanduser()
    if not root.is_dir():
        print(f"No such website folder: {root}", file=sys.stderr)
        return 1
    relative = Path(args.folder)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        print("--folder must be a sub-folder of the website, such as forest", file=sys.stderr)
        return 1
    until = date.today() if args.include_this_week else date.today() - timedelta(days=date.today().weekday())
    store = Store(paths.db())
    try:
        gather(store, args)
        months = model.build_all(store, until=until)
    finally:
        store.close()
    if not months:
        print("No finished week to publish yet. A week is published from the Monday after it ends.", file=sys.stderr)
        return 1
    public = [export.reduce(m) for m in months]
    written = site.publish(root / relative, public, south=args.south, trees=args.trees)
    quoted = shlex.quote(str(root))
    print(f"Wrote {len(written)} files to {root / relative}. Nothing is public yet.")
    for month in public:
        print(f"  {month['month']}: {len(month['trees'])} trees, up to day {month['through']}")
    print("Review, then publish:")
    print(f"  git -C {quoted} status --short {shlex.quote(str(relative))}")
    print(f"  git -C {quoted} add {shlex.quote(str(relative))}")
    print(f"  git -C {quoted} diff --cached --stat")
    print(f"  git -C {quoted} commit -m 'forest: new week' -- {shlex.quote(str(relative))}")
    print(f"  git -C {quoted} push")
    return 0


GUIDE = """clickdust: your Claude Code sessions grow an ink forest.

  1. clickdust start                      record in the background (macOS asks once for Input Monitoring)
  2. clickdust landscape --open           build your forest and open it in the browser
  3. clickdust landscape --demo --open    just look first, with made-up data

  clickdust status      is it recording, and what has been saved
  clickdust publish     put the forest on your website:  clickdust publish --help
  clickdust --help      every command

Docs: https://github.com/sanketsans/clickdust
"""

NEXT_STEPS = """
Next: open your forest any time with
  clickdust landscape --open
Check on it with  clickdust status   Stop with  clickdust stop"""


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        print(GUIDE)
        return 0
    if args.command in ("start", "run") and doctor.permission_missing():
        if args.command == "start" and not (args.no_keys and args.no_trail) and not doctor.request_permission():
            print(doctor.ASK_NOTE, file=sys.stderr)
        else:
            print(f"Warning: macOS may record nothing yet.\n{doctor.PERMISSION_HINT}", file=sys.stderr)
    if args.command == "start":
        code = daemon.start(trail=not args.no_trail, keys=not args.no_keys, sessions=not args.no_claude)
        if code == 0:
            if not args.no_claude and not any(claude.logs_root().rglob("*.jsonl")):
                print("\nNote: " + claude.explain())
            print(NEXT_STEPS)
        return code
    if args.command == "run":
        return tracker.run(trail=not args.no_trail, keys=not args.no_keys, sessions=not args.no_claude)
    if args.command == "probe":
        return probe.run(args.seconds)
    if args.command == "landscape":
        return landscape(args)
    if args.command == "publish":
        return publish(args)
    if args.command == "autopublish":
        return weekly.run(args)
    if args.command == "schedule":
        if not args.remove and not args.site:
            print("--site is required", file=sys.stderr)
            return 1
        return weekly.schedule(args)
    if args.command == "stop":
        return daemon.stop()
    if args.command == "doctor":
        return doctor.run(request=args.request)
    if args.command == "demo":
        write(demo.make(date.today()), STYLES, args.out, open_it=args.open, prefix="demo")
        return 0

    if args.command == "purge" and not args.yes:
        scope = "ALL recorded data" if args.all else f"data before {args.before}"
        if input(f"Permanently delete {scope}? [y/N] ").strip().lower() != "y":
            print("Nothing deleted.")
            return 1

    store = Store(paths.db())
    try:
        if args.command == "status":
            clicks, moves = store.counts(date.today())
            print(f"tracker : {'running' if daemon.is_running() else 'not running'}")
            print(f"today   : {store.key_total(date.today()):,} keys, {clicks:,} clicks, {moves:,} trail points")
            sessions, messages = store.claude_totals()
            print(f"forest  : {sessions:,} trees (Claude sessions), {messages:,} messages saved")
            if not messages:
                print("          " + claude.explain())
            print(f"data    : {paths.db()}")
        elif args.command == "harvest":
            new = claude.harvest(store)
            sessions, messages = store.claude_totals()
            print(f"Saved {new:,} new messages. {sessions:,} trees and {messages:,} messages in total.")
        elif args.command == "purge":
            print(f"Deleted {store.purge(args.before):,} rows.")
        else:
            day = store.load_day(args.date)
            if not day.clicks and not day.moves:  # the dot styles draw pointer data only
                print(f"No data for {args.date}. Is the tracker running? (clickdust status)", file=sys.stderr)
                return 1
            styles = STYLES if args.style == "all" else [args.style]
            write(day, styles, args.out, caption=not args.bare, open_it=args.open)
    finally:
        store.close()
    return 0
