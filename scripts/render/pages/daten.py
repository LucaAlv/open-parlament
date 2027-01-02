"""database.html, "Daten": where a reader finds out what the dataset covers,
downloads it, cites it and sees what can be asked of it. Everything comes from
the manifest of one export and from the releases published so far."""
from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import urlsplit

import build_revision
import data_manifest
import data_recipes
import publication_state
import release_changes
from derive import V1_FIRST_WAHLPERIODE
from published_releases import PublishedRelease
from render_html import format_count, format_date, format_int
from sitting_coverage import EXCLUSION_REASONS

from .. import shell
from ..common import bill_slug, slugify_document_number
from ..components import releases as parts
from ..components.lists import Bullets, fact_list, folded_group, lead, official_title, prose, section
from ..components.provenance import gap
from ..components.tables import Column, data_table
from ..markup import Html, MarkupError, Template, attrs, href, join

#: How many corrected values of one release the page lists itself.
CORRECTIONS_SHOWN = 10
LICENCE_LAYERS = "sources.html#lizenz"

_LINK = Template("target text", '<a href="{target}">{text}</a>')
#: A link that is all its line holds, so it is a target of full height.
_ALONE = Template("target text", '<a class="alone" href="{target}">{text}</a>')
_NOTE = Template("text", '<p class="note">{text}</p>')
#: Where a column name may break on paper, where no table scrolls.
_BREAK = Template("mark", "{mark}<wbr>").render(mark="_")
_RESULT_FILE = Template("target", '<p><a class="ctl" href="{target}">Ergebnis als CSV</a></p>')
_TEXT = Template("text", "<p>{text}</p>")
#: The mark by which the publication check finds a failed export.
_FAILED = Template("state body", "<div {state}>{body}</div>")


def link(target: str, text: str | Html) -> Html:
    return _LINK.render(target=href(target), text=text)


# ---------------------------------------------------------------------------
# The releases
# ---------------------------------------------------------------------------

_EXPLAINED = (
    "Der laufende Stand enthält neuere Sitzungen und Korrekturen. Der stabile Stand ist zusätzlich von Hand geprüft "
    "und bleibt bis zur nächsten Prüfung derselbe, damit sich eine zitierte Zahl nachprüfen lässt."
)
#: While both are one version, neither is ahead of the other.
_EXPLAINED_SAME = (
    "Kommen neue Sitzungen oder Korrekturen dazu, geht der laufende Stand voraus. Der stabile Stand bleibt bis zur nächsten Prüfung von Hand "
    "derselbe, damit sich eine zitierte Zahl nachprüfen lässt."
)
_STABLE_MEANS = "Ein stabiler Stand ist ein laufender Stand, den zusätzlich ein Mensch von Hand geprüft hat."


def _sentence(item: PublishedRelease, kind: str, same: bool) -> str:
    if kind == "stable":
        return f"Von Hand geprüft am {format_date(item.reviewed)}. Für Zitate der richtige Stand."
    checked = "Hat alle automatischen Prüfungen bestanden. Diese Website zeigt immer den laufenden Stand."
    return f"{checked} Zurzeit ist er zugleich der stabile." if same else checked


def _release(item: PublishedRelease, kind: str, *, same: bool) -> Html:
    files = [
        (entry["kind"], entry["bytes"], parts.File(entry["name"], _file(item, entry["name"]), data_manifest.format_size_de(entry["bytes"])))
        for entry in item.manifest["files"]]
    tables = [(size, file) for of, size, file in files if of in ("table_csv", "recipe_csv")]
    return parts.release(parts.Release(
        kind=kind, version=item.version, sentence=_sentence(item, kind, same),
        database=next(file for of, _, file in files if of == "sqlite"),
        checksum=next(entry["sha256"] for entry in item.manifest["files"] if entry["kind"] == "sqlite"),
        checksums=parts.File("SHA256SUMS", _file(item, "SHA256SUMS")),
        tables=[file for _, file in tables], tables_size=data_manifest.format_size_de(sum(size for size, _ in tables)),
    ))


def _file(item: PublishedRelease, name: str) -> Any:
    return href(data_manifest.release_file_href(item.base_url, name))


def _stable(releases: Sequence[PublishedRelease]) -> PublishedRelease | None:
    return next((item for item in releases if item.reviewed), None)


def _releases(manifest: Mapping[str, Any], releases: Sequence[PublishedRelease]) -> Html:
    if not releases:
        tables = sum(entry["kind"] == "table_csv" for entry in manifest["files"])
        origin = ("Diese Seite kommt aus einem lokalen Build, nicht aus einer Datenveröffentlichung." if manifest["tag"] == "local" else
                  f"Diese Seite beschreibt Release {manifest['tag']}, aber dieser Build kennt keine Adresse für seine Dateien.")
        return join((
            gap("Keine Dateien zum Herunterladen",
                f"{origin} Zu jeder Veröffentlichung gehören eine SQLite-Datei mit "
                f"allen Tabellen, {format_count(tables, 'CSV-Tabelle', 'CSV-Tabellen')} und DATA.md, das jede Tabelle und Spalte beschreibt."),
            prose(["Veröffentlicht wird in zwei Arten. Ein laufender Stand (main) erscheint erst, wenn er alle automatischen Prüfungen bestanden hat. "
                   "Ein stabiler Stand (stable) ist ein laufender Stand, den zusätzlich ein Mensch von Hand geprüft hat. Beide bleiben unverändert abrufbar."]),
        ))
    main, stable = releases[0], _stable(releases)
    if stable is None:
        return parts.releases((_release(main, "main", same=False), gap("Noch kein stabiler Stand", f"{_STABLE_MEANS} Veröffentlicht ist noch keiner.")))
    same = stable is main
    return join((
        parts.releases((_release(stable, "stable", same=same), _release(main, "main", same=same))),
        prose([_EXPLAINED_SAME if same else _EXPLAINED]),
    ))


def _citation(manifest: Mapping[str, Any], releases: Sequence[PublishedRelease]) -> Html:
    if not releases:
        missing = "Dieser Build gehört zu keiner." if manifest["tag"] == "local" else f"Für Release {manifest['tag']} kennt dieser Build keine Adresse."
        return section("Zitieren", [
            f"Zitiert wird eine Datenveröffentlichung, mit ihrer Version und ihrer Adresse. {missing}"], anchor="zitieren")
    cited = _stable(releases) or releases[0]
    note = ("Für eine einzelne Abstimmung oder Sitzung die Nummer des Plenarprotokolls davorsetzen, etwa „Plenarprotokoll 21/84“."
            + (" Ist eine Sitzung noch nicht im stabilen Stand, den laufenden Stand mit seinem Datum zitieren." if cited is not releases[0] else "")
            + " Jeder veröffentlichte Stand bleibt abrufbar.")
    return section(
        "Zitieren", [], blocks=(parts.citation(f"{data_manifest.citation(cited.manifest)}, {cited.page}"), _NOTE.render(text=note)), anchor="zitieren")


def _correction(entry: Mapping[str, Any]) -> str:
    old, new = release_changes.correction_values(entry["old"], entry["new"])
    return f"{entry['table']}.{entry['column']}, {entry['key']}: alter Wert {old}, neuer Wert {new}. {entry['reason']}"


def _change(item: PublishedRelease) -> parts.Change:
    corrections = item.changes["corrections"]
    moved = [_correction(entry) for entry in corrections[:CORRECTIONS_SHOWN]]
    if len(corrections) > CORRECTIONS_SHOWN:
        moved.append(f"{format_count(len(corrections) - CORRECTIONS_SHOWN, 'weitere Korrektur', 'weitere Korrekturen')} in CHANGES.md")
    return parts.Change(
        date=item.changes["released"], kind="stable" if item.reviewed else "main", version=item.version,
        summary=item.changes["summary"], target=href(item.page if item.page != item.base_url else f"{item.base_url}CHANGES.md"), moved=moved)


def _changes(releases: Sequence[PublishedRelease]) -> Html:
    text = "Was jede Veröffentlichung geändert hat. Eine Korrektur nennt den alten und den neuen Wert."
    return section("Änderungen", [text if releases else "Hier steht, was jede Datenveröffentlichung geändert hat. Dieser Build enthält keine solche Liste."],
                   blocks=[parts.changes(_change(item) for item in releases)] if releases else (), anchor="aenderungen")


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------


def _coverage_by_year(manifest: Mapping[str, Any]) -> Html:
    coverage = manifest["coverage"]
    held = {row["year"]: row["sittings"] for row in coverage["withheld"]["by_year"]}
    left_out = Counter((row["date"] or "")[:4] or "unbekannt" for row in coverage["excluded"])
    # "unbekannt" sorts behind the years, so it stands first: it is not a year gone by.
    years = sorted({*held, *left_out}, reverse=True)
    return data_table(
        "Sitzungen je Jahr", [Column("Jahr"), Column("Erfasst", numeric=True), Column("Ausgeschlossen", numeric=True)],
        [("ohne Datum" if year == "unbekannt" else year, held.get(year, 0), left_out[year]) for year in years])


def _cut_protocols(cut_sittings: Sequence[Mapping[str, Any]]) -> str:
    # A sitting DIP has not indexed has no count (reden None): the sums leave
    # it out and become floors, as does a cut that leaves DIP Reden unplaced.
    indexed = [row for row in cut_sittings if row["unplaced_reden"] is not None]
    unindexed = len(cut_sittings) - len(indexed)
    head = format_count(len(cut_sittings), "Protokolldatei endet", "Protokolldateien enden")
    if not indexed:
        detail = "was fehlt, hat DIP noch nicht erfasst"
    else:
        reden = format_count(sum(row["reden"] for row in indexed), "Rede", "Reden")
        written = format_count(sum(row["zu_protokoll"] for row in indexed), "zu Protokoll gegebene Rede", "zu Protokoll gegebene Reden")
        reden_floor = "mindestens " if unindexed or any(row["unplaced_reden"] for row in indexed) else ""
        detail = f"laut DIP {reden_floor}{reden} und {'mindestens ' if unindexed else ''}{written} nicht gedruckt"
        if unindexed:
            detail += f", {format_count(unindexed, 'Sitzung', 'Sitzungen')} von DIP noch nicht erfasst"
    return f"{head} vorzeitig ({detail}; nicht mitgezählt, Liste in unprinted_contributions)"


def coverage_facts(manifest: Mapping[str, Any]) -> Html:
    """What a reader needs to judge a count, and where the export comes from."""
    coverage, votes = manifest["coverage"], manifest["votes"]
    excluded = coverage["excluded"]
    exceptions = ", bis auf die ausgeschlossenen Sitzungen" if excluded else ""
    facts: list[tuple[str, str | Html]] = [
        ("Umfang", f"Jede Sitzung ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode, für die DIP ein XML-Protokoll führt{exceptions}. Frühere Wahlperioden haben kein strukturiertes XML."),
        ("Inhalt", f"{format_int(len(manifest['tables']))} Tabellen mit {format_count(manifest['total_rows'], 'Zeile', 'Zeilen')}, darunter "
                   f"{format_count(votes['count'], 'namentliche Abstimmung', 'namentliche Abstimmungen')} mit {format_count(votes['members'], 'Einzelstimme', 'Einzelstimmen')}"),
        ("Protokolle", f"{format_int(coverage['dossier_count'])} von {format_int(coverage['catalog_count'])} Protokollen im Katalog von DIP erfasst"
         if coverage["catalog_count"] is not None else
         f"{format_int(coverage['dossier_count'])} erfasst. Wie viele Protokolle DIP führt, ist für diesen Stand nicht bekannt"),
    ]
    if excluded:
        facts.append(("Ausgeschlossen", "; ".join(
            f"{row['document_number']} ({EXCLUSION_REASONS.get(row['reason'], row['reason'])}: {row['reason_detail']})" for row in excluded)))
    held_rows = coverage["withheld"]["by_year"]
    held = sum(row["reden_withheld"] for row in held_rows)
    if held:
        words = sum(row["words_withheld"] for row in held_rows)
        share = data_manifest.share_percent(words, sum(row["words_stored"] for row in held_rows))
        of_all = "" if share is None else f", {share * 100:.2f} % der Redewörter".replace(".", ",")
        facts.append(("Zurückgehalten", f"{format_count(held, 'Rede', 'Reden')} zurückgehalten ({format_count(words, 'Wort', 'Wörter')}{of_all}; "
                      "nicht mitgezählt, Text in withheld_units und withheld_turns, soweit nicht auf Verlangen entfernt)"))
    if coverage["cut_protocols"]["by_sitting"]:
        facts.append(("Unvollständig gedruckt", _cut_protocols(coverage["cut_protocols"]["by_sitting"])))
    source = manifest.get("stammdaten")
    facts.append(("Sitzzahlen", f"MdB-Stammdaten des Bundestages, Stand {data_recipes.stammdaten_stand_day(source)}; auch Grundlage der berichtigten Zuordnung namentlicher Abstimmungen"
                  if source else "keine (MdB-Stammdaten nicht geladen); jede Stimme zählt, wo die Abstimmungsseite das Mitglied führt"))
    facts.append(("Bestandteile", " · ".join(f"{data_manifest.BAUSTEINE_LABELS[key]}: {value}" for key, value in coverage["bausteine"].items())))
    display, _ = data_manifest.format_datenstand_timestamp(manifest["generated_at"])
    origin = [f"Exportiert am {display}", f"Exportformat {manifest['export_format']}"]
    if manifest.get("commit"):
        origin.append(f"Commit {manifest['commit']}")
        if not build_revision.is_release_revision(manifest["commit"]):
            origin.append(data_manifest.REVISION_SUFFIX_NOTE.replace("`", ""))
    facts.append(("Herkunft", " · ".join(origin)))
    return fact_list(facts)


def _coverage(manifest: Mapping[str, Any], release: PublishedRelease | None) -> Html:
    return section(
        "Abdeckung je Jahr", [f"Die Sitzungen des laufenden Stands {release.version}."] if release else [], blocks=(
            _coverage_by_year(manifest),
            _NOTE.render(text=Template("sittings", "Warum eine Sitzung fehlt, steht bei den {sittings}.").render(sittings=link("overview.html", "Sitzungen"))),
            coverage_facts(manifest),
        ), anchor="abdeckung")


# ---------------------------------------------------------------------------
# Recipes
# ---------------------------------------------------------------------------


def resolve_entity_link(
    link_kind: str | None, value: Any, *, mp_lookup: Mapping[str, str], document_numbers: set[str], bill_slugs: set[str],
) -> str | None:
    """The page of an entity a recipe row names ("mp", "document" or
    "proceeding"), or None when this build has none: the row then stands as text."""
    if value is None or link_kind is None:
        return None
    if link_kind == "mp":
        cid = mp_lookup.get(str(value))
        return f"abgeordnete/{cid}.html" if cid is not None else None
    if link_kind == "document":
        return f"protocols/plenarprotokoll-{slugify_document_number(str(value))}.html" if str(value) in document_numbers else None
    if link_kind == "proceeding":
        slug = bill_slug(value)
        return f"bills/{slug}.html" if slug in bill_slugs else None
    return None


def _value(column: Mapping[str, Any], value: Any, *, linked: bool) -> str | int | Html:
    """``linked`` says that the row's entity has a page here, which shows a long title whole."""
    if value is None:
        return "kein Wert"
    if column["align"] == "num":
        return value if isinstance(value, int) else str(value).replace(".", ",")
    # r5 selects protocols.document_number despite this export column's name.
    text = f"BT-PlPr. {value}" if column["name"] == "erste_drucksache" else str(value)
    return official_title(text, clamp=linked) if column.get("official") else text


def _result(recipe: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], links: Mapping[str, Any], *, csv: bool) -> Html:
    """The table of a recipe. A long result is cut, and its caption says how far."""
    shown = rows[:recipe.get("excerpt")]
    visible = [column for column in recipe["columns"] if not column.get("hidden")]
    key = next((column["name"] for column in recipe["columns"] if column.get("hidden")), None)

    def cell(column: Mapping[str, Any], row: Mapping[str, Any]) -> str | int | Html:
        target = resolve_entity_link(column.get("link"), row.get(key), **links) if key and row.get(column["name"]) is not None else None
        shown = _value(column, row.get(column["name"]), linked=target is not None)
        return shown if target is None else link(target, str(shown) if isinstance(shown, int) else shown)

    caption = "Ergebnis" if not recipe.get("excerpt") else (
        f"Auszug: {format_int(len(shown))} von {format_int(len(rows))} Zeilen, {len(visible)} von {len(recipe['columns'])} Spalten."
        + (" Die CSV enthält alle." if csv else ""))
    # The first column names its row, so it stands left even where it is a number.
    return data_table(caption, [Column(join(column["name"].split("_"), _BREAK), numeric=column["align"] == "num" and column is not visible[0]) for column in visible],
                      [[cell(column, row) for column in visible] for row in shown], wide=True, label=f"Ergebnis: {recipe['title']}")


def recipes(
    manifest: Mapping[str, Any], *, mp_lookup: Mapping[str, str], document_numbers: set[str], bill_slugs: set[str], release: PublishedRelease | None = None,
) -> Html:
    """One group per recipe: its result, what limits it, its SQL. The group itself
    is the target of the links the analyses set, so that it opens."""
    links = {"mp_lookup": mp_lookup, "document_numbers": document_numbers, "bill_slugs": bill_slugs}
    groups = []
    for item in manifest["recipes"]:
        # validate_manifest (an override) or the export itself (this build's
        # manifest) guarantees every id is a local recipe with the same SQL.
        recipe, rows = data_recipes.RECIPES_BY_ID[item["id"]], item["rows"]
        body = [_result(recipe, rows, links, csv=release is not None) if rows else _TEXT.render(text=item.get("empty_reason") or "keine Daten in diesem Build")]
        caveat = data_recipes.recipe_caveat(recipe, manifest.get("stammdaten"), manifest["coverage"].get("cut_protocols"))
        if caveat:
            body.append(_NOTE.render(text=caveat))
        if release:
            body.append(_RESULT_FILE.render(target=_file(release, item["file"])))
        body.append(parts.code(recipe["sql"], label=f"SQL: {recipe['title']}"))
        groups.append(folded_group(recipe["title"], join(body), data={"id": f"recipe-{item['id']}-title"}))
    return join(groups)


# ---------------------------------------------------------------------------
# Codebook, licence, contact
# ---------------------------------------------------------------------------


def _licence(manifest: Mapping[str, Any], release: PublishedRelease | None) -> Html:
    """The operator's licence text. It names its file ("Details in
    LICENSE-DATA.md"), and that mention becomes the link to the release's copy."""
    text, layers = manifest.get("license") or "", link(LICENCE_LAYERS, "Lizenz je Quelle")
    if release is None:
        return join((text, layers), " · ") if text else _ALONE.render(target=href(LICENCE_LAYERS), text="Lizenz je Quelle")
    (name,) = [entry["name"] for entry in manifest["files"] if entry["kind"] == "license"]
    target = _LINK.render(target=_file(release, name), text=name)
    before, mentioned, after = text.partition(name)
    own = join((before, target, after)) if mentioned else join((text, " (", target, ")")) if text else target
    return join((own, layers), " · ")


def issues_link_label(url: str) -> str:
    """"(GitHub)" only for an https://github.com URL: --data-issues-url also takes
    a mailto: address or a site-relative path."""
    parts = urlsplit(url)
    return "Datenfehler melden (GitHub)" if parts.scheme == "https" and parts.hostname == "github.com" else "Datenfehler melden"


def _issues_link(manifest: Mapping[str, Any]) -> Html | None:
    url = data_manifest.safe_issues_url(manifest.get("issues_url"))
    try:
        return None if url is None else _ALONE.render(target=href(url), text=issues_link_label(url))
    except (MarkupError, ValueError):  # an address no browser could open
        return None


def _codebook(manifest: Mapping[str, Any], release: PublishedRelease | None) -> Html:
    items: list[str | Html] = []
    if release is None:
        text = "DATA.md und zwei Anleitungen für den Einstieg erscheinen mit jeder Datenveröffentlichung."
    else:
        (codebook,) = [entry["name"] for entry in manifest["files"] if entry["kind"] == "codebook"]
        guides = zip(data_manifest.GUIDE_FILES, ("Erste Schritte (deutsch)", "First steps (English)"))
        text = "SQLite ist die maßgebliche Form. CSV unterscheidet einen leeren nicht von einem fehlenden Wert; in einer Tabellenkalkulation als Text einlesen."
        items.append(Template("file", "{file}: jede Tabelle und Spalte, die Methoden und die bekannten Grenzen").render(
            file=_LINK.render(target=_file(release, codebook), text=codebook)))
        items += [_ALONE.render(target=_file(release, name), text=label) for (name, _, _), label in guides]
        names = ("CHANGES.md", "changes.json", "datenstand.json")
        changes, for_programs, state = (_LINK.render(target=_file(release, name), text=name) for name in names)
        items.append(Template("changes data", "{changes}: was diese Veröffentlichung geändert hat, für Programme als {data}").render(changes=changes, data=for_programs))
        items.append(Template("state", "{state}: Stand, Abdeckung und Dateiliste für Programme").render(state=state))
    items.append(_licence(manifest, release))
    items += [item for item in (_issues_link(manifest),) if item is not None]
    return section("Schema und Codebook", [text, Bullets(items)], anchor="schema")


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------


def _page(body: Html, stand: Html | None = None) -> str:
    return shell.page(title="open-parlament · Daten", heading="Daten", body=body, active="database", stand=stand)


def page(
    manifest: Mapping[str, Any], *, releases: Sequence[PublishedRelease] = (), mp_lookup: Mapping[str, str] | None = None,
    document_numbers: Iterable[str] = (), bill_slugs: Iterable[str] = (),
) -> str:
    """``releases`` are newest first, and ``manifest`` is the newest one's. Without
    any, the manifest describes a local export whose files are nowhere online."""
    release = releases[0] if releases else None
    protocols = manifest["protocols"]
    newest = shell.Sitting(protocols["last"], protocols["to"][:10]) if protocols["last"] and protocols["to"] else None
    count = data_recipes.recipe_count_word()
    return _page(join((
        lead("Der Datensatz hinter dieser Website: Reden, Tagesordnungspunkte, Vorgänge und namentliche Abstimmungen des Bundestages "
             f"ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode, als SQLite-Datei und als CSV."),
        _releases(manifest, releases),
        _citation(manifest, releases),
        _coverage(manifest, release),
        _changes(releases),
        section("Rezepte", [f"{count.capitalize()} SQL-Abfragen, die bei jedem Export gegen den Datensatz laufen, mit ihrem Ergebnis."
                            + (f" Wer sie auf der SQLite-Datei des laufenden Stands {release.version} ausführt, bekommt dieselben Zeilen." if release else "")],
                blocks=[recipes(manifest, mp_lookup=mp_lookup or {}, document_numbers=set(document_numbers), bill_slugs=set(bill_slugs), release=release)],
                anchor="rezepte"),
        _codebook(manifest, release),
    )), shell.stand_line(newest, None if manifest["tag"] == "local" else data_manifest.export_label(manifest)))


def unavailable_page(*, export_failed: bool = False) -> str:
    """The page of a build without an export: none was made, or it failed. A
    failed one carries the mark by which the publication check refuses the site;
    its reason, which may hold paths and SQL, is in the build log alone."""
    if not export_failed:
        return _page(gap("Kein Datenexport", "Dieser Build hat keine SQLite-Datei exportiert. Deshalb gibt es hier weder Downloads noch Abdeckung und Rezepte."))
    return _page(_FAILED.render(
        state=attrs({publication_state.FAILED_EXPORT_MARK: True}),
        body=gap("Datenexport fehlgeschlagen", "Der Datenexport dieses Builds ist fehlgeschlagen. Downloads, Abdeckung und Rezepte stehen deshalb nicht zur "
                 "Verfügung. Ein älterer Export wird hier nicht ersatzweise angeboten.")))
