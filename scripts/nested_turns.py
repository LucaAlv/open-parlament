"""What becomes of another person's turn inside a Rede.

``validate_dip_protocol.speech_segments`` gives the turns of a ``<rede>`` that are not its
Redner's, each with the evidence printed around it (``Nested``). Here each gets its
``Treatment``, in two steps. ``settle`` reads the turns a Rede's neighbours explain: the
chair's own words, an election's acceptance, an answer that belongs to the next Rede.
``read_open`` reads the ones it left ``OPEN``: a Zwischenfrage, an Erwiderung, a turn of a Befragung, or
``REFUSED`` with a reason, which withholds the Rede (ADR 0005), so the turns after it get
none. The parser stores what they say.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Iterator, NamedTuple, Sequence

import derive
import protocol_text
import rede_turns
import speech_kinds

#: The treatments beside the Kinds of ``speech_kinds`` (a turn that is a Beitrag has its Kind).
PROCEDURAL = "procedural"
MERGED_ERWIDERUNG = "merged_erwiderung"
MERGED_REDE = "merged_rede"
MERGED_ZWISCHENFRAGE = "merged_zwischenfrage"
OPEN = "open"
REFUSED = "refused"

#: Why a turn is ``REFUSED``: the reason code its withheld Rede carries.
NO_KIND = "refused_nested_contribution"
NO_SPEAKER = "refused_nested_question_speaker"

# ponytail: reviewed grant wording only; extend with source-backed regressions.
GRANT_EVIDENCE = re.compile(
    r"(?P<grant>\bich\s+(?:lasse|gestatte|erlaube)\b.{0,80}\b(?:Zwischenfrage|Frage|Zwischenbemerkung)\b.{0,40}\bzu\b)"
    r"|(?P<direct>\bich\s+(?:erlaube\s+Zwischenfragen|freue mich auf Ihre Zwischenfrage)\b)"
    r"|(?P<ack>\b(?:dank\w*|bedanke(?: mich)?)\b.{0,100}\b(?:Zwischenfrage|Frage|Zwischenbemerkung)\b.{0,70}\b(?:zulass\w*|zugelassen haben)\b)",
    re.IGNORECASE,
)
# 6b: the chair gives the floor, with no question asked, to an MdB whose
# turn says the Redner addressed them.
ADDRESSED_MEMBER = re.compile(
    r"\bangesprochen\b|\bSie haben (?:was |etwas )?(?:zu|über) mir gesagt\b|\bSie haben mich\b"
    r"|\bweil Sie\b[^.!?]{0,40}\bzitiert\b", re.IGNORECASE)
# The elected Präsident's acceptance, answering the chair's question (6d). 18/1
# prints "Herr Alterspräsident, lieber Kollege Riesenhuber, ich nehme die Wahl
# gerne an." (ADR 0004 plan, P4): any salutation of the chair, then the words.
ELECTION_QUESTION = re.compile(r"\bNehmen Sie die Wahl an\?\s*$")
ELECTION_ACCEPTANCE = re.compile(
    r"(?:(?:Herr|Frau) (?:Alters)?[Pp]räsident(?:in)?(?:, [^.!?]{1,60})?, )?[Ii]ch nehme die Wahl (?:sehr )?(?:gerne? )?an\.")

# 6e: the debated Redner may answer a Kurzintervention, and does not. A closed list: any other short word stays open.
_ANSWER_OFFERED = re.compile(r"\bSie\b.*?\b(?:antworten|erwidern)\b|\bgebe ich das Wort\b|\bWollen Sie beide zusammen\?", re.IGNORECASE)
_ANSWER_WAIVED = re.compile(
    r"Nein\.|Nein, es lohnt sich nicht\.|Ich verzichte, vielen Dank\."  # 19/14, 19/12, 19/20
    r"|Ich bedanke mich und wünsche eine gute Zeit!|Wir können das nacheinander machen\.")  # 18/11, 19/189
#: The fewest words of an answer read as an Erwiderung: the five of the 813 files have 64 to 179, the
#: words of those who waive one at most 8, and a shorter one no rule knows is for a person to read.
_ANSWER_WORDS = 30
# 6f: the chair calls the next Redner, who says something before their own <rede> begins (20/11, 19/193).
_NEXT_REDNER = re.compile(r"\bNächste(?:r Redner|\s*Rednerin)\b.*", re.DOTALL)


@dataclass
class Nested:
    """One turn inside a ``<rede>``, with what was said around it."""

    speaker: dict[str, Any] | None
    #: The ordinal of its marker in the ``<rede>``, resumptions counted.
    marker: int
    paragraphs: list[str] = field(default_factory=list)
    #: The chair's words before it, and whatever grants or acknowledges the question.
    announcement: str = ""
    #: The chair's, printed as a marker (WP 18 and 19).
    chair: bool = False
    #: The Redner's own (``speech_segments(all_speakers=True)`` alone gives those).
    own: bool = False
    #: The last words before it, whoever said them.
    prompt: str = ""
    #: The Kind the reviewed list gives a speaker printed as ``<name>``.
    listed_kind: str | None = None
    #: Counts the Redner's refusals; a grant holds within one.
    grant_epoch: int = 0
    #: Counts the chair's offers; one asker's turns within one are one Zwischenfrage.
    exchange: int = 0
    refused: bool = False
    granted: bool = False
    authorized: bool = False
    #: The chair or the Redner gave the floor to somebody else.
    recipient_mismatch: bool = False
    #: The chair was cut off while asking for it, and the Redner's consent or the chair's floor is missing.
    incomplete_exchange: bool = False
    #: The chair gave the floor and named no Kurzintervention or Erwiderung.
    chair_floor: bool = False
    #: It reads like an answer that no neighbouring Rede takes (``settle``).
    unsupported_reply: bool = False
    #: The Rede it answers for as an Erwiderung of its own (``settle``).
    answers_for: str | None = None

    @property
    def text(self) -> str:
        return protocol_text.collapse_whitespace(" ".join(self.paragraphs))

    @property
    def key(self) -> str | None:
        return derive.first_redner_id((self.speaker or {}).get("xml_redner_id"))


class Rede(NamedTuple):
    """A ``<rede>`` as its neighbours' turns see it."""

    id: str | None
    label: speech_kinds.RedeLabel
    redner: ET.Element | None
    #: Its Redner's own words on one line.
    words: str
    #: The chair's words in it.
    chair: str
    #: Whether its Tagesordnungspunkt prints its id once.
    unique: bool = True
    #: Whether a reviewed entry says what it is (``read_unit``).
    read_unit: bool = False
    #: Whether the reviewed list gives its Kind; what is said in it then needs an entry too (ADR 0002).
    listed: bool = False
    #: Everything said in it, in printed order.
    turns: Sequence[rede_turns.Turn] = ()

    @property
    def key(self) -> str | None:
        return rede_turns.redner_key(self.redner)


class Treatment(NamedTuple):
    """What one turn is: a Kind of ``speech_kinds`` or a treatment above."""

    turn: Nested
    treatment: str
    #: The words that decide it.
    evidence: str = ""
    #: The Rede a merged turn belongs to.
    target: str | None = None
    #: The reason code of a refused turn.
    reason: str | None = None


def resumes(rede: Rede, before: Rede | None) -> bool:
    """Whether ``rede`` only interrupts the Rede before it to have somebody summoned
    (Herbeirufung): then its own words are procedural, and the Redner who goes on in it
    still gives the Rede before."""
    return bool(before is not None and (rede.label.kind is None or rede.read_unit) and before.label.kind is None and before.unique
                and re.search(r"unterbreche den eigenen Redner", rede.words, re.IGNORECASE)
                and re.search(r"\bHerbeirufung\b", rede.words)
                and re.search(r"Sie können weiterreden", rede.chair))


def _only_answer(rede: Rede, turn: Nested) -> bool:
    """Whether ``turn`` is an answer to the Kurzintervention ``rede`` that stands in it whole: the chair
    calls for it by name, and nobody but the chair speaks after it or beside it (18/42, Kekeritz)."""
    said = [spoken for spoken in rede.turns if spoken.speaker != rede_turns.CHAIR and spoken.words()]
    place = next((n for n, spoken in enumerate(said) if spoken.marker == turn.marker), None)
    return (not rede.listed and place is not None and place == len(said) - 1
            and all(spoken.speaker == rede_turns.OWNER for spoken in said[:place])
            and speech_kinds.names_asker(said[place].redner, turn.announcement)
            and len(turn.text.split()) >= _ANSWER_WORDS)


def _handed_over(rede: Rede, turn: Nested, following: Rede | None) -> bool:
    """Whether the Rede is over and ``turn`` is what the next Redner says to the chair who called them
    (20/11: "Das freut mich sehr."). An asker who speaks next is called after the answer (18/9)."""
    if following is None or following.label.kind is not None or following.key != turn.key:
        return False
    last = max((n for n, spoken in enumerate(rede.turns) if spoken.speaker == rede_turns.OWNER and spoken.words()), default=None)
    after = rede.turns[last + 1:] if last is not None else ()
    called = False
    for spoken in after:
        if spoken.speaker == rede_turns.CHAIR:
            call = _NEXT_REDNER.search(spoken.words())
            called = called or bool(call and speech_kinds.names_asker(following.redner, call.group()))
        elif not called or spoken.key != turn.key:
            return False
    return any(spoken.marker == turn.marker for spoken in after)


def settle(rede: Rede, turns: list[Nested], *, before: Rede | None = None, after: Rede | None = None,
           main_key: str | None = None) -> list[Treatment]:
    """One treatment per turn from what ``rede`` and its neighbours are; ``OPEN`` where they
    say nothing. ``main_key``: the Redner of the Rede a Kurzintervention or Erwiderung is about."""
    label = rede.label
    kurzintervention = label.kind == speech_kinds.KURZINTERVENTION
    following = after if after is not None and after.unique else None
    reply = following if (following is not None and following.label.kind == speech_kinds.ERWIDERUNG
                          and following.label.parent_rede_id == label.parent_rede_id) else None
    interrupts = resumes(rede, before)
    goes_on = False  # the interrupted Redner has the floor again

    def treat(turn: Nested) -> Treatment:
        nonlocal goes_on
        text, key = turn.text, turn.key
        if turn.chair:
            return Treatment(turn, PROCEDURAL, "Sitzungsleitung: " + ((turn.speaker or {}).get("role") or ""))
        if ELECTION_QUESTION.search(turn.prompt) and ELECTION_ACCEPTANCE.fullmatch(text):
            return Treatment(turn, PROCEDURAL, "election acceptance: " + turn.prompt)
        answers = kurzintervention and key == main_key
        invited = re.search(r"(?:möchten Sie|dürfen.*Sie|Sie dürfen).*?(?:antworten|erwidern)", turn.announcement, re.IGNORECASE)
        # 20/113: the one offered a Kurzintervention haggles before giving it.
        if (label.kind is None and following is not None and following.label.kind == speech_kinds.KURZINTERVENTION
                and following.label.parent_rede_id == rede.id and following.key == key
                and speech_kinds.offers_one_kurzintervention(following.redner, turn.announcement)
                and re.fullmatch(r"Eine einzige\? Ja, warum sollte ich mehrere Kurzinterventionen machen\?", text)):
            return Treatment(turn, PROCEDURAL, rede.chair)
        if label.kind is None and _handed_over(rede, turn, following):
            return Treatment(turn, PROCEDURAL, "called as the next Redner: " + rede.chair.strip())
        # 20/191: the Redner asks the chair to let somebody else answer.
        if (answers and invited and reply is not None and reply.key != key
                and speech_kinds.delegates_answer(reply.redner, text, rede.chair)):
            return Treatment(turn, PROCEDURAL, rede.chair)
        if (answers and invited and re.fullmatch(r"(?:Nein\.|Nein, ich antworte nicht\.|Sehr gerne\.|Ja\.)", text)
                and (text.startswith("Nein") or (reply is not None and reply.key == key))):
            return Treatment(turn, PROCEDURAL, turn.announcement)
        if answers and _ANSWER_OFFERED.search(turn.announcement) and _ANSWER_WAIVED.fullmatch(text):
            return Treatment(turn, PROCEDURAL, turn.announcement)
        if (answers and reply is not None and reply.key == key
                and re.search(r"(?:antworten|erwidern)", rede.chair, re.IGNORECASE)):
            return Treatment(turn, MERGED_ERWIDERUNG, rede.chair, reply.id)
        if interrupts and before is not None and key == before.key:
            if text == "Alles gut.":
                return Treatment(turn, PROCEDURAL, "summons interruption: " + rede.words)
            if goes_on or re.search(r"Sie können weiterreden", turn.announcement):
                goes_on = True
                return Treatment(turn, MERGED_REDE, rede.chair, before.id)
        if (answers and label.parent_rede_id and not (after is not None and after.label.kind == speech_kinds.ERWIDERUNG)
                and _only_answer(rede, turn)):
            turn.answers_for = label.parent_rede_id
            return Treatment(turn, OPEN)
        turn.unsupported_reply = bool(interrupts or answers or speech_kinds.asks_to_delegate(text))
        return Treatment(turn, OPEN)

    return [treat(turn) for turn in turns]


def read_open(turns: list[Nested], *, befragung: bool = False) -> Iterator[Treatment]:
    """The Kind of each turn ``settle`` left open, in order. The first ``REFUSED`` one ends
    it: its Rede is withheld whole (ADR 0005)."""
    granted_speaker = None  # whoever asked last; they may go on without a new grant
    open_exchange = None
    grant_epoch = 0
    for turn in turns:
        if turn.grant_epoch != grant_epoch:
            granted_speaker = open_exchange = None
            grant_epoch = turn.grant_epoch
        if turn.answers_for:
            yield Treatment(turn, speech_kinds.ERWIDERUNG, target=turn.answers_for)
            continue
        speaker = turn.speaker or {}
        side, member = derive.sprechrolle(turn.speaker), bool(speaker.get("fraktion"))
        if befragung:
            if not side and not member:
                yield Treatment(turn, REFUSED, reason=NO_SPEAKER)
                return
            granted_speaker = open_exchange = None
            yield Treatment(turn, speech_kinds.BEFRAGUNG_ANTWORT if side else speech_kinds.BEFRAGUNG_FRAGE)
            continue
        speaker_id = speaker.get("xml_redner_id")
        contradicted = (turn.recipient_mismatch or turn.incomplete_exchange or turn.unsupported_reply
                        or (turn.refused and not turn.granted))
        asks = (any("?" in paragraph for paragraph in turn.paragraphs) or _announced(turn)
                or (speaker_id and speaker_id == granted_speaker))
        if contradicted or side or not member or not asks:
            yield Treatment(turn, REFUSED, reason=NO_KIND)
            return
        granted_speaker = speaker_id
        if open_exchange == (speaker_id, turn.exchange):
            # The same asker again, with no new chair offer since: one
            # Zwischenfrage, not one per marker.
            yield Treatment(turn, MERGED_ZWISCHENFRAGE, "same asker, same exchange")
            continue
        open_exchange = (speaker_id, turn.exchange)
        yield Treatment(turn, speech_kinds.ZWISCHENFRAGE)


def _announced(turn: Nested) -> bool:
    """Whether somebody gave the asker the floor, without a question mark to show it."""
    return bool(turn.authorized or turn.granted
                or re.search(r"Zwischenfrage|Zwischenbemerkung", turn.announcement, re.IGNORECASE)
                or GRANT_EVIDENCE.search(turn.announcement)
                or (turn.chair_floor and ADDRESSED_MEMBER.search(" ".join(turn.paragraphs)[:300])))
