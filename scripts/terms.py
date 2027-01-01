"""Which words of a Rede belong to a topic: the lists of the term series and the
one rule that matches them.

The lists stand in ``term_lists.json``, reviewed like code. A word is a run of
letters and digits, so a hyphen separates ("EU-Klimaziel" holds "Klimaziel"),
and case does not count. A pattern is a whole word, or the start of one with a
star at its end; it never matches inside a word, because "Geschäftsklimaindex"
is no word about the climate. ``except`` wins over ``include``. "CO 2", as many
older protocols print it, is the word "co2".

The export counts with it (``data_export._write_terms``) and ships the patterns
beside the counts, so a reader of the download can count again.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().with_name("term_lists.json")

_WORD = re.compile(r"[^\W_]+")
_PATTERN = re.compile(r"[^\W_]+\*?")
_TOPIC_ID = re.compile(r"[a-z]+(?:-[a-z]+)*")
_SOFT_HYPHEN = "\u00ad"
# Until July 2019 most Protokoll files print the lowered 2 of CO2 apart: "CO 2 -Steuer", "CO 2grenzwerte".
_SPLIT_CO2 = re.compile(r"\bco\s+2(?!\d)")


class TermsError(ValueError):
    """The lists cannot be used; the message names the topic and the pattern."""


def _normal(text: str) -> str:
    return _SPLIT_CO2.sub("co2", unicodedata.normalize("NFKC", text).replace(_SOFT_HYPHEN, "").lower())


def _matches(pattern: str, word: str) -> bool:
    return word.startswith(pattern[:-1]) if pattern.endswith("*") else word == pattern


@dataclass(frozen=True)
class Topic:
    id: str
    label: str
    include: tuple[str, ...]
    without: tuple[str, ...]

    def takes(self, word: str) -> bool:
        return any(_matches(p, word) for p in self.include) and not any(_matches(p, word) for p in self.without)


@dataclass(frozen=True)
class TermLists:
    version: str
    topics: tuple[Topic, ...]
    # The topics of each word met so far: a Rede repeats the words of the last one.
    _known: dict[str, tuple[str, ...]] = field(default_factory=dict, compare=False, repr=False)

    def _topics_of(self, word: str) -> tuple[str, ...]:
        known = self._known.get(word)
        if known is None:
            known = self._known[word] = tuple(topic.id for topic in self.topics if topic.takes(word))
        return known

    def count(self, text: str) -> dict[tuple[str, str], int]:
        """How often ``text`` says each word form of each topic, by (topic id,
        word form). A word counts once per topic, however many patterns reach it."""
        return {(topic, word): n for word, n in Counter(_WORD.findall(_normal(text))).items() for topic in self._topics_of(word)}


def _topic(entry: Any) -> Topic:
    name = entry.get("id") if isinstance(entry, dict) else None
    if not isinstance(name, str) or not _TOPIC_ID.fullmatch(name):
        raise TermsError(f"term lists: a topic needs an id of small letters, not {name!r}")
    if set(entry) != {"id", "label", "include", "except"}:
        raise TermsError(f"term lists: topic {name} needs the keys id, label, include and except, and no other")
    if not isinstance(entry["label"], str) or not entry["label"].strip():
        raise TermsError(f"term lists: topic {name} has no label")
    if not entry["include"]:
        raise TermsError(f"term lists: topic {name} has an empty include")
    seen: set[str] = set()
    for key in ("include", "except"):
        if not isinstance(entry[key], list):
            raise TermsError(f"term lists: {key} of topic {name} is no list")
        for pattern in entry[key]:
            if not isinstance(pattern, str) or not _PATTERN.fullmatch(pattern) or pattern != _normal(pattern):
                raise TermsError(f"term lists: topic {name}: {pattern!r} is no pattern (one word in small letters, a star only at its end)")
            if pattern in seen:
                raise TermsError(f"term lists: topic {name} names {pattern!r} twice")
            seen.add(pattern)
    for pattern in entry["include"]:
        hidden_by = [e for e in entry["except"] if e.endswith("*") and pattern.startswith(e[:-1])]
        if hidden_by:
            raise TermsError(f"term lists: topic {name}: the exception {hidden_by[0]!r} hides all of {pattern!r}")
    return Topic(name, entry["label"], tuple(entry["include"]), tuple(entry["except"]))


def parse(text: str) -> TermLists:
    """The lists of a file's text, or ``TermsError``."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TermsError(f"term lists: no JSON ({exc})") from exc
    if not isinstance(payload, dict) or set(payload) != {"version", "topics"}:
        raise TermsError("term lists: the file needs the keys version and topics, and no other")
    if not isinstance(payload["version"], str) or not payload["version"].strip():
        raise TermsError("term lists: the version is empty")
    if not isinstance(payload["topics"], list) or not payload["topics"]:
        raise TermsError("term lists: there is no topic")
    topics = tuple(_topic(entry) for entry in payload["topics"])
    double = [topic for topic, n in Counter(topic.id for topic in topics).items() if n > 1]
    if double:
        raise TermsError(f"term lists: topic {double[0]} stands twice")
    return TermLists(payload["version"], topics)
