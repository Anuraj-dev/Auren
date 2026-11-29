"""Reminders: open loops in loops.md that have a due time.

A reminder is an ordinary open loop with one more field in its comment, the local time it is due:

    - Call Sam about the lease <!-- id=3f9a2c saved=2026-11-29 due=2026-11-29T17:00 -->

The time is read as local time. Nothing else is kept about it: when Auren has said it, the proactive
record (state.py) notes the fact's id and that due time, so it is said once, across restarts too. One that
came due while Auren wasn't running is said once when it is back. The loop stays open until the user is
done with it (or it is forgotten); giving it a new time makes it due again.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from ..memory.store import Store, writing

FORMAT = "%Y-%m-%dT%H:%M"
LOOPS = "loops.md"


@dataclass(frozen=True)
class Reminder:
    id: str
    text: str
    due: str                    # as written: 2026-11-29T17:00

    @property
    def when(self) -> dt.datetime:
        return parse(self.due)

    def key(self) -> str:
        return f"reminder:{self.id}:{self.due}"


def parse(text: str) -> dt.datetime:
    """A due time: an ISO date and time, read as local time (one with a UTC offset is turned into local
    time). Seconds are dropped. ValueError if it isn't one."""
    text = (text or "").strip()
    if not text:
        raise ValueError("no time given")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError("a date alone isn't a time: give the hour too, as YYYY-MM-DDTHH:MM")
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{text!r} isn't a time: give it as YYYY-MM-DDTHH:MM") from None
    if when.tzinfo is not None:
        when = when.astimezone().replace(tzinfo=None)
    return when.replace(second=0, microsecond=0)


def remind(store: Store, text: str, when: str, now: dt.datetime) -> tuple[Reminder, dt.datetime]:
    """Save `text` as an open loop due at `when` (local), which must be after `now`. The same text already
    open is given the new time, not doubled."""
    due = parse(when)
    if due <= now.replace(second=0, microsecond=0):
        raise ValueError(f"{due.strftime(FORMAT)} has already passed (it is {now.strftime(FORMAT)} now): "
                         "give a time in the future")
    stamp = due.strftime(FORMAT)
    with writing(store.root):
        fact = store.save(text, "loops")
        fact = store._change(fact, lambda page, f: f.fields.update(due=stamp))
    return Reminder(fact.id, fact.text, stamp), due


def reminders(store: Store) -> list[Reminder]:
    """Every open loop with a readable due time. One whose time can't be read is skipped."""
    out = []
    for f in store.facts([LOOPS]):
        stamp = f.fields.get("due", "")
        if not stamp:
            continue
        try:
            parse(stamp)
        except ValueError:
            continue
        out.append(Reminder(f.id, f.text, stamp))
    return out


def due(found: list[Reminder], fired: dict, now: dt.datetime) -> list[Reminder]:
    """The reminders whose time has come and that weren't said yet (at this due time), soonest first."""
    ready = [r for r in found if r.when <= now and fired.get(r.id) != r.due]
    return sorted(ready, key=lambda r: r.when)


def next_due(found: list[Reminder], fired: dict, now: dt.datetime) -> dt.datetime | None:
    later = [r.when for r in found if r.when > now and fired.get(r.id) != r.due]
    return min(later) if later else None


def spoken(r: Reminder, now: dt.datetime) -> str:
    """What Auren says. One said late (Auren wasn't running, or it had to wait) says when it was for."""
    text = r.text.rstrip(".!?")
    late = now - r.when
    if late >= dt.timedelta(minutes=10):
        when = r.when.strftime("%-I:%M %p").replace(":00 ", " ").lower()
        if r.when.date() != now.date():
            when += " " + ("yesterday" if r.when.date() == now.date() - dt.timedelta(days=1)
                           else r.when.strftime("on %A"))
        return f"A reminder from {when}: {text}."
    return f"Reminder: {text}."


def tidy_fired(fired: dict, found: list[Reminder]) -> dict:
    """Forget what was fired for loops that are gone or closed (a wipe, a forget, a done)."""
    ids = {r.id for r in found}
    return {k: v for k, v in fired.items() if k in ids}


def describe(due: dt.datetime, now: dt.datetime) -> str:
    """'17:00 today', '09:30 tomorrow', '14:00 on Friday 4 December'."""
    clock = due.strftime("%H:%M")
    if due.date() == now.date():
        return f"{clock} today"
    if due.date() == now.date() + dt.timedelta(days=1):
        return f"{clock} tomorrow"
    return f"{clock} on {due.strftime('%A')} {due.day} {due.strftime('%B %Y')}"
