"""Keep what Piloto types for the user out of the run log.

The text of a `type` line can be a password, so the log keeps only its length:
`type "hunter2"` is stored as `type [texto: 7 caracteres]`. The same text can
come back in other events (the model's reply, the confirmed lines in the next
turn, an error, the app's element table, the final summary), so a scrubber
remembers what was typed in this run and hides it there too. Everything else
passes through `redact` for recognizable keys.
"""

from __future__ import annotations

import re
from typing import Any

from .commands import VERB_ALIASES, _clean, _unquote, quote
from .redact import MAX_SCAN, redact, scrub_long_tokens

# Shorter texts are hidden in their own line, but not searched for elsewhere:
# they would match inside ordinary words.
MIN_REMEMBERED = 4
# Up to this length a remembered text only matches as a whole word.
_WHOLE_WORD_UP_TO = 5
MAX_REMEMBERED = 1_000

# Fields with a fixed vocabulary or an id: never typed text, and replay needs
# them (typing "done" must not hide a status).
_FIXED_FIELDS = frozenset(
    {"type", "verb", "status", "verdict", "provider", "decider", "kind", "backend", "cmd_id", "session_id"}
)

_TYPE_WORDS = "|".join(["type", *(a for a, verb in VERB_ALIASES.items() if verb == "type")])
_PRESS_WORDS = "|".join(["press", "hold", "release", *(a for a, verb in VERB_ALIASES.items() if verb == "press")])
_ID = r"(?:#\d+\b\s*)?"
_QUOTES = "\"'“”„‘’"
# A whole line, already through the parser's `_clean`.
_TYPE_LINE = re.compile(rf"(?P<head>(?P<verb>{_TYPE_WORDS})\b\s*{_ID}:?\s*)(?P<rest>.+)$", re.I | re.S)
_POINT_TAG = re.compile(r"\s+\[point \d+\]$")
# A type line quoted inside other text: "Confirmed commands: type "x" (ok); ...".
# It may be cut before its closing quote, and repr() may have doubled its
# backslashes, so it runs to a quote with no backslash before it, to the next
# type line or to the end of the line: hiding too much is fine, too little is not.
_OPENING = rf"\b(?:{_TYPE_WORDS})\b[\s:(]*{_ID}[\s:(]*\\*[{_QUOTES}]"
_TYPE_INLINE = re.compile(
    # Not the "type": key of a JSON error.
    rf"(?P<head>\b(?:{_TYPE_WORDS})\b(?![\"']\s*:)[\s:(]*{_ID}[\s:(]*)\\*"
    r"(?:(?P<double>[\"“”„])|['‘’])"
    rf"(?P<body>(?:(?!{_OPENING})(?:\\+[^\n]|(?(double)[^\"“”\\\n]|[^'‘’\\\n])))*)"
    r"(?:(?(double)[\"“”]|['‘’]))?",
    re.I,
)
# One printable key: a password can also be spelled out key by key. Named
# keys and shortcuts (enter, cmd+c) stay.
_PRESS_CHAR = re.compile(rf"(\b(?:{_PRESS_WORDS})\b[\s:(]*[\"']?(?:shift\s*\+\s*)?)([^\s\"'`;,()])(?![\w+])", re.I)
KEY_MARK = "[tecla]"

# While a text is being scrubbed each hidden part is one private-use character
# (its length as an offset), so a later step can never match inside a marker.
_BASE = 0xF0000
_MAX_LEN = 0xFFFD
_HIDDEN = re.compile(f"[{chr(_BASE)}-{chr(_BASE + _MAX_LEN)}]")


def marker(length: int) -> str:
    return f"[texto: {length} {'carácter' if length == 1 else 'caracteres'}]"


def _hidden(length: int) -> str:
    return chr(_BASE + min(length, _MAX_LEN))


def _typed_line(line: str) -> tuple[str, str, str, str] | None:
    """(cleaned line, head, typed text, tail) when `line` is a type line."""
    clean = _clean(line)
    m = _TYPE_LINE.match(clean)
    if m is None:
        return None
    rest = m["rest"]
    if m["verb"][0].isupper() and rest[0] not in "\"'" and "#" not in m["head"]:
        return None  # "Type the query into..." is prose for the parser too
    tag = _POINT_TAG.search(rest)
    tail = tag.group(0) if tag else ""
    body = rest[: len(rest) - len(tail)].strip()
    text = _unquote(body)
    if text == body and body[:1] in ("'", '"'):  # cut before its closing quote
        text = body[1:]
    return clean[: len(clean) - len(tail)], m["head"], text, tail


class TypedTextScrubber:
    """One per run: `scrub` returns the fields of an event ready to store."""

    def __init__(self) -> None:
        # What was typed, and the lines that typed it -> how to store them.
        self._texts: dict[str, int] = {}
        self._lines: dict[str, str] = {}

    def scrub(self, fields: dict[str, Any]) -> dict[str, Any]:
        self._collect(fields)
        return {k: self._value(k, v) for k, v in fields.items()}

    # ------------------------------------------------------------ remember
    def _collect(self, value: Any) -> None:
        if isinstance(value, dict):
            for v in value.values():
                self._collect(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                self._collect(v)
        elif isinstance(value, str):
            for line in value.splitlines():
                if (typed := _typed_line(line)) is not None:
                    self._remember(*typed[:3])

    def _remember(self, line: str, head: str, text: str) -> None:
        size = len(text)
        for form in {line, repr(line)[1:-1]}:
            self._lines.setdefault(form, head + _hidden(size))
        # The app shows a text of several lines in parts.
        for part in {text, *text.splitlines()}:
            part = part.strip()
            if len(part) < MIN_REMEMBERED:
                continue
            escaped = quote(part)[1:-1]
            for form in {part, escaped, repr(part)[1:-1], repr(escaped)[1:-1]}:
                self._texts.setdefault(form, len(part))
        for known in (self._lines, self._texts):
            while len(known) > MAX_REMEMBERED:
                del known[next(iter(known))]

    # ------------------------------------------------------------ hide
    def _value(self, key: Any, value: Any) -> Any:
        if value is None or isinstance(value, (bool, int, float)) or key in _FIXED_FIELDS:
            return value
        if isinstance(value, dict):
            return {k: self._value(k, v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._value(None, v) for v in value]
        return self.text(value if isinstance(value, str) else str(value))

    def text(self, text: str) -> str:
        if not text:
            return text
        text = "".join(map(self._line, text.splitlines(keepends=True)))
        for known in (self._lines, self._texts):
            # Longest first: a short text may be the start of a longer one.
            for form in sorted((f for f in known if f in text), key=len, reverse=True):
                stored = known[form]
                text = self._replace(text, form, stored if isinstance(stored, str) else _hidden(stored))
        text = _TYPE_INLINE.sub(lambda m: m["head"] + _hidden(len(m["body"])), text)
        text = _PRESS_CHAR.sub(lambda m: m[1] + (m[2] if _HIDDEN.match(m[2]) else KEY_MARK), text)
        text = "".join(
            scrub_long_tokens(redact(text[i : i + MAX_SCAN])) for i in range(0, len(text), MAX_SCAN)
        )
        return _HIDDEN.sub(lambda m: marker(ord(m[0]) - _BASE), text)

    @staticmethod
    def _line(line: str) -> str:
        typed = _typed_line(line)
        if typed is None:
            return line
        _, head, text, tail = typed
        end = line[len(line.rstrip("\r\n")) :]
        return head + _hidden(len(text)) + tail + end

    @staticmethod
    def _replace(text: str, form: str, hidden: str) -> str:
        if len(form) > _WHOLE_WORD_UP_TO and " " not in form[:_WHOLE_WORD_UP_TO]:
            return text.replace(form, hidden)
        before = r"(?<!\w)" if form[0].isalnum() else ""
        after = r"(?!\w)" if form[-1].isalnum() else ""
        return re.sub(before + re.escape(form) + after, lambda _: hidden, text)
