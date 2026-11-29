"""What Auren remembers about the user (decision 0004): Markdown files in MEMORY_DIR, a keyword index
over them and history.jsonl, and the core that goes with every request.

`enabled()` is the one switch. When it is false (memory.enabled = false, and always on macOS for now)
nothing here runs: the prompt, the messages and the tool list are what they were before memory, and the
memory folder is neither read nor written. Turning it back on picks up the same files.

A process that runs a brain (the daemon, `auren chat`, `auren ask`) sets the switch once, with
`set_enabled`, from config.toml as it was when it started; the daemon sets it again when it turns memory on
or off, as one step with the restart of Claude (daemon.set_memory). Until it is set, config.toml is read.

LOCK is held by each memory tool for the whole of its work, and by the daemon to turn memory off or wipe
it: a tool call that was running when memory went off or was wiped (an interrupted answer's) finds it so
when it gets the lock, and does nothing. Each of those steps also moves `generation()` on, so a call that
began before it is refused even though memory is still on after a wipe.
"""

from __future__ import annotations

import threading
from pathlib import Path

from .. import config
from ..config import HISTORY, MEMORY_DIR

ROOT: Path = MEMORY_DIR
HISTORY_FILE: Path = HISTORY

TOOLS = frozenset({"memory_search", "memory_secret", "memory_save", "memory_forget", "memory_pin",
                   "memory_remind"})    # memory_remind: proactive/scheduler.py
OFF = "memory is off: the user turned it off (they can say \"turn your memory on\"). Nothing was saved or looked up."
CHANGED = "error: memory was turned off or wiped while this ran: nothing was done. Don't retry."
UNAVAILABLE = "Memory isn't available on this computer yet."

LOCK = threading.RLock()
_state: bool | None = None          # set by set_enabled; None: config.toml decides
_generation = 0


def enabled() -> bool:
    """Is memory on? Linux only for now; on macOS the setting is ignored."""
    if config.MAC:
        return False
    if _state is not None:
        return _state
    from ..settings import current
    return current().get("memory.enabled", True) is not False


def set_enabled(on: bool | None) -> None:
    """The switch for this process from now on (None: read config.toml again)."""
    global _state, _generation
    with LOCK:
        _state = None if on is None else bool(on)
        _generation += 1


def generation() -> int:
    return _generation


def wipe() -> bool:
    """Delete what is remembered (Store.wipe), after any memory tool still running. True if there was any."""
    global _generation
    with LOCK:
        _generation += 1
        return open_store().wipe()


def open_store():
    from .store import Store
    return Store(ROOT)


def open_index():
    from .index import Index
    return Index(open_store(), HISTORY_FILE)
