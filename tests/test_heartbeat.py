"""The heartbeat (src/auren/proactive/heartbeat.py): now and then one cheap call asks whether anything is
worth saying. No desktop, no model and no wall clock: the quiet probes, the one-off call and the time are
given here, and the engine's rounds are run one by one."""

import asyncio
import datetime as dt
import json
import sys
import threading
import types

import pytest

from auren import config, memory, proactive, settings
from auren.brain import BrainError, Interrupted
from auren.proactive import engine as engine_mod
from auren.proactive import heartbeat as hb_mod
from auren.proactive import scheduler
from auren.proactive import state as record
from auren.proactive.events import Events
from auren.proactive.quiet import Quiet

linux = pytest.mark.skipif(sys.platform == "darwin", reason="speaking first is Linux only")
DAY = dt.datetime(2026, 11, 30, 9, 0)            # a Monday morning, local time
BEAT = 30 * 60.0


def at(h, m=0, days=0) -> float:
    return (DAY.replace(hour=h, minute=m) + dt.timedelta(days=days)).timestamp()


class Clock:
    def __init__(self, t: float):
        self.t = t

    def __call__(self) -> float:
        return self.t


class World:
    def __init__(self):
        self.dnd = self.locked = False

    def quiet(self) -> Quiet:
        return Quiet({"do not disturb": lambda: self.dnd, "screen locked": lambda: self.locked})

    def events(self) -> Events:
        return Events(jobs=dict, statuses=dict, screen=lambda p: "", battery=dict, update=dict)


class Model:
    """The one-off call: answers `reply` (or raises `error`), and keeps what it was asked."""

    def __init__(self, reply="Your build finished an hour ago and you haven't looked.", error=None):
        self.reply, self.error, self.asked = reply, error, []
        self.stops = 0

    def reset(self):
        pass

    def stop(self):
        self.stops += 1

    def ask(self, system, message, mode="auto", backup_first=False):
        self.asked.append(message)
        if self.error:
            raise self.error
        return self.reply, "claude"


class Stuck(Model):
    """A call that runs until it is stopped, as a real `claude -p` would."""

    def __init__(self):
        super().__init__()
        self.started, self.stopped, self.finished = threading.Event(), threading.Event(), threading.Event()

    def reset(self):
        self.stopped.clear()

    def stop(self):
        super().stop()
        self.stopped.set()

    def ask(self, system, message, mode="auto", backup_first=False):
        self.asked.append(message)
        self.started.set()
        try:
            if self.stopped.wait(10):
                raise Interrupted("cancelled")
            return self.reply, "claude"
        finally:
            self.finished.set()


class Host:
    def __init__(self, **s):
        self.settings = {"proactive.briefing": False, "proactive.interrupts": False,
                         **{f"proactive.{k}": v for k, v in s.items()}}
        self.clear = True
        self.spoken = []
        self.brain = types.SimpleNamespace(mode="auto", using_backup=False)

    def proactive_clear(self):
        return self.clear

    async def speak_proactive(self, text, kinds, brain):
        if not self.clear or not memory.enabled():
            return False
        self.spoken.append((text, kinds))
        return True


def make(host=None, clock=None, world=None, model=None):
    world = world or World()
    e = engine_mod.Proactive(host or Host(heartbeat=True), clock=clock or Clock(at(9)), quiet=world.quiet(),
                             events=world.events(), oneoff=Model(), failed=list,
                             heartbeat_oneoff=model or Model())
    e.world = world
    return e


async def rounds(e, seconds: float) -> None:
    """The engine's rounds for `seconds` of its clock, each beat it starts run to its end."""
    end = e.clock.t + seconds
    while e.clock.t < end:
        wait = await e.step()
        if e.heartbeat._task is not None:
            await e.heartbeat._task
        e.clock.t += wait


def drive(e, seconds: float) -> None:
    asyncio.run(rounds(e, seconds))


def at_beat(e, t: float, seconds: float = 30) -> None:
    e.clock.t = t
    drive(e, seconds)


# --- the setting -----------------------------------------------------------------------------------

@linux
def test_off_by_default():
    assert settings.load()["proactive.heartbeat"] is False
    assert not proactive.heartbeat_on(settings.load())
    assert not proactive.wanted({**settings.load(), "proactive.briefing": False, "proactive.interrupts": False})
    model = Model()
    host = Host()                                       # nothing said about the heartbeat
    host.settings["proactive.briefing"] = True          # so the engine runs at all
    e = make(host, model=model)
    for k in range(1, 6):
        at_beat(e, at(9) + k * BEAT)
    assert model.asked == [] and not any(s[1] == ["heartbeat"] for s in host.spoken)
    assert asyncio.run(e.heartbeat.beat(at(12))) == "off"
    assert proactive.wanted({"proactive.briefing": False, "proactive.interrupts": False, "proactive.heartbeat": True})


def test_never_on_a_mac(monkeypatch):
    monkeypatch.setattr(config, "MAC", True)
    assert not proactive.heartbeat_on({"proactive.heartbeat": True})


# --- beats, the cap and the day -----------------------------------------------------------------

@linux
def test_a_beat_every_interval_the_first_one_interval_after_the_start():
    model = Model()
    host = Host(heartbeat=True, heartbeat_minutes=30)
    e = make(host, model=model)
    drive(e, 29 * 60)
    assert model.asked == []                            # a restart doesn't bring a call
    drive(e, 120)
    assert len(model.asked) == 1
    assert host.spoken == [("Your build finished an hour ago and you haven't looked.", ["heartbeat"])]
    drive(e, 20 * 60)
    assert len(model.asked) == 1                        # not again until the next interval


@linux
def test_at_most_daily_cap_remarks_a_day_and_no_call_once_it_is_reached():
    model = Model()
    host = Host(heartbeat=True, daily_cap=2)
    e = make(host, model=model)
    drive(e, 5)
    for k in range(1, 5):
        at_beat(e, at(9) + k * BEAT)
    assert len(host.spoken) == 2 and len(model.asked) == 2
    assert json.loads(record.path().read_text())["heartbeat"] == {"day": "2026-11-30", "said": 2}
    e2 = make(host, Clock(at(15)), model=model)          # the daemon started again: still today's cap
    drive(e2, 5)
    at_beat(e2, at(15) + BEAT)
    assert len(model.asked) == 2
    at_beat(e2, at(3, 30, days=1))                      # past midnight, but the day starts at 4 am
    assert len(model.asked) == 2
    at_beat(e2, at(4, 30, days=1))
    assert len(host.spoken) == 3 and len(model.asked) == 3
    assert "Already said to the user today" not in model.asked[-1]    # a new day
    at_beat(e2, at(4, 30, days=1) + BEAT)
    assert "Already said to the user today" in model.asked[-1]        # so it isn't said twice


@linux
def test_a_cap_of_zero_never_calls():
    model = Model()
    e = make(Host(heartbeat=True, daily_cap=0), model=model)
    drive(e, 5)
    at_beat(e, at(9) + BEAT)
    assert model.asked == []


# --- quiet, busy, silence ----------------------------------------------------------------------

@linux
def test_a_beat_waits_out_quiet_and_busy_without_a_call_then_speaks_once_clear():
    model = Model()
    host, w = Host(heartbeat=True), World()
    e = make(host, world=w, model=model)
    drive(e, 5)
    w.dnd = True
    at_beat(e, at(9) + BEAT, 5)
    assert model.asked == [] and host.spoken == []
    assert e.heartbeat._next == pytest.approx(at(9) + BEAT + hb_mod.RETRY)       # tried again soon
    drive(e, hb_mod.RETRY + 5)
    assert model.asked == []                            # still quiet: still no call
    w.dnd, host.clear = False, False                    # quiet ended, but a request is being answered
    drive(e, hb_mod.RETRY + 5)
    assert model.asked == []
    host.clear = True
    drive(e, hb_mod.RETRY + 10)
    assert len(model.asked) == 1 and len(host.spoken) == 1


@linux
def test_a_remark_waiting_through_quiet_is_said_when_quiet_ends():
    host, w = Host(heartbeat=True), World()
    e = make(host, world=w)
    drive(e, 5)
    e.clock.t = at(9) + BEAT
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    w.dnd = True                                        # do not disturb came on after it was written
    drive(e, 120)
    assert host.spoken == [] and e.queue.kinds() == ["heartbeat"]
    w.dnd = False
    drive(e, 30)
    assert [s[1] for s in host.spoken] == [["heartbeat"]] and not e.queue


@linux
def test_nothing_worth_saying_is_silence():
    for reply in ("NOTHING", "Nothing.", "  nothing  ", "**NOTHING**", ""):
        assert hb_mod.remark(reply) is None, reply
    assert hb_mod.remark("Nothing is due, but Sam's lease call is at five.") is not None
    model = Model(reply="NOTHING")
    host = Host(heartbeat=True)
    e = make(host, model=model)
    drive(e, 5)
    at_beat(e, at(9) + BEAT, 60)
    assert len(model.asked) == 1 and host.spoken == [] and not e.queue
    assert record.load()[0]["heartbeat"] == {}          # silence doesn't count toward the cap


@linux
def test_both_brains_limited_skips_the_turn():
    model = Model(error=BrainError("both brains are at their usage limit"))
    host = Host(heartbeat=True)
    e = make(host, model=model)
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "failed"
    assert host.spoken == [] and not e.queue


# --- what goes in, and what may come out --------------------------------------------------------

@linux
def test_the_call_gets_the_open_loops_and_recent_events_without_any_secret():
    st = memory.open_store()
    st.save("hunter22", "secrets", "router")
    scheduler.remind(st, "Call Sam about the lease", "2026-11-30T17:00", DAY)
    st.save("Type hunter22 into the router page", "loops")
    model = Model()
    e = make(model=model)
    e.state["recent"] = [{"key": "job:a", "kind": "job", "text": "The Claude job docs has finished.", "at": at(8),
                          "said": False},
                         {"key": "job:b", "kind": "job", "text": "The hunter22 command failed.", "at": at(8)}]
    e.clock.t = at(9, 30)
    asyncio.run(e.heartbeat.beat(e.clock.t))
    (asked,) = model.asked
    assert "Call Sam about the lease (due 2026-11-30 17:00)" in asked
    assert "The Claude job docs has finished. (not yet told)" in asked
    assert "hunter22" not in asked


@linux
def test_a_remark_holding_a_secret_is_never_said_nor_kept():
    memory.open_store().save("hunter22", "secrets", "router")
    host = Host(heartbeat=True)
    e = make(host, model=Model(reply="Your router password is hunter22."))
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "secret"
    drive(e, 30)
    assert host.spoken == [] and not e.queue
    assert "hunter22" not in record.path().read_text() if record.path().exists() else True


@linux
def test_a_secret_saved_after_the_remark_was_written_stops_it_before_speech_and_history():
    host = Host(heartbeat=True)
    e = make(host, model=Model(reply="Remember to rotate swordfish99 today."))
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    memory.open_store().save("swordfish99", "secrets", "vault")
    drive(e, 30)
    assert host.spoken == [] and not e.queue
    assert "swordfish99" not in record.path().read_text()


# --- memory, the generation, turning it off ----------------------------------------------------

@linux
def test_memory_off_or_a_wipe_after_the_remark_was_written_means_it_isnt_said():
    host, model = Host(heartbeat=True), Model()
    e = make(host, model=model)
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    model.reply = "NOTHING"                             # later beats find nothing: only that remark could be said
    memory.wipe()                                       # memory still on, a new generation
    drive(e, 30)
    assert host.spoken == []
    e.clock.t = at(10, 30)
    model.reply = "Sam's lease call is at five."
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    model.reply = "NOTHING"
    memory.set_enabled(False)
    memory.set_enabled(True)                            # off and on again: a new generation too
    drive(e, 30)
    assert host.spoken == []


@linux
def test_a_remark_left_by_an_earlier_run_is_not_said():
    host = Host(heartbeat=True)
    e = make(host)
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    assert record.load()[0]["pending"]                  # it was saved with the rest of the queue
    again = make(host, Clock(at(9, 31)))
    drive(again, 30)
    assert host.spoken == [] and not again.queue


@linux
def test_turned_off_mid_beat_the_call_is_stopped_and_awaited_and_nothing_is_said():
    model = Stuck()
    host = Host(heartbeat=True)
    e = make(host, model=model)

    async def go():
        await e.step()                                  # the first beat is one interval away
        e.clock.t = at(9) + BEAT
        await e.step()
        task = e.heartbeat._task
        assert task is not None and await asyncio.to_thread(model.started.wait, 5)
        host.settings["proactive.heartbeat"] = False
        await e.step()
        assert task.done() and model.finished.is_set()  # cancelled and waited for, thread and all
        assert e.heartbeat._task is None
        e.clock.t += 3600
        await rounds(e, 60)
    asyncio.run(go())
    assert model.stops >= 1 and len(model.asked) == 1
    assert host.spoken == [] and not e.queue


@linux
def test_the_loop_stopped_mid_beat_stops_and_awaits_the_call():
    model = Stuck()
    host = Host(heartbeat=True)
    e = make(host, model=model)
    e.heartbeat._next = e.clock.t                       # a beat is due at once

    async def go():
        loop = asyncio.create_task(e.run())
        assert await asyncio.to_thread(model.started.wait, 5)
        memory.set_enabled(False)                       # what the daemon does, then it cancels the loop
        loop.cancel()
        with pytest.raises(asyncio.CancelledError):
            await loop
        assert model.finished.is_set() and e.heartbeat._task is None
    asyncio.run(go())
    assert host.spoken == []


@linux
def test_turned_off_with_a_remark_waiting_drops_it():
    host = Host(heartbeat=True)
    e = make(host)
    e.clock.t = at(9, 30)
    assert asyncio.run(e.heartbeat.beat(e.clock.t)) == "queued"
    host.settings["proactive.heartbeat"] = False
    host.settings["proactive.briefing"] = True          # the engine still runs for the rest
    drive(e, 30)
    assert not any(s[1] == ["heartbeat"] for s in host.spoken) and "heartbeat" not in e.queue.kinds()


@linux
def test_with_memory_off_a_heartbeat_run_makes_no_files():
    memory.set_enabled(False)
    model = Model()
    host = Host(heartbeat=True, briefing=True, interrupts=True)
    e = make(host, model=model)
    assert not e.heartbeat.on
    drive(e, 5)
    for k in range(1, 4):
        at_beat(e, at(9) + k * BEAT)
    assert asyncio.run(e.heartbeat.beat(at(11))) == "off"
    assert model.asked == [] and host.spoken == []
    assert not memory.ROOT.exists()
