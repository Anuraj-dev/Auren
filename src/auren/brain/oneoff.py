"""One-off calls to the brain's models, outside the conversation (decision 0004: extraction, and later the
briefing and the heartbeat): instructions and one message in, the model's text out.

    text = once(RULES, message, brain)      # brain: the daemon's Brain (its mode and limit), or None

Claude first, like the brain: Haiku through a fresh `claude -p` with no tools, no MCP servers and none of the
user's Claude settings (the judge's way, brain/judge.py). On a usage limit, Codex (`codex exec`, read-only,
no MCP servers), unless the brain is set to Claude only. In codex mode, or while the brain answers with Codex
after a limit, Codex straight away. Raises UsageLimit when the one that answers is limited (both, in auto),
BrainError for anything else (not installed, a timeout, an error).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import signal
import subprocess

from ..config import brain_dir
from . import LIMIT_WORDS, BrainError, UsageLimit

log = logging.getLogger("auren.oneoff")
TIMEOUT = 180.0             # seconds for one answer


def _end(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def _run(cmd: list[str], text: str, timeout: float) -> tuple[int, str, str]:
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, cwd=brain_dir(), start_new_session=True)
    except OSError as e:
        raise BrainError(f"{cmd[0]} can't start: {e}") from e
    try:
        out, err = proc.communicate(text, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        _end(proc)
        raise BrainError(f"{cmd[0]} took longer than {timeout:.0f}s") from e
    finally:
        if proc.poll() is None:
            _end(proc)
    return proc.returncode, out or "", err or ""


def _limited(text: str) -> bool:
    return any(w in text.lower() for w in LIMIT_WORDS)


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
    result = str(ev.get("result") or "") if isinstance(ev, dict) else ""
    if code != 0 or not isinstance(ev, dict) or ev.get("is_error") or not result:
        why = result or err[-300:] or f"exit {code}"
        if _limited(why):
            raise UsageLimit(why[:300])
        raise BrainError("claude failed: " + why[:300])
    return result


def codex(system: str, message: str, model: str = "gpt-6-luna", effort: str = "low",
          timeout: float = TIMEOUT) -> str:
    if shutil.which("codex") is None:
        raise BrainError("Codex isn't installed (no codex command)")
    last = brain_dir() / f"codex-once-{os.getpid()}-{secrets.token_hex(4)}.txt"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-m", model,
           "-c", f"model_reasoning_effort={effort}", "-c", "project_doc_max_bytes=0", "-c", "mcp_servers={}",
           "--json", "--output-last-message", str(last), "-"]
    try:
        code, out, err = _run(cmd, f"{system}\n\nDo not run any commands. Reply with text only.\n\n{message}",
                              timeout)
        text = last.read_text().strip() if last.exists() else ""
    finally:
        last.unlink(missing_ok=True)
    if code != 0 or not text:
        why = (out[-300:] + err[-300:]).strip() or f"exit {code}"
        if _limited(why):
            raise UsageLimit(why[:300])
        raise BrainError("codex failed: " + why[:300])
    return text


def once(system: str, message: str, brain=None) -> str:
    """The answer from the brain's models, by its mode (module docstring)."""
    mode = getattr(brain, "mode", "auto")
    primary, backup = getattr(brain, "primary", None), getattr(brain, "backup", None)
    model = getattr(primary, "model", "haiku")
    to_codex = {"model": getattr(backup, "model", "gpt-6-luna"), "effort": getattr(backup, "effort", "low")}
    if mode == "codex" or (mode == "auto" and getattr(brain, "using_backup", False)):
        return codex(system, message, **to_codex)
    try:
        return claude(system, message, model=model)
    except UsageLimit as e:
        if mode == "claude":
            raise
        log.info("one-off call: Claude is limited (%s), asking Codex", str(e)[:120])
    except BrainError as e:
        if mode == "claude" or shutil.which("claude") is not None:
            raise
        log.info("one-off call: %s, asking Codex", e)       # only Codex is installed
    return codex(system, message, **to_codex)
