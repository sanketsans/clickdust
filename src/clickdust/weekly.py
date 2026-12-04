"""Publish the finished week to a website repository by itself, once a week.

`clickdust publish` only writes files. This is the one command that runs git: it pulls,
publishes, commits only the forest folder and pushes. `schedule` installs a macOS
LaunchAgent that runs it every Monday morning (a missed run happens when the Mac wakes).
"""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import paths

LABEL = "com.clickdust.autopublish"
AGENT = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
DAYS = {"sunday": 0, "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6}


def log(text: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M} {text}"
    print(line)
    with open(paths.home() / "autopublish.log", "a") as handle:
        handle.write(line + "\n")


def git(site: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(site), *args], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def run(args) -> int:
    site, folder = args.site.expanduser(), args.folder
    try:
        if git(site, "rev-parse", "--abbrev-ref", "HEAD") != args.branch:
            raise RuntimeError(f"the website is not on branch {args.branch}, so nothing was published")
        git(site, "pull", "--ff-only", "--quiet")
        from . import cli

        wrote = cli.main(["publish", "--site", str(site), "--folder", folder, "--trees", args.trees] + (["--south"] if args.south else []))
        if wrote:
            log("nothing to publish yet (no finished week)")
            return 0
        if not git(site, "status", "--porcelain", "--", folder):
            log("already up to date")
            return 0
        git(site, "add", "--", folder)
        git(site, "commit", "--quiet", "-m", "forest: new week", "--", folder)  # only this folder, whatever else is staged
        git(site, "push", "--quiet")
        log(f"pushed {git(site, 'rev-parse', '--short', 'HEAD')}")
        return 0
    except RuntimeError as problem:
        log(f"stopped: {problem}")
        return 1


def schedule(args) -> int:
    if sys.platform != "darwin":
        print("schedule works on macOS only. Elsewhere, run `clickdust autopublish` from cron or a systemd timer.", file=sys.stderr)
        return 1
    uid = str(os.getuid())
    if args.remove:
        subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LABEL}"], capture_output=True)
        AGENT.unlink(missing_ok=True)
        print("Removed the weekly publish.")
        return 0
    site = args.site.expanduser().resolve()
    if not (site / ".git").exists():
        print(f"{site} is not a git checkout.", file=sys.stderr)
        return 1
    command = [sys.executable, "-m", "clickdust", "autopublish", "--site", str(site), "--folder", args.folder, "--branch", args.branch, "--trees", args.trees] + (["--south"] if args.south else [])
    plist = {
        "Label": LABEL,
        "ProgramArguments": command,
        "StartCalendarInterval": {"Weekday": DAYS[args.day], "Hour": args.hour, "Minute": 0},
        "StandardOutPath": str(paths.home() / "autopublish.out"),
        "StandardErrorPath": str(paths.home() / "autopublish.out"),
        "EnvironmentVariables": {"PATH": ":".join(dict.fromkeys([str(Path(shutil.which("git") or "/usr/bin/git").parent), "/usr/bin", "/bin", "/opt/homebrew/bin", "/usr/local/bin"]))},
    }
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    with open(AGENT, "wb") as handle:
        plistlib.dump(plist, handle)
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LABEL}"], capture_output=True)
    done = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(AGENT)], capture_output=True, text=True)
    if done.returncode:
        print(f"Wrote {AGENT} but could not load it: {done.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Scheduled: every {args.day.title()} at {args.hour:02d}:00 it pulls {site}, publishes the finished week, and pushes {args.folder}/.")
    print(f"Log: {paths.home() / 'autopublish.log'}   Stop it with: clickdust schedule --remove")
    return 0


def add_commands(commands) -> None:
    def common(sub):
        sub.add_argument("--folder", default="forest", help="sub-folder of the website (default: forest)")
        sub.add_argument("--branch", default="master", help="the branch GitHub Pages builds (default: master)")
        sub.add_argument("--trees", choices=("season", "maple"), default="season")
        sub.add_argument("--south", action="store_true", help="southern hemisphere seasons")
    auto = commands.add_parser("autopublish", help="pull, publish the finished week, commit the forest folder and push")
    auto.add_argument("--site", type=Path, required=True, help="your website's git checkout")
    common(auto)
    plan = commands.add_parser("schedule", help="run autopublish every week (macOS LaunchAgent)")
    plan.add_argument("--site", type=Path, help="your website's git checkout")
    plan.add_argument("--day", choices=list(DAYS), default="monday")
    plan.add_argument("--hour", type=int, choices=range(24), default=9, metavar="0-23")
    plan.add_argument("--remove", action="store_true", help="stop the weekly publish")
    common(plan)
