import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import pytest

from clickdust import backends, claude, cli, demo, paths, probe, tracker
from clickdust.landscape import export, model, site
from clickdust.lock import InstanceLock
from clickdust.render import STYLES, render
from clickdust.store import Click, Day, Keys, Move, Store
from clickdust.tracker import Recorder

DAY = date(2026, 3, 14)
NOON = datetime(2026, 3, 14, 12).timestamp()


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLICKDUST_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))  # never read the real session logs


class Clock:
    now = NOON

    def __call__(self):
        return self.now


def test_recorder_pairs_press_and_release():
    clock = Clock()
    rec = Recorder(clock=clock)
    rec.on_click(10, 20, "left", True)
    clock.now += 0.5
    rec.on_click(60, 20, "left", False)
    store = Store(paths.db())
    rec.flush(store)
    assert store.load_day(DAY).clicks == [Click(NOON, 10, 20, "left", 60, 20, 0.5)]


def test_recorder_throttles_moves_and_can_disable_trail():
    clock = Clock()
    rec = Recorder(clock=clock)
    rec.on_move(0, 0)
    rec.on_move(100, 0)  # too soon
    clock.now += 1
    rec.on_move(1, 0)  # too close
    rec.on_move(100, 0)
    assert rec.moves.qsize() == 2
    quiet = Recorder(trail=False, clock=clock)
    quiet.on_move(5, 5)
    assert quiet.moves.qsize() == 0


def test_held_button_is_kept_on_shutdown():
    rec = Recorder(clock=Clock())
    rec.on_click(1, 2, "left", True)
    rec.release_all()
    assert rec.clicks.qsize() == 1


def test_load_day_filters_by_local_day_and_keeps_earlier_screen_layout():
    store = Store(paths.db())
    store.add_screens(NOON - 3 * 86400, [(0, 0, 100, 100)])
    store.add(
        [Click(NOON, 1, 1, "left", 1, 1, 0.1), Click(NOON + 86400, 2, 2, "left", 2, 2, 0.1)],
        [Move(NOON - 86400, 3, 3)],
    )
    day = store.load_day(DAY)
    assert len(day.clicks) == 1 and day.moves == [] and day.screens == [(0, 0, 100, 100)]


def test_purge_before_keeps_later_days():
    store = Store(paths.db())
    store.add([Click(NOON - 86400, 1, 1, "left", 1, 1, 0.1), Click(NOON, 2, 2, "left", 2, 2, 0.1)])
    assert store.purge(DAY) == 1
    assert store.counts(DAY) == (1, 0)


@pytest.mark.parametrize("style", list(STYLES))
@pytest.mark.parametrize("day", [demo.make(DAY), Day(DAY)], ids=["full", "empty"])
def test_every_style_renders_valid_svg(style, day):
    root = ET.fromstring(render(day, style))
    assert root.tag.endswith("svg")


def test_negative_monitor_coordinates_stay_inside_the_frame():
    day = Day(DAY, clicks=[Click(NOON, -500, -300, "left", -500, -300, 0.1)], screens=[(0, 0, 100, 100)])
    x, y, w, h = map(float, ET.fromstring(render(day)).get("viewBox").split())
    assert x < -500 and y < -300 and x + w > 100 and y + h > 100


def test_lock_allows_one_holder():
    first, second = InstanceLock(paths.lock_file()), InstanceLock(paths.lock_file())
    assert first.acquire()
    assert second.is_held() and not second.acquire()
    first.release()
    assert not second.is_held()


def test_cli_render_and_demo(tmp_path, capsys):
    assert cli.main(["render", "--out", str(tmp_path)]) == 1  # nothing recorded
    assert cli.main(["demo", "--out", str(tmp_path / "demo")]) == 0
    assert len(list((tmp_path / "demo").glob("*.svg"))) == len(STYLES)
    store = Store(paths.db())
    store.add([Click(datetime.now().timestamp(), 1, 1, "left", 1, 1, 0.1)])
    assert cli.main(["render", "--style", "all", "--out", str(tmp_path / "real")]) == 0


# ---------- keyboard rhythm and storage ----------


def test_keys_are_only_counted_per_ten_second_slot():
    clock = Clock()
    rec = Recorder(clock=clock)
    for _ in range(3):
        rec.on_key("ext")
    rec.on_key("int")
    store = Store(paths.db())
    rec.flush(store)
    clock.now += 5
    rec.on_key("ext")  # same slot, written in a later flush
    rec.flush(store)
    clock.now += 10
    rec.on_key("ext")
    rec.flush(store)
    assert store.load_day(DAY).keys == [Keys(NOON, "ext", 4), Keys(NOON, "int", 1), Keys(NOON + 10, "ext", 1)]
    columns = [row[1] for row in store.db.execute("PRAGMA table_info(keys)")]
    assert columns == ["ts", "device", "n"]  # nowhere to put which key


def test_database_from_version_0_1_gains_the_device_column():
    old = sqlite3.connect(paths.db())
    old.execute("CREATE TABLE clicks (ts REAL, x REAL, y REAL, button TEXT, x2 REAL, y2 REAL, held REAL)")
    old.execute("INSERT INTO clicks VALUES (?, 1, 1, 'left', 1, 1, 0.1)", (NOON,))
    old.commit()
    old.close()
    assert Store(paths.db()).load_day(DAY).clicks[0].device == "unknown"


# ---------- reading Claude Code logs ----------

SECRET = "please-never-store-this"


def stamp(ts):
    return datetime.fromtimestamp(ts).astimezone().isoformat()


def said(uuid, ts, text=SECRET, **extra):
    record = {"type": "user", "uuid": uuid, "timestamp": stamp(ts), "message": {"content": text}}
    return {**record, "origin": {"kind": "human"}, **extra}


def answered(message_id, ts, tokens):
    message = {"id": message_id, "usage": {"output_tokens": tokens}, "content": [{"type": "text", "text": SECRET}]}
    return {"type": "assistant", "uuid": f"{message_id}-{tokens}", "timestamp": stamp(ts), "message": message}


def write_log(tmp_path, name, records):
    path = tmp_path / "claude" / "projects" / "-secret-project" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records) + '{"half a li')
    return path


def test_harvest_keeps_numbers_only(tmp_path):
    write_log(
        tmp_path,
        "session-a.jsonl",
        [
            said("m1", NOON, "x" * 120 + "<system-reminder>injected text</system-reminder>"),
            answered("r1", NOON + 5, 10),
            answered("r1", NOON + 6, 400),  # the same reply, logged again as it grew
            said("m2", NOON + 60, "y" * 9000),
            said("m3", NOON + 90, promptSource="suggestion_accepted"),
            said("tool", NOON + 95, origin={"kind": "task-notification"}),
            said("meta", NOON + 96, isMeta=True),
            said("side", NOON + 97, isSidechain=True),
            {"type": "system", "subtype": "compact_boundary", "uuid": "c1", "timestamp": stamp(NOON + 99)},
        ],
    )
    write_log(tmp_path, "session-a/subagents/agent-1.jsonl", [answered("r9", NOON + 70, 100), said("x", NOON + 71)])
    store = Store(paths.db())
    assert claude.harvest(store) == 3
    assert claude.harvest(store) == 0  # unchanged files are skipped
    messages, replies, events = store.claude_rows(NOON + 10_000)
    assert [m[3] for m in messages] == [120, claude.PASTE_CAP, 0]
    assert sum(r[3] for r in replies) == 500 and len({m[1] for m in messages} | {r[1] for r in replies}) == 1
    assert sorted(e[3] for e in events) == ["compact", "helper"]
    dump = "\n".join(store.db.iterdump())
    assert SECRET not in dump and "secret-project" not in dump and "session-a" not in dump


def test_old_log_formats_are_recognised_by_prompt_source():
    typed = {"promptSource": "typed", "timestamp": stamp(NOON), "type": "user", "uuid": "u", "message": {"content": "hi"}}
    system = {**typed, "uuid": "v", "promptSource": "system"}
    found = claude.parse([json.dumps(typed), json.dumps(system), "not json", "[1]"], "s")
    assert [m[0] for m in found.messages] == ["u"]


def test_sessions_survive_when_the_log_is_deleted_and_stay_deleted_after_purge(tmp_path):
    log = write_log(tmp_path, "s.jsonl", [said("m1", NOON)])
    store = Store(paths.db())
    claude.harvest(store)
    log.unlink()
    claude.harvest(store)
    assert store.claude_totals() == (1, 1)
    write_log(tmp_path, "s.jsonl", [said("m1", NOON)])
    assert store.purge() >= 1
    log.write_text(log.read_text() + "\n")
    claude.harvest(store)
    assert store.claude_totals() == (0, 0)


# ---------- from numbers to trees ----------


def planted(store, session, when, count=1, chars=100, tokens=1000, gap=60):
    ts = when.timestamp()
    store.add_claude(
        [(f"{session}-m{i}", session, ts + i * gap, chars) for i in range(count)],
        [(f"{session}-r{i}", session, ts + i * gap + 1, tokens) for i in range(count)],
        [],
    )


def test_leaf_equation_is_per_message():
    assert model.leaves(0, 0) == (3, 0)
    assert model.leaves(400, 9000) == (11, 6)


def test_keys_before_a_message_replace_its_length_and_count_once():
    messages = [("a", "s", NOON, 50), ("b", "s", NOON + 100, 50), ("c", "t", NOON + 5000, 70)]
    slots = [(NOON - 400, 999), (NOON - 200, 30), (NOON + 20, 40), (NOON + 4000, 999)]
    assert model.typed_before(messages, slots) == [30, 40, 70]  # too old a slot is ignored


def test_a_session_is_one_tree_that_grows_in_the_month_it_was_planted():
    store = Store(paths.db())
    planted(store, "long", datetime(2026, 3, 30, 10), count=2, gap=3 * 86400)
    planted(store, "short", datetime(2026, 4, 2, 10))
    march, april = model.build_all(store, today=date(2026, 4, 10))
    [tree] = march["trees"]
    assert [m[3] for m in tree["msgs"]] == [0, 3] and tree["msgs"][1][2] == pytest.approx(30.99)
    assert tree["msgs"][0][:2] == [7, 2] and tree["facts"]["tokens"] == 2000
    assert len(april["trees"]) == 1 and april["through"] == 10 and march["through"] == 31


def test_animals_and_ground():
    store = Store(paths.db())
    planted(store, "focus", datetime(2026, 3, 2, 10), count=8, gap=500)  # 58 minutes
    planted(store, "late", datetime(2026, 3, 11, 1))
    planted(store, "weekend", datetime(2026, 3, 15, 12))
    store.add([click(datetime(2026, 3, 2, 12).timestamp() + i) for i in range(100)])
    [month] = model.build_all(store, today=date(2026, 3, 22))
    assert month["birds"] == [2]
    assert [(t["day"], t["owls"], t["facts"]["late"]) for t in month["trees"]] == [(2, [], []), (11, [0], ["01:00"]), (15, [], [])]
    assert month["deer"] == [7]  # 14-15 had a message; 21-22 is not over yet
    assert month["fallen"][1] == 10 and sum(month["fallen"]) == 10
    assert len(month["claude"]) == 31 and sum(month["claude"]) == sum(t["facts"]["tokens"] for t in month["trees"]) > 0
    assert month["claude"][1] == month["trees"][0]["facts"]["tokens"]


def click(ts, device="ext"):
    return Click(ts, 5, 5, "left", 5, 5, 0.1, device)


def test_publishing_stops_before_this_week():
    store = Store(paths.db())
    planted(store, "old", datetime(2026, 3, 2, 10))
    planted(store, "old", datetime(2026, 3, 10, 10))
    planted(store, "new", datetime(2026, 3, 9, 10))
    store.add(keys=[Keys(datetime(2026, 3, 9, 9).timestamp(), "ext", 4000)])
    [month] = model.build_all(store, today=date(2026, 3, 10), until=date(2026, 3, 9))
    assert len(month["trees"]) == 1 and month["through"] == 8 and sum(month["daily"]) == 100
    assert model.build_all(store, today=date(2026, 3, 4), until=date(2026, 3, 2)) == []


def test_sweeps_are_long_movements_only():
    screen = [(0, 0, 1000, 1000)]
    moves = [Move(NOON, 0, 0), Move(NOON + 0.1, 900, 900), Move(NOON + 5, 10, 10), Move(NOON + 5.1, 20, 20)]
    assert model.sweeps_of(Day(DAY, moves=moves, screens=screen)) == [[0.0, 0.0, 0.9, 0.9]]


def test_sweeps_treat_sideways_and_up_the_same_on_a_wide_desktop():
    screen = [(0, 0, 4000, 1000)]  # diagonal 4123, so 619 points are needed either way
    def swept(x, y):
        return model.sweeps_of(Day(DAY, moves=[Move(NOON, 0, 0), Move(NOON + 0.1, x, y)], screens=screen))
    assert not swept(600, 0) and not swept(0, 600)
    assert swept(700, 0) and swept(0, 700)
    [[x1, y1, x2, y2]] = swept(800, 800)
    assert x2 - x1 == pytest.approx(y2 - y1)  # a 45 degree move stays 45 degrees


def test_public_sweeps_span_the_whole_month_and_carry_no_position():
    month = sample_month()
    month["sweeps"] = [[0.4, 0.2, 0.4 + i / 1000, 0.2] for i in range(170)]
    public = export.reduce(month)["sweeps"]
    assert len(public) == 120 and public[-1][2] == pytest.approx(0.15)  # from the end of the month
    assert all(sweep[:2] == [0, 0] for sweep in public)


# ---------- publishing ----------


def sample_month():
    store = Store(paths.db())
    planted(store, "session-name", datetime(2026, 3, 2, 9, 47, 13), count=3, chars=1234, tokens=56789)
    store.add(keys=[Keys(datetime(2026, 3, 3, 15).timestamp(), "int", 777)])
    [month] = model.build_all(store, today=date(2026, 3, 20))
    return month


def test_public_months_carry_no_times_or_raw_counts():
    local = sample_month()
    public = export.reduce(local)
    [tree] = public["trees"]
    assert set(tree) == {"seed", "day", "msgs", "owls"} and public["public"] is True
    assert [m[:2] for m in tree["msgs"]] == [m[:2] for m in local["trees"][0]["msgs"]]
    assert [m[2] for m in tree["msgs"]] == [1.25, 1.5, 1.75]  # order within the day, not the time
    assert all(n % 500 == 0 for n in public["daily"])
    assert all(n % 5000 == 0 for n in public["claude"]) and len(public["claude"]) == public["days"]
    text = json.dumps(public)
    assert not any(secret in text for secret in ("facts", "1234", "3702", "56789", "170367", "777", "session-name"))


def test_publish_writes_a_static_folder_and_keeps_older_months(tmp_path):
    folder = tmp_path / "forest"
    older = folder / "data" / "2025-01.js"
    older.parent.mkdir(parents=True)
    older.write_text("// kept")
    site.publish(folder, [export.reduce(sample_month())], trees="maple")
    assert older.read_text() == "// kept"
    index = (folder / "index.html").read_text()
    assert index.index("data/2025-01.js") < index.index("data/2026-03.js") < index.index("viewer.js")
    assert 'data-trees="maple"' in index
    assert (folder / "viewer.js").exists() and (folder / "viewer.css").exists()


def test_local_page_is_self_contained(tmp_path):
    page = site.write_page(tmp_path / "a.html", [sample_month()], south=True).read_text()
    assert 'data-hemisphere="south"' in page and 'data-trees="season"' in page and "CLICKDUST_MONTHS" in page
    assert "src=" not in page and "<!--" not in page


def test_publish_command_refuses_to_leave_the_site(tmp_path, capsys):
    assert cli.main(["publish", "--site", str(tmp_path / "missing")]) == 1
    for folder in ("..", "/etc", "a/../.."):
        assert cli.main(["publish", "--site", str(tmp_path), "--folder", folder]) == 1


def test_publish_command_reads_logs_writes_only_its_folder_and_runs_no_git(tmp_path, capsys):
    long_ago = datetime.combine(date.today() - timedelta(days=14), datetime.min.time()).timestamp() + 36000
    write_log(tmp_path, "s.jsonl", [said("m1", long_ago)])
    web = tmp_path / "web"
    web.mkdir()
    assert cli.main(["publish", "--site", str(web), "--no-claude"]) == 1  # nothing saved yet
    assert cli.main(["publish", "--site", str(web)]) == 0
    assert [p.name for p in web.iterdir()] == ["forest"]
    out = capsys.readouterr().out
    assert "1 trees" in out and "Nothing is public yet" in out


def test_harvest_and_status_commands(tmp_path, capsys):
    write_log(tmp_path, "s.jsonl", [said("m1", NOON)])
    assert cli.main(["harvest"]) == 0 and cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Saved 1 new messages" in out and "1 trees" in out


def test_landscape_demo_builds_a_page(tmp_path):
    assert cli.main(["landscape", "--demo", "--out", str(tmp_path / "demo.html")]) == 0
    assert (tmp_path / "demo.html").stat().st_size > 50_000


def test_landscape_with_nothing_recorded_says_so(capsys):
    assert cli.main(["landscape"]) == 1
    assert "Nothing to draw" in capsys.readouterr().err


# ---------- capture ----------


class FakeBackend:
    notes = []

    def __init__(self, sink, keys):
        self.sink, self.keys, self.closed = sink, keys, False

    def pump(self, seconds):
        if self.keys:
            self.sink.on_key("int")
        self.sink.on_click(1, 2, "left", True, "ext")
        self.sink.on_click(1, 2, "left", False, "ext")
        paths.stop_file().touch()  # ask the tracker to stop after one round

    def alive(self):
        return True

    def close(self):
        self.closed = True


@pytest.mark.parametrize("with_keys", [True, False])
def test_tracker_records_through_a_backend(monkeypatch, with_keys):
    monkeypatch.setattr(backends, "open_backend", FakeBackend)
    monkeypatch.setattr(tracker.signal, "signal", lambda *_: None)
    assert tracker.run(keys=with_keys) == 0
    store = Store(paths.db())
    assert store.key_total(date.today()) == (1 if with_keys else 0)
    assert store.load_day(date.today()).clicks[0].device == "ext"


@pytest.mark.parametrize("sessions, saved", [(True, 1), (False, 0)])
def test_tracker_saves_claude_sessions_unless_told_not_to(tmp_path, monkeypatch, sessions, saved):
    write_log(tmp_path, "s.jsonl", [said("m1", NOON)])
    monkeypatch.setattr(backends, "open_backend", FakeBackend)
    monkeypatch.setattr(tracker.signal, "signal", lambda *_: None)
    assert tracker.run(sessions=sessions) == 0
    assert Store(paths.db()).claude_totals()[1] == saved


def test_probe_report_counts_by_device():
    tally = probe.Tally()
    tally.on_key("int")
    tally.on_click(0, 0, "left", True, "ext")
    tally.on_click(0, 0, "left", False, "ext")
    text = probe.report(tally)
    assert "built-in         1       0       0" in text and "external         0       1       0" in text


def test_probe_explains_missing_keys():
    tally = probe.Tally()
    tally.on_click(0, 0, "left", True, "ext")
    assert "does not have Input Monitoring" in probe.diagnose(tally, False, None)[0]
    assert "Secure Input is switched on by 1Password" in probe.diagnose(tally, True, "1Password")[0]
    assert "tmux kill-server" in probe.diagnose(tally, True, None)[0]


def test_probe_is_quiet_when_everything_arrived():
    tally = probe.Tally()
    for device in ("int", "ext"):
        tally.on_key(device)
        tally.on_move(0, 0, device)
    assert probe.diagnose(tally, True, None) == []


@pytest.mark.parametrize("typed, status", [(True, 0), (False, 1)])
def test_probe_run_fails_without_keys(monkeypatch, capsys, typed, status):
    class Backend(FakeBackend):
        def pump(self, seconds):
            if typed:
                self.sink.on_key("ext")
            self.sink.on_move(1, 1, "ext")

    monkeypatch.setattr(backends, "open_backend", Backend)
    monkeypatch.setattr(probe.doctor, "permission_missing", lambda: False)
    monkeypatch.setattr(probe.doctor, "secure_input_holder", lambda: None)
    assert probe.run(0.05) == status
    assert ("No keys, although permission is granted" in capsys.readouterr().out) == (not typed)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_mac_dispatcher_reads_events_it_is_given():
    """Events are constructed here and handed straight to the handler; none are posted to the system."""
    import Quartz

    from clickdust.backends.macos import Dispatcher

    seen = []

    class Sink:
        def on_key(self, device):
            seen.append(("key", device))

        def on_click(self, x, y, button, pressed, device):
            seen.append(("click", x, y, button, pressed, device))

        def on_move(self, x, y, device):
            seen.append(("move", x, y, device))

    class Devices:
        last = {"keyboard": "int", "pointer": "ext"}

    secure = [False]
    dispatcher = Dispatcher(Sink(), Devices(), lambda: secure[0])
    key = Quartz.CGEventCreateKeyboardEvent(None, 0, True)
    dispatcher.handle(Quartz.kCGEventKeyDown, key)
    Quartz.CGEventSetIntegerValueField(key, Quartz.kCGKeyboardEventAutorepeat, 1)
    dispatcher.handle(Quartz.kCGEventKeyDown, key)  # held key: not counted
    Quartz.CGEventSetIntegerValueField(key, Quartz.kCGKeyboardEventAutorepeat, 0)
    secure[0] = True
    dispatcher.handle(Quartz.kCGEventKeyDown, key)  # password field: not counted
    down = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventRightMouseDown, (30, 40), 1)
    dispatcher.handle(Quartz.kCGEventRightMouseDown, down)
    dispatcher.handle(Quartz.kCGEventMouseMoved, down)
    assert seen == [("key", "int"), ("click", 30.0, 40.0, "right", True, "ext"), ("move", 30.0, 40.0, "ext")]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_device_classification_and_real_device_list():
    from clickdust.backends import hid

    assert hid.classify(True, "FIFO") == "int" and hid.classify(None, "SPI") == "int"
    assert hid.classify(False, "Bluetooth") == "ext" and hid.classify(None, "USB") == "ext"
    assert hid.classify(None, None) == "unknown"
    assert hid.kind_of(0x07) == "keyboard" and hid.kind_of(0x09) == "pointer" and hid.kind_of(0xFF00) is None
    assert all(kind in ("int", "ext", "unknown") for _, kind in hid.DeviceTracker().devices())


def test_autopublish_commits_only_the_forest_folder_and_pushes(tmp_path):
    import subprocess
    def sh(*cmd, cwd=None):
        return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    remote, web = tmp_path / "remote.git", tmp_path / "web"
    sh("git", "init", "--bare", "-b", "master", str(remote))
    sh("git", "clone", str(remote), str(web))
    for key, value in (("user.email", "t@example.com"), ("user.name", "t")):
        sh("git", "config", key, value, cwd=web)
    (web / "about.html").write_text("hi")
    sh("git", "add", ".", cwd=web); sh("git", "commit", "-m", "start", cwd=web); sh("git", "push", "origin", "HEAD:master", cwd=web)
    (web / "notes.txt").write_text("someone's unrelated draft")
    sh("git", "add", "notes.txt", cwd=web)  # staged, but not the forest's business
    long_ago = datetime.combine(date.today() - timedelta(days=14), datetime.min.time()).timestamp() + 36000
    write_log(tmp_path, "s.jsonl", [said("m1", long_ago)])
    assert cli.main(["autopublish", "--site", str(web), "--branch", "master"]) == 0
    assert sh("git", "show", "--name-only", "--format=%s", "HEAD", cwd=web).startswith("forest: new week")
    assert "notes.txt" not in sh("git", "show", "--name-only", "--format=", "HEAD", cwd=web)
    assert sh("git", "rev-parse", "HEAD", cwd=web) == sh("git", "rev-parse", "master", cwd=remote)
    head = sh("git", "rev-parse", "HEAD", cwd=web)
    assert cli.main(["autopublish", "--site", str(web), "--branch", "master"]) == 0  # nothing new: no second commit
    assert sh("git", "rev-parse", "HEAD", cwd=web) == head
    assert cli.main(["autopublish", "--site", str(web), "--branch", "pages"]) == 1  # wrong branch: refuses


def test_start_asks_macos_for_permission_when_it_is_missing(monkeypatch, capsys):
    from clickdust import daemon, doctor
    asked = []
    monkeypatch.setattr(doctor, "permission_missing", lambda: True)
    monkeypatch.setattr(doctor, "request_permission", lambda: asked.append(1) or False)
    monkeypatch.setattr(daemon, "start", lambda **kw: 0)
    assert cli.main(["start"]) == 0
    assert asked and "click Allow" in capsys.readouterr().err
    asked.clear()
    assert cli.main(["start", "--no-keys", "--no-trail"]) == 0  # listening to nothing, so nothing to ask for
    assert not asked


def test_older_claude_code_prompts_without_origin_are_counted():
    from clickdust import claude
    lines = [
        json.dumps({"type": "user", "uuid": "a", "timestamp": "2026-01-01T10:00:00Z", "message": {"content": "hello there"}}),
        json.dumps({"type": "user", "uuid": "b", "timestamp": "2026-01-01T10:01:00Z", "message": {"content": [{"type": "tool_result", "content": "x"}]}}),
        json.dumps({"type": "user", "uuid": "c", "timestamp": "2026-01-01T10:02:00Z", "message": {"content": "[Request interrupted by user]"}}),
        json.dumps({"type": "user", "uuid": "d", "timestamp": "2026-01-01T10:03:00Z", "message": {"content": "<command-name>/clear</command-name>"}}),
    ]
    assert [m[0] for m in claude.parse(lines, "s").messages] == ["a"]


def test_bare_command_prints_the_guide(capsys):
    assert cli.main([]) == 0
    assert "clickdust start" in capsys.readouterr().out


def test_empty_forest_explains_where_it_looked(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLICKDUST_HOME", str(tmp_path / "h"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    assert cli.main(["landscape"]) == 1
    err = capsys.readouterr().err
    assert "No Claude Code logs at" in err and "--demo" in err
