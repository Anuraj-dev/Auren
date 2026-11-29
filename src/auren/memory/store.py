"""The memory files: plain Markdown in MEMORY_DIR, the source of truth (decision 0004).

    core.md              always in the prompt (core.py keeps it within budget)
    prefs.md  loops.md
    people/<name>.md  projects/<name>.md
    secrets.md           mode 0600; never indexed, never searched, never in the prompt

A fact is one Markdown list item. What the store needs to find it again sits in an HTML comment at the
end of the line, which Markdown viewers (Obsidian, a browser) don't show:

    - Uses Zen for work and Chrome for banking <!-- id=3f9a2c saved=2026-11-29 used=2026-12-02 -->
    - Likes short answers <!-- id=8d2c11 saved=2026-11-29 pinned -->
    - Fixed the router <!-- id=a71e02 saved=2026-11-02 closed=2026-11-20 -->
    - Lives in Lisbon <!-- id=51bb07 saved=2026-10-01 replaced=c02d9e -->

The comment holds `key=value` pairs and bare flags: `id` (6 hex characters), `saved` and `used` (dates),
`pinned`, and `closed` (a finished loop) or `replaced` (the id of the fact that took its place). Closed
and replaced facts stay in the file, for the record, but aren't searched or put in the prompt. A list
item written by hand without a comment is a fact too: its id comes from its text, and the comment is
written the next time the store saves that file. Headings and any other lines are kept as they are.

In secrets.md a fact is `- name: value`. The store writes the value as a JSON string (`- wifi: "a  b"`),
so that it comes back exactly as it was given: spaces, `<!--` and any character included. A value
written by hand without the quotes is taken as it is.

Every write goes to a temporary file in the same folder and is renamed over the old one, so a crash
leaves the old file or the new one, never half of one. Files are mode 0600 in a folder of mode 0700.
Each read-modify-write holds an flock on `.lock` in the memory folder, so the daemon and `auren ask`
(another process) don't write over each other's changes.

`.tombstones` keeps a salted hash of every secret value ever saved (guard.py), so that what was said
about one stays out of search after it is forgotten or changed, and after a wipe.
"""

from __future__ import annotations

import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import secrets as _random
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .guard import TOMBSTONES, Guard, digest, name_form, normal

PLACES = ("core", "prefs", "loops", "people", "projects", "secrets")
NAMED = ("people", "projects")             # one file per person or project
SECRETS = "secrets.md"
TITLES = {"core": "Core", "prefs": "Preferences", "loops": "Open loops", "secrets": "Secrets"}

_ITEM = re.compile(r"^(?P<lead>\s*[-*]\s+)(?P<text>.*?)\s*(?:<!--(?P<meta>[^>]*)-->)?\s*$")
LOCKFILE = ".lock"
_WRITING = threading.RLock()               # tools run in threads: one change to the files at a time
_depth = 0                                 # how deep this process is in writing() (held with _WRITING)


@contextlib.contextmanager
def writing(root: Path):
    """One change to the memory files at a time, across threads (_WRITING) and processes (an flock on
    root/.lock). Re-entrant within a thread."""
    global _depth
    with _WRITING:
        if _depth:
            _depth += 1
            try:
                yield
            finally:
                _depth -= 1
            return
        from ..config import _private
        while True:
            _private(root)
            fd = os.open(root / LOCKFILE, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:                        # the folder was removed by hand while this waited: take the new one
                    same = os.fstat(fd).st_ino == os.stat(root / LOCKFILE).st_ino
                except FileNotFoundError:
                    same = False
            except BaseException:
                os.close(fd)
                raise
            if same:
                break
            os.close(fd)
        _depth = 1
        try:
            yield
        finally:
            _depth = 0
            os.close(fd)                    # releases the flock


def today() -> str:
    return datetime.date.today().isoformat()


@dataclass
class Fact:
    text: str
    file: str                              # relative to the memory folder: "prefs.md", "people/sam.md"
    fields: dict[str, str] = field(default_factory=dict)
    lead: str = "- "

    @property
    def id(self) -> str:
        return self.fields.get("id") or hashlib.sha1(f"{self.file}\n{self.text}".encode()).hexdigest()[:6]

    @property
    def pinned(self) -> bool:
        return "pinned" in self.fields

    @property
    def active(self) -> bool:
        return "closed" not in self.fields and "replaced" not in self.fields

    @property
    def secret(self) -> bool:
        return self.file == SECRETS

    @property
    def name(self) -> str:
        """A secret's name (the part before the colon)."""
        return self.text.split(":", 1)[0].strip()

    @property
    def value(self) -> str:
        """A secret's value, exactly as it was saved (the part after the colon)."""
        raw = self.text.split(":", 1)[1].strip() if ":" in self.text else ""
        if raw.startswith('"'):
            with contextlib.suppress(ValueError):
                got = json.loads(raw)
                if isinstance(got, str):
                    return got
        return raw

    def line(self) -> str:
        fields = {"id": self.id, **self.fields}
        meta = " ".join(k if v == "" else f"{k}={v}" for k, v in fields.items())
        return f"{self.lead}{self.text} <!-- {meta} -->"


def parse_fields(meta: str) -> dict[str, str]:
    out = {}
    for part in meta.split():
        k, _, v = part.partition("=")
        out[k] = v
    return out


def parse_line(line: str, file: str) -> Fact | None:
    m = _ITEM.match(line)
    if not m or not m["text"]:
        return None
    return Fact(m["text"], file, parse_fields(m["meta"] or ""), m["lead"])


@dataclass
class Page:
    """One file: its lines, with the facts parsed."""
    file: str
    lines: list[str | Fact]

    @property
    def facts(self) -> list[Fact]:
        return [x for x in self.lines if isinstance(x, Fact)]

    def text(self) -> str:
        return "".join((x.line() if isinstance(x, Fact) else x) + "\n" for x in self.lines)


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise ValueError("a name is needed (the person or project)")
    return s[:60]


def where_file(where: str, name: str = "") -> str:
    where = (where or "core").strip().lower()
    if where not in PLACES:
        raise ValueError(f"where must be one of {', '.join(PLACES)}")
    if where in NAMED:
        return f"{where}/{slug(name)}.md"
    return SECRETS if where == "secrets" else f"{where}.md"


def one_line(text: str) -> str:
    """A fact's text as it is written: one line, with no comment markers that would hide its id."""
    return " ".join(text.replace("<!--", "").replace("-->", "").split())


def encode(value: str) -> str:
    """A secret's value as it is written: a JSON string on one line, with nothing that ends a comment."""
    return json.dumps(value, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")


def _write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:       # mkstemp makes it 0600
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    os.chmod(path, 0o600)


def _normal(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)

    # --- reading -----------------------------------------------------------------------------------

    def files(self) -> list[str]:
        """The fact files, secrets.md left out (relative paths, sorted)."""
        if not self.root.is_dir():
            return []
        found = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*.md") if p.is_file()]
        return sorted(f for f in found if f != SECRETS and not f.startswith("."))

    def read(self, file: str) -> Page:
        try:
            raw = (self.root / file).read_text(encoding="utf-8")
        except FileNotFoundError:
            return Page(file, [])
        lines: list[str | Fact] = []
        for line in raw.splitlines():
            fact = parse_line(line, file)
            lines.append(fact if fact else line)
        return Page(file, lines)

    def facts(self, files: list[str] | None = None, inactive: bool = False) -> list[Fact]:
        out = []
        for f in self.files() if files is None else files:
            out += [x for x in self.read(f).facts if inactive or x.active]
        return out

    def find(self, what: str, secrets: bool = False) -> list[Fact]:
        """Facts by id, or else those whose text has all of the words (secrets by name only)."""
        what = what.strip()
        pool = self.facts() + (self.facts([SECRETS]) if secrets else [])
        exact = [f for f in pool if f.id == what.lower()]
        if exact:
            return exact
        words = _normal(what).split()
        if not words:
            return []
        hits = []
        for f in pool:
            have = set(_normal(f.name if f.secret else f"{f.file} {f.text}").split())
            if all(w in have for w in words):
                hits.append(f)
        return hits

    def secret(self, name: str) -> Fact | None:
        """One secret, by its name: exact first, else the only one whose name has all the words."""
        pool = self.facts([SECRETS])
        want = _normal(name)
        exact = [f for f in pool if _normal(f.name) == want]
        if exact:
            return exact[0]
        words = want.split()
        hits = [f for f in pool if words and all(w in _normal(f.name).split() for w in words)]
        return hits[0] if len(hits) == 1 else None

    def secret_names(self) -> list[str]:
        return [f.name for f in self.facts([SECRETS])]

    def secret_values(self) -> list[str]:
        return [v for v in (f.value for f in self.facts([SECRETS], inactive=True)) if v.strip()]

    def tombstones(self) -> tuple[bytes, dict[int, set[str]]]:
        """The salt and the hashes of every secret value saved, by number of words."""
        try:
            lines = (self.root / TOMBSTONES).read_text(encoding="utf-8").splitlines()
        except (FileNotFoundError, UnicodeDecodeError):
            return b"", {}
        salt, buried = b"", {}
        for line in lines:
            parts = line.split()
            if len(parts) == 2 and parts[0] == "salt":
                with contextlib.suppress(ValueError):
                    salt = bytes.fromhex(parts[1])
            elif len(parts) == 2 and parts[1].isdigit():
                buried.setdefault(int(parts[1]), set()).add(parts[0])
        return salt, buried

    def guard(self) -> Guard:
        """What must never be shown: the secrets' values now, and every one saved before."""
        salt, buried = self.tombstones()
        return Guard(self.secret_values(), salt, buried)

    def bury(self, values: list[str]) -> None:
        """Add these values to .tombstones (those already there are kept once)."""
        values = [v for v in values if normal(v)]
        values += [n for v in values if (n := name_form(v)) and n != normal(v)]    # as a file name would have it
        if not values:
            return
        with writing(self.root):
            salt, buried = self.tombstones()
            path = self.root / TOMBSTONES
            try:
                old = path.read_text(encoding="utf-8").splitlines()
            except (FileNotFoundError, UnicodeDecodeError):
                old = []
            if not salt:
                salt = os.urandom(16)
                old = [f"salt {salt.hex()}"]
            new = []
            for v in values:
                h, n = digest(salt, v), len(normal(v).split())
                if h not in buried.get(n, ()):
                    buried.setdefault(n, set()).add(h)
                    new.append(f"{h} {n}")
            if new or not path.exists():
                _write_text(path, "".join(line + "\n" for line in old + new))

    def bury_secrets(self) -> None:
        """Keep a hash of each secret now in secrets.md (one written by hand too)."""
        values = self.secret_values()
        if not values:
            return
        salt, buried = self.tombstones()
        if salt and all(digest(salt, v) in buried.get(len(normal(v).split()), ()) for v in values):
            return
        self.bury(values)

    def count(self) -> int:
        return len(self.files()) + (1 if (self.root / SECRETS).is_file() else 0)

    # --- writing -----------------------------------------------------------------------------------

    def write(self, page: Page) -> None:
        """Save one file atomically: a temporary file next to it, renamed over it."""
        from ..config import _private
        path = self.root / page.file
        _private(self.root)
        if path.parent != self.root:
            _private(path.parent)
        _write_text(path, page.text())

    def save(self, text: str, where: str = "core", name: str = "", pinned: bool = False) -> Fact:
        """Add a fact (the same text already there is kept, not doubled). For a secret, `name` is its name
        and `text` its value, kept exactly as it is."""
        file = where_file(where, name)
        value = text
        if file == SECRETS:
            if not value.strip():
                raise ValueError("nothing to save")
            name = one_line(name.replace(":", " "))
            if not name:
                raise ValueError("a secret needs a name (what it's for)")
            text = f"{name}: {encode(value)}"
        else:
            text = one_line(text)
            if not text:
                raise ValueError("nothing to save")
        with writing(self.root):
            if file == SECRETS:
                self.bury([value])
            page = self.read(file)
            if not page.lines:
                title = TITLES.get(where.strip().lower()) or " ".join(name.split())
                page.lines += [f"# {title}", ""]
            for f in page.facts:
                same = (_normal(f.name) == _normal(name)) if file == SECRETS else (_normal(f.text) == _normal(text))
                if f.active and same:
                    f.text = text
                    f.fields["used"] = today()
                    if pinned:
                        f.fields["pinned"] = ""
                    self.write(page)
                    return f
            fact = Fact(text, file, {"id": self._new_id(), "saved": today(), **({"pinned": ""} if pinned else {})})
            page.lines.append(fact)
            self.write(page)
            return fact

    def _new_id(self) -> str:
        taken = {f.id for f in self.facts(inactive=True) + self.facts([SECRETS], inactive=True)}
        while True:
            new = _random.token_hex(3)
            if new not in taken:
                return new

    def _change(self, fact: Fact, how) -> Fact:
        """Apply `how(page, fact)` to the fact as it is in its file now."""
        with writing(self.root):
            page = self.read(fact.file)
            for f in page.facts:
                if f.id == fact.id:
                    how(page, f)
                    self.write(page)
                    return f
        raise ValueError("that memory is gone")

    def remove(self, fact: Fact) -> None:
        def drop(page: Page, f: Fact) -> None:
            page.lines.remove(f)
        with writing(self.root):
            self._change(fact, drop)
            self._tidy(fact.file)

    def _tidy(self, file: str) -> None:
        """A person's or project's file with no facts left (only its heading) is removed (writing() held)."""
        page = self.read(file)
        if "/" in file and all(isinstance(x, str) and (not x.strip() or x.startswith("#")) for x in page.lines):
            with contextlib.suppress(OSError):
                (self.root / file).unlink()

    def pin(self, fact: Fact, on: bool = True) -> Fact:
        """Pin a fact (kept in the core, first): one in another file moves to core.md."""
        if fact.secret:
            raise ValueError("secrets can't be pinned")
        if not on:
            return self._change(fact, lambda page, f: f.fields.pop("pinned", None))
        if fact.file == "core.md":
            return self._change(fact, lambda page, f: f.fields.update(pinned=""))
        with writing(self.root):
            now = next((f for f in self.read(fact.file).facts if f.id == fact.id), None)
            if now is None:
                raise ValueError("that memory is gone")
            page = self.read("core.md")
            if not page.lines:
                page.lines += [f"# {TITLES['core']}", ""]
            moved = Fact(now.text, "core.md", {"id": now.id, **now.fields, "pinned": ""})
            page.lines.append(moved)
            self.write(page)            # the new copy first: a failed write leaves the old one where it was
            self.remove(now)
            return moved

    def touch(self, facts: list[Fact]) -> None:
        """Mark facts as used today (search returned them): written only when the date changes."""
        day = today()
        by_file: dict[str, set[str]] = {}
        for f in facts:
            if f.fields.get("used") != day:
                by_file.setdefault(f.file, set()).add(f.id)
        if not by_file:
            return
        with writing(self.root):
            for file, ids in by_file.items():
                page = self.read(file)
                for f in page.facts:
                    if f.id in ids:
                        f.fields["used"] = day
                self.write(page)

    def update(self, fact: Fact, text: str) -> Fact:
        return self._change(fact, lambda page, f: setattr(f, "text", one_line(text)))

    def close(self, fact: Fact) -> Fact:
        """A finished loop: kept in the file, no longer searched or in the core."""
        return self._change(fact, lambda page, f: f.fields.update(closed=today()))

    def replace(self, fact: Fact, text: str) -> Fact:
        """A fact that is no longer true: the new one is saved and the old one marked as replaced by it."""
        with writing(self.root):
            new = Fact(one_line(text), fact.file, {"id": self._new_id(), "saved": today()})

            def swap(page: Page, f: Fact) -> None:
                f.fields["replaced"] = new.id
                page.lines.insert(page.lines.index(f) + 1, new)
            self._change(fact, swap)
            return new

    def wipe(self) -> bool:
        """Delete everything remembered, index included. True if there was anything. .tombstones stays (it
        holds no value, only hashes): history.jsonl still has what was said, and old secrets in it stay out
        of search. So does .lock, which others may be waiting on."""
        if not self.root.is_dir():
            return False
        with writing(self.root):
            found = False
            for p in list(self.root.iterdir()):
                if p.name in (TOMBSTONES, LOCKFILE):
                    continue
                found = found or p.suffix == ".md" or p.is_dir()
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p)
                else:
                    p.unlink()
            return found

