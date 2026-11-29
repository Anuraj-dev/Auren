"""What Auren remembers about the user (decision 0004): Markdown files in MEMORY_DIR, a keyword index
over them and history.jsonl, and the core that goes with every request.

`enabled()` is the one switch. When it is false (memory.enabled = false, and always on macOS for now)
nothing here runs: the prompt, the messages and the tool list are what they were before memory, and the
memory folder is neither read nor written. Turning it back on picks up the same files.

The switch is the same for every process that runs a brain (the daemon, `auren chat`, `auren ask`): each
reads memory.enabled from config.toml (again only when the file changed) when a request starts and at each
memory tool call. `switch()` changes it, and `wipe()` deletes what is remembered; both move `generation()`
on (memory.gen, next to the memory folder, so that memory off creates nothing in it), holding the files'
lock alone (store.writing). A memory tool holds that lock and LOCK for the whole of its work, and does
nothing if memory is off or the generation isn't the one its request started with: a tool call that was
running when memory went off or was wiped (an interrupted answer's, another process's) finds it so when it
gets the lock. A process whose brain was started with another `state()` starts it again before it answers
(its prompt and tools are fixed when it starts): the daemon, and `auren chat` before each message.

If config.toml can't be read (a mistake in it, while it's being edited), the last value read stays.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import threading
from pathlib import Path

from .. import config
from ..config import HISTORY, MEMORY_DIR

ROOT: Path = MEMORY_DIR
HISTORY_FILE: Path = HISTORY

TOOLS = frozenset({"memory_search", "memory_secret", "memory_save", "memory_forget", "memory_pin"})
OFF = "memory is off: the user turned it off (they can say \"turn your memory on\"). Nothing was saved or looked up."
CHANGED = "error: memory was turned off or wiped while this ran: nothing was done. Don't retry."
UNAVAILABLE = "Memory isn't available on this computer yet."
GEN = ".gen"                        # memory.gen: the memory folder's name with this after it

LOCK = threading.RLock()
_state: bool | None = None          # set by set_enabled (tests): None, config.toml decides
_read: tuple[tuple, bool] | None = None   # config.toml as last read: (path, inode, mtime, size), memory.enabled


def enabled() -> bool:
    """Is memory on? Linux only for now; on macOS the setting is ignored."""
    if config.MAC:
        return False
    if _state is not None:
        return _state
    return _configured()


def _configured() -> bool:
    """memory.enabled in config.toml, read again only when the file changed (it is asked often)."""
    global _read
    from .. import settings
    path = settings.CONFIG_FILE
    try:
        st = path.stat()
    except OSError:
        return True                 # no config.toml yet: the default
    key = (str(path), st.st_ino, st.st_mtime_ns, st.st_size)
    if _read is not None and _read[0] == key:
        return _read[1]
    last = _read[1] if _read is not None and _read[0][0] == key[0] else True
    import tomlkit
    try:
        text = path.read_text()
        tomlkit.parse(text)
    except (OSError, ValueError, tomlkit.exceptions.TOMLKitError):
        on = last                   # being edited: what it said before
    else:
        on = settings.read(text)[0].get("memory.enabled", True) is not False
    _read = (key, on)
    return on


def _gen_file() -> Path:
    from .store import beside
    return beside(ROOT, GEN)


def generation() -> int:
    """How many times memory was turned on or off or wiped (memory.gen; 0 before the first)."""
    try:
        return int(_gen_file().read_text().strip() or 0)
    except (OSError, ValueError):
        return 0


def _bump() -> None:
    """Move generation() on (the files' lock is held alone)."""
    path = _gen_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(f"{generation() + 1}\n")
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def state() -> tuple[bool, int]:
    """What a brain started now would be given: memory on or off, and the generation. A process whose brain
    was started with another one starts it again before it answers."""
    if config.MAC:
        return False, 0
    from .store import reading
    with reading(ROOT):
        return enabled(), generation()


def switch(on: bool) -> bool:
    """Turn memory on or off for every process: memory.enabled in config.toml (if it says otherwise), and
    the generation moved on, after any memory tool still running. False if config.toml can't be saved
    (nothing changes then)."""
    global _state
    from ..settings import save
    from .store import writing
    with LOCK, writing(ROOT):
        if _configured() != on and not save({"memory.enabled": on}):
            return False
        if _state is not None:
            _state = on
        _bump()
        return True


def set_enabled(on: bool | None) -> None:
    """The switch for this process alone (tests): None, config.toml decides again. The generation moves on."""
    global _state
    from .store import writing
    with LOCK, writing(ROOT):
        _state = None if on is None else bool(on)
        _bump()


def wipe() -> bool:
    """Delete what is remembered (Store.wipe), after any memory tool still running. True if there was any."""
    from .store import writing
    with LOCK, writing(ROOT):
        _bump()
        return open_store().wipe()


def has_anything() -> bool:
    """Is there anything to wipe (any file in the memory folder, the index too)?"""
    return open_store().has_anything()


def open_store():
    from .store import Store
    return Store(ROOT)


def open_index():
    from .index import Index
    return Index(open_store(), HISTORY_FILE)
