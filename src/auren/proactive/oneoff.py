"""One model call outside the conversation (the briefing): Claude Haiku through `claude -p`, or Codex when
the Claude call fails, as the brain's mode says. Nothing of it goes into the warm conversation.

Claude runs with no tools, no MCP servers, none of the user's own Claude settings and no session kept,
from the brain's working folder (outside $HOME, so no CLAUDE.md is read). Codex runs read-only, ephemeral,
without project docs and with no MCP servers (see `codex_cmd`).

Each call has its own `Call`, which holds its own process: an automatic briefing and a requested one can
run side by side, and stopping one never touches the other. A process is started in a session of its own,
so Stop and the timeout kill its whole process group, and once it is killed its pipes are read for at most
KILL_GRACE seconds more, so a descendant that slipped out of the group can't hold the caller.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import threading
import time
import tomllib
from pathlib import Path

from ..brain import LIMIT_WORDS, BrainError, Interrupted, UsageLimit, speakable
from ..config import brain_dir

TIMEOUT = 60
KILL_GRACE = 2.0                # after a kill, how long the pipes are still read before they are given up
SLICE = 0.2                     # how often a running call looks at its stop flag
LIMITS = (*LIMIT_WORDS, "hit your limit")      # Claude Code says "You've hit your limit · resets 3pm"
SYSTEM_CONFIG = Path("/etc/codex/config.toml")
_PLAIN_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _limit(text: str) -> bool:
    return any(w in text.lower() for w in LIMITS)


def _kill(proc: subprocess.Popen) -> None:
    """Kill the process and everything in its session (it was started with start_new_session)."""
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError, OSError):
        proc.kill()


class Call:
    """One model call's process slot: `stop()` (from any thread) kills only this call's process."""

    def __init__(self):
        self._lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.stopped = False

    def stop(self) -> None:
        with self._lock:
            self.stopped = True
            proc = self.proc
        if proc is not None and proc.poll() is None:
            _kill(proc)


def system_servers(path: Path = SYSTEM_CONFIG) -> list[str]:
    """The MCP servers named in Codex's system config, which --ignore-user-config still loads."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise BrainError(f"can't read {path}: {e}") from e
    servers = data.get("mcp_servers") or {}
    return sorted(servers) if isinstance(servers, dict) else []


def codex_cmd(model: str, effort: str, last: Path, system_config: Path = SYSTEM_CONFIG) -> list[str]:
    """Codex with no MCP servers. Codex has no `-c` value that empties `mcp_servers`: `-c` values are a
    layer merged key by key over the config files (codex-rs/config/src/overrides.rs and merge.rs), so
    `-c mcp_servers={}` leaves every configured server in place. Instead the user's config.toml, where
    servers and plugins are set up, isn't loaded (`--ignore-user-config`), and each server the system
    config (/etc/codex/config.toml) names is turned off with `-c mcp_servers.<name>.enabled=false`. A
    server name that can't be written as a `-c` key means Codex isn't used (BrainError)."""
    off = []
    for name in system_servers(system_config):
        if not _PLAIN_KEY.fullmatch(name):
            raise BrainError(f"codex: can't turn off the MCP server {name!r} for a one-off call")
        off += ["-c", f"mcp_servers.{name}.enabled=false"]
    return ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config", "-s", "read-only",
            "-m", model, "-c", f"model_reasoning_effort={effort}", "-c", "project_doc_max_bytes=0", *off,
            "--output-last-message", str(last), "-"]


class OneOff:
    def __init__(self, claude_model: str = "haiku", codex_model: str = "gpt-6-luna", codex_effort: str = "low"):
        self.claude_model, self.codex_model, self.codex_effort = claude_model, codex_model, codex_effort
        self._lock = threading.Lock()
        self._calls: set[Call] = set()
        self._closed = False

    # --- running one process ---------------------------------------------------------------------------

    def call(self) -> Call:
        """A new call's slot. After close(), it is stopped from the start."""
        c = Call()
        with self._lock:
            c.stopped = self._closed
        return c

    def _run(self, cmd: list[str], stdin: str, cwd, call: Call | None = None) -> tuple[int, str, str]:
        call = call or self.call()
        with self._lock:
            self._calls.add(call)
        try:
            with call._lock:
                if call.stopped:
                    raise Interrupted("cancelled")
                try:
                    call.proc = proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                        stderr=subprocess.PIPE, text=True, cwd=cwd,
                                                        start_new_session=True)
                except FileNotFoundError as e:
                    raise BrainError(f"{cmd[0]} isn't installed") from e
            return self._wait(proc, stdin, call, cmd[0])
        finally:
            with call._lock:
                call.proc = None
            with self._lock:
                self._calls.discard(call)

    def _wait(self, proc: subprocess.Popen, stdin: str, call: Call, name: str) -> tuple[int, str, str]:
        end = time.monotonic() + TIMEOUT
        killed_at: float | None = None
        first = stdin
        while True:
            try:
                out, err = proc.communicate(first, timeout=SLICE)
                break
            except subprocess.TimeoutExpired:
                first = None                        # stdin was written: retrying must not send it again
            now = time.monotonic()
            if killed_at is None and (call.stopped or now >= end):
                _kill(proc)
                killed_at = now
            elif killed_at is not None and now - killed_at >= KILL_GRACE:
                for pipe in (proc.stdout, proc.stderr):     # a descendant outside the group holds them
                    with contextlib.suppress(OSError):
                        pipe.close()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=KILL_GRACE)
                out = err = ""
                break
        if call.stopped:
            raise Interrupted("cancelled")
        if killed_at is not None:
            raise BrainError(f"{name} took longer than {TIMEOUT}s")
        return proc.returncode, out, err

    def stop(self) -> None:
        """Stop every call in progress (from any thread), and any started after: they raise Interrupted.
        For turning the loop off; Stop stops only its own call (`Call.stop`)."""
        with self._lock:
            self._closed = True
            calls = list(self._calls)
        for c in calls:
            c.stop()

    # --- the two brains --------------------------------------------------------------------------------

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

    def codex(self, system: str, message: str, call: Call | None = None) -> str:
        workdir = brain_dir()
        last = workdir / f"codex-oneoff-{os.getpid()}-{secrets.token_hex(4)}.txt"
        cmd = codex_cmd(self.codex_model, self.codex_effort, last)
        try:
            code, out, err = self._run(cmd, f"{system}\n\n{message}", workdir, call)
            text = last.read_text().strip() if last.exists() else ""
        finally:
            last.unlink(missing_ok=True)
        if code != 0 or not text:
            raise BrainError("codex failed: " + (err or out)[-300:])
        return text

    def ask(self, system: str, message: str, mode: str = "auto", backup_first: bool = False,
            call: Call | None = None) -> tuple[str, str]:
        """(text, which brain) for one message. mode: the brain's mode (auto, claude, codex); backup_first:
        auto mode while Codex is standing in for Claude. In auto mode any failure of the Claude call (a
        usage limit, an error, a timeout) goes to Codex. Raises BrainError when neither answers, Interrupted
        when `call` (or the whole OneOff) is stopped."""
        call = call or self.call()
        if mode == "codex" or (mode == "auto" and (backup_first or not shutil.which("claude"))):
            return speakable(self.codex(system, message, call)), "codex"
        try:
            return speakable(self.claude(system, message, call)), "claude"
        except Interrupted:
            raise
        except BrainError:
            if mode == "claude":
                raise
        return speakable(self.codex(system, message, call)), "codex"
