"""How each Fraktion voted by show of hands, read from the chair's words.

DIP does not record it, and bundestag.de lists roll calls only. The chair often says it, in one of three forms:

- in the result: "ist mit den Stimmen der Koalitionsfraktionen gegen die Stimmen der AfD angenommen";
- as the answer to each question: "Wer stimmt dafür? – Die FDP. Wer stimmt dagegen? – Der Rest des Hauses.";
- in sentences after the result: "Zugestimmt haben …, dagegengestimmt hat …, enthalten hat sich …".

``read_votes`` gives one ``Vote`` for every question "Wer stimmt dafür?" of a stretch of the chair's words. A side is
the set of groups the chair names for it, empty where the chair says that nobody was on it, and None where the chair
does not say. A passage with words outside the grammar ("mit Ausnahme", "Teile der Fraktion") gives ``unread`` and no
side at all: a wrong side is worse than none. Nothing in the store reads this module yet (TODOS.md, "What became of a
motion or bill"); its error rate is in docs/plans/show-of-hands.md.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable

import rede_turns

GROUPS: dict[str, str] = {
    "CDU/CSU": r"CDU\s?/\s?CSU|CDU und CSU|Union(?:sfraktion)?\b",
    "SPD": r"SPD|Sozialdemokrat\w*",
    "AfD": r"AfD",
    "FDP": r"FDP|Freien? Demokraten",
    "Grüne": r"(?:BÜNDNIS|Bündnis(?:ses)?|Bündnisses)\s?90\s?/\s?(?:DIE GRÜNEN|[Dd]ie Grünen|[Dd]er Grünen|Grünen?)|Bündnisgrünen?|Grünen?\b",
    "Die Linke": r"(?:[Dd]ie |[Dd]er |DIE )?(?:LINKEN?|Linken?)\b|Linksfraktion",
    "BSW": r"BSW|Bündnis(?:ses)? Sahra Wagenknecht",
}
_GROUP = re.compile("|".join(f"(?P<g{n}>{words})" for n, words in enumerate(GROUPS.values())))
_NAMES = tuple(GROUPS)

_COALITION = re.compile(
    r"(?:(?:Große[nr]?|Ampel-?) ?)?(?:Regierungs|Ampel)?-?[Kk]oalition(?:sfraktion(?:en)?|sparteien|äre|s)?\b|\bAmpel(?:fraktionen|parteien)?\b|[Rr]egierungstragenden?(?: Fraktion(?:en)?| Parteien)?"
    r"|Regierungsfraktionen|die (?:Koalition|Regierung) tragenden Fraktionen")
_OPPOSITION = re.compile(r"(?:gesamte[nr]? |ganze[nr]? |übrigen? |restlichen? )?[Oo]pposition(?:sfraktion(?:en)?)?\b(?: im Übrigen)?")
_REST = re.compile(
    r"(?:alle[nr]? )?(?:übrigen?|anderen?|restlichen?|sonstigen?)(?: (?:anderen|übrigen))?(?: (?:Fraktionen|Teile|Mitglieder|Stimmen|Kolleginnen und Kollegen|Häuser|Hauses?))*"
    r"(?: (?:des|dieses|im|vom) (?:ganzen )?(?:Hohen )?Hause?s?)?|(?:der |dem |den )?(?:ganze )?Rest(?: des (?:Hohen )?Hauses)?")
_ALL = re.compile(
    r"(?:alle[rn]?|sämtliche[rn]?) (?:hier (?:im Hause? )?vertretenen |anwesenden |im Hause? vertretenen )?(?:Fraktionen|Mitglieder|Stimmen)(?: und (?:der )?Gruppen?)?(?: (?:des|dieses|im|hier im) (?:ganzen |gesamten )?(?:Hohen )?(?:Hause?s?|Saal))?"
    r"|(?:des |das |dem )?(?:ganzen?|gesamten?) (?:Hohen )?Hause?s?|[Aa]lle Anwesenden|^(?:– )?(?:Das sind |Das waren |Ich sehe )?[Aa]lle\b")
_NOBODY = re.compile(
    r"\b(?:[Kk]eine[rns]?|[Nn]iemand(?:en|em)?|[Ss]ehe ich (?:auch )?nicht|sehe ich (?:hier )?(?:auch )?keine|nicht der Fall|nicht erkennen|[Nn]icht zu sehen|[Ee]benfalls nicht|[Ee]benso nicht|"
    r"[Ss]ehe (?:und höre )?ich|[Ii]ch sehe (?:auch )?(?:niemanden|nichts)|[Aa]uch nicht)\b")
#: "Alle Fraktionen bis auf die AfD": the groups after these words are the ones left out.
_BUT = re.compile(r"(?:,? ?(?:bis auf|außer|mit Ausnahme|ausgenommen))\b(?P<left_out>.*)$")
#: Members without a group and members called by name: their vote is their own, not a group's.
_SINGLE = re.compile(
    r"(?:(?:,|und|sowie|und auch) )?(?:(?:der|die|den|dem|des|ein|einem|eines|einer|einige[nr]?|zwei|drei) )?"
    r"(?:[Ff]raktionslose[nrms]?(?: (?:Abgeordnete[nr]?|Kolleg(?:e|en|in|innen)|Mitglieder))*(?: (?:Herrn? |Frau )?(?!Fraktion|Bündnis|Grüne|Linke|Die|Der)[A-ZÄÖÜ][a-zäöüß-]+)?"
    r"|(?:Herrn? |Frau |Abgeordneten? |Kollegen? |Kollegin |Abgeordnete )+(?:Dr\. )?[A-ZÄÖÜ][a-zäöüß-]+)")
_ABSENT = re.compile(r"\b(?:(?:nimmt|nehmen|hat|haben|ist|sind) )?(?:sich )?(?:an der Abstimmung )?(?:fehlt|fehlen|nicht dabei)\b|\b(?:(?:nimmt|nehmen|hat|haben) )?(?:sich )?(?:an der Abstimmung )?nicht (?:mehr )?(?:anwesend|da|vertreten|im Saal|im Raum|präsent)\b|\bnicht (?:an der Abstimmung )?(?:teilgenommen|beteiligt|abgestimmt|teil)\b|\babwesend\b")
_PLURAL = re.compile(r"(?:\b[Aa]lle[nr]?|übrigen?|anderen?|restlichen?)(?: \w+)? Fraktionen")
#: Words that carry no group and change no meaning.
_FILL = re.compile(
    r"\b(?:das|dies|es|sie|sind|ist|war|waren|wieder(?:um)?|auch|noch|(?:noch )?einmal|erneut|hier|jetzt|nun|also|damit|dann|somit|die|der|den|dem|des|von|vom|seitens|bei|durch|ebenfalls|lediglich|logischerweise|sehr schön|(?:an|be)tragstellende[nr]?|mit großer Mehrheit|sowie|und|"
    r"Fraktion(?:en|s)?|Gruppen?|Stimmen?|Hauses?|Haus|ich|sehe|wir|haben|hat|gab|gibt|kamen|kommen|kam|ja|genau|so|weit|offensichtlich|geschlossen|gesamten?|ganzen?|jeweils|nur|allein|"
    r"Abgeordneten|Mitglieder|dagegen|dafür|im|in|zweiter|dritter|Beratung|Lesung|sich|gleichen?|beiden?|diese[rsnm]?|gut|okay|danke(?: schön)?|Vielen Dank|dementsprechend|entsprechend)\b",
    re.I)
#: A wording whose sides the grammar cannot tell.
_UNKNOWN = re.compile(
    r"Ausnahme|ausgenommen|\bbis auf\b|\bohne die\b|\b[Tt]eile?n?\b|\bteilweise\b|einige[nr]?\b|einzelne[nr]?\b|mehrere[nr]?\b|\bein(?:e[mnrs]?)? (?:Abgeordnete|Kolleg|Mitglied|Gegenstimme|Enthaltung|Stimme)"
    r"|\bhalbe|\bwenige|\bvereinzelt|\bzum Teil|unterschiedlich|uneinheitlich|\bwohl\b|ich glaube|vermutlich|\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|\d+) |\b(?:[Ss]timmen?|[Ee]nthaltung(?:en)?|[Gg]egenstimmen?) (?:aus|in)\b|\b[Aa]us (?:der|den|dem)\b|[Rr]eihen\b|[Mm]ehrheitlich")

_FOR = re.compile(
    r"Wer (?:\w+ )?(?:stimmt|ist|möchte)\b(?![^?!.]*(?:dagegen|enth|gegen ))[^?!.]*[?!.]|(?:[Bb]itte|[Ff]rage)[^?!.]*\b(?:diejenigen|alle|jene)\b[^?!.]*(?:zustimm|dafür|Zustimmung|annehmen|für (?:de|di)|folgen)[^?!.]*[?!.]"
    r"|(?:[Ww]er|[Dd]iejenigen)[^?!.]*(?:zustimmen|zustimmt|dafür ist|dafür sind)[^?!.]*(?:Handzeichen|erheben|Hand|aufzustehen)[^?!.]*[?!.]")
_AGAINST = re.compile(r"Wer (?:\w+ )?(?:stimmt|ist|möchte)[^?!.]*(?:dagegen|gegen )[^?!.]*[?!.]|(?:Die )?Gegenprobe(?:[?!.:]| –)|(?:Gibt es |Sehe ich |Und )?(?:die )?(?:Gegenstimmen|Nein-?[Ss]timmen) ?[?!:]|"
                      r"(?:Stimmt|Ist) jemand dagegen ?[?!]|Gibt es (?:dazu )?jemanden, der [^?!.]*(?:dagegen|nicht zustimm)[^?!.]*[?!]|(?:Und )?[Dd]agegen ?[?!]|Wer lehnt[^?!.]*ab ?[?!]")
_ABSTAIN = re.compile(r"(?:Und )?[Ww]er (?:\w+ )?(?:enthält|möchte|will|hat)[^?!.]*(?:sich|enthalt)[^?!.]*[?!.]|(?:Gibt es |Und )?(?:Stimme?n?thaltungen|Enthaltungen|Enthaltung)(?: dazu)? ?[?!:]|"
                      r"(?:Enthält|Möchte|Will|Enthalten) sich (?:noch )?(?:jemand|irgendjemand)[^?!.]*[?!]|Gibt es (?:dazu )?(?:Stimme?n?thaltungen|Enthaltungen)[^?!.]*[?!]|Gibt es jemanden, der sich enth[^?!.]*[?!]")
_CHAIR = re.compile(r"(?:Vize|Alters)?[Pp]räsident")
_OUTCOME = re.compile(r"\b(nicht angenommen|angenommen|beschlossen|abgelehnt|zurückgewiesen)\b")
_RESULT = {"angenommen": "angenommen", "beschlossen": "angenommen", "nicht angenommen": "abgelehnt", "abgelehnt": "abgelehnt", "zurückgewiesen": "abgelehnt"}

_AS_BEFORE = re.compile(
    r"\b(?:gleiche[nmr]?|dem?selben|derselben|genannten|dieselben) (?:Stimm|Stimmen|Mehrheit|Abstimmungs|Ergebnis)\w*|wie (?:zuvor|vorher|eben|in (?:der )?zweiter Beratung)")
_AWAY = re.compile(r"\b(?:bei|in) Abwesenheit (?P<who>[^,.]+?)(?= angenommen| abgelehnt| beschlossen|[,.]|$)")
_UNANIMOUS = re.compile(r"\b[Ee]instimmig\w*|\b[Ee]invernehmlich\b")
_NONE_OF = re.compile(r"\b(?:[Oo]hne|[Kk]eine) (?P<side>Gegenstimmen?|(?:Stimme?n?)?[Ee]nthaltung(?:en)?)(?: (?:und|oder) (?:ohne |keine )?(?P<other>Gegenstimmen?|(?:Stimme?n?)?[Ee]nthaltung(?:en)?))?")

#: The thing voted on, where it stands between the groups and the result.
_MOTION = re.compile(
    r"\b(?:(?:ist|sind|wird|wurde) )?(?:(?:damit|somit|so|auch|dann|also|ebenfalls) )*(?:(?:der|die|das|diese[rs]?) )?(?:(?:soeben|eben) genannte \w+ )?"
    r"(?:Beschlussempfehlung|(?:Entschließungs|Änderungs|Geschäftsordnungs)?[Aa]ntrag|Gesetzentwurf|Sammelübersicht|(?:Überweisungs|Wahl)?[Vv]orschlag|Einzelplan|Artikel|Buchstabe)\b")

#: What a stretch of a sentence says of the groups after it, up to the next of these words.
_SIDE = re.compile(
    r"(?P<carried>\b[Mm]it (?:den |der |allen |sämtlichen )?(?:Ja-?)?(?:Stimmen|Stimme|Mehrheit)\b|\b[Dd]urch die Stimmen\b)"
    r"|(?P<yes>\b(?:(?:[Bb]ei|[Uu]nter|[Mm]it) )?(?:der )?Zustimmung\b|\b[Zz]ugestimmt(?: haben| hat)?\b|\b[Dd]afür ?(?:gestimmt )?(?:haben|hat|waren|war|stimmten|stimmen|stimmt)\b(?: gestimmt)?|\b[Dd]afürgestimmt(?: haben| hat)?\b|\b[Ff]ür (?:den|die|das|diese\w*) [^,.]{3,60}? (?:haben|hat) (?:gestimmt )?)"
    r"|(?P<no>\b[Gg]egen (?:den|die|das|diese\w*) [^,.]{3,60}? (?:haben|hat) gestimmt\b|\b[Dd]agegen ?(?:gestimmt )?(?:haben|hat|waren|war|stimmten|stimmen|stimmt)\b(?: gestimmt)?|\b[Dd]agegengestimmt(?: haben| hat)?\b|\b(?:[Bb]ei |[Mm]it |[Gg]egen )?(?:den |die |der )?(?:Gegenstimmen?|Neinstimmen|Ablehnung)\b(?: kamen| gab es| kommen)?|\b[Aa]bgelehnt (?:haben|hat)\b)"
    r"|(?P<opposed>\b[Gg]egen (?:die |das |den |die der )?(?:Stimmen?|Votum)\b|\b[Gg]egen (?=(?:die |den |das )?(?:Fraktion|CDU|SPD|AfD|FDP|übrigen|anderen|der |Bündnis|BÜNDNIS|Grüne|Linke|Opposition|Koalition|DIE)))"
    r"|(?P<abstain>\b(?:[Bb]ei |[Uu]nter |[Mm]it )?(?:der )?(?:Stimme?n?thaltung(?:en)?|Enthaltung(?:en)?|Enthalten|enthalten)\b(?: (?:hat|haben) sich| gab es| kamen)?|\b[Dd]er Stimme enthalten (?:hat|haben) sich\b)")


#: From which day on the chamber has these groups, with their seats, and which of them carry the government. The seats
#: are those of the first day: they only say which side is the larger one. An empty government is a caretaker one, of
#: which no chair says "die Koalition" with one meaning.
#: While the BSW sat in the chamber, it and Die Linke were Gruppen: "alle Fraktionen" says nothing of them (20/163).
GRUPPEN = frozenset({"Die Linke", "BSW"})
ONLY_FRAKTIONEN = " fraktionen"
_WP18 = {"CDU/CSU": 311, "SPD": 193, "Die Linke": 64, "Grüne": 63}
_WP19 = {"CDU/CSU": 246, "SPD": 153, "AfD": 94, "FDP": 80, "Die Linke": 69, "Grüne": 67}
_WP20 = {"SPD": 206, "CDU/CSU": 197, "Grüne": 118, "FDP": 92, "AfD": 83}
_WP21 = {"CDU/CSU": 208, "AfD": 152, "SPD": 120, "Grüne": 85, "Die Linke": 64}
CHAMBERS: tuple[tuple[str, dict[str, int], tuple[str, ...]], ...] = (
    ("2013-10-22", _WP18, ()),
    ("2013-12-17", _WP18, ("CDU/CSU", "SPD")),
    ("2017-10-24", _WP19, ()),
    ("2018-03-14", _WP19, ("CDU/CSU", "SPD")),
    ("2021-10-26", {**_WP20, "Die Linke": 39}, ()),
    ("2021-12-08", {**_WP20, "Die Linke": 39}, ("SPD", "Grüne", "FDP")),
    ("2023-12-06", _WP20, ("SPD", "Grüne", "FDP")),
    ("2024-02-02", {**_WP20, "Die Linke": 28, "BSW": 10}, ("SPD", "Grüne", "FDP")),
    ("2024-11-07", {**_WP20, "Die Linke": 28, "BSW": 10}, ("SPD", "Grüne")),
    ("2025-03-25", _WP21, ()),
    ("2025-05-06", _WP21, ("CDU/CSU", "SPD")),
)


def chamber(day: str) -> tuple[dict[str, int], tuple[str, ...]]:
    """The groups of the chamber on an ISO date with their seats, and those that carry the government."""
    *_, (_since, seats, government) = (row for row in CHAMBERS if row[0] <= day)
    return seats, government


@dataclass
class Vote:
    """One vote by show of hands as the chair words it."""

    outcome: str | None = None
    yes: frozenset[str] | None = None
    no: frozenset[str] | None = None
    abstain: frozenset[str] | None = None
    #: Groups the chair says took no part.
    absent: frozenset[str] = frozenset()
    #: The chair named groups in words the grammar does not know.
    unread: bool = False
    #: The words the vote was read from.
    words: str = field(default="", repr=False)

    def rest(self, present: Iterable[str]) -> tuple[str, frozenset[str]] | None:
        """The one side the chair did not name, and the groups left for it: a conclusion, not the chair's words."""
        open_sides = [side for side in ("yes", "no", "abstain") if getattr(self, side) is None]
        if self.unread or len(open_sides) != 1:
            return None
        named = (self.yes or frozenset()) | (self.no or frozenset()) | (self.abstain or frozenset()) | self.absent
        return open_sides[0], frozenset(present) - named


def chair_stretches(root: ET.Element) -> list[str]:
    """What the chair says between two speakers, one text per stretch, a line per paragraph."""
    stretches: list[list[str]] = [[]]
    chair = False
    for element in root.iterfind("./sitzungsverlauf//"):
        if element.tag == "name" and element.find("nachname") is None:
            chair = bool(_CHAIR.match("".join(element.itertext()).strip()))
        elif element.tag == "p" and rede_turns.is_marker(element):
            chair = rede_turns.is_chair(element.find("redner"))
        elif element.tag == "p" and chair:
            stretches[-1].append(" ".join("".join(element.itertext()).split()))
            continue
        else:
            continue
        if not chair and stretches[-1]:
            stretches.append([])
    return ["\n".join(lines) for lines in stretches if lines]


class _Unknown(Exception):
    """Words about a side that the grammar does not know."""


def _groups(words: str) -> tuple[set[str], set[str]] | None:
    """The groups and the collectives ("rest", "all", "coalition", "opposition") a few words name; empty sets for
    "niemand", None where they name no one. Words that could change who is meant raise ``_Unknown``."""
    named: set[str] = set()
    many: set[str] = set()

    def take(match: re.Match[str]) -> str:
        named.add(_NAMES[next(n for n in range(len(_NAMES)) if match[f"g{n}"])])
        return " "

    if but := _BUT.search(words):
        left_out, whole = _groups(but["left_out"]), _groups(words[:but.start()])
        if left_out is None or left_out[1] or "Gruppe" in but["left_out"] or whole is None or whole[0] or len(whole[1]) != 1 or not (kind := next(iter(whole[1]))).startswith(("all", "rest")):
            raise _Unknown(words)
        return set(), {f"all but {name}{ONLY_FRAKTIONEN if kind.endswith(ONLY_FRAKTIONEN) else ''}" for name in left_out[0]}
    words = _SINGLE.sub(" ", words)
    left = _GROUP.sub(take, words)
    for label, pattern in (("coalition", _COALITION), ("opposition", _OPPOSITION), ("rest", _REST), ("all", _ALL)):
        left = left.strip()
        found = [match[0] for match in pattern.finditer(left) if match[0]]
        left = pattern.sub(" ", left)
        if found:
            many.add(label + (ONLY_FRAKTIONEN if label in ("all", "rest") and _PLURAL.search(words) and "Gruppe" not in words else ""))
    nobody = bool(_NOBODY.search(left))
    if not named and not many:
        if _UNKNOWN.search(left):
            raise _Unknown(words)
        return (named, many) if nobody else None
    if nobody or _UNKNOWN.search(words) or re.search(r"\w", _FILL.sub(" ", left)):
        raise _Unknown(words)
    return named, many


def _sentences(text: str) -> list[str]:
    guarded = re.sub(r"\b(Dr|Nr|Abs|Art|h|c|bzw|Prof|St|ca|z|B|d)\.", lambda m: m[1] + "\u2024", text)
    guarded = re.sub(r"(?<![/\d])(\d{1,2})\.(?= \w)", lambda m: m[1] + "\u2024", guarded)
    return [part.replace("\u2024", ".").strip(" –") for part in re.split(r"(?<=[.?!])\s+|\n|\s–\s–", guarded) if part.strip(" –.")]


#: "Die AfD hat dagegengestimmt, alle anderen dafür": the verb after the group, put before it.
_AFTER = re.compile(
    r"(?:^|(?<=[,;] )|(?<=und ))(?P<who>(?:(?!zugestimmt|gestimmt|enthalten|Enthaltung|gegen die Stimmen|Gegenstimme|mit den Stimmen|abgelehnt haben)[^;:.?!])+?) "
    r"(?:(?:(?P<one>hat|ist|war|stimmt|stimmte)|haben|sind|waren|stimmen|stimmten) )?(?:also |auch |alle |ebenfalls |geschlossen )?"
    r"(?P<how>dagegengestimmt|dagegen gestimmt|dagegen|zugestimmt|dafürgestimmt|dafür gestimmt|dafür|sich (?:der Stimme )?enthalten|enthält sich|enthalten sich)(?=\s*(?:[,;.!]|und |$))")
_HOW = {"dag": "dagegengestimmt haben", "zug": "zugestimmt haben", "daf": "zugestimmt haben", "sic": "enthalten haben sich", "ent": "enthalten haben sich"}


def _verb_first(sentence: str) -> str:
    """Each clause with its verb before its groups. A clause whose groups are not clear stays as it is."""
    def turned(match: re.Match[str]) -> str:
        who = match["who"]
        lead, comma, last = who.rpartition(", ")
        if comma and match["one"]:  # "dagegen haben gestimmt CDU/CSU und AfD, die Linke hat sich enthalten": one subject
            return f"{lead}; {_HOW[match['how'][:3]]} {last};"
        if comma and _SIDE.search(lead + " "):  # "Zugestimmt hat die AfD, alle anderen haben dagegengestimmt"
            return f"{lead}; {_HOW[match['how'][:3]]} {last}"
        return f"{_HOW[match['how'][:3]]} {who};" if _GROUP.search(who) or _COALITION.search(who) or _REST.search(who) or _ALL.search(who) else match[0]

    return _AFTER.sub(turned, sentence)


_Sides = dict[str, tuple[set[str], set[str]]]


def _add(sides: _Sides, side: str, found: tuple[set[str], set[str]] | None) -> None:
    if found is None:
        return
    named, many = sides.setdefault(side, (set(), set()))
    named |= found[0]
    many |= found[1]


def _worded(sentence: str) -> _Sides:
    """The sides a sentence words itself: "mit den Stimmen …" (``carried``), "gegen die Stimmen …" (``opposed``),
    "dagegengestimmt hat …" (``no``)."""
    sides: _Sides = {}
    for none in _NONE_OF.finditer(sentence):
        for words in filter(None, (none["side"], none["other"])):
            _add(sides, "no" if words.startswith("Gegen") else "abstain", (set(), set()))
    sentence = _verb_first(_NONE_OF.sub(" ", sentence))
    marks = list(_SIDE.finditer(sentence))
    for n, mark in enumerate(marks):
        region = sentence[mark.end():marks[n + 1].start() if n + 1 < len(marks) else len(sentence)]
        region = _MOTION.split(_OUTCOME.split(region)[0])[0]
        if not _GROUP.search(region):
            region = re.split(r"\b(?:in (?:der )?(?:zweiter|dritter)|so|damit)\b|[;:]", region)[0]
        _add(sides, mark.lastgroup or "", _groups(region))
    return sides


def read_votes(text: str, present: dict[str, int] | Iterable[str], government: Iterable[str]) -> list[Vote]:
    """The votes by show of hands in a stretch of the chair's words, in order. ``present`` names the groups of the
    chamber on the day, with their seats where a reading is to be checked against its outcome."""
    chamber, ruling = frozenset(present), frozenset(government)
    seats = present if isinstance(present, dict) else None
    starts = [match.start() for match in _FOR.finditer(text)]
    for n, start in enumerate(starts):  # the side against asked for first (20/203)
        since = text[starts[n - 1] if n else 0:start]
        first = list(_AGAINST.finditer(since))
        if first and not any(asked.search(since, first[-1].end()) for asked in (_OUTCOME, _ABSTAIN)) and (not n or _OUTCOME.search(since[:first[-1].start()])):
            starts[n] = start - len(since) + first[-1].start()
    votes: list[Vote] = []
    for n, start in enumerate(starts):
        votes.append(_read_vote(text[start:starts[n + 1] if n + 1 < len(starts) else len(text)], chamber, ruling, seats,
                                votes[-1] if votes else None))
    return votes


def _read_vote(words: str, chamber: frozenset[str], ruling: frozenset[str], seats: dict[str, int] | None, before: Vote | None) -> Vote:
    vote = Vote()
    asked = _FOR.search(words)
    cuts = [(asked.start(), asked.end(), "yes")] if asked else []
    for side, pattern in (("no", _AGAINST), ("abstain", _ABSTAIN)):
        cuts += [(match.start(), match.end(), side) for match in pattern.finditer(words) if not asked or not asked.start() <= match.start() < asked.end()]
    cuts.sort()
    answers: _Sides = {}
    worded: _Sides = {}
    end = len(words)
    try:
        for n, (_start, stop, side) in enumerate(cuts):
            answer = words[stop:cuts[n + 1][0] if n + 1 < len(cuts) else len(words)]
            for sentence in _sentences(answer):
                outcome = _OUTCOME.search(sentence)
                if outcome and vote.outcome is None:
                    vote.outcome = _RESULT[outcome[1]]
                    if _AS_BEFORE.search(sentence) and not answers and before is not None and before.outcome == vote.outcome and not before.unread:
                        vote.yes, vote.no, vote.abstain = before.yes, before.no, before.abstain
                    if away := _AWAY.search(sentence):
                        _add(worded, "absent", _groups(away["who"]))
                        sentence = _AWAY.sub(" ", sentence)
                    if _UNANIMOUS.search(sentence):
                        worded.update(yes=(set(), {"all"}), no=(set(), set()))
                        _add(worded, "abstain", _worded(_UNANIMOUS.sub(" ", sentence)).get("abstain"))
                    else:
                        for name, found in _worded(sentence).items():
                            _add(worded, name, found)
                elif vote.outcome is not None:
                    more = _worded(sentence) if _SIDE.search(_verb_first(sentence)) and len(sentence) < 400 and not re.search(
                        r"empfiehlt|Drucksache|rufe|kommen (?:wir|nun|jetzt)|Wir kommen|Wort|Anlage", sentence) else {}
                    if not more:
                        end = words.find(sentence[:40]) if sentence[:40] in words else end
                        raise StopIteration
                    for name, found in more.items():
                        _add(worded, name, found)
                elif gone := _ABSENT.search(sentence):
                    _add(answers, "absent", _groups(sentence[:gone.start()]))
                elif _SIDE.search(_verb_first(sentence)) and (said := _worded(sentence)):
                    for name, found in said.items():
                        _add(answers, name, found)
                else:
                    _add(answers, "abstain" if "nthalt" in sentence and _NOBODY.search(sentence) else side, _groups(sentence))
    except StopIteration:
        pass
    except _Unknown:
        outcome = _OUTCOME.search(words)
        vote.outcome = vote.outcome or (_RESULT[outcome[1]] if outcome else None)
        return Vote(vote.outcome, unread=True, words=words)
    vote.words = words[:end].strip()
    said = _turned(_resolve(answers, chamber, ruling), vote.outcome, chamber, seats), _turned(_resolve(worded, chamber, ruling), vote.outcome, chamber, seats)
    for resolved in said:
        for side, groups in (resolved or {}).items():
            if getattr(vote, side) not in (None, frozenset(), groups) or (groups != getattr(vote, side) is not None and side != "absent"):
                return Vote(vote.outcome, unread=True, words=vote.words)  # the chair says two different things
            setattr(vote, side, groups)
    if None in said or not _plausible(vote, chamber, seats):
        return Vote(vote.outcome, unread=True, words=vote.words)
    return vote


def _resolve(sides: _Sides, chamber: frozenset[str], ruling: frozenset[str]) -> dict[str, frozenset[str]] | None:
    """The sides with "die Koalition" and "der Rest" spelled out; None where a group stands on two of them."""
    if not ruling and any({"coalition", "opposition"} & many for _named, many in sides.values()):
        return None
    sure = {side: {*named, *(ruling if "coalition" in many else ())} for side, (named, many) in sides.items()}
    fraktionen = chamber - GRUPPEN if "BSW" in chamber else chamber
    for label, whole in (("opposition", chamber - ruling), ("all but", chamber), ("rest", chamber), ("rest" + ONLY_FRAKTIONEN, fraktionen),
                         ("all", chamber), ("all" + ONLY_FRAKTIONEN, fraktionen)):
        for side, (_named, many) in sides.items():
            if label == "all but":
                left_out = {name.removeprefix("all but ") for name in many if name.startswith("all but ")}
                only = {name.removesuffix(ONLY_FRAKTIONEN) for name in left_out}
                whole = ((fraktionen if only != left_out else chamber) - only) if left_out else frozenset()
            elif label not in many:
                continue
            sure[side] |= whole - set().union(*(groups for other, groups in sure.items() if other != side))
    if sum(map(len, sure.values())) != len(set().union(*sure.values())) or not set().union(*sure.values()) <= chamber:
        return None
    return {side: frozenset(groups) for side, groups in sure.items()}


def _turned(sides: dict[str, frozenset[str]] | None, outcome: str | None, chamber: frozenset[str],
            seats: dict[str, int] | None) -> dict[str, frozenset[str]] | None:
    """``carried`` and ``opposed`` as yes and no. Of a rejected motion some chairs name first who rejected it, others who
    voted for it ("mit den Stimmen von FDP und AfD … abgelehnt", 19/66); the seats tell which, and without an answer
    from them nothing is read."""
    if sides is None or not {"carried", "opposed"} & set(sides):
        return sides
    if outcome is None:
        return None
    sides = dict(sides)
    carried, opposed = sides.pop("carried", None), sides.pop("opposed", None)
    won, lost = ("yes", "no") if outcome == "angenommen" else ("no", "yes")
    if outcome == "abgelehnt" and seats is not None:
        others = chamber - (sides.get("abstain") or frozenset()) - (sides.get("absent") or frozenset())
        weight = lambda groups: sum(seats[group] for group in groups)  # noqa: E731
        if carried is not None and weight(carried) <= weight(others - carried if opposed is None else opposed):
            if not opposed:
                return None
            won, lost = lost, won
        elif carried is None and opposed is not None and weight(opposed) >= weight(others - opposed):
            return None
    for side, groups in ((won, carried), (lost, opposed)):
        if groups is not None:
            if sides.get(side, groups) != groups:
                return None
            sides[side] = groups
    return sides


def _plausible(vote: Vote, chamber: frozenset[str], seats: dict[str, int] | None) -> bool:
    """No group on two sides, and where every group is placed, the larger side won."""
    sides = [side or frozenset() for side in (vote.yes, vote.no, vote.abstain, vote.absent)]
    if sum(map(len, sides)) != len(frozenset().union(*sides)):
        return False
    if seats is None or vote.outcome is None or frozenset().union(*sides) != chamber or not sides[0] | sides[1]:
        return True
    return (sum(seats[g] for g in sides[0]) > sum(seats[g] for g in sides[1])) == (vote.outcome == "angenommen")
