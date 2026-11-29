"""The proactive loop the daemon runs (only while memory is on and briefing, interrupts or the heartbeat
is on, on Linux). The heartbeat (heartbeat.py) is driven from its round and delivered like the rest.

Every TICK seconds it looks for reminders that came due (loops.md is read again only when it changes),
and every events.POLL_EVERY seconds it polls the events and checks whether the user is there (the away
signal, briefing.py). What it finds is queued. While something waits, it checks every PENDING_TICK
whether the daemon is clear (`host.proactive_clear()`: idle, no listen, no turn, no answer, no question
waiting); once it has been clear for SETTLE seconds it asks the quiet rules, and if none holds, it says
what is waiting as one utterance (`host.speak_proactive`), which the daemon speaks holding its lock, like
a reply. A briefing is written first (a one-off model call), and the quiet rules are asked again after
it, just before speaking.

Delivery is at most once. What an utterance names is marked delivered when it starts to be heard (the
first sentence's audio, or the bubble showing), and the mark is written then, so a daemon that dies
mid-sentence doesn't say it again. Stop counts as heard (dismissed). A press of the talk key, a quiet
rule that comes on while it speaks (the lock, the mic), or a failure before any of it was heard undoes
the mark and puts it back in the queue. Items past what one utterance names ("And one more.") stay
queued. Each item's kind is checked against its setting when it is said, so turning interrupts off
leaves a briefing free to go and the reverse.

Nothing blocking runs on the event loop: the record, memory and the probes are read in worker threads,
which the engine tracks, so `close()` returns only after every one of them is done. The record's lock is
held only for work in memory, never across a probe, a herdr call or a write.

The host is the daemon. Tests give a fake one, a clock, quiet probes and events of their own.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import copy
import datetime as dt
import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .. import memory
from ..brain import BrainError, Interrupted
from . import briefing, interrupts_on, scheduler
from . import briefing_on as _briefing_on
from . import state as record
from .events import POLL_EVERY, Events, failed_services
from .heartbeat import KIND as HEARTBEAT
from .heartbeat import Heartbeat
from .oneoff import Call, OneOff
from .queue import Queue, merge
from .quiet import WATCH, Quiet

log = logging.getLogger("auren")
TICK = 5.0
PENDING_TICK = 1.0
SETTLE = 3.0                    # seconds the daemon must have been clear before Auren speaks up
QUIET_BACKOFF = 10.0            # after a quiet rule held, seconds before the rules are asked again
SAVE_PRESENT_EVERY = 300.0      # last_present is written at most this often (it's kept in memory meanwhile)
COMPOSED_FOR = 600.0            # a briefing written but not yet said is kept this long
POLLED = ("jobs", "jobs_polled", "battery_warned")     # what an events poll changes in the record
# Said instead of an item whose text holds a saved secret's value.
GENERIC = {"reminder": "A reminder you set is due.", "job": "A job has finished.",
           "battery": "Your battery is low.", "update": "An Auren update is ready to install."}


@dataclass
class Brief:
    """A requested briefing, written and not yet said: `delivered()` consumes what was in its prompt."""
    text: str
    brain: str
    items: list[dict]
    at: float
    gen: int
    keys: frozenset = field(default_factory=frozenset)


class Proactive:
    def __init__(self, host, clock: Callable[[], float] = time.time, quiet: Quiet | None = None,
                 events: Events | None = None, oneoff: OneOff | None = None,
                 failed: Callable[[], list[str]] = failed_services):
        self.host, self.clock = host, clock
        self.quiet = quiet or Quiet()
        self.events = events or Events(since=clock())
        s = host.settings
        self.oneoff = oneoff or OneOff(claude_model="haiku", codex_model=s.get("brain.codex_model", "gpt-6-luna"),
                                       codex_effort="low")
        self.failed = failed
        self._lock = threading.Lock()           # the record and the queue, for work in memory only
        self._collecting = threading.Lock()     # one collect at a time
        self._saving = threading.Lock()         # one write at a time, in order
        self.state: dict | None = None          # loaded in a worker thread, by the first collect
        self.gen: int | None = None
        self.queue = Queue()
        self._loops_key: tuple | None = None
        self._reminders: list[scheduler.Reminder] = []
        self._next_events = 0.0
        self._next_quiet = 0.0
        self._clear_since: float | None = None
        self._saved_present = 0.0
        self._composed: tuple[str, str, float, frozenset, int] | None = None
        self._closed = False
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="proactive")
        self._work: set[concurrent.futures.Future] = set()
        self._auto: Call | None = None          # the automatic briefing's call, while it is written
        self._asked: Call | None = None         # "what's up"'s call, while it is written
        self.heartbeat = Heartbeat(self)

    # --- settings -----------------------------------------------------------------------------------------

    @property
    def briefing_on(self) -> bool:
        return _briefing_on(self.host.settings)

    @property
    def interrupts_on(self) -> bool:
        return interrupts_on(self.host.settings)

    def allowed(self, kind: str) -> bool:
        """May an item of this kind be said now? (Checked when it is said, not only when it is queued.)"""
        if kind == HEARTBEAT:
            return self.heartbeat.allowed()
        return self.briefing_on if kind == "briefing" else self.interrupts_on

    # --- worker threads -----------------------------------------------------------------------------------

    async def _thread(self, fn, *args):
        """Run fn in a worker the engine tracks (close() waits for it)."""
        if self._closed:
            raise asyncio.CancelledError
        f = self._pool.submit(fn, *args)
        self._work.add(f)
        f.add_done_callback(self._work.discard)
        return await asyncio.wrap_future(f)

    async def close(self, task: asyncio.Task | None = None) -> None:
        """Stop for good: every call in progress is killed, the loop is cancelled, and this returns once
        every worker thread has finished. Nothing is written after it."""
        self._closed = True
        self.oneoff.stop()
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except BaseException:  # noqa: BLE001 - cancelled, or a round that failed: it is over either way
                pass
        await self.heartbeat.close()
        while self._work:
            await asyncio.wait([asyncio.wrap_future(f) for f in list(self._work)])
        self._pool.shutdown(wait=False)

    # --- the record ---------------------------------------------------------------------------------------

    def _ensure(self) -> bool:
        """The record is loaded and of this memory generation (a wipe or an off-and-on starts from the record
        as it is now: gone, after a wipe). Blocking. False once closed."""
        if self.state is not None and memory.generation() == self.gen:
            return not self._closed
        data, gen = record.load()
        with self._lock:
            if self._closed:
                return False
            self.state, self.gen = data, gen
            self.queue = Queue(data["pending"])
            self._loops_key, self._reminders, self._composed = None, [], None
            self._saved_present = data.get("last_present") or 0.0
        return True

    def _save(self) -> None:
        """Write the record (blocking). Never once closed, nor into another generation (state.save)."""
        with self._saving:
            with self._lock:
                if self._closed or self.state is None:
                    return
                self.state["pending"] = self.queue.items
                data, gen = copy.deepcopy(self.state), self.gen
            record.save(data, gen)

    # --- what may be said ---------------------------------------------------------------------------------

    def _guard(self):
        """The memory secret guard, or None when memory is off."""
        with memory.LOCK:
            if not memory.enabled():
                return None
            return memory.open_store().guard()

    def _safe(self, it: dict, guard) -> dict:
        """The item, with its text replaced by a plain one if it holds a saved secret's value."""
        if guard is not None and guard.holds(it.get("text", "")):
            return {**it, "text": GENERIC.get(it["kind"], "Something needs you.")}
        return it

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
        with self._collecting:
            if self._closed or not memory.enabled() or not self._ensure():
                return
            found = self._read_reminders()
            if found is None:
                return
            when = dt.datetime.fromtimestamp(now).astimezone()
            due_now = scheduler.due(found, self.state["fired"], when)
            guard = self._guard() if due_now else None
            dirty = False
            with self._lock:
                if memory.generation() != self.gen:
                    return
                fired = self.state["fired"]
                tidy = scheduler.tidy_fired(fired, found)
                if tidy != fired:
                    self.state["fired"], fired, dirty = tidy, tidy, True
                current = {r.key() for r in found}
                if self.queue.drop(lambda it: it["kind"] != "reminder" or it["key"] in current):
                    dirty = True                          # done, forgotten or given another time meanwhile
                for r in scheduler.due(found, fired, when):
                    if self.interrupts_on:
                        it = {"key": r.key(), "kind": "reminder", "text": scheduler.spoken(r, when), "at": now,
                              "id": r.id, "due": r.due}
                        dirty |= self.queue.add(self._safe(it, guard))
                    else:                                 # spoken reminders are off: it's in the briefing
                        fired[r.id] = r.due
                        dirty = True
                poll = now >= self._next_events
                if poll:
                    self._next_events = now + POLL_EVERY
                    snapshot = copy.deepcopy(self.state)
            if poll:
                dirty |= self._poll(snapshot, now)
            if dirty:
                self._save()

    def _poll(self, snapshot: dict, now: float) -> bool:
        """Events, what went stale, and whether the user is here, asked with the record unlocked (herdr and
        the probes take seconds), then merged in. True if the record changed enough to write."""
        found = self.events.poll(snapshot, now)
        with self._lock:
            waiting = list(self.queue.items)
        stale = {it["key"] for it in waiting if self.events.stale(it)}
        here = self.quiet.locked() is False
        guard = self._guard() if found else None
        with self._lock:
            if self._closed or memory.generation() != self.gen:
                return False
            before = json.dumps({k: v for k, v in self.state.items() if k != "last_present"}, sort_keys=True)
            for k in POLLED:
                if k in snapshot:
                    self.state[k] = snapshot[k]
            said = {r.get("key") for r in self.state.get("recent", []) if r.get("said")}
            plain = {e["key"]: self._safe(e, guard)["text"] for e in found}     # the record is on disk too
            self.state["recent"] = [{**r, "said": r.get("said") or r.get("key") in said,
                                     "text": plain.get(r.get("key"), r.get("text"))}
                                    for r in snapshot.get("recent", [])]
            count = len(self.queue)
            for e in found:
                if self.interrupts_on:
                    self.queue.add(self._safe(e, guard))
            self.queue.drop(lambda it: it["key"] not in stale)
            self.queue.drop(lambda it: it["kind"] != "briefing" or (now - it["at"] < briefing.STALE and self.briefing_on))
            if not self.interrupts_on:                   # turned off meanwhile: only a briefing may still wait
                self.queue.drop(lambda it: it["kind"] in ("briefing", HEARTBEAT))
            dirty = len(self.queue) != count
            if here:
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

    # --- delivery marks (in worker threads) ---------------------------------------------------------------

    def mark(self, items: list[dict], now: float, gen: int, briefed: bool = False) -> dict | None:
        """They are being heard: reminders are marked fired, an update as said, a briefing marks the day and
        every recent event, and they leave the queue; written at once. Returns what undo() needs to put it
        all back, or None if nothing was marked (closed, or memory changed meanwhile)."""
        with self._lock:
            if self._closed or self.state is None or gen != self.gen or memory.generation() != gen:
                return None
            st = self.state
            undo = {"gen": gen, "items": [dict(x) for x in items], "fired": {}, "update_said": st.get("update_said"),
                    "briefed": (st.get("briefed_day"), st.get("briefed_at")), "recent": []}
            for x in items:
                if x["kind"] == "reminder":
                    undo["fired"][x["id"]] = st["fired"].get(x["id"])
                    st["fired"][x["id"]] = x["due"]
                elif x["kind"] == "update" and x.get("version"):
                    st["update_said"] = x["version"]
            keys = {x["key"] for x in items}
            everything = briefed or any(x["kind"] == "briefing" for x in items)
            undo["heartbeat"] = self.heartbeat.marked(st, items, now, everything)
            if everything:
                briefing.briefed(st, now)
            for r in st.get("recent", []):
                if not r.get("said") and (everything or r.get("key") in keys):
                    r["said"] = True
                    undo["recent"].append(r.get("key"))
            self.queue.take(keys)
            self._composed = None
        self._save()
        return undo

    def undo(self, undo: dict | None) -> None:
        """It wasn't heard after all (the talk key, a quiet rule, a failure): back as it was, and queued."""
        if not undo:
            return
        with self._lock:
            if self._closed or self.state is None or undo["gen"] != self.gen or memory.generation() != self.gen:
                return
            st = self.state
            for rid, was in undo["fired"].items():
                if was is None:
                    st["fired"].pop(rid, None)
                else:
                    st["fired"][rid] = was
            st["update_said"] = undo["update_said"]
            st["briefed_day"], st["briefed_at"] = undo["briefed"]
            self.heartbeat.unmarked(st, undo.get("heartbeat"))
            back = set(undo["recent"])
            for r in st.get("recent", []):
                if r.get("key") in back:
                    r["said"] = False
            for x in undo["items"]:
                self.queue.add(x)
        self._save()

    # --- speaking (on the loop) ---------------------------------------------------------------------------

    async def step(self) -> float:
        """One round: collect, and speak if the way is clear. Returns the seconds until the next round."""
        now = self.clock()
        await self._thread(self.collect, now)
        await self.heartbeat.sync(now)
        if not self._ready() or not memory.enabled():
            self._clear_since = None
            return TICK
        if not self.host.proactive_clear():
            self._clear_since = None
            return PENDING_TICK
        if self._clear_since is None:
            self._clear_since = now
        if now - self._clear_since < SETTLE or now < self._next_quiet:
            return PENDING_TICK
        if await self._quiet(now):
            return PENDING_TICK
        await self.deliver(now)
        return PENDING_TICK

    def _ready(self) -> list[dict]:
        """What is waiting and may be said now (its setting is on)."""
        with self._lock:
            return [dict(x) for x in self.queue.items if self.allowed(x["kind"])]

    async def _quiet(self, now: float) -> bool:
        reasons = await self._thread(self.quiet.reasons)
        if reasons:
            self._next_quiet = now + QUIET_BACKOFF
            log.debug("proactive: keeping quiet (%s)", ", ".join(reasons))
        return bool(reasons)

    async def deliver(self, now: float) -> bool:
        """Say what is waiting, as one utterance. False if it couldn't be said now (it keeps waiting)."""
        items = self._ready()
        gen = self.gen
        if not items or gen is None:
            return False
        items = await self._thread(self.heartbeat.ready, items, now)
        if not items:
            return False
        keys = frozenset(x["key"] for x in items)
        brief = next((x for x in items if x["kind"] == "briefing"), None)
        if brief:
            c = self._composed
            if c and c[3] == keys and c[4] == gen and now - c[2] < COMPOSED_FOR:
                text, brain = c[0], c[1]
            else:
                self._auto = call = self.oneoff.call()
                try:
                    text, brain = await self._thread(self.compose, now, brief.get("why"), call)
                except Interrupted:
                    return False
                finally:
                    self._auto = None
                self._composed = (text, brain, now, keys, gen)
            named = items
            if not memory.enabled() or memory.generation() != gen:      # wiped or turned off while it was written
                self._composed = None
                return False
            if await self._quiet(now):                     # it took a while: is the way still clear?
                return False
        else:
            guard = await self._thread(self._guard)
            text, named = merge([self._safe(x, guard) for x in items])
            brain = "none"
        if not text or not named:
            return False
        kinds = sorted({x["kind"] for x in named})
        marked: list = []

        def ok() -> bool:
            return (not self._closed and memory.enabled() and memory.generation() == gen
                    and all(self.allowed(k) for k in kinds))

        def started() -> None:                              # from a thread: the first of it is being heard
            if not marked:
                marked.append(self.mark(named, now, gen))

        def watch() -> bool:                                # from a thread, while it is said
            return bool(self.quiet.reasons(WATCH))

        outcome = await self.host.speak_proactive(text, kinds, brain, ok=ok, started=started, watch=watch)
        if outcome == "refused":
            return False
        if outcome == "requeue":
            if marked:
                await self._thread(self.undo, marked[0])
            return False
        if not marked:                                      # stopped before a word was heard: dismissed
            await self._thread(started)
        return True

    # --- the briefing --------------------------------------------------------------------------------------

    def facts(self, now: float, why: str | None) -> tuple[str, list, list, list]:
        """(core, loops due today, news, machine) for a briefing (blocking: files and probes). What holds a
        saved secret's value is left out."""
        when = dt.datetime.fromtimestamp(now).astimezone()
        core = ""
        loops: list[tuple[str, str]] = []
        guard = None
        with memory.LOCK:
            if memory.enabled():
                from ..memory import core as core_mod
                st = memory.open_store()
                guard = st.guard()
                core = core_mod.render(st)
                today_ends = (when - dt.timedelta(hours=briefing.DAY_STARTS)).replace(
                    hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1, hours=briefing.DAY_STARTS)
                for r in sorted(scheduler.reminders(st), key=lambda r: r.when):
                    if r.when < today_ends and not guard.holds(r.text):
                        loops.append((r.text, r.when.astimezone().strftime("%H:%M") if r.when > when else "overdue"))
        with self._lock:
            state = self.state or {}
            since = state.get("briefed_at") or 0
            news = [r["text"] for r in state.get("recent", [])
                    if r.get("kind") == "job" and not r.get("said") and r.get("at", 0) > since]
        if guard is not None:
            news = [n for n in news if not guard.holds(n)]
        machine = []
        p = self.events._soft("battery", self.events.battery, None) or {}
        if str(p.get("battery_status", "")).lower() == "discharging" and p.get("battery_percent", 100) < 20:
            machine.append(f"Battery at {p['battery_percent']} percent and not charging")
        if (self.events._soft("update status", self.events.update, None) or {}).get("state") == "available":
            machine.append("An Auren update is ready to install")
        bad = self.failed()
        if bad:
            machine.append("Failed user services: " + ", ".join(bad[:4]))
        return core, loops, news, machine

    def compose(self, now: float, why: str | None, call: Call | None = None) -> tuple[str, str]:
        """(briefing, which brain wrote it: claude, codex or none). Raises Interrupted when stopped. A
        model's briefing that holds a saved secret's value isn't used: the plain one is."""
        when = dt.datetime.fromtimestamp(now).astimezone()
        core, loops, news, machine = self.facts(now, why)
        message = briefing.facts(when, why, core, loops, news, machine)
        brain = getattr(self.host, "brain", None)
        mode = getattr(brain, "mode", "auto")
        backup = bool(getattr(brain, "using_backup", False))
        try:
            text, used = self.oneoff.ask(briefing.SYSTEM, message, mode=mode, backup_first=backup, call=call)
            text = briefing.cap(text)
            guard = self._guard()
            if text and not (guard is not None and guard.holds(text)):
                return text, used
            if text:
                log.warning("proactive: the written briefing held a saved secret: using the plain one")
        except Interrupted:
            raise
        except BrainError as e:
            log.warning("proactive: the briefing call failed, using the plain one: %s", e)
        return briefing.fallback(when, why, loops, news, machine), "none"

    async def brief_now(self) -> Brief:
        """ "What's up": a briefing now, whatever the quiet rules say (the daemon holds its lock). Nothing is
        consumed until the daemon says it (`delivered`), and then only what was waiting when it was
        written. Raises Interrupted on Stop (`stop_requested`)."""
        now = self.clock()
        self._asked = call = self.oneoff.call()
        try:
            await self._thread(self.collect, now)
            items = [x for x in self._ready()]
            gen = self.gen
            text, brain = await self._thread(self.compose, now, None, call)
        except asyncio.CancelledError:
            call.stop()
            raise
        finally:
            self._asked = None
        if call.stopped:
            raise Interrupted("cancelled")
        return Brief(text, brain, items, now, gen if gen is not None else -1, frozenset(x["key"] for x in items))

    def stop_requested(self) -> None:
        """Stop: the "what's up" being written, if any (the automatic one is left alone)."""
        call = self._asked
        if call is not None:
            call.stop()

    async def delivered(self, b: Brief) -> None:
        """The requested briefing is being said: what was in it leaves the queue, and the day is briefed."""
        with self._lock:
            items = [dict(x) for x in self.queue.items if x["key"] in b.keys]
        await self._thread(self.mark, items, b.at, b.gen, True)

    # --- the loop ----------------------------------------------------------------------------------------

    async def run(self) -> None:
        try:
            await self._rounds()
        finally:
            await self.heartbeat.close()          # a beat in progress is stopped and awaited, thread and all

    async def _rounds(self) -> None:
        log.info("proactive: started (briefing %s, interrupts %s)",
                 "on" if self.briefing_on else "off", "on" if self.interrupts_on else "off")
        while not self._closed:
            try:
                wait = await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad round never stops the loop
                log.exception("proactive: a round failed")
                wait = TICK
            await asyncio.sleep(wait)
