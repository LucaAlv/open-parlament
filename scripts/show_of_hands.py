"""How each Fraktion voted by show of hands, read from the chair's words.

DIP does not record it, and bundestag.de lists roll calls only. The chair often says it, in one of three forms:

- in the result: "ist mit den Stimmen der Koalitionsfraktionen gegen die Stimmen der AfD angenommen";
- as the answer to each question: "Wer stimmt dafür? – Die FDP. Wer stimmt dagegen? – Der Rest des Hauses.";
- in sentences after the result: "Zugestimmt haben …, dagegengestimmt hat …, enthalten hat sich …".

``read_votes`` gives one ``Vote`` for every question "Wer stimmt dafür?" of a stretch of the chair's words. A side is
the set of groups the chair names for it, empty where the chair says that nobody was on it, and None where the chair
does not say. Words on who voted how that the grammar cannot place ("Teile der Fraktion", "die Antragsteller") give
``unread`` and no side at all: a wrong side is worse than none. Nothing in the store reads this module yet (TODOS.md, "What became of a
motion or bill"); its error rate is in docs/plans/show-of-hands.md.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable, Iterator

import protocol_text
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
    r"(?:\b(?:[Aa]lle[nr]?|[Ss]ämtliche[nr]?) )?(?:(?:Große[nr]?|Ampel-?) ?)?(?:Regierungs|Ampel)?-?[Kk]oalition(?:sfraktion(?:en)?|sparteien|äre|s)?\b|\bAmpel(?:fraktionen|parteien)?\b|[Rr]egierungstragenden?(?: Fraktion(?:en)?| Parteien)?"
    r"|Regierungsfraktionen|die (?:Koalition|Regierung) tragenden Fraktionen")
_OPPOSITION = re.compile(r"(?:\b[Aa]lle[nr]? |gesamte[nr]? |ganze[nr]? |übrigen? |restlichen? )?[Oo]pposition(?:sfraktion(?:en)?)?\b(?: im Übrigen)?")
_REST = re.compile(
    r"(?:alle[nr]? )?(?:übrigen?|anderen?|restlichen?|sonstigen?)(?: (?:anderen|übrigen))?(?: (?:Fraktionen|Teile|Mitglieder|Stimmen|Kolleginnen und Kollegen|Häuser|Hauses?))*"
    r"(?: (?:des|dieses|im|vom) (?:ganzen )?(?:Hohen )?Hause?s?)?|(?:der |dem |den )?(?:ganze )?Rest(?: des (?:Hohen )?Hauses)?")
_ALL = re.compile(
    r"(?:[Aa]lle[rn]?|[Ss]ämtliche[rn]?) (?:hier (?:im Hause? )?vertretenen |anwesenden |im Hause? vertretenen )?(?:Fraktionen|Mitglieder|Stimmen)(?: und (?:der )?Gruppen?)?(?: (?:des|dieses|im|hier im) (?:ganzen |gesamten )?(?:Hohen )?(?:Hause?s?|Saal))?"
    r"|(?:des |das |dem )?(?:ganzen?|gesamten?) (?:Hohen )?Hause?s?|[Aa]lle Anwesenden|^(?:– )?(?:Das sind |Das waren |Ich sehe )?(?:diesmal |wieder |auch |jetzt |hier )*[Aa]lle(?=\s*(?:[.,;!?]|$))")
_NOBODY = re.compile(
    r"\b(?:[Kk]eine[rns]?|[Nn]iemand(?:en|em)?|[Ss]ehe ich (?:auch )?nicht|sehe ich (?:hier )?(?:auch )?keine|nicht der Fall|nicht erkennen|[Nn]icht zu sehen|gibt es (?:\w+ )?nicht|liegen nicht vor|nicht (?:erkennbar|festzustellen|dabei)|[Ee]benfalls nicht|[Ee]benso nicht|"
    r"[Ss]ehe (?:und höre )?ich|[Ii]ch sehe (?:auch )?(?:niemanden|nichts)|[Aa]uch nicht)\b")
#: "Alle Fraktionen bis auf die AfD": the groups after these words are the ones left out.
_BUT = re.compile(r"(?:,? ?(?:bis auf|außer|mit Ausnahme|ausgenommen))\b(?P<left_out>.*)$")
#: Members without a group and members called by name: their vote is their own, not a group's.
_SINGLE = re.compile(
    r"(?:(?:,|und|sowie|und auch) )?(?:(?:der|die|den|dem|des|ein|einem|eines|einer|einige[nr]?|zwei|drei) )?"
    r"(?:[Ff]raktionslose[nrms]?(?: (?:Abgeordnete[nr]?|Kolleg(?:e|en|in|innen)|Mitglieder))*(?: (?:Herrn? |Frau )?(?!Fraktion|Bündnis|Grüne|Linke|Die|Der)[A-ZÄÖÜ][a-zäöüß-]+)?"
    r"|(?:Herrn? |Frau |Abgeordneten? |Kollegen? |Kollegin |Abgeordnete )+(?:Dr\. )?[A-ZÄÖÜ][a-zäöüß-]+)")
_ABSENT = re.compile(r"\b(?:(?:nimmt|nehmen|hat|haben|ist|sind) )?(?:sich )?(?:an der Abstimmung )?(?:fehlt|fehlen|nicht dabei)\b|\b(?:(?:nimmt|nehmen|hat|haben) )?(?:sich )?(?:an der Abstimmung )?nicht (?:mehr )?(?:anwesend|da|vertreten|im Saal|im Raum|präsent)\b|\bnicht (?:an der Abstimmung )?(?:teilgenommen|beteiligt|abgestimmt|teil)\b|\babwesend\b")
#: Die Linke and the BSW from 2024-02-02 on.
_BOTH_GRUPPEN = re.compile(r"\b(?:die |der |den )?beiden? Gruppen\b")
_PLURAL = re.compile(r"(?:\b[Aa]lle[nr]?|übrigen?|anderen?|restlichen?)(?: \w+)? Fraktionen")
#: Words that carry no group and change no meaning.
_FILL = re.compile(
    r"\b(?:das|dies|es|sie|sind|ist|war|waren|wieder(?:um)?|auch|noch|(?:noch )?einmal|erneut|hier|jetzt|nun|also|damit|dann|somit|die|der|den|dem|des|von|vom|seitens|bei|durch|ebenfalls|lediglich|logischerweise|sehr schön|(?:an|be)tragstellende[nr]?|mit großer Mehrheit|sowie|und|"
    r"Fraktion(?:en|s)?|Gruppen?|Stimmen?|Hauses?|Haus|ich|sehe|wir|haben|hat|gab|gibt|kamen|kommen|kam|ja|genau|so|weit|offensichtlich|geschlossen|gesamten?|ganzen?|jeweils|nur|allein|"
    r"Abgeordneten|Mitglieder|im|in|zweiter|dritter|Beratung|Lesung|sich|gleichen?|beiden?|diese[rsnm]?|gut|okay|danke(?: schön)?|Vielen Dank|dementsprechend|entsprechend)\b",
    re.I)
#: A wording whose sides the grammar cannot tell.
_UNKNOWN = re.compile(
    r"Ausnahme|ausgenommen|\bbis auf\b|\bohne die\b|\b[Tt]eile?n?\b|\bteilweise\b|einige[nr]?\b|einzelne[nr]?\b|mehrere[nr]?\b|\bein(?:e[mnrs]?)? (?:Abgeordnete|Kolleg|Mitglied|Gegenstimme|Enthaltung|Stimme)"
    r"|\bhalbe|\bwenige|\bvereinzelt|\bzum Teil|unterschiedlich|uneinheitlich|\bwohl\b|ich glaube|vermutlich|\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|\d+) |\b(?:[Ss]timmen?|[Ee]nthaltung(?:en)?|[Gg]egenstimmen?) (?:aus|in)\b|\b[Aa]us (?:der|den|dem)\b|[Rr]eihen\b|[Mm]ehrheitlich")

#: A question or a request of the chair, told by what it asks for first: "Wer stimmt für den Einspruch gegen …" asks who is
#: in favour. "Dafür" and "dagegen" count with a verb of voting or alone, not in "dafür zu sorgen".
_ASKED = re.compile(
    r"(?P<abstain>\b[Ee]nthält\b|\b[Ee]nthalten\b|[Ee]nthaltung)"
    r"|(?P<no>\bdagegen ?(?:zu )?(?:stimm\w*|gestimmt|ist|sind|sein|war|waren)?(?=\W|$)(?! (?:Widerspruch|Einw))|\bgegen(?= [^?]*\bstimm)|\b(?:stimmt|ist) (?:\w+ )?gegen\b|\b[Ww]er (?:\w+ )?gegen\b|\bnicht (?:\w+ ){0,2}(?:zustimm|dafür\b)|\bstimmt\b[^?]{0,80}\bnicht zu\b|\blehnt\b|\bablehn)"
    r"|(?P<yes>\bdafür ?(?:zu )?(?:stimm\w*|gestimmt|ist|sind|sein|war|waren)?(?=\W|$)(?! (?:zu|Sorge|sorg))|\bhierfür\b|\b[Zz]u(?:ge)?stimm|\bfür (?=[^?]*\bstimm)|\bstimmt (?:\w+ ){0,3}für\b|\bannehmen\b|\b[Ww]er ist für\b|\bfolgen (?:will|wollen|möchte)|\b(?:[Ww]er|[Dd]ie) (?:also |nun |jetzt )?für [^?,]* (?:ist|sind)\b)")
_WHO = re.compile(r"\b(?:[Ww]er|[Jj]emand\w*|[Ii]rgendjemand\w*|[Dd]iejenigen|[Jj]ene|[Aa]lle|[Dd]ie, die|[Dd]ie Kolleg\w+|wenn Sie)\b")
_REQUEST = re.compile(r"\b[Bb]itten?\b|\b[Mm]ög(?:e|en)\b|[Hh]andzeichen|\b(?:er|auf)?[Hh]eb|\baufstehen|aufzustehen|\bsteht?\b|\bHand\b|\bZeichen\b|\b[Ff]rage\b|\bhat (?:das )?jetzt\b")
#: Votes by name or by door, and other uses of the same words.
_OTHER_VOTE = re.compile(r"\bTür|abgestimmt|abgegeben|Stimmkarte|Stimmzettel|\b(?:mit|ein) „?(?:Ja|Nein)\b|Wort\b|\bverlassen\b|\bPlatz (?:zu )?nehmen|Plätze einzunehmen|\bIhre Zustimmung\b")
#: "Enthaltungen?", "Gibt es Gegenstimmen?", "Dagegen stimmt?". "Keine Gegenstimmen?" is an answer and not one of them.
_SHORT = re.compile(
    r"(?:(?:[Uu]nd|[Dd]ann|[Jj]etzt|[Nn]un|[Ss]ehe ich|[Ii]ch sehe|[Gg]ibt es|[Hh]aben wir|[Dd]ie|[Ee]s|weitere|irgendwelche|noch|eine|hier|dazu) )*"
    r"(?:(?P<no>[Gg]egenstimmen?|[Nn]ein-?[Ss]timmen?|[Dd]agegen|[Gg]egenprobe)|(?P<abstain>(?:[Ss]timme?n?)?[Ee]nthaltung(?:en)?|[Ee]nthält sich)|(?P<yes>[Zz]ustimmung|[Dd]afür|[Jj]a-?[Ss]timmen))"
    r"(?: (?:stimmt|stimmen|ist|sind|dazu|dagegen|hierzu))* ?(?:[?:!]|(?<=probe)\.?|(?<=stimmen)\.?|(?<=ungen)\.?)")
_COUNTER_CHECK = re.compile(r"\b(?:mache|machen|kommen|kommt)\b[^.?!:]*\bGegenprobe\b")
_CHAIR = re.compile(r"(?:Vize|Alters)?[Pp]räsident")
#: "Abgelehnt haben die Grünen" says who voted how, and "die haben Sie abgelehnt" what came before; neither is the result.
_OUTCOME = re.compile(
    r"\b(?:(?P<lost>nicht (?:so |mehrheitlich )?(?:angenommen|beschlossen)|(?:hat|findet|fand) keine Mehrheit|(?<!haben Sie )(?:abgelehnt|zurückgewiesen)(?! (?:haben|hat)\b))|(?P<won>(?<!haben Sie )(?:angenommen|beschlossen)))\b")
_MATTER = re.compile(r"[Bb]eschlussempfehlung|[Ee]ntschließungsantr|[Ää]nderungsantr|[Aa]ntr[aä]g|[Gg]esetzentw|[Ss]ammelübersicht|[Üü]berweisung|[Vv]orschlag|[Ee]inspruch|[Ee]inzelplan")
#: The hands decided nothing, or the vote is another kind: what follows is not the result of this one.
_ELSEWHERE = re.compile(r"Hammelsprung|nicht einig|[Uu]neinig|uneins|keine (?:Einigkeit|einstimmige)|sich einig ist|nicht in der Lage|namentliche")
#: The chair has gone on to the next item, whose speaking time is "so beschlossen" too (19/11).
_NEXT_ITEM = re.compile(r"\bAussprache\b|\bMinuten\b|\brufe\b.*\bauf\b|\bDas Wort hat\b|\berteile\b")
#: The chair takes back what it has just said.
_SLIP = re.compile(r"[Ee]ntschuldigung|[Vv]erzeihung|[Pp]ardon|[Kk]orrektur|[Ii]rrtum")

_AS_BEFORE = re.compile(
    r"\b(?:gleiche[nmr]?|dem?selben|derselben|genannten|dieselben) (?:Stimm|Stimmen|Mehrheit|Abstimmungs|Ergebnis)\w*|wie (?:zuvor|vorher|eben|in (?:der )?zweiter Beratung)")
_AWAY = re.compile(r"\b(?:[Bb]ei|[Ii]n) Abwesenheit (?P<who>[^,.]+?)(?= angenommen| abgelehnt| beschlossen| einstimmig|[,.]|$)")
_UNANIMOUS = re.compile(r"(?<!nicht )(?<!nicht ganz )(?<!keine )\b(?:[Ee]instimmig\w*|[Ee]invernehmlich|[Ee]inmütig\w*)\b")
_NONE_OF = re.compile(r"\b(?:[Oo]hne|[Kk]eine) (?P<side>Gegenstimmen?|(?:Stimme?n?)?[Ee]nthaltung(?:en)?)(?: (?:und|oder) (?:ohne |keine )?(?P<other>Gegenstimmen?|(?:Stimme?n?)?[Ee]nthaltung(?:en)?))?")

#: Words on who voted how. An answer that holds them, and in which the grammar finds no group and no "niemand", refuses the vote.
_TELLING = re.compile(r"\bdagegen|\bdafür(?! (?:zu|sorg|dank|dass))|nthält|nthalt|egenstimm|ein-?stimmen\b|zugestimmt|\b[Zz]ustimmung")
#: A group that is meant and not named: "die Antragsteller".
_MOVER = re.compile(r"[Aa]ntragsteller\w*|[Ee]inbringer\w*|[Ii]nitiator\w*|(?:(?:an|be)trag|ein)(?:stell|bring)ende[nr]?(?! (?:Fraktion(?:en)?,? )?(?:der |des |von |die )?(?:Fraktion |Gruppe )?(?:%s))" % re.sub(r"\?P<g\d>", "?:", _GROUP.pattern))

#: The thing voted on, where it stands between the groups and the result.
_MOTION = re.compile(
    r"\b(?:(?:ist|sind|wird|wurde) )?(?:(?:damit|somit|so|auch|dann|also|ebenfalls) )*(?:(?:der|die|das|diese[rs]?) )?(?:(?:soeben|eben) genannte \w+ )?"
    r"(?:Beschlussempfehlung|(?:Entschließungs|Änderungs|Geschäftsordnungs)?[Aa]ntrag|Gesetzentwurf|Sammelübersicht|(?:Überweisungs|Wahl)?[Vv]orschlag|Einzelplan|Artikel|Buchstabe)\b")

#: What a stretch of a sentence says of the groups after it, up to the next of these words.
_SIDE = re.compile(
    r"(?P<carried>\b[Mm]it (?:den |der |allen |sämtlichen )?(?:Stimmen|Stimme|Mehrheit)\b|\b[Dd]urch die Stimmen\b)"
    r"|(?P<yes>\b(?:(?:[Bb]ei|[Uu]nter|[Mm]it) )?(?:der )?Zustimmung\b|\b[Zz]ugestimmt(?: haben| hat)?\b|\b[Dd]afür ?(?:gestimmt )?(?:haben|hat|waren|war|stimmten|stimmen|stimmt)\b(?: gestimmt)?|\b[Dd]afür stimmten?\b|\b[Dd]afürgestimmt(?: haben| hat)?\b|\b(?:[Bb]ei |[Mm]it )?(?:den |der )?Ja-?[Ss]timmen?\b|\b[Ff]ür (?:den|die|das|diese\w*) [^,.]{3,60}? (?:haben|hat) (?:gestimmt )?|\b[Dd]afür\b)"
    r"|(?P<no>\b[Gg]egen (?:den|die|das|diese\w*) [^,.]{3,60}? (?:haben|hat) gestimmt\b|\b[Dd]agegen ?(?:gestimmt )?(?:haben|hat|waren|war|stimmten|stimmen|stimmt)\b(?: gestimmt)?|\b[Dd]agegengestimmt(?: haben| hat)?\b|\b(?:[Bb]ei |[Mm]it |[Gg]egen )?(?:den |die |der )?(?:Gegenstimmen?|Neinstimmen|Ablehnung)\b(?: kamen| gab es| kommen)?|\b[Aa]bgelehnt (?:haben|hat)\b|\b[Dd]agegen\b)"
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
        elif element.tag == "p" and element.get("klasse") == protocol_text.KLASSE_NAME:  # 20/4: the opening of a sitting
            chair = bool(_CHAIR.match("".join(element.itertext()).strip()))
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
    if _MOVER.search(words):
        raise _Unknown(words)
    words = _SINGLE.sub(" ", words)
    left = _GROUP.sub(take, words)
    for label, pattern in (("gruppen", _BOTH_GRUPPEN), ("coalition", _COALITION), ("opposition", _OPPOSITION), ("rest", _REST), ("all", _ALL)):
        left = left.strip()
        found = [match[0] for match in pattern.finditer(left) if match[0]]
        left = pattern.sub(" ", left)
        if found:
            many.add(label + (ONLY_FRAKTIONEN if "Gruppe" not in words and (label in ("all", "rest") and _PLURAL.search(words) or "Oppositionsfraktionen" in found[0]) else ""))
    nobody = bool(_NOBODY.search(left))
    if not named and not many:
        if _UNKNOWN.search(left) or not nobody and _TELLING.search(words):
            raise _Unknown(words)
        return (named, many) if nobody else None
    if nobody or _UNKNOWN.search(words) or re.search(r"\w", _FILL.sub(" ", left)):
        raise _Unknown(words)
    return named, many


def _guarded(text: str) -> str:
    """The text with the full stops that end no sentence replaced, at the same length."""
    guarded = re.sub(r"\b(Dr|Nr|Abs|Art|h|c|bzw|Prof|St|ca|z|B|d)\.", lambda m: m[1] + "\u2024", text)
    guarded = re.sub(r"(?<=diejenigen) – [^–.?!\n]{1,60} –", lambda m: "_" * len(m[0]), guarded)  # "– Sie wissen es –" (18/106)
    return re.sub(r"(?<![/\d])(\d{1,2})\.(?= \w)", lambda m: m[1] + "\u2024", guarded)


def _pieces(text: str, boundary: re.Pattern[str]) -> Iterator[tuple[int, int]]:
    """Where each piece between two boundaries starts and ends, without blanks and dashes around it."""
    at = 0
    for start, stop in [*((match.start(), match.end()) for match in boundary.finditer(text)), (len(text), len(text))]:
        piece = text[at:start]
        if piece.strip(" –."):
            yield at + len(piece) - len(piece.lstrip(" –")), at + len(piece.rstrip(" –"))
        at = stop


_SENTENCE_END = re.compile(r"(?<=[.?!])\s+|\n|\s–\s–")
_CLAUSE_END = re.compile(r"(?<=[.?!:])\s+|(?<=\d)(?=Wer\b)|(?<=[?!])(?=[-–])|\n|\s–\s|(?<=,) (?=(?:und )?wer\b)| (?=und wer\b)")


def _sentences(text: str) -> list[tuple[int, str]]:
    return [(start, text[start:stop]) for start, stop in _pieces(_guarded(text), _SENTENCE_END)]


def _questions(text: str) -> list[tuple[int, int, str]]:
    """Where the chair asks for a side, and for which one."""
    found = []
    for start, stop in _pieces(_guarded(text), _CLAUSE_END):
        clause = text[start:stop]
        if (short := _SHORT.fullmatch(clause)) or _COUNTER_CHECK.search(clause):
            found.append((start, stop, short.lastgroup if short else "no"))
        elif (who := _WHO.search(clause)) and not _OTHER_VOTE.search(clause):
            asked = _ASKED.search(clause)
            # "Wer stimmt diesem Antrag zu?", and "Wer dies möchte, den bitte ich um das Handzeichen" (18/46)
            plain = re.search(r"\b[Ww]er (?:\w+ )?stimmt\b", clause) or re.search(r"\b[Ww]er\b.*\bHandzeichen\b", clause)
            if (asked or plain) and (clause[-1:] in "?:" and who[0].lower() not in ("alle", "die, die") or _REQUEST.search(clause) or plain and plain.end() < 30):
                found.append((start, stop, asked.lastgroup if asked else "yes"))
    return found


#: "Die AfD hat dagegengestimmt, alle anderen dafür": the verb after the group, put before it.
_AFTER = re.compile(
    r"(?:^|(?<=[,;:] )|(?<=und ))(?P<who>(?:(?!zugestimmt|gestimmt|enthalten|Enthaltung|gegen die Stimmen|Gegenstimme|mit den Stimmen|abgelehnt haben)[^;:.?!])+?) "
    r"(?:(?:(?P<one>hat|ist|war|stimmt|stimmte)|haben|sind|waren|stimmen|stimmten) )?(?:also |auch |alle |ebenfalls |geschlossen )?"
    r"(?P<how>dagegengestimmt|dagegen gestimmt|dagegen|zugestimmt|dafürgestimmt|dafür gestimmt|dafür|sich (?:der Stimme )?enthalten|enthält sich|enthalten sich)(?=\s*(?:[,;.!?]|und |$))")
_HOW = {"dag": "dagegengestimmt haben", "zug": "zugestimmt haben", "daf": "zugestimmt haben", "sic": "enthalten haben sich", "ent": "enthalten haben sich"}


def _verb_first(sentence: str) -> str:
    """Each clause with its verb before its groups. A clause whose groups are not clear stays as it is."""
    def turned(match: re.Match[str]) -> str:
        who = match["who"]
        lead, comma, last = who.rpartition(", ")
        if comma and sentence[:match.start()].endswith("und "):  # "Dagegen haben gestimmt AfD und Linke, die anderen dafür" (20/106)
            if ", " in lead:
                raise _Unknown(sentence)
            return f"{lead}; {_HOW[match['how'][:3]]} {last};"
        if comma and (match["one"] or match["how"].startswith("enthält")):  # "dagegen haben gestimmt CDU/CSU und AfD, die Linke hat sich enthalten": one subject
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


def _worded(sentence: str, asked: str | None = None) -> _Sides:
    """The sides a sentence words itself: "mit den Stimmen …" (``carried``), "gegen die Stimmen …" (``opposed``),
    "dagegengestimmt hat …" (``no``). Groups before the first of these words answer the question ``asked``."""
    sides: _Sides = {}
    for none in _NONE_OF.finditer(sentence):
        for words in filter(None, (none["side"], none["other"])):
            _add(sides, "no" if words.startswith("Gegen") else "abstain", (set(), set()))
    sentence = _verb_first(_NONE_OF.sub(" ", sentence))
    marks = list(_SIDE.finditer(sentence))
    if asked and marks:
        _add(sides, asked, _groups(sentence[:marks[0].start()]))
    for n, mark in enumerate(marks):
        region = sentence[mark.end():marks[n + 1].start() if n + 1 < len(marks) else len(sentence)]
        region = _MOTION.split(_OUTCOME.sub("\0", region).split("\0")[0])[0]
        if not _GROUP.search(region):
            region = re.split(r"\b(?:in (?:der )?(?:zweiter|dritter)|so|damit)\b|[;:]", region)[0]
        _add(sides, mark.lastgroup or "", _groups(region))
    return sides


def _without_absent(sentence: str, sides: _Sides) -> str:
    """The sentence without its clause on who was not there; the groups of that clause go to ``absent``."""
    if away := _AWAY.search(sentence):
        _add(sides, "absent", _groups(away["who"]))
        sentence = _AWAY.sub(" ", sentence)
    if not (gone := _ABSENT.search(sentence)):
        return sentence
    before, after = sentence[:gone.start()], sentence[gone.end():]
    start = max((match.end() for match in re.finditer(r"[;,]|\bwobei\b", before)), default=0)
    if gone[0].startswith(("sind", "haben", "nehmen")) and ";" not in before and len(_GROUP.findall(before[start:])) == 1:
        start = 0  # "Die Linke, das BSW sind nicht da"
    who = before[start:] if _GROUP.search(before[start:]) else after if _GROUP.search(after) else ""
    if not who:
        return sentence
    _add(sides, "absent", _groups(re.sub(r"\b(?:wobei|aber|allerdings|wieder|heute|leider)\b", " ", who)))
    return before[:start].rstrip(" ,;") if who is not after else before


def _result(sentence: str, matter: str) -> str | None:
    """The result a sentence gives on ``matter``, the words of the question; None where it gives none."""
    found = [(match.lastgroup, [noun[0].lower() for noun in _MATTER.finditer(sentence[:match.start()])][-1:]) for match in _OUTCOME.finditer(sentence)]
    voted = [noun[0].lower() for noun in _MATTER.finditer(matter)][:1]
    if len({result for result, _noun in found}) > 1:  # "der Antrag abgelehnt bzw. die Beschlussempfehlung angenommen" (18/143)
        found = [(result, noun) for result, noun in found if noun and noun == voted]
        if len({result for result, _noun in found}) != 1:
            raise _Unknown(sentence)
    elif found and found[0][0] == "lost" and voted == ["beschlussempfehlung"] and found[0][1] and found[0][1] != voted and "eschlussempfehlung" not in sentence:
        raise _Unknown(sentence)  # the motion fell because its Beschlussempfehlung was accepted (19/58)
    return {"won": "angenommen", "lost": "abgelehnt"}[found[0][0] or ""] if found else None


def _result_or_none(sentence: str, matter: str) -> str | None:
    try:
        return _result(sentence, matter)
    except _Unknown:
        return None


def read_votes(text: str, present: dict[str, int] | Iterable[str], government: Iterable[str]) -> list[Vote]:
    """The votes by show of hands in a stretch of the chair's words, in order. ``present`` names the groups of the
    chamber on the day, with their seats where a reading is to be checked against its outcome."""
    text = text.replace(",\n", ", ")  # a list that goes on in the next paragraph (20/182)
    chamber, ruling = frozenset(present), frozenset(government)
    seats = present if isinstance(present, dict) else None
    questions = _questions(text)
    first = []  # the question that opens each vote
    for n, (start, _stop, side) in enumerate(questions):
        if side != "yes":
            continue
        opening = n
        if n and questions[n - 1][2] == "no" and not _OUTCOME.search(text, questions[n - 1][1], start) and (
                not first or _OUTCOME.search(text, questions[first[-1]][1], questions[n - 1][0])):
            opening = n - 1  # the side against asked for first (20/203)
        first.append(opening)
    votes: list[Vote] = []
    for opening, following in zip(first, [*first[1:], len(questions)]):
        start, end = questions[opening][0], questions[following][0] if following < len(questions) else len(text)
        asked = [(begin - start, stop - start, side) for begin, stop, side in questions[opening:following]]
        votes.append(_read_vote(text[start:end], asked, chamber, ruling, seats, votes[-1] if votes else None))
    return votes


def _read_vote(words: str, asked: list[tuple[int, int, str]], chamber: frozenset[str], ruling: frozenset[str], seats: dict[str, int] | None,
               before: Vote | None) -> Vote:
    vote = Vote()
    answers: _Sides = {}
    worded: _Sides = {}
    matter = " ".join(words[start:stop] for start, stop, side in asked if side == "yes")
    sentences = [(stop + at, side, sentence) for n, (_start, stop, side) in enumerate(asked)
                 for at, sentence in _sentences(words[stop:asked[n + 1][0] if n + 1 < len(asked) else len(words)])]
    end = len(words)
    for n, (at, _side, sentence) in enumerate(sentences):
        if _ELSEWHERE.search(sentence) or _NEXT_ITEM.search(sentence) and not _OUTCOME.search(sentence):
            if _ELSEWHERE.search(sentence) and not any(_OUTCOME.search(said) for _at, _side, said in sentences[:n]):
                return Vote(unread=True, words=words[:at].strip())
            sentences, end = sentences[:n], at
            break
    try:
        for at, side, sentence in sentences:
            if len(sentence) > 3000:  # the longest in the Protokolle has under 1,400 characters, and the patterns are quadratic
                raise _Unknown(sentence)
            result = _result(sentence, matter)
            if (result or vote.outcome) and _SLIP.search(sentence):
                raise _Unknown(sentence)
            if result and vote.outcome is None:
                vote.outcome = result
                if _AS_BEFORE.search(sentence) and not answers and before is not None and before.outcome == vote.outcome and not before.unread:
                    vote.yes, vote.no, vote.abstain = before.yes, before.no, before.abstain
                sentence = _without_absent(sentence, worded)
                if _UNANIMOUS.search(sentence):
                    worded.update(yes=(set(), {"all"}), no=(set(), set()))
                    _add(worded, "abstain", _worded(_UNANIMOUS.sub(" ", sentence)).get("abstain"))
                else:
                    for name, found in _worded(sentence).items():
                        _add(worded, name, found)
            elif vote.outcome is not None:
                present = _without_absent(sentence, worded)
                more = _worded(present) if _SIDE.search(_verb_first(present)) and len(present) < 400 and not re.search(
                    r"empfiehlt|Drucksache|rufe|kommen (?:wir|nun|jetzt)|Wir kommen|Wort|Anlage", present) else {}
                if not more and present == sentence:
                    end = at
                    break
                for name, found in more.items():
                    _add(worded, name, found)
            else:
                sentence = _without_absent(sentence, answers)
                if side == "yes" and _UNANIMOUS.search(sentence):
                    if "yes" not in answers:  # groups named before it stay the chair's count (20/160)
                        _add(answers, "yes", (set(), {"all"}))
                    _add(answers, "no", (set(), set()))
                    _add(answers, "abstain", _worded(_UNANIMOUS.sub(" ", sentence)).get("abstain"))
                elif _NOBODY.search(sentence) and not any(named.search(sentence) for named in (_GROUP, _COALITION, _OPPOSITION, _REST, _ALL)):
                    about = [name for name, said in (("abstain", "nthalt"), ("no", "[Dd]agegen|egenstimm")) if re.search(said, sentence)]
                    for name in about or [side]:
                        _add(answers, name, (set(), set()))
                elif _SIDE.search(_verb_first(sentence)) and (said := _worded(sentence, side)):
                    for name, found in said.items():
                        _add(answers, name, found)
                elif found := _groups(sentence):
                    _add(answers, side, found)
    except _Unknown:
        told = next((sentence for _at, _side, sentence in sentences if _OUTCOME.search(sentence)), "")  # a later one is on the next matter
        return Vote(vote.outcome or _result_or_none(told, matter), unread=True, words=words)
    vote.words = words[:end].strip()
    for one, other in ((answers, worded), (worded, answers)):
        if "absent" in one:
            _add(other, "absent", one["absent"])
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
    if not ruling and any({"coalition", "opposition", "opposition" + ONLY_FRAKTIONEN} & many for _named, many in sides.values()):
        return None
    if "BSW" not in chamber and any("gruppen" in many for _named, many in sides.values()):
        return None
    sure = {side: {*named, *(ruling if "coalition" in many else ()), *(GRUPPEN if "gruppen" in many else ())} for side, (named, many) in sides.items()}
    fraktionen = chamber - GRUPPEN if "BSW" in chamber else chamber
    for label, whole in (("opposition", chamber - ruling), ("opposition" + ONLY_FRAKTIONEN, fraktionen - ruling), ("all but", chamber), ("rest", chamber), ("rest" + ONLY_FRAKTIONEN, fraktionen),
                         ("all", chamber), ("all" + ONLY_FRAKTIONEN, fraktionen)):
        for side, (_named, many) in sides.items():
            if label == "all but":
                left_out = {name.removeprefix("all but ") for name in many if name.startswith("all but ")}
                only = {name.removesuffix(ONLY_FRAKTIONEN) for name in left_out}
                whole = ((fraktionen if only != left_out else chamber) - only) if left_out else frozenset()
            elif label not in many:
                continue
            others = set().union(*(groups for other, groups in sure.items() if other != side))
            if label.startswith("rest") and not others:
                return None  # the rest of whom, the chair left open (19/128)
            sure[side] |= whole - others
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
    """No group on two sides, somebody on the side that won, and a side that won that can have been the larger one."""
    sides = [side or frozenset() for side in (vote.yes, vote.no, vote.abstain, vote.absent)]
    if sum(map(len, sides)) != len(frozenset().union(*sides)):
        return False
    if vote.outcome is None:
        return True
    won, lost = (vote.yes, vote.no) if vote.outcome == "angenommen" else (vote.no, vote.yes)
    if won == frozenset():
        return False
    if seats is None or not (won or lost):
        return True
    unplaced = chamber - frozenset().union(*sides)
    return sum(seats[group] for group in (won or frozenset()) | unplaced) > sum(seats[group] for group in lost or ())
