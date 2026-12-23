"""datenschutz.html (ADR 0003 D4): what a visit to the site processes."""
from __future__ import annotations

from urllib.parse import urlsplit

from .. import shell
from ..common import Operator, operator_address, operator_link, operator_value
from ..components.lists import Bullets, prose, section
from ..markup import Html, Template, join

# The sessionStorage keys the pages' scripts write, each on a click only, with what
# it holds (ADR 0003 question 8: one session, DSK Orientierungshilfe Rn. 80). tests/test_demo_site.py checks this against the scripts.
STORAGE_KEYS = (
    ("open-parlament-theme", "ob Sie das helle oder das dunkle Design gewählt haben, sobald Sie den Schalter „Dunkel“/„Hell“ betätigen"),
    ("open-parlament-ai-summaries-v1", "ob die KI-Zusammenfassungen ein- oder ausgeklappt sind, sobald Sie den Schalter dafür betätigen"),
)
# Hosts the pages load anything from (scripts, styles, fonts, images): none.
LOADED_HOSTS: tuple[str, ...] = ()

_CONTROLLER = Template("address email", "{address}<br>E-Mail: {email}")
_HOST = Template(
    "provider address",
    "Die Website liegt bei {provider}, {address}. Wenn Sie eine Seite aufrufen, erhält dessen Server "
    "technisch bedingt Ihre IP-Adresse, den Zeitpunkt, die aufgerufene Adresse und die Angaben, die Ihr "
    "Browser mitsendet.",
)
_HOST_LOGS = Template(
    "retention privacy",
    "Wie lange der Hoster darüber hinaus eigene Server-Logs speichert: {retention}. "
    "Datenschutzhinweise des Hosters: {privacy}.",
)
_DOWNLOADS = Template(
    "host",
    " Die Datendownloads der Seite „Daten“ liegen auf {host}; erst wenn Sie eine "
    "Datei herunterladen, ruft Ihr Browser diesen Server auf.",
)
_STORED = Template("key meaning", "<code>{key}</code>: {meaning}.")
_CONTACT = Template(
    "email",
    "Wenn Sie per E-Mail schreiben ({email}), werden Ihre "
    "Adresse und Ihre Nachricht verarbeitet, um Ihr Anliegen zu beantworten. Das Postfach liegt bei unserem "
    "Hoster Uberspace. Fehlermeldungen über GitHub "
    "Issues sind öffentlich; für sie gelten die Datenschutzbestimmungen von GitHub.",
)
_RIGHTS = Template(
    "authority",
    "Sie haben das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), "
    "Einschränkung der Verarbeitung (Art. 18), Datenübertragbarkeit (Art. 20) und Widerspruch (Art. 21). "
    "Sie können sich bei einer Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO), etwa bei "
    "{authority}.",
)
_AUTHORITY = Template("name url", "{name} ({url})")


def page(operator: Operator, *, data_base_url: str | None = None) -> Html:
    """``data_base_url`` is where the build's downloads lie, None when it offers none."""
    return shell.page(
        title="open-parlament · Datenschutz",
        heading="Datenschutz",
        body=join((prose(["Welche Daten beim Besuch dieser Website verarbeitet werden."]), *_sections(operator, _download_host(data_base_url)))),
        active="datenschutz",
    )


def _download_host(data_base_url: str | None) -> str | None:
    """The server a download leaves the site for. Absolute and protocol-relative
    ("//host/") bases leave it; a site path has no host, and None means the build
    offers no downloads. resolve_data_base_url refused unparseable hosts."""
    try:
        return urlsplit(data_base_url).hostname if data_base_url else None
    except ValueError:
        return None


def _authority(operator: Operator) -> str | Html:
    """The supervisory authority as one link when both values are given,
    otherwise each value or its placeholder."""
    name = (operator or {}).get("supervisory_authority.name")
    if name and (operator or {}).get("supervisory_authority.url"):
        return operator_link(operator, "supervisory_authority.url", label=name)
    return _AUTHORITY.render(
        name=operator_value(operator, "supervisory_authority.name"), url=operator_link(operator, "supervisory_authority.url"))


def _sections(operator: Operator, download_host: str | None) -> tuple[Html, ...]:
    email = operator_link(operator, "email", mailto=True)
    return (
        section("Verantwortlicher", prose([_CONTROLLER.render(address=operator_address(operator), email=email)])),
        # What the access log holds and for how long is how Uberspace works (decided
        # 2026-12-19, TODOS "Site hosting plan"); another host needs another text here.
        # What is kept of it: scripts/visit_totals.py.
        section("Hosting und Server-Logs", prose([
            _HOST.render(provider=operator_value(operator, "hosting.provider"), address=operator_value(operator, "hosting.address")),
            "Aus diesen Angaben entsteht ein Zugriffsprotokoll. Es enthält nur eine gekürzte IP-Adresse: von einer "
            "IPv4-Adresse die ersten beiden ihrer vier Zahlen, von einer IPv6-Adresse die ersten 32 ihrer 128 Bit. "
            "Das Protokoll wird nach sieben Tagen gelöscht.",
            "Aus dem Zugriffsprotokoll bilden wir Tagessummen: wie oft jede Seite aufgerufen wurde, welche Adressen es nicht gab "
            "und wie viele Aufrufe von erkennbaren Programmen wie Suchmaschinen kamen. Die Tagessummen bewahren wir "
            "dauerhaft auf; sie enthalten weder die IP-Adressen der Besucher noch Browserangaben. Eine Adresse, die es nicht gab, "
            "kann darin so, wie sie eingegeben wurde, stehen bleiben, wenn sie wie eine Seite dieser Website aufgebaut ist.",
            "Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO. Das berechtigte Interesse ist, die Website sicher und "
            "fehlerfrei zu betreiben und zu wissen, welche Seiten gelesen werden.",
            _HOST_LOGS.render(retention=operator_value(operator, "hosting.log_retention"), privacy=operator_link(operator, "hosting.privacy_url")),
        ])),
        section("Keine Cookies, kein Tracking, keine fremden Inhalte", prose([
            "Die Seiten dieser Website setzen keine Cookies und enthalten keine Analyse- oder Tracking-Werkzeuge. Seiten, "
            "Skripte, Stile und Bilder kommen vom selben Server; Schriften, Skripte oder andere Inhalte von "
            "fremden Servern werden nicht geladen." + (_DOWNLOADS.render(host=download_host) if download_host else ""),
        ])),
        section("Speicherung in Ihrem Browser", prose([
            "Diese Einstellungen speichert die Website im Sitzungsspeicher Ihres Browsers (sessionStorage), "
            "jeweils erst, wenn Sie den zugehörigen Schalter betätigen:",
            Bullets([_STORED.render(key=key, meaning=meaning) for key, meaning in STORAGE_KEYS]),
            "Die Werte bleiben in Ihrem Browser, werden nicht übertragen und gelten nur in dem Tab, in dem Sie "
            "den Schalter betätigt haben, oder in einer Kopie dieses Tabs, jeweils solange der Tab geöffnet ist; stellt Ihr Browser geschlossene Tabs oder die "
            "letzte Sitzung wieder her, stellt er sie mit wieder her. Rechtsgrundlage ist §\u00a025 Abs. 2 Nr. 2 TDDDG: Die Speicherung ist "
            "unbedingt erforderlich, um die von Ihnen gewählte Einstellung bereitzustellen.",
        ])),
        section("Links auf andere Websites", prose([
            "Die Seiten verlinken auf andere Websites, etwa bundestag.de, dip.bundestag.de, "
            "abgeordnetenwatch.de und gesetze-im-internet.de. Erst wenn Sie einen solchen Link anklicken, ruft "
            "Ihr Browser die andere Website auf; dort gelten deren Datenschutzbestimmungen.",
        ])),
        section("Kontakt", prose([_CONTACT.render(email=email)])),
        section("Personen in den Daten", prose([
            "Website und Datendownloads enthalten Namen, Abstimmungsverhalten und Reden von Mitgliedern des "
            "Bundestages sowie Angaben wie Geburtsjahr, Beruf und Wahlkreis. Sie stammen aus öffentlichen "
            "Quellen: den Plenarprotokollen und dem DIP des Deutschen Bundestages, den Ergebnissen namentlicher "
            "Abstimmungen auf bundestag.de, den MdB-Stammdaten des Bundestages sowie Wahlkreis, Bundesland, "
            "Geburtsjahr, Beruf und Geschlecht von "
            "abgeordnetenwatch.de. Zweck ist, die Arbeit des Bundestages "
            "nachvollziehbar zu machen.",
            "Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO. Das berechtigte Interesse ist, das öffentliche "
            "Handeln der Abgeordneten aus dem amtlichen Protokoll nachvollziehbar und überprüfbar zu machen. "
            "Soweit Abstimmungen, Fraktionszugehörigkeit und Reden politische Meinungen erkennen lassen, gilt "
            "zusätzlich Art. 9 Abs. 2 lit. e DSGVO: Die Abgeordneten haben sie im Plenum offensichtlich öffentlich "
            "gemacht. Die Reden geben den Wortlaut des amtlichen Protokolls wieder; Personen, die darin genannt "
            "werden, erscheinen so, wie das Protokoll sie nennt. Für diese Veröffentlichung des amtlichen "
            "Protokolls stützen wir uns außerdem auf Art. 85 DSGVO in Verbindung mit §\u00a023 MStV.",
            "Empfänger sind alle, die die Website oder die Datendownloads abrufen. Die Datenstände werden "
            "auf GitHub und, für geprüfte Versionen, bei Zenodo veröffentlicht und als versioniertes Archiv "
            "dauerhaft aufbewahrt, damit Zitate nachprüfbar bleiben. Eine veröffentlichte Version wird nicht "
            "nachträglich geändert; eine Berichtigung erscheint in der nächsten Version. Einen Widerspruch nach "
            "Art. 21 DSGVO prüfen wir; gibt er Anlass zu einer Änderung, erscheint sie in der nächsten Version.",
            "Geben wir einem Lösch- oder Widerspruchsverlangen statt, entfernen wir den Text der betroffenen Rede "
            "oder des betroffenen Beitrags ab der nächsten Version aus dem veröffentlichten Datensatz und von den "
            "Seiten dieser Website; Redner, Seite und Umfang bleiben stehen, damit Zählungen nachprüfbar bleiben. "
            "Veröffentlichte Versionen bleiben unverändert. Das Plenarprotokoll des Deutschen Bundestages selbst "
            "bleibt bei der Quelle öffentlich.",
        ])),
        section("Ihre Rechte", prose([_RIGHTS.render(authority=_authority(operator))])),
    )
