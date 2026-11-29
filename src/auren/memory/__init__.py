"""What Auren remembers about the user (decision 0004): Markdown files in MEMORY_DIR, a keyword index
over them and history.jsonl, and the core that goes in every prompt.

`enabled()` is the one switch. When it is false (memory.enabled = false, and always on macOS for now)
nothing here runs: the prompt and the tool list are what they were before memory, and the memory folder
is neither read nor written. Turning it back on picks up the same files.
"""

from __future__ import annotations

from pathlib import Path

from .. import config
from ..config import HISTORY, MEMORY_DIR

ROOT: Path = MEMORY_DIR
HISTORY_FILE: Path = HISTORY

TOOLS = frozenset({"memory_search", "memory_secret", "memory_save", "memory_forget", "memory_pin"})
OFF = "memory is off: the user turned it off (they can say \"turn your memory on\"). Nothing was saved or looked up."


def enabled() -> bool:
    """Is memory on? Linux only for now; on macOS the setting is ignored."""
    if config.MAC:
        return False
    from ..settings import current
    return current().get("memory.enabled", True) is not False


def open_store():
    from .store import Store
    return Store(ROOT)


def open_index():
    from .index import Index
    return Index(open_store(), HISTORY_FILE)
