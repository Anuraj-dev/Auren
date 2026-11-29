"""One model call outside the conversation (the briefing): Claude Haiku through `claude -p`, or Codex when
Claude's usage limit is reached, as the brain's mode says. Nothing of it goes into the warm conversation.

Claude runs with no tools, no MCP servers, none of the user's own Claude settings and no session kept,
from the brain's working folder (outside $HOME, so no CLAUDE.md is read). Codex runs read-only, ephemeral,
without project docs. Either can be stopped from another thread (`stop()`), which Stop does.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import threading

from ..brain import LIMIT_WORDS, BrainError, Interrupted, UsageLimit, speakable
from ..config import brain_dir

TIMEOUT = 60


def _limit(text: str) -> bool:
    return any(w in text.lower() for w in LIMIT_WORDS)


class OneOff:
    def __init__(self, claude_model: str = "haiku", codex_model: str = "gpt-6-luna", codex_effort: str = "low"):
        self.claude_model, self.codex_model, self.codex_effort = claude_model, codex_model, codex_effort
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._stopped = False

    # --- running one process ---------------------------------------------------------------------------

    def _run(self, cmd: list[str], stdin: str, cwd) -> tuple[int, str, str]:
        with self._lock:
            if self._stopped:
                raise Interrupted("cancelled")
            try:
                self._proc = proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                     stderr=subprocess.PIPE, text=True, cwd=cwd)
            except FileNotFoundError as e:
                raise BrainError(f"{cmd[0]} isn't installed") from e
        try:
            out, err = proc.communicate(stdin, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise BrainError(f"{cmd[0]} took longer than {TIMEOUT}s") from None
        finally:
            with self._lock:
                self._proc = None
        if self._stopped:
            raise Interrupted("cancelled")
        return proc.returncode, out, err

    def reset(self) -> None:
        """Before a new call: a stop() from now on stops it (one that came earlier is forgotten)."""
        with self._lock:
            self._stopped = False

    def stop(self) -> None:
        """Stop the call in progress (from any thread): it raises Interrupted."""
        with self._lock:
            self._stopped = True
            if self._proc and self._proc.poll() is None:
                self._proc.kill()

    # --- the two brains --------------------------------------------------------------------------------

    def claude(self, system: str, message: str) -> str:
        cmd = ["claude", "-p", "--model", self.claude_model, "--effort", "low", "--output-format", "json",
               "--settings", json.dumps({"alwaysThinkingEnabled": False}),
               "--system-prompt", system, "--tools", "", "--strict-mcp-config",
               "--mcp-config", json.dumps({"mcpServers": {}}), "--setting-sources", "local",
               "--no-session-persistence"]
        code, out, err = self._run(cmd, message, brain_dir())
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

    def codex(self, system: str, message: str) -> str:
        workdir = brain_dir()
        last = workdir / f"codex-oneoff-{os.getpid()}-{secrets.token_hex(4)}.txt"
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-m", self.codex_model,
               "-c", f"model_reasoning_effort={self.codex_effort}", "-c", "project_doc_max_bytes=0",
               "--output-last-message", str(last), "-"]
        try:
            code, out, err = self._run(cmd, f"{system}\n\n{message}", workdir)
            text = last.read_text().strip() if last.exists() else ""
        finally:
            last.unlink(missing_ok=True)
        if code != 0 or not text:
            raise BrainError("codex failed: " + (err or out)[-300:])
        return text

    def ask(self, system: str, message: str, mode: str = "auto", backup_first: bool = False) -> tuple[str, str]:
        """(text, which brain) for one message. mode: the brain's mode (auto, claude, codex); backup_first:
        auto mode while Codex is standing in for Claude. Raises BrainError when neither answers, Interrupted
        when stopped since the last reset()."""
        if mode == "codex" or (mode == "auto" and (backup_first or not shutil.which("claude"))):
            return speakable(self.codex(system, message)), "codex"
        try:
            return speakable(self.claude(system, message)), "claude"
        except UsageLimit:
            if mode == "claude":
                raise
        return speakable(self.codex(system, message)), "codex"
