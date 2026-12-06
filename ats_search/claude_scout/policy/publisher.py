"""Posts whose author is a known hiring-scam pattern stay off the board.

Drop posts published under Indian, Pakistani, or Arab personal
names, and geo-bait pages such as Lahore job mills. Company pages with a European
or product name are not matched by these tokens.
"""

from __future__ import annotations

import re

_TOKENS = {
    "aarya", "abdul", "abdulla", "abdullah", "agarwal", "ahmed", "ankit",
    "deepansh", "deepanshu", "dipanshu", "kukkadapu", "kumar", "lahore",
    "manoj", "mohammed", "mohit", "muhammad", "nair", "navitha", "olalekan",
    "patel", "sangwan", "sharma", "singh", "sirajudeen", "sreeram", "sriram",
}

_WORD = re.compile(r"[a-z]+", re.I)
_STEMS = ("ahmed", "akhmed", "moham")


def publisher_excluded(name: str) -> bool:
    words = {w.lower() for w in _WORD.findall(name or "")}
    if words & _TOKENS:
        return True
    return any(stem in word for word in words for stem in _STEMS)
