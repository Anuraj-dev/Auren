"""Auren speaking first (src/auren/proactive/): the quiet rules, the queue, reminders, events, the briefing,
and how the daemon says it all. No desktop, no model and no clock: the probes, the event sources, the
one-off model call and the time are all given here, and the engine's rounds are run one by one."""

import asyncio
import datetime as dt
import json
import logging
import sys
import threading
import types

import pytest

from auren import daemon, memory, settings
from auren.brain import BrainError, Interrupted, UsageLimit
from auren.proactive import briefing, scheduler
from auren.proactive import engine as engine_mod
from auren.proactive import state as record
from auren.proactive.events import POLL_EVERY, Events, failed_services
from auren.proactive.oneoff import OneOff
from auren.proactive.queue import Queue, merge
from auren.proactive.quiet import Quiet, dnd, fullscreen, locked, mic
from auren.tools import Runtime

linux = pytest.mark.skipif(sys.platform == "darwin", reason="speaking first is Linux only")
DAY = dt.datetime(2026, 11, 30, 9, 0)            # a Monday morning, local time


def at(h, m=0, days=0) -> float:
    return (DAY.replace(hour=h, minute=m) + dt.timedelta(days=days)).timestamp()


# --- the quiet rules ----------------------------------------------------------------------------------

def runner(answers: dict):
    """A fake command runner: the first word or two of the command -> (exit code, stdout)."""
    calls = []

    def run(cmd):
        calls.append(cmd)
        for k, v in answers.items():
            if cmd[:len(k.split())] == k.split():
                if isinstance(v, Exception):
                    raise v
                return v
        raise FileNotFoundError(cmd[0])
    run.calls = calls
    return run


def has(*names):
    return lambda n: n in names


def test_do_not_disturb_from_mako_or_the_omarchy_shell():
    assert dnd(runner({"makoctl mode": (0, "default\ndo-not-disturb\n")}), has("makoctl"))
    assert not dnd(runner({"makoctl mode": (0, "default\n")}), has("makoctl"))
    assert dnd(runner({"omarchy-shell": (0, "on\n")}), has("omarchy-shell"))
    assert not dnd(runner({"omarchy-shell": (0, "off\n")}), has("omarchy-shell"))
    with pytest.raises(RuntimeError):
        dnd(runner({}), has())


def test_fullscreen_from_hyprland():
    def win(**w):
        return runner({"hyprctl activewindow": (0, json.dumps(w))})
    assert fullscreen(win(fullscreen=2)) and fullscreen(win(fullscreen=3))
    assert not fullscreen(win(fullscreen=0)) and not fullscreen(win(fullscreen=1))     # 1 is maximized
    assert fullscreen(win(fullscreen=True, fullscreenMode=2))
    assert not fullscreen(win(fullscreen=True, fullscreenMode=1))
    assert not fullscreen(runner({"hyprctl activewindow": (0, "{}")}))                  # no window
    with pytest.raises(RuntimeError):
        fullscreen(runner({"hyprctl activewindow": (1, "")}))


def _pactl(streams, sources=()):
    return runner({"pactl -f json list source-outputs": (0, json.dumps(streams)),
                   "pactl -f json list sources": (0, json.dumps(list(sources)))})


def _stream(pid=None, source=1, corked=False, **props):
    p = dict(props)
    if pid is not None:
        p["application.process.id"] = str(pid)
    return {"source": source, "corked": corked, "properties": p}


def test_the_mic_counts_other_apps_but_not_auren_its_monitors_or_meters():
    sources = [{"index": 1, "name": "alsa_input.mic"}, {"index": 2, "name": "alsa_output.speakers.monitor"}]
    ours = {"auren.ears": "500"}                                       # Auren's pw-record, marked with its pid

    def probe(*streams):
        return mic(_pactl(list(streams), sources), own=500)
    assert not probe()
    assert not probe(_stream(501, **ours))                             # Auren's own listen
    assert not probe(_stream(900, source=2))                           # recording the speakers
    assert not probe(_stream(900, corked=True))                        # paused
    assert not probe(_stream(900, **{"media.name": "Peak detect"}))    # pavucontrol's level meter
    assert not probe(_stream(900, **{"stream.monitor": "true"}))
    assert probe(_stream(501, **ours), _stream(900))                   # a call in another app
    assert probe(_stream(500))                                         # unmarked: not Auren's, whatever its pid
    assert probe(_stream(None))                                        # someone, not known to be Auren


def test_the_screen_lock_from_hyprlock_or_logind():
    assert locked(runner({"pgrep": (0, "1234\n")}), has("pgrep"), session="")
    assert not locked(runner({"pgrep": (1, "")}), has("pgrep"), session="")
    assert locked(runner({"pgrep": (1, ""), "loginctl": (0, "LockedHint=yes\n")}), has("pgrep", "loginctl"),
                  session="3")
    assert not locked(runner({"pgrep": (1, ""), "loginctl": (0, "LockedHint=no\n")}), has("pgrep", "loginctl"),
                      session="3")
    with pytest.raises(RuntimeError):
        locked(runner({}), has(), session="")


def test_each_rule_is_a_reason_and_a_broken_probe_counts_as_quiet_logged_once(caplog):
    def broken():
        raise FileNotFoundError("hyprctl")
    on = {"dnd": True}
    q = Quiet({"do not disturb": lambda: on["dnd"], "fullscreen": broken, "microphone in use": lambda: False})
    with caplog.at_level(logging.WARNING, logger="auren"):
        assert q.reasons() == ["do not disturb", "fullscreen"]
        on["dnd"] = False
        assert q.reasons() == ["fullscreen"] and q.reasons() == ["fullscreen"]
    assert sum("can't tell fullscreen" in r.getMessage() for r in caplog.records) == 1
    assert q.locked() is None                                           # no lock probe: can't tell
    assert Quiet({"screen locked": broken}).locked() is None
    assert Quiet({"screen locked": lambda: True}).locked() is True


def test_failed_user_services_for_the_briefing():
    out = "waybar.service loaded failed failed Waybar\nmako.service loaded failed failed Mako\n"
    assert failed_services(runner({"systemctl": (0, out)})) == ["waybar", "mako"]
    assert failed_services(runner({"systemctl": (1, "")})) == []
    assert failed_services(runner({})) == []                           # no systemctl: nothing to tell


# --- the queue ----------------------------------------------------------------------------------------

def it(key, kind, text, t=0.0):
    return {"key": key, "kind": kind, "text": text, "at": t}


def test_one_thing_is_said_as_it_is_and_several_become_one_utterance_reminders_first():
    assert merge([it("a", "job", "The Claude job x has finished.")]) == "The Claude job x has finished."
    got = merge([it("u", "update", "An Auren update is ready to install."),
                 it("j", "job", "The Claude job x has finished."), it("r", "reminder", "Reminder: Call Sam.")])
    assert got == ("Three things. Reminder: Call Sam. The Claude job x has finished. "
                   "An Auren update is ready to install.")
    many = [it(f"j{i}", "job", f"Job {i} is done.", i) for i in range(6)]
    assert merge(many) == "A few things. Job 0 is done. Job 1 is done. Job 2 is done. Job 3 is done. And 2 more."
    assert merge(many[:5]).endswith(" And one more.")
    assert merge([]) == ""


def test_the_same_thing_is_queued_once():
    q = Queue()
    assert q.add(it("battery", "battery", "low")) and not q.add(it("battery", "battery", "low again"))
    assert len(q) == 1
    assert q.drop(lambda x: x["kind"] != "battery") and not q


# --- reminders ----------------------------------------------------------------------------------------

def test_a_due_time_is_local_and_needs_the_hour():
    assert scheduler.parse("2026-11-30T17:00") == dt.datetime(2026, 11, 30, 17, 0)
    assert scheduler.parse("2026-11-30T17:00:45") == dt.datetime(2026, 11, 30, 17, 0)
    utc = dt.datetime(2026, 11, 30, 17, 0, tzinfo=dt.UTC)
    assert scheduler.parse(utc.isoformat()) == utc.astimezone().replace(tzinfo=None)
    for bad in ("2026-11-30", "five", ""):
        with pytest.raises(ValueError):
            scheduler.parse(bad)


def test_a_reminder_is_an_open_loop_with_a_due_time_in_the_future():
    st = memory.open_store()
    now = DAY
    with pytest.raises(ValueError, match="already passed"):
        scheduler.remind(st, "Call Sam", "2026-11-30T08:00", now)
    with pytest.raises(ValueError, match="already passed"):
        scheduler.remind(st, "Call Sam", "2026-11-30T09:00", now)          # this very minute
    r, due = scheduler.remind(st, "Call Sam", "2026-11-30T17:00", now)
    assert due == dt.datetime(2026, 11, 30, 17, 0) and r.due == "2026-11-30T17:00"
    assert "due=2026-11-30T17:00" in (memory.ROOT / "loops.md").read_text()
    again, _ = scheduler.remind(st, "Call Sam", "2026-12-01T10:00", now)    # the same thing, a new time
    assert again.id == r.id and [x.due for x in scheduler.reminders(st)] == ["2026-12-01T10:00"]
    assert scheduler.describe(due, now) == "17:00 today"
    assert scheduler.describe(dt.datetime(2026, 12, 1, 9, 30), now) == "09:30 tomorrow"
    assert scheduler.describe(dt.datetime(2026, 12, 4, 14, 0), now) == "14:00 on Friday 4 December 2026"


def test_a_late_reminder_says_when_it_was_for():
    r = scheduler.Reminder("abc123", "Call Sam.", "2026-11-30T17:00")
    assert scheduler.spoken(r, dt.datetime(2026, 11, 30, 17, 3)) == "Reminder: Call Sam."
    assert scheduler.spoken(r, dt.datetime(2026, 11, 30, 19, 0)) == "A reminder from 5 pm: Call Sam."
    assert scheduler.spoken(r, dt.datetime(2026, 12, 1, 8, 0)) == "A reminder from 5 pm yesterday: Call Sam."
    assert scheduler.spoken(r, dt.datetime(2026, 12, 3, 8, 0)) == "A reminder from 5 pm on Monday: Call Sam."


@linux
def test_memory_remind_tool(tmp_path, monkeypatch):
    rt = Runtime(tmp_path / "tools.sock")
    when = (dt.datetime.now() + dt.timedelta(days=1)).replace(second=0, microsecond=0)
    out = rt.call("daemon", "memory_remind", {"text": "Call Sam", "when": when.strftime(scheduler.FORMAT)})
    assert out[0].startswith(f"reminder set for {when.strftime('%H:%M')} tomorrow [")
    assert [r.text for r in scheduler.reminders(memory.open_store())] == ["Call Sam"]
    past = rt.call("daemon", "memory_remind", {"text": "Call Sam", "when": "2020-01-01T10:00"})
    assert "already passed" in past[0]
    settings.CONFIG_FILE.write_text("[proactive]\ninterrupts = false\n")
    off = rt.call("daemon", "memory_remind", {"text": "Water plants", "when": when.strftime(scheduler.FORMAT)})
    assert "spoken reminders are off" in off[0]


# --- the engine, with everything given ---------------------------------------------------------------

class Clock:
    def __init__(self, t: float):
        self.t = t

    def __call__(self) -> float:
        return self.t


class World:
    """What the probes and event sources see."""

    def __init__(self):
        self.locked, self.dnd = False, False
        self.jobs, self.statuses, self.screens = {}, {}, {}
        self.power = {}
        self.update = {"state": "current"}
        self.failed = []

    def quiet(self) -> Quiet:
        return Quiet({"do not disturb": lambda: self.dnd, "screen locked": lambda: self.locked})

    def events(self) -> Events:
        return Events(jobs=lambda: self.jobs, statuses=lambda: self.statuses, screen=lambda p: self.screens[p],
                      battery=lambda: self.power, update=lambda: self.update)


class FakeOneOff:
    def __init__(self, reply="Good morning. Call Sam at five.", error=None):
        self.reply, self.error, self.asked = reply, error, []

    def reset(self):
        pass

    def stop(self):
        pass

    def ask(self, system, message, mode="auto", backup_first=False):
        self.asked.append({"message": message, "mode": mode, "backup_first": backup_first})
        if self.error:
            raise self.error
        return self.reply, "claude"


class Host:
    def __init__(self, **settings):
        self.settings = {"proactive.briefing": True, "proactive.interrupts": True,
                         **{f"proactive.{k}": v for k, v in settings.items()}}
        self.clear = True
        self.spoken = []
        self.brain = types.SimpleNamespace(mode="auto", using_backup=False)

    def proactive_clear(self):
        return self.clear

    async def speak_proactive(self, text, kinds, brain):
        if not self.clear:
            return False
        self.spoken.append((text, kinds, brain))
        return True


def make(host=None, clock=None, world=None, oneoff=None):
    world = world or World()
    e = engine_mod.Proactive(host or Host(), clock=clock or Clock(DAY.timestamp()), quiet=world.quiet(),
                             events=world.events(), oneoff=oneoff or FakeOneOff(), failed=lambda: world.failed)
    e.world = world
    return e


def drive(e, seconds: float) -> None:
    """Run the engine's rounds for `seconds` of its clock (each round says how long until the next)."""
    async def go():
        end = e.clock.t + seconds
        while e.clock.t < end:
            wait = await e.step()
            e.clock.t += wait
    asyncio.run(go())


@linux
def test_a_reminder_is_said_once_at_its_time_and_not_again_after_a_restart():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host, clock = Host(briefing=False), Clock(at(16, 50))
    e = make(host, clock)
    drive(e, 60)
    assert host.spoken == []                                         # not yet
    clock.t = at(17, 0)
    drive(e, 30)
    assert host.spoken == [("Reminder: Call Sam.", ["reminder"], "none")]
    drive(e, 120)
    assert len(host.spoken) == 1                                     # once
    assert [r.text for r in scheduler.reminders(memory.open_store())] == ["Call Sam"]   # the loop stays open
    later = Host(briefing=False)
    e2 = make(later, Clock(at(17, 30)))                              # the daemon started again
    drive(e2, 120)
    assert later.spoken == []
    assert json.loads(record.path().read_text())["fired"]            # what made it once is on disk
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T18:00", DAY)    # given a new time
    e2.clock.t = at(18, 0)
    drive(e2, 30)
    assert later.spoken == [("Reminder: Call Sam.", ["reminder"], "none")]


@linux
def test_a_reminder_that_came_due_while_auren_was_off_is_said_once_when_it_is_back():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False)
    drive(make(host, Clock(at(8, 0, days=1))), 30)
    assert host.spoken == [("A reminder from 5 pm yesterday: Call Sam.", ["reminder"], "none")]


@linux
def test_with_interrupts_off_a_reminder_is_not_spoken():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False, interrupts=False)
    e = make(host, Clock(at(17, 1)))
    drive(e, 60)
    assert host.spoken == [] and not e.queue


@linux
def test_it_waits_while_the_daemon_is_busy_and_while_a_quiet_rule_holds():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False)
    e = make(host, Clock(at(17, 0)))
    host.clear = False                                               # a request, a listen, the key held
    drive(e, 60)
    assert host.spoken == [] and e.queue.kinds() == ["reminder"]
    host.clear = True
    e.world.dnd = True
    drive(e, 60)
    assert host.spoken == []
    e.world.dnd = False
    drive(e, 30)
    assert [s[0] for s in host.spoken] == ["Reminder: Call Sam."]


@linux
def test_it_speaks_only_after_the_way_has_been_clear_for_a_moment():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False)
    e = make(host, Clock(at(17, 0)))
    asyncio.run(e.step())                                            # clear just now
    assert host.spoken == []
    e.clock.t += engine_mod.SETTLE
    asyncio.run(e.step())
    assert [s[0] for s in host.spoken] == ["Reminder: Call Sam."]


@linux
def test_things_waiting_together_are_said_as_one_utterance():
    st = memory.open_store()
    scheduler.remind(st, "Call Sam", "2026-11-30T17:00", DAY)
    scheduler.remind(st, "Water the plants", "2026-11-30T17:01", DAY)
    host = Host(briefing=False)
    e = make(host, Clock(at(17, 2)))
    e.world.power = {"battery_percent": 9, "battery_status": "Discharging"}
    drive(e, 30)
    assert host.spoken == [("Three things. Reminder: Call Sam. Reminder: Water the plants. "
                            "Your battery is at 9 percent.", ["battery", "reminder"], "none")]


@linux
def test_a_failed_delivery_keeps_it_waiting():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False)
    e = make(host, Clock(at(17, 0)))
    said = []

    async def refuse(text, kinds, brain):           # a press came between the check and the lock
        said.append(text)
        return False
    host.speak_proactive = refuse
    drive(e, 10)
    assert said and e.queue.kinds() == ["reminder"]
    assert not json.loads(record.path().read_text())["fired"]


# --- events -------------------------------------------------------------------------------------------

def test_an_agent_job_is_told_each_time_it_finishes_and_a_command_job_once():
    w = World()
    ev = w.events()
    state = record.fresh()
    w.jobs = {"fixer": {"kind": "claude", "pane_id": "p1", "started": 1},
              "build": {"kind": None, "pane_id": "p2", "started": 2},
              "old": {"kind": None, "pane_id": "p3", "started": 3}}
    w.statuses = {"p1": "working"}
    w.screens = {"p2": "make\n", "p3": "done\nAUREN_EXIT=0\n"}
    assert ev.poll(state, 100) == []                 # "old" was over when first seen: nothing to tell
    w.statuses = {"p1": "idle"}
    w.screens["p2"] = "make\nAUREN_EXIT=2\n"
    got = [x["text"] for x in ev.poll(state, 145)]
    assert got == ["The Claude job fixer has finished.", "The build command failed, with exit code 2."]
    assert ev.poll(state, 190) == []                 # once
    w.statuses = {"p1": "working"}
    ev.poll(state, 235)
    w.statuses = {"p1": "done"}
    assert [x["text"] for x in ev.poll(state, 280)] == ["The Claude job fixer has finished."]
    w.jobs = {}
    ev.poll(state, 325)
    assert state["jobs"] == {}                       # closed jobs are forgotten
    assert [r["text"] for r in state["recent"]] == ["The Claude job fixer has finished.",
                                                     "The build command failed, with exit code 2.",
                                                     "The Claude job fixer has finished."]


def test_herdr_not_answering_tells_nothing_and_says_so_once(caplog):
    w = World()

    def gone():
        raise FileNotFoundError("herdr")
    ev = Events(jobs=lambda: {"fixer": {"kind": "claude", "pane_id": "p1", "started": 1}}, statuses=gone,
                screen=lambda p: "", battery=lambda: w.power, update=lambda: w.update)
    with caplog.at_level(logging.INFO, logger="auren"):
        assert ev.poll(record.fresh(), 1) == [] and ev.poll(record.fresh(), 2) == []
    assert sum("herdr agents unavailable" in r.getMessage() for r in caplog.records) == 1


def test_the_battery_once_per_discharge_and_an_update_once_per_version():
    w = World()
    ev = w.events()
    state = record.fresh()
    w.power = {"battery_percent": 30, "battery_status": "Discharging"}
    assert ev.poll(state, 1) == []
    w.power["battery_percent"] = 14
    assert [x["kind"] for x in ev.poll(state, 2)] == ["battery"]
    w.power["battery_percent"] = 10
    assert ev.poll(state, 3) == []
    assert ev.stale({"kind": "battery"}) is False
    w.power = {"battery_percent": 10, "battery_status": "Charging"}
    assert ev.poll(state, 4) == [] and ev.stale({"kind": "battery"})
    w.power = {"battery_percent": 10, "battery_status": "Discharging"}
    assert [x["kind"] for x in ev.poll(state, 5)] == ["battery"]          # a new discharge
    w.update = {"state": "available", "latest": {"tag": "v0.1.7"}}
    assert [x["key"] for x in ev.poll(state, 6)] == ["update:v0.1.7"]
    assert ev.poll(state, 7) == []
    w.update = {"state": "available", "latest": {"tag": "v0.1.8"}}
    assert [x["key"] for x in ev.poll(state, 8)] == ["update:v0.1.8"]


@linux
def test_events_are_polled_every_poll_interval_not_every_round():
    calls = []
    w = World()
    e = make(Host(briefing=False), Clock(at(10)), w)
    e.events.battery = lambda: calls.append(1) or {}
    drive(e, POLL_EVERY * 2 - 1)
    assert len(calls) == 2


# --- the briefing -------------------------------------------------------------------------------------

def test_when_a_briefing_is_due():
    s = record.fresh()
    assert briefing.due(s, at(9)) == "morning"                        # never seen
    briefing.briefed(s, at(9))
    s["last_present"] = at(9)
    assert briefing.due(s, at(9, 30)) is None                          # not twice
    s["last_present"] = at(10)
    assert briefing.due(s, at(15)) == "back"                           # more than 4 hours away
    briefing.briefed(s, at(15))
    s["last_present"] = at(15)
    assert briefing.due(s, at(15, 45)) is None
    s["last_present"] = at(8, days=1)                                  # came in at 8 the next day: briefed then
    s["briefed_day"] = briefing.day(at(8, days=1))
    s["briefed_at"] = at(8, days=1)
    s["last_present"] = at(3, 55, days=2)                              # working past 4 am into the next day
    assert briefing.due(s, at(4, 5, days=2)) is None
    s["last_present"] = at(23, days=1)
    assert briefing.due(s, at(7, days=2)) == "morning"                 # a night's sleep: a new day
    assert briefing.day(at(3, 59)) == "2026-11-29" and briefing.day(at(4)) == "2026-11-30"


def test_a_briefing_is_capped_at_about_sixty_words_at_a_sentence():
    long = " ".join(f"Sentence number {i} is here." for i in range(20))
    got = briefing.cap(long)
    assert len(got.split()) <= briefing.MAX_WORDS and got.endswith(".")
    assert briefing.cap("Good morning.  Nothing needs you.") == "Good morning. Nothing needs you."


@linux
def test_the_first_sight_of_the_day_brings_one_briefing_written_by_the_one_off_call():
    st = memory.open_store()
    st.save("Name is Sam", "core", pinned=True)
    scheduler.remind(st, "Call the bank", "2026-11-30T17:00", DAY)
    w = World()
    w.failed = ["waybar"]
    host, one = Host(), FakeOneOff()
    e = make(host, Clock(at(9)), w, one)
    drive(e, 30)
    assert host.spoken == [("Good morning. Call Sam at five.", ["briefing"], "claude")]
    msg = one.asked[0]["message"]
    assert "Greeting: Good morning." in msg and "Name is Sam" in msg
    assert "- Call the bank (17:00)" in msg and "Failed user services: waybar" in msg
    drive(e, 600)
    assert len(host.spoken) == 1                                       # not twice
    saved = json.loads(record.path().read_text())
    assert saved["briefed_day"] == "2026-11-30" and saved["pending"] == []


@linux
def test_back_after_more_than_four_hours_away_brings_another_and_quiet_holds_it():
    w = World()
    host, one = Host(), FakeOneOff(error=BrainError("no model"))
    e = make(host, Clock(at(9)), w, one)
    drive(e, 30)
    assert host.spoken[0][0].startswith("Good morning.") and host.spoken[0][2] == "none"   # the plain one
    w.locked = True                                                    # away: the screen locks
    drive(e, 5 * 3600)
    assert len(host.spoken) == 1
    w.locked, w.dnd = False, True                                      # back, but do not disturb is on
    drive(e, 120)
    assert len(host.spoken) == 1 and e.queue.kinds() == ["briefing"]
    w.dnd = False
    drive(e, 30)
    assert len(host.spoken) == 2 and host.spoken[1][0].startswith("Welcome back.")
    assert host.spoken[1][1] == ["briefing"]


@linux
def test_job_news_goes_in_the_briefing_once():
    w = World()
    w.jobs = {"fixer": {"kind": "claude", "pane_id": "p1", "started": 1}}
    w.statuses = {"p1": "working"}
    w.locked = True                                                    # nobody here yet
    host, one = Host(interrupts=False), FakeOneOff()
    e = make(host, Clock(at(8)), w, one)
    drive(e, 60)
    w.statuses = {"p1": "idle"}
    drive(e, 60)
    assert host.spoken == []                                           # interrupts off: not said on its own
    w.locked = False
    drive(e, 60)
    assert "- The Claude job fixer has finished." in one.asked[0]["message"]
    asked = len(one.asked)
    asyncio.run(e.brief_now())
    assert len(one.asked) == asked + 1 and "fixer" not in one.asked[-1]["message"]   # already told


@linux
def test_with_briefing_off_no_briefing_is_queued():
    host = Host(briefing=False)
    e = make(host, Clock(at(9)))
    drive(e, 120)
    assert host.spoken == [] and not e.queue


def test_the_one_off_call_uses_haiku_and_codex_on_a_usage_limit(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)
    o = OneOff()
    calls = []

    def claude(system, message):
        calls.append("claude")
        raise UsageLimit("You've hit your limit")

    def codex(system, message):
        calls.append("codex")
        return "**Good morning.** Nothing new."
    o.claude, o.codex = claude, codex
    assert o.ask("s", "m") == ("Good morning. Nothing new.", "codex") and calls == ["claude", "codex"]
    calls.clear()
    assert o.ask("s", "m", backup_first=True)[1] == "codex" and calls == ["codex"]
    with pytest.raises(UsageLimit):
        o.ask("s", "m", mode="claude")


def test_the_one_off_claude_call_runs_without_tools_settings_or_a_session(monkeypatch):
    o = OneOff()
    seen = {}

    def run(cmd, stdin, cwd):
        seen["cmd"], seen["stdin"] = cmd, stdin
        return 0, json.dumps({"result": "Good morning.", "is_error": False}), ""
    o._run = run
    assert o.claude("system", "facts") == "Good morning."
    cmd = seen["cmd"]
    assert cmd[:4] == ["claude", "-p", "--model", "haiku"] and seen["stdin"] == "facts"
    for flag in ("--no-session-persistence", "--strict-mcp-config", "--tools"):
        assert flag in cmd
    assert cmd[cmd.index("--setting-sources") + 1] == "local"

    def limited(cmd, stdin, cwd):
        return 1, json.dumps({"result": "Claude usage limit reached", "is_error": True}), ""
    o._run = limited
    with pytest.raises(UsageLimit):
        o.claude("system", "facts")


def test_a_stopped_one_off_call_is_interrupted(monkeypatch):
    o = OneOff()
    o.stop()
    with pytest.raises(Interrupted):
        o._run(["true"], "", None)
    o.reset()
    assert o._run(["true"], "", None)[0] == 0


# --- the daemon ---------------------------------------------------------------------------------------

BRIEF_SAID = ["what's up", "What's up?", "whats up", "hey auren, what's up?", "brief me", "Brief me please.",
              "give me the status", "give me a briefing", "what's the status", "okay what is up",
              "give me the rundown"]
NOT_BRIEF = ["what's up with my wifi", "what's upstairs", "brief me on the lease", "turn off your memory",
             "memory off", "wipe your memory", "forget everything", "start fresh", "clear your memory",
             "what's the status of the build"]


def test_the_briefing_phrases_dont_overlap_the_other_spoken_commands():
    for s in BRIEF_SAID:
        assert daemon.BRIEF.match(s), s
        assert not (daemon.FORGET.match(s) or daemon.MEMORY_TOGGLE.match(s) or daemon.MEMORY_WIPE.match(s)), s
    for s in NOT_BRIEF:
        assert not daemon.BRIEF.match(s), s


class _Voice:
    """A voice that speaks until stopped: speak() returns when stop() is called (as the real one does)."""
    name = "test"

    def __init__(self):
        self.started, self.stopped = threading.Event(), threading.Event()
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)
        self.started.set()
        return self.stopped.wait(10) and False

    def stop(self):
        self.stopped.set()


class _Brain:
    mode, using_backup = "auto", False

    def __init__(self):
        self.asked = []

    def ask(self, text):
        self.asked.append(text)
        yield ("say", "brain says")

    def interrupt(self):
        pass


class _Harness(daemon.Daemon):
    def __init__(self, tmp_path, voice=None):
        self.settings = settings.load()
        memory.set_enabled(self.settings["memory.enabled"])
        self.tools = Runtime(tmp_path / "tools.sock")
        self.brain = _Brain()
        self.voice = voice
        self.speak_enabled = voice is not None
        self.profile = self.listening = None
        self.vocab = []
        self.said, self.history, self.states = [], [], []
        self._request = ""
        self.state = "idle"
        self.level = types.SimpleNamespace(set=lambda v: None)

    async def say(self, text, **extra):
        if self.voice:
            return await super().say(text, **extra)
        self.said.append((text, extra))

    def set_state(self, state, detail="", **extra):
        self.state, self.detail = state, detail
        self.states.append((state, extra))

    def _history(self, record):
        self.history.append(record)

    def _refresh_state(self):
        pass


def harnessed(tmp_path, steps, voice=None, engine=None):
    async def go():
        d = _Harness(tmp_path, voice)
        d.busy = asyncio.Lock()
        d.loop = asyncio.get_running_loop()
        if engine:
            d._proactive = engine(d)
        await steps(d)
        return d
    return asyncio.run(go())


@linux
def test_what_s_up_gives_the_briefing_now_whatever_the_quiet_rules_say(tmp_path):
    w = World()
    w.dnd = True
    one = FakeOneOff(reply="Good morning. Nothing needs you.")

    async def steps(d):
        await d.respond("what's up?", source="voice")
    d = harnessed(tmp_path, steps, engine=lambda d: make(d, Clock(at(9)), w, one))
    assert d.said == [("Good morning. Nothing needs you.", {})]
    assert d.brain.asked == []                                         # not the conversation
    rec = d.history[-1]
    assert rec["proactive"] == ["briefing"] and rec["brain"] == "claude" and rec["transcript"] == "what's up?"
    assert "Good morning. Nothing needs you." in d._earlier[-1]        # the brain hears of it next time
    assert briefing.due(d._proactive.state, at(9, 5)) is None          # it counts as the day's briefing


@linux
def test_what_s_up_goes_to_the_brain_with_briefings_off(tmp_path):
    settings.CONFIG_FILE.write_text("[proactive]\nbriefing = false\n")

    async def steps(d):
        await d.respond("what's up", source="voice")
    d = harnessed(tmp_path, steps, engine=lambda d: make(d, Clock(at(9))))
    assert d.brain.asked == ["what's up"]


@linux
def test_a_stopped_what_s_up_says_nothing(tmp_path):
    async def steps(d):
        await d.respond("brief me", source="voice")
    d = harnessed(tmp_path, steps, engine=lambda d: make(d, Clock(at(9)), oneoff=FakeOneOff(error=Interrupted("x"))))
    assert d.said == [] and d.history[-1]["reply"] == "(cancelled)"


@linux
def test_said_unprompted_like_a_reply_and_kept_in_the_history(tmp_path):
    async def steps(d):
        assert await d.speak_proactive("Reminder: Call Sam.", ["reminder"], "none")
    d = harnessed(tmp_path, steps)
    assert d.said == [("Reminder: Call Sam.", {"proactive": ["reminder"]})]
    rec = d.history[-1]
    assert rec["source"] == "proactive" and rec["proactive"] == ["reminder"] and rec["reply"] == "Reminder: Call Sam."
    assert "Reminder: Call Sam." in d._earlier[-1]


@linux
def test_nothing_is_said_unprompted_while_anything_is_going_on(tmp_path):
    async def steps(d):
        d.state = "thinking"
        assert not d.proactive_clear() and not await d.speak_proactive("x", ["job"])
        d.state = "idle"
        d.listening = object()                                         # the talk key is held
        assert not await d.speak_proactive("x", ["job"])
        d.listening = None
        d._wipe_pending = 1.0                                          # waiting on "wipe your memory?"
        assert not await d.speak_proactive("x", ["job"])
        d._wipe_pending = None
        await d.busy.acquire()                                         # a request is being answered
        assert not await d.speak_proactive("x", ["job"])
        d.busy.release()
        assert d.proactive_clear()
    d = harnessed(tmp_path, steps)
    assert d.said == [] and d.history == []


@linux
def test_a_press_of_the_talk_key_stops_it_like_a_reply(tmp_path, monkeypatch):
    class NoMic:
        def __init__(self, *a, **k):
            pass

        async def start(self):
            raise RuntimeError("no mic in tests")
    monkeypatch.setattr(daemon, "Listening", NoMic)
    voice = _Voice()

    async def steps(d):
        d.settings["voice"] = True
        task = asyncio.create_task(d.speak_proactive("Reminder: Call Sam.", ["reminder"], "none"))
        assert await asyncio.to_thread(voice.started.wait, 10)        # it is speaking
        assert d.state == "speaking" and d.states[-1][1]["proactive"] == ["reminder"]
        await d.press()                                                # the user starts talking
        assert await task                                              # the speech ended
        assert voice.stopped.is_set() and not d.busy.locked()          # nothing holds up the request
    harnessed(tmp_path, steps, voice=voice)


@linux
def test_the_loop_runs_only_while_memory_and_a_proactive_setting_are_on(tmp_path, monkeypatch):
    made = []

    class Idle:
        oneoff = FakeOneOff()

        async def run(self):
            await asyncio.Event().wait()
    monkeypatch.setattr(daemon.Daemon, "_new_proactive", lambda self: made.append(1) or Idle())

    async def steps(d):
        d._sync_proactive()
        assert d._proactive_task is None                               # not serving: never
        d._serving = True
        d._sync_proactive()
        assert d._proactive_task and len(made) == 1
        d._sync_proactive()
        assert len(made) == 1                                          # one at a time
        d.settings.update({"proactive.briefing": False, "proactive.interrupts": False})
        d._sync_proactive()
        assert d._proactive_task is None and d._proactive is None
        d.settings.update({"proactive.briefing": True})
        d._sync_proactive()
        assert len(made) == 2
        memory.set_enabled(False)                                      # what set_memory does, then this
        d._sync_proactive()
        assert d._proactive_task is None
        await asyncio.sleep(0)
    harnessed(tmp_path, steps)


@linux
def test_a_wipe_starts_the_record_afresh_and_memory_off_writes_nothing():
    scheduler.remind(memory.open_store(), "Call Sam", "2026-11-30T17:00", DAY)
    host = Host(briefing=False)
    e = make(host, Clock(at(17, 0)))
    drive(e, 10)
    assert record.path().exists()
    memory.wipe()
    assert not record.path().exists()
    drive(e, 10)
    assert len(host.spoken) == 1 and not record.path().exists()       # nothing left to say, nothing written
    memory.set_enabled(False)
    data, gen = record.load()
    assert data == record.fresh() and not record.save(data, gen) and not record.path().exists()


def test_with_memory_off_what_s_up_is_an_ordinary_request(tmp_path):
    settings.CONFIG_FILE.write_text("[memory]\nenabled = false\n")

    async def steps(d):
        d._serving = True
        d._sync_proactive()                                            # starts nothing
        await d.respond("what's up", source="voice")
    d = harnessed(tmp_path, steps)
    assert d._proactive is None and d.brain.asked == ["what's up"]
