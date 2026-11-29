"""One model call outside the conversation (the briefing): Claude Haiku through `claude -p`. Nothing of it
goes into the warm conversation, and no other model is tried: when Claude isn't installed, fails, hits its
usage limit or times out, the caller uses its plain template instead (BrainError). With the brain set to
Codex, or Codex standing in for Claude, the caller doesn't call it at all.

Claude runs with no tools, no MCP servers (`--tools ""`, `--strict-mcp-config` with an empty config), none
of the user's own Claude settings and no session kept, from the brain's working folder (outside $HOME, so
no CLAUDE.md is read). The message goes in on stdin from a temporary file, never a pipe, so a child that is
slow to read it can't leave the write half done.

Each call has its own `Call`, which holds its own process: an automatic briefing and a requested one can
run side by side, and stopping one never touches the other. A process is started in a session of its own;
its process group is remembered, so Stop, the timeout and the end of the call kill the whole group, even
after its leader has exited. Once it is killed its pipes are read for at most KILL_GRACE seconds more, so
a descendant that slipped out of the group can't hold the caller. After `OneOff.stop()` no call starts.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from ..brain import LIMIT_WORDS, BrainError, Interrupted, UsageLimit, speakable
from ..config import brain_dir

TIMEOUT = 60
KILL_GRACE = 2.0                # after a kill, how long the pipes are still read before they are given up
SLICE = 0.2                     # how often a running call looks at its stop flag
LIMITS = (*LIMIT_WORDS, "hit your limit")      # Claude Code says "You've hit your limit · resets 3pm"


def _limit(text: str) -> bool:
    return any(w in text.lower() for w in LIMITS)


def _killpg(pgid: int | None) -> None:
    """Kill everything in the process group (the call's session: start_new_session), leader or not."""
    if pgid is not None:
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            os.killpg(pgid, signal.SIGKILL)


def _kill(proc: subprocess.Popen, pgid: int | None) -> None:
    _killpg(pgid)
    with contextlib.suppress(ProcessLookupError, OSError):
        proc.kill()


class Call:
    """One model call's process slot: `stop()` (from any thread) kills only this call's process group."""

    def __init__(self):
        self._lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.pgid: int | None = None
        self.stopped = False

    def stop(self) -> None:
        with self._lock:
            self.stopped = True
            proc, pgid = self.proc, self.pgid
        if proc is not None:
            _kill(proc, pgid)               # the group even when its leader has already exited


class OneOff:
    def __init__(self, claude_model: str = "haiku"):
        self.claude_model = claude_model
        self._lock = threading.Lock()
        self._calls: set[Call] = set()
        self._closed = False

    # --- running one process ---------------------------------------------------------------------------

    def call(self) -> Call:
        """A new call's slot. After stop(), it is stopped from the start."""
        c = Call()
        with self._lock:
            c.stopped = self._closed
        return c

    def _run(self, cmd: list[str], stdin: str, cwd, call: Call | None = None) -> tuple[int, str, str]:
        """(exit code, stdout, stderr). BrainError when it can't be started or took too long; Interrupted
        when stopped (this call, or the whole OneOff, even before it started)."""
        call = call or self.call()
        with self._lock:
            self._calls.add(call)
            closed = self._closed
        try:
            with tempfile.TemporaryFile() as feed:
                feed.write(stdin.encode("utf-8"))
                feed.seek(0)
                with call._lock:
                    if call.stopped or closed:
                        call.stopped = True
                        raise Interrupted("cancelled")
                    try:
                        call.proc = proc = subprocess.Popen(cmd, stdin=feed, stdout=subprocess.PIPE,
                                                            stderr=subprocess.PIPE, cwd=cwd, start_new_session=True)
                    except FileNotFoundError as e:
                        raise BrainError(f"{cmd[0]} isn't installed") from e
                    except OSError as e:              # not executable, no such folder, out of processes
                        raise BrainError(f"{cmd[0]} couldn't start: {e}") from e
                    call.pgid = proc.pid              # its own session: the group id is its pid
                try:
                    return self._wait(proc, call, cmd[0])
                finally:
                    _killpg(call.pgid)                # nothing of it outlives the call
        finally:
            with call._lock:
                call.proc = call.pgid = None
            with self._lock:
                self._calls.discard(call)

    def _wait(self, proc: subprocess.Popen, call: Call, name: str) -> tuple[int, str, str]:
        end = time.monotonic() + TIMEOUT
        killed_at: float | None = None
        while True:
            try:
                out, err = proc.communicate(timeout=SLICE)
                break
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            if killed_at is None and (call.stopped or now >= end):
                _kill(proc, call.pgid)
                killed_at = now
            elif killed_at is not None and now - killed_at >= KILL_GRACE:
                for pipe in (proc.stdout, proc.stderr):     # a descendant outside the group holds them
                    with contextlib.suppress(OSError):
                        pipe.close()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=KILL_GRACE)
                out = err = b""
                break
        if call.stopped:
            raise Interrupted("cancelled")
        if killed_at is not None:
            raise BrainError(f"{name} took longer than {TIMEOUT}s")
        return (proc.returncode, (out or b"").decode("utf-8", "replace"), (err or b"").decode("utf-8", "replace"))

    def stop(self) -> None:
        """Stop every call in progress (from any thread), and any started after: they raise Interrupted.
        For turning the loop off; Stop stops only its own call (`Call.stop`)."""
        with self._lock:
            self._closed = True
            calls = list(self._calls)
        for c in calls:
            c.stop()

    # --- the call ---------------------------------------------------------------------------------------

    def claude(self, system: str, message: str, call: Call | None = None) -> str:
        cmd = ["claude", "-p", "--model", self.claude_model, "--effort", "low", "--output-format", "json",
               "--settings", json.dumps({"alwaysThinkingEnabled": False}),
               "--system-prompt", system, "--tools", "", "--strict-mcp-config",
               "--mcp-config", json.dumps({"mcpServers": {}}), "--setting-sources", "local",
               "--no-session-persistence"]
        code, out, err = self._run(cmd, message, brain_dir(), call)
        try:
            got = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
        except (ValueError, IndexError):
            got = {}
        text = str(got.get("result") or "") if isinstance(got, dict) else ""
        if (isinstance(got, dict) and got.get("is_error")) or code != 0 or not text:
            why = text or err[-300:] or out[-300:]
            if _limit(why):
                raise UsageLimit(why[:300])
            raise BrainError("claude failed: " + why[:300])
        return text

    def ask(self, system: str, message: str, mode: str = "auto", backup_first: bool = False,
            call: Call | None = None) -> tuple[str, str]:
        """(text, "claude") for one message. mode: the brain's mode (auto, claude, codex); backup_first: auto
        mode while Codex is standing in for Claude. Claude is asked only in auto (not standing in) or claude
        mode; in codex mode, while Codex stands in, or when Claude isn't installed, this raises BrainError at
        once, as it does when the call fails: the caller says its plain version. Interrupted when `call` (or
        the whole OneOff) is stopped."""
        call = call or self.call()
        if mode == "codex" or (mode == "auto" and backup_first):
            raise BrainError("the brain is on Codex: no one-off call")
        if not shutil.which("claude"):
            raise BrainError("claude isn't installed")
        return speakable(self.claude(system, message, call)), "claude"
