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

In secrets.md a fact is `- name: value`.

Every write goes to a temporary file in the same folder and is renamed over the old one, so a crash
leaves the old file or the new one, never half of one. Files are mode 0600 in a folder of mode 0700.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import os
import re
import secrets as _random
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

PLACES = ("core", "prefs", "loops", "people", "projects", "secrets")
NAMED = ("people", "projects")             # one file per person or project
SECRETS = "secrets.md"
TITLES = {"core": "Core", "prefs": "Preferences", "loops": "Open loops", "secrets": "Secrets"}

_ITEM = re.compile(r"^(?P<lead>\s*[-*]\s+)(?P<text>.*?)\s*(?:<!--(?P<meta>[^>]*)-->)?\s*$")
_WRITING = threading.RLock()               # tools run in threads: one change to the files at a time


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
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:       # mkstemp makes it 0600
                f.write(page.text())
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
        os.chmod(path, 0o600)

    def save(self, text: str, where: str = "core", name: str = "", pinned: bool = False) -> Fact:
        """Add a fact (the same text already there is kept, not doubled). For a secret, `name` is its name
        and `text` its value."""
        text = one_line(text)
        if not text:
            raise ValueError("nothing to save")
        file = where_file(where, name)
        if file == SECRETS:
            name = one_line(name.replace(":", " "))
            if not name:
                raise ValueError("a secret needs a name (what it's for)")
            text = f"{name}: {text}"
        with _WRITING:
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
        with _WRITING:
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
        self._change(fact, drop)
        self._tidy(fact.file)

    def _tidy(self, file: str) -> None:
        """A person's or project's file with no facts left (only its heading) is removed."""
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
        with _WRITING:
            self.remove(fact)
            page = self.read("core.md")
            if not page.lines:
                page.lines += [f"# {TITLES['core']}", ""]
            moved = Fact(fact.text, "core.md", {"id": fact.id, **fact.fields, "pinned": ""})
            page.lines.append(moved)
            self.write(page)
            return moved

    def touch(self, facts: list[Fact]) -> None:
        """Mark facts as used today (search returned them): written only when the date changes."""
        day = today()
        by_file: dict[str, set[str]] = {}
        for f in facts:
            if f.fields.get("used") != day:
                by_file.setdefault(f.file, set()).add(f.id)
        with _WRITING:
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
        with _WRITING:
            new = Fact(one_line(text), fact.file, {"id": self._new_id(), "saved": today()})

            def swap(page: Page, f: Fact) -> None:
                f.fields["replaced"] = new.id
                page.lines.insert(page.lines.index(f) + 1, new)
            self._change(fact, swap)
            return new

    def wipe(self) -> bool:
        """Delete the memory folder, index included. True if there was one."""
        with _WRITING:
            if not self.root.exists():
                return False
            shutil.rmtree(self.root)
            return True

