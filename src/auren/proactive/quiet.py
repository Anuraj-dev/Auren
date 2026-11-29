"""When Auren keeps quiet: nothing unprompted is said while any of these holds.

- do not disturb is on (mako's `do-not-disturb` mode, or the Omarchy shell's notifications switch);
- the window in front is fullscreen (`hyprctl activewindow -j`);
- another app is recording from the microphone (a PipeWire capture stream; Auren's own, the pw-record
  this daemon started and marked with OWN_STREAM, isn't counted, nor are monitors of the speakers or level
  meters);
- the screen is locked (the Omarchy shell's lock, the compositor's session lock, hyprlock, or logind's
  LockedHint): nobody is there to hear it.

A probe that fails (the command is missing, it times out, its output can't be read) counts as quiet: Auren
would rather wait than speak into a call or a locked screen. It is logged once. The rules are asked once
the way is clear, again just before speaking (after a briefing was written), and the lock and the mic
about once a second while it speaks (`WATCH`). Each probe is a plain function, so tests give their own.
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
OWN_STREAM = "auren.ears"       # ears.OWN_STREAM: the property Auren's pw-record carries, set to the daemon's pid
WATCH = ("screen locked", "microphone in use")     # asked while it speaks: either stops it


def run(cmd: list[str]) -> tuple[int, str]:
    """(exit code, stdout). Raises when the command is missing or takes too long."""
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    return p.returncode, p.stdout


# --- the probes, each given a runner ----------------------------------------------------------------

def dnd(runner=run, which=shutil.which) -> bool:
    """Is do not disturb on? False where there is no switch for it at all (neither makoctl nor
    omarchy-shell is installed: nothing can turn it on). Raises when an installed switch can't be read."""
    tools = [t for t in ("makoctl", "omarchy-shell") if which(t)]
    if not tools:
        return False
    if "makoctl" in tools:
        code, out = runner(["makoctl", "mode"])
        if code == 0:
            return "do-not-disturb" in out.split()
    if "omarchy-shell" in tools:
        code, out = runner(["omarchy-shell", "notifications", "isDnd"])
        if code == 0:
            return out.strip().lower() in ("on", "true", "yes", "1")
    raise RuntimeError("the do-not-disturb switch can't be read")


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


def mic(runner=run, own: int | None = None) -> bool:
    """Is another app capturing from a microphone? Only the capture stream this daemon made (its pw-record,
    marked OWN_STREAM = this pid) is Auren's own: anything else recording counts, a recorder started from
    Auren's shell included."""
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
        if str(props.get(OWN_STREAM, "")) == str(own):
            continue                                    # Auren listening
        return True
    return False


def _ask(runner, cmd: list[str]) -> tuple[int, str] | None:
    try:
        return runner(cmd)
    except Exception:  # noqa: BLE001 - one source failing leaves the others to tell
        return None


def _compositor(runner) -> bool | None:
    """Hyprland's session lock: True when a monitor is blocked by LOCK (an ext-session-lock is held, by any
    locker, even one whose client died), False when a monitor could be read and isn't, None when it can't be
    told (every monitor stopped at WORKSPACE before the lock was looked at, or hyprctl failed). The same test
    as Omarchy's own /usr/share/omarchy/bin/omarchy-hyprland-session-locked."""
    got = _ask(runner, ["hyprctl", "-j", "monitors"])
    if not got or got[0] != 0:
        return None
    try:
        monitors = json.loads(got[1] or "[]")
    except ValueError:
        return None
    if not isinstance(monitors, list):
        return None
    blockers = [m.get("solitaryBlockedBy") or [] for m in monitors if isinstance(m, dict)]
    if any("LOCK" in b for b in blockers):
        return True
    if any("WORKSPACE" not in b for b in blockers):
        return False
    return None


def locked(runner=run, which=shutil.which, session: str | None = None) -> bool:
    """Is the screen locked? Raises when it can't be told (which counts as quiet, and as not seen).

    On Omarchy two sources decide: the shell's own lock (`omarchy-shell lock isLocked`, the "lock" IPC target
    of shell/plugins/lock/Service.qml: true while a lock is asked for or held) and the compositor's session
    lock (`hyprctl -j monitors`, LOCK among a monitor's solitaryBlockedBy). Either saying locked is locked;
    one saying unlocked, with none saying locked, is unlocked. hyprlock running and logind's LockedHint count
    as locked too; only where neither Omarchy source is installed can they say unlocked."""
    shell, hypr = bool(which("omarchy-shell")), bool(which("hyprctl"))
    told = False
    if shell:
        got = _ask(runner, ["omarchy-shell", "lock", "isLocked"])
        if got and got[0] == 0:
            said = got[1].strip().lower()
            if said == "true":
                return True
            told |= said == "false"
    if hypr:
        held = _compositor(runner)
        if held:
            return True
        told |= held is False
    weak = False
    if which("pgrep"):
        got = _ask(runner, ["pgrep", "-x", "hyprlock"])
        if got and got[0] == 0:
            return True
        weak |= bool(got) and got[0] == 1
    session = os.environ.get("XDG_SESSION_ID", "") if session is None else session
    if session and which("loginctl"):
        got = _ask(runner, ["loginctl", "show-session", session, "-p", "LockedHint"])
        if got and got[0] == 0:
            said = got[1].strip().lower()
            if said == "lockedhint=yes":
                return True
            weak |= said == "lockedhint=no"
    if told or (weak and not (shell or hypr)):
        return False
    raise RuntimeError("can't tell whether the screen is locked")


DEFAULT = {"do not disturb": dnd, "fullscreen": fullscreen, "microphone in use": mic, "screen locked": locked}


class Quiet:
    """The quiet rules. `probes`: name -> a function that says whether that rule holds now."""

    def __init__(self, probes: dict[str, Callable[[], bool]] | None = None):
        self.probes = dict(DEFAULT if probes is None else probes)
        self._failing: set[str] = set()

    def _check(self, name: str) -> bool:
        try:
            on = bool(self.probes[name]())
        except Exception as e:  # noqa: BLE001 - a probe that can't tell keeps Auren quiet
            if name not in self._failing:
                self._failing.add(name)
                log.warning("proactive: can't tell %s (%s): keeping quiet", name, e)
            return True
        self._failing.discard(name)
        return on

    def reasons(self, only: tuple[str, ...] | None = None) -> list[str]:
        """Every rule that holds now or can't be told (empty: Auren may speak). only: just these rules."""
        return [name for name in self.probes if (only is None or name in only) and self._check(name)]

    def locked(self) -> bool | None:
        """The lock rule alone (the away signal). None when it can't be told: neither here nor away."""
        if "screen locked" not in self.probes:
            return None
        try:
            return bool(self.probes["screen locked"]())
        except Exception:  # noqa: BLE001
            return None
