"""Proper-noun hints for speech-to-text.

Whisper-family models mangle unusual names (seen: "Jiang" came out as Dianne, Dieng, Nguyen and Dien
across four backends). Names from the title and description, passed as hints, fix most of that.
"""

from __future__ import annotations

import re

_STOP = set(
    "The A An And Or But If In On Of For With This That My Your I You We Us Now It Is Are Was Were "
    "Has Have Had Will Would Could Should May Might Be Been Being Why How What When Where Who "
    "Episode Part Official Video Full New Best Top Shorts YouTube Subscribe Follow Watch Link "
    "Here Today Just Get Can Not All Our Their They".split()
)


def proper_nouns(meta: dict, limit: int = 20) -> list[str]:
    text = " ".join(
        str(meta.get(k) or "") for k in ("title", "uploader", "channel", "description")
    )
    seen: dict[str, None] = {}
    for w in re.findall(r"\b[A-Z][a-zA-Z0-9]{2,}\b", text):
        if w not in _STOP:
            seen.setdefault(
                w, None
            )  # keep first-seen order: title words are the most salient
    return list(seen)[:limit]


def prompt(nouns: list[str]) -> str:
    return (
        ("Proper nouns and topics in this audio: " + ", ".join(nouns) + ".")
        if nouns
        else ""
    )
