"""auren memory: the switch and a look at what is remembered.

  auren memory status     # on or off, how many files, the core's size
  auren memory on | off   # memory.enabled in config.toml; the daemon picks it up (Claude starts again)
  auren memory show       # core.md as it is
  auren memory path       # the memory folder
"""

from __future__ import annotations

import sys

USAGE = "usage: auren memory on|off|status|show|path"


def main(args: list[str]) -> int:
    from .. import config, memory
    cmd = args[0] if args else "status"
    if len(args) > 1 or cmd not in ("on", "off", "status", "show", "path"):
        print(USAGE, file=sys.stderr)
        return 2
    if cmd == "path":
        print(memory.ROOT)
        return 0
    if cmd in ("on", "off"):
        from ..settings import _tell_daemon, set_value
        try:
            set_value("memory.enabled", "true" if cmd == "on" else "false")
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        reply = _tell_daemon()
        note = " (macOS: memory isn't available here yet)" if config.MAC else ""
        print(f"memory {cmd}" + (f" ({reply})" if reply else " (used when Auren starts)") + note)
        return 0
    if cmd == "show":
        core = memory.ROOT / "core.md"
        if not core.is_file():
            print("core.md is empty (nothing saved yet)")
            return 0
        print(core.read_text(encoding="utf-8"), end="")
        return 0
    from .core import BUDGET, render, tokens
    st = memory.open_store()
    state = "on" if memory.enabled() else ("off (macOS: not available yet)" if config.MAC else "off")
    print(f"memory: {state}")
    print(f"folder: {memory.ROOT}")
    print(f"files: {st.count()}")
    print(f"core: about {tokens(render(st))} of {BUDGET} tokens")
    return 0
