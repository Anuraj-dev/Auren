"""One-off calls to Claude, outside the conversation (decision 0004: extraction, and later the briefing and
the heartbeat): instructions and one message in, the model's text out.

    text = once(RULES, message)         # Haiku

A fresh `claude -p` with no tools, no MCP servers and none of the user's Claude settings (the judge's way,
brain/judge.py). Claude only: no other model is asked, so what is sent goes to one place. Raises UsageLimit
on a usage limit (a session or weekly limit, a 429), BrainError for anything else (not installed, a timeout,
an error, shutting down). An error says what kind it was and how long the output was, never what it said:
a reply or stderr can echo what it was sent.

The child runs in its own process group. Every running one is known here, so the daemon can end them (cancel:
a wipe; close: shutting down, after which none starts).
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import threading

from ..config import brain_dir
from . import LIMIT_WORDS, BrainError, UsageLimit

TIMEOUT = 180.0             # seconds for one answer
LIMITED = (*LIMIT_WORDS, "session limit", "weekly limit", "hit your limit", "429", "too many requests",
           "rate_limit", "overloaded")

_children: set[subprocess.Popen] = set()
_lock = threading.Lock()
_closed = threading.Event()


def _end(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    if proc.poll() is None:
        proc.kill()


def cancel() -> None:
    """End the calls running now (their callers get BrainError). Later ones start as usual."""
    with _lock:
        running = list(_children)
    for proc in running:
        _end(proc)


def close() -> None:
    """Shutting down: end the calls running now, and start none after."""
    _closed.set()
    cancel()


def closed() -> bool:
    return _closed.is_set()


def _run(cmd: list[str], text: str, timeout: float) -> tuple[int, str, str]:
    if _closed.is_set():
        raise BrainError("shutting down")
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, cwd=brain_dir(), start_new_session=True)
    except OSError as e:
        raise BrainError(f"{cmd[0]} can't start ({type(e).__name__})") from None
    with _lock:
        _children.add(proc)
    try:
        if _closed.is_set():            # close() came while it started
            _end(proc)
        out, err = proc.communicate(text, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise BrainError(f"{cmd[0]} took longer than {timeout:.0f}s") from None
    finally:
        if proc.poll() is None:
            _end(proc)
        proc.wait()
        with _lock:
            _children.discard(proc)
    if _closed.is_set():
        raise BrainError("shutting down")
    return proc.returncode, out or "", err or ""


def _limited(*texts: str) -> bool:
    return any(w in t.lower() for t in texts for w in LIMITED)


def claude(system: str, message: str, model: str = "haiku", timeout: float = TIMEOUT) -> str:
    if shutil.which("claude") is None:
        raise BrainError("Claude Code isn't installed (no claude command)")
    cmd = ["claude", "-p", "--output-format", "json", "--model", model, "--effort", "low",
           "--settings", json.dumps({"alwaysThinkingEnabled": False}), "--system-prompt", system,
           "--tools", "", "--mcp-config", json.dumps({"mcpServers": {}}), "--strict-mcp-config",
           "--setting-sources", "local", "--no-session-persistence"]
    code, out, err = _run(cmd, message, timeout)
    try:
        ev = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    except (json.JSONDecodeError, IndexError):
        ev = {}
    ev = ev if isinstance(ev, dict) else {}
    result = ev.get("result") if isinstance(ev.get("result"), str) else ""
    if code != 0 or ev.get("is_error") or not result:
        status = str(ev.get("api_error_status") or "")
        if _limited(result, err, status):
            raise UsageLimit("Claude's usage limit is reached")
        raise BrainError(f"claude failed (exit {code}; {len(out)} characters out, {len(err)} on stderr)")
    return result


def once(system: str, message: str, brain=None) -> str:
    """Haiku's answer (module docstring), whatever the brain's mode: `brain` is kept for callers."""
    return claude(system, message)
