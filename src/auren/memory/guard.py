"""What is never shown, indexed or put in a prompt: the values of the saved secrets, and of every secret
ever saved.

A value and a text are compared as words: runs of letters and digits, case ignored, and anything else
(spaces, punctuation, `=`, `/`, `-`) only a boundary between them. A text holds a value when a run of its
words is the value's words: "entry=739", "739/740" and "sticker=purple-otter-42" hold 739 and
purple-otter-42, and so does a file's name (people/purple-otter.md holds "Purple Otter"). A value now in
secrets.md of at least LONG characters is also found anywhere in a text as it is, inside a longer word too.

Every value saved is kept, as a salted SHA-256 hash of its words, in `memory.tombstones` next to the memory
folder (mode 0600), and stays there when the secret is forgotten or changed, and after a wipe: past
conversations that held an old password stay out of search. The file is a first line `salt <hex>`, then
one line per value, `<hash> <number of words>`; each run of that many words of a text is hashed and
looked for. A value with no letter or digit in it can't be kept that way: only its current form is
matched, as it is.
"""

from __future__ import annotations

import hashlib
import re

LONG = 6
TOMBSTONES = ".tombstones"          # memory.tombstones: the memory folder's name with this after it
_WORD = re.compile(r"[^\W_]+")


def normal(value: str) -> str:
    """A text as its exact form is compared: spaces collapsed, and case ignored."""
    return " ".join(str(value).split()).casefold()


def words(text: str) -> tuple[str, ...]:
    """A value or a text as words: the runs of letters and digits, case ignored."""
    return tuple(_WORD.findall(str(text).casefold()))


def digest(salt: bytes, value: tuple[str, ...]) -> str:
    """A value's words, hashed as the tombstones keep them."""
    return hashlib.sha256(salt + " ".join(value).encode()).hexdigest()


class Guard:
    def __init__(self, values: list[str] = (), salt: bytes = b"", buried: dict[int, set[str]] | None = None):
        exact = {normal(v) for v in values} - {""}
        self.long = sorted(v for v in exact if len(v) >= LONG)
        self.current: dict[int, set[tuple[str, ...]]] = {}
        for v in values:
            if w := words(v):
                self.current.setdefault(len(w), set()).add(w)
        self.salt = salt
        self.buried = {n: hashes for n, hashes in (buried or {}).items() if n > 0 and hashes}

    def __bool__(self) -> bool:
        return bool(self.long or self.current or self.buried)

    def holds(self, *texts: str) -> bool:
        """Does any of these texts (a fact, an exchange, a file's name) hold a secret's value?"""
        return any(self._holds(t) for t in texts if t)

    def _holds(self, text: str) -> bool:
        flat = normal(text)
        if any(v in flat for v in self.long):
            return True
        have = words(text)
        for n in set(self.current) | set(self.buried):
            current, buried = self.current.get(n, ()), self.buried.get(n, ())
            for i in range(len(have) - n + 1):
                run = have[i:i + n]
                if run in current or (buried and digest(self.salt, run) in buried):
                    return True
        return False
