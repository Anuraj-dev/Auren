"""When Auren keeps quiet: nothing unprompted is said while any of these holds.

- do not disturb is on (mako's `do-not-disturb` mode, or the Omarchy shell's notifications switch);
- the window in front is fullscreen (`hyprctl activewindow -j`);
- another app is recording from the microphone (a PipeWire capture stream; Auren's own, made by its
  pw-record, isn't counted, nor are monitors of the speakers or level meters);
- the screen is locked (hyprlock, or logind's LockedHint): nobody is there to hear it.

A probe that fails (the command is missing, it times out, its output can't be read) counts as not quiet,
and is logged once. Each probe is a plain function, so tests give their own.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from collections.abc import Callable

log = logging.getLogger("auren")
TIMEOUT = 3.0


def run(cmd: list[str]) -> tuple[int, str]:
    """(exit code, stdout). Raises when the command is missing or takes too long."""
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    return p.returncode, p.stdout


# --- the probes, each given a runner ----------------------------------------------------------------

def dnd(runner=run, which=shutil.which) -> bool:
    if which("makoctl"):
        code, out = runner(["makoctl", "mode"])
        if code == 0:
            return "do-not-disturb" in out.split()
    if which("omarchy-shell"):
        code, out = runner(["omarchy-shell", "notifications", "isDnd"])
        if code == 0:
            return out.strip().lower() in ("on", "true", "yes", "1")
    raise RuntimeError("no do-not-disturb switch found (makoctl or omarchy-shell)")


def fullscreen(runner=run) -> bool:
    code, out = runner(["hyprctl", "activewindow", "-j"])
    if code != 0:
        raise RuntimeError(f"hyprctl activewindow failed ({code})")
    win = json.loads(out or "{}")
    if not isinstance(win, dict):
        return False
    fs = win.get("fullscreen", 0)
    if isinstance(fs, bool):           # older Hyprland: a bool, with fullscreenMode 1 for "maximized"
        return fs and win.get("fullscreenMode", 0) != 1
    try:
        return bool(int(fs) & 2)       # 0 none, 1 maximized, 2 fullscreen, 3 both
    except (TypeError, ValueError):
        return False


def _parent(pid: int) -> int:
    with open(f"/proc/{pid}/stat") as f:
        # The command name is in brackets and may hold spaces: the parent is the second field after it.
        return int(f.read().rsplit(")", 1)[1].split()[1])


def _ours(pid: int, own: int, parent: Callable[[int], int]) -> bool:
    """Is `pid` this process or one it started (any depth)?"""
    for _ in range(64):
        if pid == own:
            return True
        if pid <= 1:
            return False
        try:
            pid = parent(pid)
        except (OSError, ValueError, IndexError):
            return False
    return False


def mic(runner=run, own: int | None = None, parent: Callable[[int], int] = _parent) -> bool:
    """Is another app capturing from a microphone?"""
    own = os.getpid() if own is None else own
    code, out = runner(["pactl", "-f", "json", "list", "source-outputs"])
    if code != 0:
        raise RuntimeError(f"pactl list source-outputs failed ({code})")
    streams = json.loads(out or "[]")
    if not streams:
        return False
    code, out = runner(["pactl", "-f", "json", "list", "sources"])
    if code != 0:
        raise RuntimeError(f"pactl list sources failed ({code})")
    monitors = set()
    for s in json.loads(out or "[]"):
        name = str(s.get("name", ""))
        if name.endswith(".monitor") or s.get("monitor_of_sink") not in (None, "", "n/a"):
            monitors.add(s.get("index"))
            monitors.add(name)
    for st in streams:
        props = st.get("properties") or {}
        if st.get("corked"):
            continue                                    # paused: not recording
        if st.get("source") in monitors or str(props.get("stream.monitor", "")).lower() == "true":
            continue                                    # recording the speakers, or a level meter
        if str(props.get("media.name", "")).lower().startswith("peak detect"):
            continue                                    # pavucontrol's meters
        try:
            pid = int(props.get("application.process.id", ""))
        except ValueError:
            return True                                 # someone's recording, and it isn't known to be us
        if not _ours(pid, own, parent):
            return True
    return False


def locked(runner=run, which=shutil.which, session: str | None = None) -> bool:
    """Is the screen locked? hyprlock running, or logind says the session is locked."""
    found = False
    if which("pgrep"):
        found = True
        code, _ = runner(["pgrep", "-x", "hyprlock"])
        if code == 0:
            return True
    session = os.environ.get("XDG_SESSION_ID", "") if session is None else session
    if session and which("loginctl"):
        found = True
        code, out = runner(["loginctl", "show-session", session, "-p", "LockedHint"])
        if code == 0 and out.strip().lower() == "lockedhint=yes":
            return True
    if not found:
        raise RuntimeError("no way to tell whether the screen is locked (pgrep or loginctl)")
    return False


DEFAULT = {"do not disturb": dnd, "fullscreen": fullscreen, "microphone in use": mic, "screen locked": locked}


class Quiet:
    """The quiet rules. `probes`: name -> a function that says whether that rule holds now."""

    def __init__(self, probes: dict[str, Callable[[], bool]] | None = None):
        self.probes = dict(DEFAULT if probes is None else probes)
        self._failing: set[str] = set()

    def _check(self, name: str) -> bool:
        try:
            on = bool(self.probes[name]())
        except Exception as e:  # noqa: BLE001 - a broken probe never keeps Auren quiet
            if name not in self._failing:
                self._failing.add(name)
                log.warning("proactive: can't tell %s (%s): counted as not quiet", name, e)
            return False
        self._failing.discard(name)
        return on

    def reasons(self) -> list[str]:
        """Every rule that holds now (empty: Auren may speak)."""
        return [name for name in self.probes if self._check(name)]

    def locked(self) -> bool | None:
        """The lock rule alone (the away signal). None when it can't be told."""
        if "screen locked" not in self.probes:
            return None
        try:
            return bool(self.probes["screen locked"]())
        except Exception:  # noqa: BLE001
            return None
