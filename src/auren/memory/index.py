"""Keyword search over the memory files and history.jsonl: SQLite FTS5, ranked by BM25 (decision 0004).

The index (index.sqlite in the memory folder) is only a cache of the files. Before each search it is
brought up to date: the facts are indexed again whenever a file's mtime or size changed, and the new
lines at the end of history.jsonl are added (all of it again if the file was replaced or got shorter).
A corrupt index is deleted and built again.

secrets.md is never indexed. Past exchanges that mention passwords, keys or tokens, or that fetched a
secret, are left out too, the rest is redacted, and a hit that holds a saved secret's value is dropped.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .store import SECRETS, Fact, Store

log = logging.getLogger(__name__)

VERSION = "1"
NAME = "index.sqlite"

# Words that say nothing about what is being looked for ("what's my sister's name").
STOP = frozenset("""a an and any are as at be been but by can did do does for from had has have he her his how i
if in is it its just me my of on or our she so that the their them then there they this to was we were what
when where which who whom why will with would you your yours about tell know remember again s t d ll m re ve
""".split())

# Secrets as people say them, which safety.mentions_secrets (made for paths and commands) misses.
SPOKEN_SECRETS = re.compile(r"\b(api|access|secret|private|license|licence)\s+keys?\b|\bpass\s?(code|phrase)s?\b"
                            r"|\bpin\s+(code|number)\b|\bcredentials?\b|\b(2fa|otp|recovery|backup)\s+codes?\b", re.I)


@dataclass
class Hit:
    kind: str           # "fact" or "exchange"
    ref: str            # a fact: "<file>#<id>"; an exchange: "history:<byte offset>"
    at: str             # an exchange's date
    text: str           # what is shown to the brain

    @property
    def file(self) -> str:
        return self.ref.split("#", 1)[0]

    @property
    def id(self) -> str:
        return self.ref.split("#", 1)[1] if "#" in self.ref else ""


def query(words: str) -> str:
    """The FTS5 query for some words: any of them (BM25 ranks those with more first), stop words dropped."""
    terms = [t for t in re.findall(r"\w+", words.lower())]
    kept = [t for t in terms if t not in STOP] or terms
    seen: list[str] = []
    for t in kept:
        if t not in seen:
            seen.append(t)
    return " OR ".join(f'"{t}"' for t in seen)


def fact_body(f: Fact) -> str:
    """What a fact is found by: its text, and the name of its file (a person's or project's name)."""
    place = Path(f.file).with_suffix("").as_posix().replace("/", " ").replace("-", " ")
    return f"{f.text}\n{place}"


def exchange(record: dict, secret_values: list[str] = ()) -> str | None:
    """A history record as it is indexed and shown, or None if it's left out (secret_values: the saved
    secrets, which it mustn't hold)."""
    from ..profile.redact import redact
    from ..safety import mentions_secrets
    said, reply = str(record.get("transcript") or "").strip(), str(record.get("reply") or "").strip()
    if record.get("source") == "forget" or not said or "memory_secret" in (record.get("tools") or []):
        return None
    if any(mentions_secrets(t) or SPOKEN_SECRETS.search(t) for t in (said, reply)):
        return None
    if any(v in said or v in reply for v in secret_values):
        return None
    return redact(f"You said: {said}\nAuren: {reply}" if reply else f"You said: {said}")


def day(at) -> str:
    """A history record's date: the daemon writes `at` as seconds since the epoch."""
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return datetime.datetime.fromtimestamp(at).date().isoformat()
    return str(at or "")[:10]


class Index:
    def __init__(self, store: Store, history: Path):
        self.store = store
        self.history = Path(history)
        self.path = store.root / NAME

    def search(self, words: str, facts: int = 5, exchanges: int = 3) -> list[Hit]:
        """The best matching facts, then the best matching past exchanges."""
        q = query(words)
        if not q:
            return []
        for attempt in (1, 2):
            try:
                with contextlib.closing(self._open()) as db:
                    self._sync(db)
                    hits = self._query(db, q, "fact", facts) + self._query(db, q, "exchange", exchanges)
                break
            except sqlite3.DatabaseError as e:
                if attempt == 2:
                    raise
                log.warning("memory index unreadable (%s): building it again", e)
                self.drop()
        secret_values = self._secret_values()
        return [h for h in hits if not any(v in h.text for v in secret_values)]

    def drop(self) -> None:
        for suffix in ("", "-journal", "-wal", "-shm"):
            with contextlib.suppress(FileNotFoundError):
                Path(f"{self.path}{suffix}").unlink()

    # --- inside --------------------------------------------------------------------------------------

    def _open(self) -> sqlite3.Connection:
        from ..config import _private
        _private(self.store.root)
        new = not self.path.exists()
        db = sqlite3.connect(self.path, timeout=5)
        try:
            if new:
                self.path.chmod(0o600)
            db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5("
                       "body, kind UNINDEXED, ref UNINDEXED, at UNINDEXED, shown UNINDEXED, tokenize='porter unicode61')")
            if self._meta(db, "version") != VERSION:
                db.execute("DELETE FROM docs")
                db.execute("DELETE FROM meta")
                self._set(db, "version", VERSION)
                db.commit()
        except BaseException:
            db.close()
            raise
        return db

    @staticmethod
    def _meta(db: sqlite3.Connection, key: str) -> str | None:
        row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    @staticmethod
    def _set(db: sqlite3.Connection, key: str, value: str) -> None:
        db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))

    def _secret_values(self) -> list[str]:
        """The saved secrets' values (long enough not to match by chance)."""
        return [v for v in (f.text.split(":", 1)[-1].strip() for f in self.store.facts([SECRETS])) if len(v) >= 4]

    def _secrets_signature(self) -> str:
        """Only when secrets.md changed, not what is in it (the index never holds it)."""
        try:
            st = (self.store.root / SECRETS).stat()
        except OSError:
            return ""
        return f"{st.st_mtime_ns} {st.st_size}"

    def _signature(self) -> str:
        out = []
        for f in self.store.files():
            with contextlib.suppress(OSError):
                st = (self.store.root / f).stat()
                out.append([f, st.st_mtime_ns, st.st_size])
        return json.dumps(out)

    def _sync(self, db: sqlite3.Connection) -> None:
        # Write-locked from the first read: two searches at once (tools run in threads, `auren memory` in
        # another process) would otherwise both read the same history offset and add its lines twice.
        db.execute("BEGIN IMMEDIATE")
        sig = self._signature()
        if self._meta(db, "files") != sig:
            db.execute("DELETE FROM docs WHERE kind = 'fact'")
            db.executemany("INSERT INTO docs (body, kind, ref, at, shown) VALUES (?, 'fact', ?, '', ?)",
                           [(fact_body(f), f"{f.file}#{f.id}", f.text) for f in self.store.facts()])
            self._set(db, "files", sig)
        secrets = self._secrets_signature()
        if self._meta(db, "secrets") != secrets:        # a secret saved: past exchanges are read again without it
            self._set(db, "history", "{}")
            self._set(db, "secrets", secrets)
        self._sync_history(db)
        db.commit()

    def _sync_history(self, db: sqlite3.Connection) -> None:
        try:
            st = self.history.stat()
        except OSError:
            st = None
        known = json.loads(self._meta(db, "history") or "{}")
        secret_values = self._secret_values()
        start = int(known.get("offset", 0))
        if st is None or known.get("inode") != st.st_ino or st.st_size < start:
            db.execute("DELETE FROM docs WHERE kind = 'exchange'")
            start = 0
        if st is None:
            self._set(db, "history", "{}")
            return
        if st.st_size == start:
            return
        with self.history.open("rb") as f:
            f.seek(start)
            chunk = f.read(st.st_size - start)
        end = chunk.rfind(b"\n") + 1              # only whole lines: the daemon may be writing the last one
        rows, offset = [], start
        for raw in chunk[:end].splitlines(keepends=True):
            at = offset
            offset += len(raw)
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            shown = exchange(record, secret_values)
            if shown:
                rows.append((shown, f"history:{at}", day(record.get("at")), shown))
        db.executemany("INSERT INTO docs (body, kind, ref, at, shown) VALUES (?, 'exchange', ?, ?, ?)", rows)
        self._set(db, "history", json.dumps({"inode": st.st_ino, "offset": start + end}))

    @staticmethod
    def _query(db: sqlite3.Connection, q: str, kind: str, limit: int) -> list[Hit]:
        if limit <= 0:
            return []
        rows = db.execute("SELECT kind, ref, at, shown FROM docs WHERE docs MATCH ? AND kind = ? "
                          "ORDER BY bm25(docs) LIMIT ?", (q, kind, limit)).fetchall()
        return [Hit(*r) for r in rows]
