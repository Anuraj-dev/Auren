"""The proactive loop the daemon runs (only while memory is on and briefing or interrupts is on, on Linux).

Every TICK seconds it looks for reminders that came due (loops.md is read again only when it changes),
and every events.POLL_EVERY seconds it polls the events and checks whether the user is there (the away
signal, briefing.py). What it finds is queued. While something waits, it checks every PENDING_TICK
whether the daemon is clear (`host.proactive_clear()`: idle, no listen, no turn, no answer, no question
waiting); once it has been clear for SETTLE seconds it asks the quiet rules, and if none holds, it says
everything waiting as one utterance (`host.speak_proactive`), which the daemon speaks holding its lock,
like a reply. A press of the talk key stops it the way it stops a reply.

The host is the daemon. Tests give a fake one, a clock, quiet probes and events of their own.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import threading
import time
from collections.abc import Callable

from .. import memory
from ..brain import BrainError, Interrupted
from . import briefing, interrupts_on, scheduler
from . import briefing_on as _briefing_on
from . import state as record
from .events import POLL_EVERY, Events, failed_services
from .heartbeat import Heartbeat
from .oneoff import OneOff
from .queue import Queue, merge
from .quiet import Quiet

log = logging.getLogger("auren")
TICK = 5.0
PENDING_TICK = 1.0
SETTLE = 3.0                    # seconds the daemon must have been clear before Auren speaks up
QUIET_BACKOFF = 10.0            # after a quiet rule held, seconds before the rules are asked again
SAVE_PRESENT_EVERY = 300.0      # last_present is written at most this often (it's kept in memory meanwhile)
COMPOSED_FOR = 600.0            # a briefing written but not yet said is kept this long


class Proactive:
    def __init__(self, host, clock: Callable[[], float] = time.time, quiet: Quiet | None = None,
                 events: Events | None = None, oneoff: OneOff | None = None,
                 failed: Callable[[], list[str]] = failed_services, heartbeat_oneoff: OneOff | None = None):
        self.host, self.clock = host, clock
        self.quiet = quiet or Quiet()
        self.events = events or Events()
        s = host.settings
        self.oneoff = oneoff or OneOff(claude_model="haiku", codex_model=s.get("brain.codex_model", "gpt-6-luna"),
                                       codex_effort="low")
        self.failed = failed
        self._lock = threading.Lock()
        self.state, self.gen = record.load()
        self.queue = Queue(self.state["pending"])
        self._loops_key: tuple | None = None
        self._reminders: list[scheduler.Reminder] = []
        self._next_events = 0.0
        self._next_quiet = 0.0
        self._clear_since: float | None = None
        self._saved_present = self.state.get("last_present") or 0.0
        self._composed: tuple[str, str, float, frozenset] | None = None
        self.heartbeat = Heartbeat(self, heartbeat_oneoff)

    # --- settings -----------------------------------------------------------------------------------------

    @property
    def briefing_on(self) -> bool:
        return _briefing_on(self.host.settings)

    @property
    def interrupts_on(self) -> bool:
        return interrupts_on(self.host.settings)

    # --- the record ---------------------------------------------------------------------------------------

    def _same_generation(self) -> None:
        """Memory was wiped or switched off and on: start from the record as it is now (gone, after a wipe)."""
        if memory.generation() != self.gen:
            self.state, self.gen = record.load()
            self.queue = Queue(self.state["pending"])
            self._loops_key, self._reminders, self._composed = None, [], None
            self._saved_present = self.state.get("last_present") or 0.0

    def _save(self) -> None:
        self.state["pending"] = self.queue.items
        record.save(self.state, self.gen)

    # --- collecting (in a worker thread) ------------------------------------------------------------------

    def _read_reminders(self) -> list[scheduler.Reminder] | None:
        with memory.LOCK:
            if not memory.enabled():
                return None
            path = memory.ROOT / scheduler.LOOPS
            try:
                st = path.stat()
                key = (st.st_mtime_ns, st.st_size, st.st_ino)
            except FileNotFoundError:
                key = None
            if key != self._loops_key:
                self._reminders = scheduler.reminders(memory.open_store()) if key else []
                self._loops_key = key
            return self._reminders

    def collect(self, now: float) -> None:
        """Queue what has come up since the last call (blocking: files and probes)."""
        with self._lock:
            if not memory.enabled():
                return
            self._same_generation()
            dirty = False
            found = self._read_reminders()
            if found is None:
                return
            fired = self.state["fired"]
            tidy = scheduler.tidy_fired(fired, found)
            if tidy != fired:
                self.state["fired"], fired, dirty = tidy, tidy, True
            current = {r.key() for r in found}
            if self.queue.drop(lambda it: it["kind"] != "reminder" or it["key"] in current):
                dirty = True                              # done, forgotten or given another time meanwhile
            when = dt.datetime.fromtimestamp(now)
            for r in scheduler.due(found, fired, when):
                if self.interrupts_on:
                    dirty |= self.queue.add({"key": r.key(), "kind": "reminder", "text": scheduler.spoken(r, when),
                                             "at": now, "id": r.id, "due": r.due})
                else:                                     # spoken reminders are off: it's in the briefing
                    fired[r.id] = r.due
                    dirty = True
            if now >= self._next_events:
                self._next_events = now + POLL_EVERY
                dirty |= self._poll(now)
            if dirty:
                self._save()

    def _poll(self, now: float) -> bool:
        """Events, what went stale, and whether the user is here. True if the record changed enough to write."""
        before = json.dumps({k: v for k, v in self.state.items() if k != "last_present"}, sort_keys=True)
        waiting = len(self.queue)
        for e in self.events.poll(self.state, now):
            if self.interrupts_on:
                self.queue.add(e)
        self.queue.drop(lambda it: not self.events.stale(it))
        self.queue.drop(lambda it: it["kind"] != "briefing" or (now - it["at"] < briefing.STALE and self.briefing_on))
        if not self.interrupts_on:                       # turned off meanwhile: only a briefing may still wait
            self.queue.drop(lambda it: it["kind"] in ("briefing", "heartbeat"))     # (and a heartbeat remark)
        dirty = len(self.queue) != waiting
        if self.quiet.locked() is False:                 # the user is here
            dirty |= self._seen(now)
        after = json.dumps({k: v for k, v in self.state.items() if k != "last_present"}, sort_keys=True)
        return dirty or before != after

    def _seen(self, now: float) -> bool:
        why = briefing.due(self.state, now) if self.briefing_on else None
        if why and self.queue.add({"key": "briefing", "kind": "briefing", "text": "", "at": now, "why": why}):
            log.info("proactive: a briefing is due (%s)", why)
        self.state["last_present"] = now
        if now - self._saved_present >= SAVE_PRESENT_EVERY or why:
            self._saved_present = now
            return True
        return False

    # --- speaking (on the loop) ---------------------------------------------------------------------------

    async def step(self) -> float:
        """One round: collect, and speak if the way is clear. Returns the seconds until the next round."""
        now = self.clock()
        await asyncio.to_thread(self.collect, now)
        await self.heartbeat.sync(now)
        if not self.queue or not memory.enabled():
            self._clear_since = None
            return TICK
        if not self.host.proactive_clear():
            self._clear_since = None
            return PENDING_TICK
        if self._clear_since is None:
            self._clear_since = now
        if now - self._clear_since < SETTLE or now < self._next_quiet:
            return PENDING_TICK
        reasons = await asyncio.to_thread(self.quiet.reasons)
        if reasons:
            self._next_quiet = now + QUIET_BACKOFF
            log.debug("proactive: keeping quiet (%s)", ", ".join(reasons))
            return PENDING_TICK
        await self.deliver(now)
        return PENDING_TICK

    async def deliver(self, now: float) -> bool:
        """Say everything waiting, as one utterance. False if it couldn't be said now (it keeps waiting)."""
        items = self.heartbeat.ready(list(self.queue.items), now)
        if not items:
            return False
        keys = frozenset(x["key"] for x in items)
        brief = next((x for x in items if x["kind"] == "briefing"), None)
        if brief:
            c = self._composed
            if c and c[3] == keys and now - c[2] < COMPOSED_FOR:
                text, brain = c[0], c[1]
            else:
                self.oneoff.reset()
                try:
                    text, brain = await asyncio.to_thread(self.compose, now, brief.get("why"))
                except Interrupted:
                    return False
                self._composed = (text, brain, now, keys)
        else:
            text, brain = merge(items), "none"
        if not text or not memory.enabled():
            return False
        kinds = sorted({x["kind"] for x in items})
        if not await self.host.speak_proactive(text, kinds, brain):
            return False
        self.said(items, now)
        return True

    def said(self, items: list[dict], now: float, briefed: bool | None = None) -> None:
        """They were said: reminders are marked fired, a briefing marks the day, and they leave the queue."""
        with self._lock:
            if memory.generation() != self.gen:
                return
            for x in items:
                if x["kind"] == "reminder":
                    self.state["fired"][x["id"]] = x["due"]
            if briefed or any(x["kind"] == "briefing" for x in items):
                briefing.briefed(self.state, now)
                for r in self.state["recent"]:
                    r["said"] = True
            self.heartbeat.said(items, now)
            spoken = {x["key"] for x in items}
            for r in self.state["recent"]:
                if r["key"] in spoken:
                    r["said"] = True
            self.queue.take(set(spoken))
            self._composed = None
            self._save()

    # --- the briefing --------------------------------------------------------------------------------------

    def facts(self, now: float, why: str | None) -> tuple[str, list, list, list]:
        """(core, loops due today, news, machine) for a briefing (blocking: files and probes)."""
        when = dt.datetime.fromtimestamp(now)
        core = ""
        loops: list[tuple[str, str]] = []
        with memory.LOCK:
            if memory.enabled():
                from ..memory import core as core_mod
                st = memory.open_store()
                core = core_mod.render(st)
                today_ends = (when - dt.timedelta(hours=briefing.DAY_STARTS)).replace(
                    hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1, hours=briefing.DAY_STARTS)
                for r in sorted(scheduler.reminders(st), key=lambda r: r.when):
                    if r.when < today_ends:
                        loops.append((r.text, r.when.strftime("%H:%M") if r.when > when else "overdue"))
        with self._lock:
            since = self.state.get("briefed_at") or 0
            news = [r["text"] for r in self.state.get("recent", [])
                    if r.get("kind") == "job" and not r.get("said") and r.get("at", 0) > since]
        machine = []
        p = self.events._soft("battery", self.events.battery, {})
        if str(p.get("battery_status", "")).lower() == "discharging" and p.get("battery_percent", 100) < 20:
            machine.append(f"Battery at {p['battery_percent']} percent and not charging")
        if self.events._soft("update status", self.events.update, {}).get("state") == "available":
            machine.append("An Auren update is ready to install")
        bad = self.failed()
        if bad:
            machine.append("Failed user services: " + ", ".join(bad[:4]))
        return core, loops, news, machine

    def compose(self, now: float, why: str | None) -> tuple[str, str]:
        """(briefing, which brain wrote it: claude, codex or none). Raises Interrupted when stopped."""
        when = dt.datetime.fromtimestamp(now)
        core, loops, news, machine = self.facts(now, why)
        message = briefing.facts(when, why, core, loops, news, machine)
        brain = getattr(self.host, "brain", None)
        mode = getattr(brain, "mode", "auto")
        backup = bool(getattr(brain, "using_backup", False))
        try:
            text, used = self.oneoff.ask(briefing.SYSTEM, message, mode=mode, backup_first=backup)
            text = briefing.cap(text)
            if text:
                return text, used
        except Interrupted:
            raise
        except BrainError as e:
            log.warning("proactive: the briefing call failed, using the plain one: %s", e)
        return briefing.fallback(when, why, loops, news, machine), "none"

    async def brief_now(self) -> tuple[str, str]:
        """ "What's up": a briefing now, whatever the quiet rules say (the daemon holds its lock). What was
        waiting is in it, so it leaves the queue."""
        now = self.clock()
        self.oneoff.reset()                   # a Stop from here on stops it
        await asyncio.to_thread(self.collect, now)
        text, brain = await asyncio.to_thread(self.compose, now, None)
        self.said(list(self.queue.items), now, briefed=True)
        return text, brain

    # --- the loop ----------------------------------------------------------------------------------------

    async def run(self) -> None:
        try:
            await self._rounds()
        finally:
            await self.heartbeat.close()          # a beat in progress is stopped and awaited, thread and all

    async def _rounds(self) -> None:
        log.info("proactive: started (briefing %s, interrupts %s)",
                 "on" if self.briefing_on else "off", "on" if self.interrupts_on else "off")
        while True:
            try:
                wait = await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad round never stops the loop
                log.exception("proactive: a round failed")
                wait = TICK
            await asyncio.sleep(wait)
