"""Normalised matching view of user text, with an index map back to the original.

Adapted from VIGIL (ai_engine/extraction/normalisation.py, MIT, same author). The view is:
NFKC per character, case-folded, zero-width characters removed, non-ASCII decimal digits (Devanagari,
fullwidth...) mapped to ASCII, and whitespace runs collapsed to one space (or one newline). Every
character of the view remembers the index of the original character it came from, so spans found in
the view are mapped back to exact offsets in what the user typed.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

ZERO_WIDTH = frozenset("​‌‍⁠﻿­᠎")
NEWLINES = frozenset("\n\r  \x0b\x0c\x85")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LETTER = re.compile(r"[^\W\d_]")


@dataclass(frozen=True)
class View:
    """The folded, lower-cased view of the text, with a map back to original offsets."""

    text: str
    index: tuple[int, ...]
    original_length: int

    def span(self, start: int, end: int) -> tuple[int, int]:
        """Map a [start, end) span of the view back to the original text."""
        if end <= start:
            pos = self.index[start] if start < len(self.index) else self.original_length
            return pos, pos
        return self.index[start], self.index[end - 1] + 1


def fold_char(ch: str) -> str:
    """Fold one character: NFKC, confusables, Devanagari digits, lower case."""
    if ch in ZERO_WIDTH:
        return ""
    if ch.isdecimal() and not ch.isascii():
        return str(unicodedata.decimal(ch))
    return unicodedata.normalize("NFKC", ch).casefold()


def fold(text: str) -> str:
    """The same per-character folding as the view, without whitespace collapsing (used for patterns)."""
    return "".join(fold_char(ch) for ch in text)


def build_view(text: str) -> View:
    """Build the matching view of ``text`` and its offset map."""
    chars: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        if ch.isspace():
            ws = "\n" if ch in NEWLINES else " "
            if chars and chars[-1] in " \n":
                if ws == "\n" and chars[-1] == " ":
                    chars[-1] = "\n"
                continue
            chars.append(ws)
            index.append(i)
            continue
        for c in fold_char(ch):
            chars.append(c)
            index.append(i)
    return View("".join(chars), tuple(index), len(text))


def count_words(text: str) -> int:
    """Count words, for the "not enough to judge" check."""
    return sum(1 for token in text.split() if LETTER.search(token) or token.isdigit())


def count_letters(text: str) -> int:
    """Count letters in any script."""
    return len(LETTER.findall(text))
