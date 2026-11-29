"""What is never shown, indexed or put in a prompt: the values of the saved secrets, and of every secret
ever saved.

The values in secrets.md are matched as they are. Every value saved is also kept, as a salted SHA-256 hash,
in .tombstones in the memory folder (mode 0600), and stays there when the secret is forgotten or changed:
past conversations that held an old password stay out of search. The file is one line per value,
`<hash> <number of words>`, after a first line `salt <hex>`. A text holds a buried value when a run of that
many of its words, with or without the punctuation around it, hashes the same.

A value of at least LONG characters is found anywhere in a text; a shorter one ("739") only as a whole
word, so that it doesn't match by chance inside other words or numbers. A file's name is checked against
the values as a file name is made from them (store.slug: "Purple Otter" is people/purple-otter.md), and
that form is buried too.
"""

from __future__ import annotations

import hashlib
import re
import string
from pathlib import PurePosixPath

LONG = 6
TOMBSTONES = ".tombstones"
_EDGE = set(string.punctuation + "“”‘’«»")
_MAX_EDGE = 3           # punctuation characters tried off each end of a word ("hunter2!." said at the end)


def normal(value: str) -> str:
    """How values and texts are compared: spaces collapsed, and case ignored ("Hunter22" said for hunter22)."""
    return " ".join(str(value).split()).casefold()


def digest(salt: bytes, value: str) -> str:
    return hashlib.sha256(salt + normal(value).encode()).hexdigest()


def name_form(value: str) -> str:
    """A value as a file name made from it would hold it (store.slug, without its length limit)."""
    return re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")


def _variants(chunk: str):
    lead = 0
    while lead < min(_MAX_EDGE, len(chunk)) and chunk[lead] in _EDGE:
        lead += 1
    trail = 0
    while trail < min(_MAX_EDGE, len(chunk) - lead) and chunk[-1 - trail] in _EDGE:
        trail += 1
    for a in range(lead + 1):
        for b in range(trail + 1):
            v = chunk[a:len(chunk) - b]
            if v:
                yield v


class Guard:
    def __init__(self, values: list[str] = (), salt: bytes = b"", buried: dict[int, set[str]] | None = None):
        self.values = sorted({normal(v) for v in values if normal(v)})
        self.long = [v for v in self.values if len(v) >= LONG]
        self.short: dict[int, set[str]] = {}
        for v in self.values:
            if len(v) < LONG:
                self.short.setdefault(len(v.split()), set()).add(v)
        self.names = {name_form(v) for v in self.values} - {""}
        self.salt = salt
        self.buried = buried or {}

    def __bool__(self) -> bool:
        return bool(self.values or self.buried)

    def holds(self, *texts: str) -> bool:
        """Does any of these texts hold a secret's value?"""
        return any(self._holds(t) for t in texts if t)

    def holds_fact(self, text: str, file: str) -> bool:
        """Does a fact hold a secret's value, in its text or in its file's name (a person's, a project's)?"""
        return self.holds(text) or self.holds_file(file)

    def holds_file(self, file: str) -> bool:
        stem = PurePosixPath(file).stem
        if any(len(n) >= LONG and n in stem for n in self.names):
            return True
        parts = [p for p in stem.split("-") if p]
        one = self.buried.get(1, ())
        for i in range(len(parts)):
            for j in range(i + 1, len(parts) + 1):
                chunk = "-".join(parts[i:j])
                if chunk in self.names or (one and digest(self.salt, chunk) in one):
                    return True
        return False

    def _holds(self, text: str) -> bool:
        flat = normal(text)
        if any(v in flat for v in self.long):
            return True
        words = flat.split()
        for n in set(self.short) | set(self.buried):
            short, buried = self.short.get(n, ()), self.buried.get(n, ())
            for i in range(len(words) - n + 1):
                for v in _variants(" ".join(words[i:i + n])):
                    if v in short or (buried and digest(self.salt, v) in buried):
                        return True
        return False
