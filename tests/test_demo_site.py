from __future__ import annotations

import contextlib
import copy
import io
import json
import re
import socket
import sqlite3
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
from _page import Page
import _site_store_fixture
import build_demo_site as demo
import build_site as site
import publication_state as publication
import reviewed_units
import render_html as pulse_html
import speech_kinds
from features import EnrichmentSelection
from render.pages import datenschutz


# A complete operator file's values, flattened as load_operator returns them.
COMPLETE_OPERATOR = {
    "name": "Erika <script>alert(1)</script> Muster",
    "street": "Musterstraße 1",
    "postal_code": "12345",
    "city": "Musterstadt",
    "email": "impressum@example.org",
    "hosting.provider": "Beispiel Hosting GmbH",
    "hosting.address": "Hostweg 2, 54321 Hoststadt",
    "hosting.privacy_url": "https://hosting.example.org/datenschutz",
    "hosting.log_retention": "7 Tage",
    "supervisory_authority.name": "Landesbeauftragte für Datenschutz Musterland",
    "supervisory_authority.url": "https://datenschutz.example.org/",
}
OPERATOR_KEYS = set(COMPLETE_OPERATOR)
LEGAL_SPAN_RE = re.compile(r'<span class="legal-links">.*?</span>', re.S)


def storage_keys(script: str) -> set[str]:
    """The sessionStorage keys one script file uses. Raises for a key that cannot
    be read off the source: each argument of getItem, setItem and removeItem is a
    string literal or a constant bound to one, and storage is used no other way."""
    if len(re.findall(r"\w+Storage\b", script)) != len(re.findall(r"\bsessionStorage\.(?:getItem|setItem|removeItem)\(", script)):
        raise ValueError("storage is used in a form whose key cannot be read")
    keys = set()
    for call, argument in re.findall(r"\.(getItem|setItem|removeItem)\(\s*([^,)]*)", script):
        literal = re.fullmatch(r"""(["'])([^"'`$\\]+)\1""", argument.strip())
        if literal:
            keys.add(literal.group(2))
            continue
        name = argument.strip()
        bound = re.findall(rf"""\bconst {re.escape(name)} = (["'])([^"'`$\\]+)\1;""", script) if name.isidentifier() else []
        others = len(re.findall(rf"\b(?:let|var|const|function) {re.escape(name)}\b", script))
        if len(bound) != 1 or others != 1:
            raise ValueError(f"{call}({argument}): the key is neither a literal nor one constant")
        keys.add(bound[0][1])
    return keys


def _site_pages(output: Path) -> dict[str, str]:
    """Every generated page but the meta-refresh alias redirects, by relative path."""
    pages = {}
    for path in sorted(output.rglob("*.html")):
        markup = path.read_text(encoding="utf-8")
        if 'http-equiv="refresh"' not in markup:
            pages[path.relative_to(output).as_posix()] = markup
    return pages


class LegalPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.output = Path(cls._tmp.name) / "site"
        demo.build_demo(cls.output)
        cls.pages = _site_pages(cls.output)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    # Value: protects=the TODO's done criterion: every non-redirect page links impressum.html and datenschutz.html with the prefix of its depth, and both targets exist; fails_when=a footer lacks the links, a depth-1 page links impressum.html relative to its own directory, or a target is not written; why_new=ADR 0003 D4 needs the legal pages reachable from every page; seam=build_demo; no_claim=footer wording
    def test_every_page_links_both_legal_pages_at_its_depth(self) -> None:
        self.assertGreater(len(self.pages), 10)
        for relative, markup in self.pages.items():
            with self.subTest(page=relative):
                prefix = "../" * relative.count("/")
                footer = Page(markup).select("footer")[-1].links()
                self.assertIn(f"{prefix}impressum.html", footer)
                self.assertIn(f"{prefix}datenschutz.html", footer)
        for name in ("impressum.html", "datenschutz.html"):
            self.assertTrue((self.output / name).is_file())
        for depth_one in ("protocols/plenarprotokoll-21-84.html", "bills/index.html", "abgeordnete/index.html", "votes/index.html"):
            self.assertIn(depth_one, self.pages)

    # Value: protects=Stage 2 step 0 (docs/plans/render-layer-and-order.md): the catalog page, the settings notice and the Fakt der Woche pages are not built, no page links to them, and the sources page and the overview drop the sitting list and the catalog button; fails_when=a cut page or its link comes back
    def test_the_cut_pages_are_gone_and_nothing_links_them(self) -> None:
        written = {path.relative_to(self.output).as_posix() for path in self.output.rglob("*")}
        leftovers = sorted(name for name in written if name in ("api-sitzungen.html", "settings.html", "fakt") or name.startswith("fakt/"))
        self.assertEqual(leftovers, [])
        for relative, markup in self.pages.items():
            with self.subTest(page=relative):
                self.assertNotRegex(markup, r'href="(\.\./)*(api-sitzungen\.html|settings\.html|fakt/)')
                self.assertNotIn("Fakt der Woche", markup)
        self.assertNotIn("Erzeugte Sitzungsdatensätze", self.pages["sources.html"])
        self.assertNotIn("Katalog durchsuchen", self.pages["overview.html"])
        self.assertNotIn("Alle API-Sitzungen", self.pages["overview.html"])

    # Value: protects=no page of the whole site leads to the drafts of the term series before the owner's yes; fails_when=the home
    #   page, a Dossier or the Daten page links one; why_new=test_begriffe_pages sees analysen/ only; seam=build_demo
    def test_no_page_outside_the_drafts_links_a_draft(self) -> None:
        drafts = {name for name in self.pages if name.startswith("analysen/begriffe")}
        self.assertEqual(len(drafts), 7)
        for relative in self.pages.keys() - drafts:
            with self.subTest(page=relative):
                self.assertEqual([link for link in Page(self.pages[relative]).links() if "analysen/begriffe" in link or link.startswith("begriffe")], [])

    # Value: protects=no page's navigation leads nowhere; fails_when=render_site no longer writes a page the navigation names; why_new=dropping write_analysen_pages from render_site left the demo, build and upload tests green (2026-12-28); seam=build_demo; no_claim=links outside the navigation
    def test_every_page_of_the_navigation_is_written(self) -> None:
        for relative, markup in self.pages.items():
            for nav in Page(markup).select("nav"):
                for link in nav.links():
                    target = link.partition("#")[0]
                    with self.subTest(page=relative, link=link):
                        self.assertTrue(not target or (self.output / relative).parent.joinpath(target).resolve().is_file())

    # Value: protects=the overview of a build without DIP's whole list says that only Sitzungen mit Dossier are counted and the votes archive footer treats DIP as neuter; fails_when=the sentence or the article is wrong; seam=build_demo; no_claim=wording beyond these two phrases
    def test_the_overview_names_what_its_counts_cover_and_the_footer_says_des_dip(self) -> None:
        self.assertIn("Gezählt sind nur Sitzungen mit Dossier.", self.pages["overview.html"])
        self.assertNotIn("DIP-Katalog", self.pages["overview.html"])
        self.assertIn("nicht jede Sitzung des DIP", self.pages["votes/index.html"])
        self.assertNotIn("Sitzung der DIP", self.pages["votes/index.html"])

    # Value: protects=a render into an output directory a pre-cut build left behind removes the cut pages, so the published tree matches a fresh build; fails_when=fakt/, api-sitzungen.html or settings.html survive a rebuild; why_new=code review of the surface cut; seam=build_demo into a seeded directory; no_claim=other stale files
    def test_a_rebuild_removes_the_cut_pages_an_older_build_left(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            (output / "fakt" / "cards").mkdir(parents=True)
            (output / "fakt" / "index.html").write_text("old", encoding="utf-8")
            (output / "fakt" / "cards" / "card.svg").write_text("old", encoding="utf-8")
            (output / "api-sitzungen.html").write_text("old", encoding="utf-8")
            (output / "settings.html").write_text("old", encoding="utf-8")
            demo.build_demo(output)
            for cut in ("fakt", "api-sitzungen.html", "settings.html"):
                with self.subTest(cut=cut):
                    self.assertFalse((output / cut).exists())

    # Value: protects=the legal links are set off from whatever precedes them in a footer, and the Impressum headings keep "§" on the line of its number; fails_when=a footer reads "Quellen und Methode Impressum · Datenschutz" again, or a heading wraps between "§" and "18"; why_new=TODOS.md Impressum/licence ship findings item 9 and review findings item 13; seam=build_demo; no_claim=layout at a given width
    def test_the_legal_links_have_a_leading_separator_and_paragraph_signs_do_not_wrap(self) -> None:
        for relative, markup in self.pages.items():
            if Page(markup).select("footer.site-foot"):
                continue  # the shared footer sets each link apart as a target of its own
            with self.subTest(page=relative):
                (span,) = LEGAL_SPAN_RE.findall(markup)
                self.assertTrue(span.startswith('<span class="legal-links">&middot; <a '), span)
                # The separator follows a word or a link, never a full stop (". · Impressum").
                self.assertNotRegex(markup, r"\.\s*<span class=\"legal-links\">")
        impressum = self.pages["impressum.html"]
        self.assertIn("Angaben gemäß § 5 DDG und § 18 Abs. 1 MStV", impressum)
        self.assertIn("Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV", impressum)
        self.assertNotRegex(impressum, r"<h2>[^<]*§ ")

    # Value: protects=without an operator file each operator field renders one marked placeholder kind per page, and only the two legal pages carry markers; fails_when=a missing value renders blank or unmarked, a field has no marker, or a marker leaks onto another page; why_new=eng review D2 A; seam=build_demo; no_claim=the deploy gate on markers (TODOS hosting item)
    def test_without_an_operator_file_every_field_is_a_marked_placeholder(self) -> None:
        def fields(markup: str) -> set[str]:
            return set(re.findall(r'<span data-operator-missing="([^"]+)">Angabe folgt\.</span>', markup))

        self.assertEqual(fields(self.pages["impressum.html"]), {"name", "street", "postal_code", "city", "email"})
        self.assertEqual(fields(self.pages["datenschutz.html"]), OPERATOR_KEYS)
        self.assertEqual(sorted(name for name, markup in self.pages.items() if "data-operator-missing" in markup), ["datenschutz.html", "impressum.html"])

    # Value: protects=with a complete operator file no generated page carries data-operator-missing, every value is escaped, sources.html no longer says the licence "steht noch aus", and the authority is one link; fails_when=a field is not read, a value is written raw, or the licence placeholder remains; why_new=eng review D2 A done criterion; seam=build_demo with an operator; no_claim=legal sufficiency of the text
    def test_a_complete_operator_file_leaves_no_marker_and_is_escaped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            demo.build_demo(output, operator=COMPLETE_OPERATOR)
            pages = _site_pages(output)
        self.assertEqual([name for name, markup in pages.items() if "data-operator-missing" in markup], [])
        for name in ("impressum.html", "datenschutz.html"):
            with self.subTest(name):
                self.assertNotIn("<script>alert(1)</script>", pages[name])
                self.assertIn("Erika &lt;script&gt;alert(1)&lt;/script&gt; Muster", pages[name])
                self.assertIn('<a href="mailto:impressum@example.org">impressum@example.org</a>', pages[name])
        self.assertIn('<a href="https://datenschutz.example.org/">Landesbeauftragte für Datenschutz Musterland</a>', pages["datenschutz.html"])
        self.assertIn("7 Tage", pages["datenschutz.html"])
        self.assertNotIn("steht noch aus", pages["sources.html"])
        self.assertIn('id="lizenz"', pages["sources.html"])
        self.assertIn("BT-PlPr.", pages["sources.html"])

    # Value: protects=a half-filled supervisory authority renders the given value and the marked placeholder for the missing half, and a complete one renders one link; fails_when=a missing name or url renders blank, unmarked or as a dead link; why_new=the half-filled branch had no row; seam=datenschutz.page; no_claim=page wording around it
    def test_a_half_filled_supervisory_authority_marks_the_missing_half(self) -> None:
        name, url = "supervisory_authority.name", "supervisory_authority.url"
        marker = '<span data-operator-missing="%s">Angabe folgt.</span>'
        rows = (
            ("only the name", {name: "Landesbeauftragte"}, f"Landesbeauftragte ({marker % url})"),
            ("only the url", {url: "https://datenschutz.example.org/"}, f'{marker % name} (<a href="https://datenschutz.example.org/">https://datenschutz.example.org/</a>)'),
            ("both", {name: "Landesbeauftragte", url: "https://datenschutz.example.org/"}, '<a href="https://datenschutz.example.org/">Landesbeauftragte</a>'),
        )
        for label, operator, expected in rows:
            with self.subTest(label):
                self.assertIn(f"{expected}.", datenschutz.page(operator, data_base_url=None))

    # Value: protects=the Datenschutz page names the download host for an absolute --data-base-url, and none for a site path; fails_when=a base whose downloads leave the site is treated as same-server; why_new=red-team review of this branch; seam=datenschutz.page; no_claim=the Daten page links
    def test_datenschutz_names_the_download_host_of_a_remote_base(self) -> None:
        for base, host in (("https://cdn.example.net/x/", "cdn.example.net"), ("data/exports/", None)):
            with self.subTest(base=base):
                page = datenschutz.page(None, data_base_url=base)
                if host:
                    self.assertIn(f"Die Datendownloads der Seite „Daten“ liegen auf {host};", page)
                else:
                    self.assertNotIn("Die Datendownloads der Seite", page)

    # Value: protects=the legal pages attribute personal data to the source that supplies it, state the legal bases, recipients, Art. 21 route and sessionStorage/TDDDG basis (the settings hold in the tab and in a copy of it), and do not promise the licence file inside every single download; fails_when=roll-call results are credited to abgeordnetenwatch.de again, a legal-basis, recipient, Art. 21 or TDDDG sentence is dropped, the page says localStorage again, or sources.html says LICENSE-DATA.md comes with each download; why_new=red-team review of this branch, owner decisions D1 A and D2 A; seam=datenschutz.page, render_sources_page; no_claim=legal sufficiency
    def test_legal_pages_name_sources_and_the_licence_file_accurately(self) -> None:
        persons = self.pages["datenschutz.html"].split("<h2>Personen in den Daten</h2>")[1].split("</section>")[0]
        self.assertIn("namentlicher Abstimmungen auf bundestag.de", persons)
        self.assertNotIn("bundestag.de und abgeordnetenwatch.de", persons)
        self.assertIn("Geburtsjahr, Geschlecht, Beruf, Wahlkreis und Landesliste aus den MdB-Stammdaten des Bundestages", persons)
        self.assertIn("Links zu Profilen auf abgeordnetenwatch.de", persons)
        layers = self.pages["sources.html"].split('id="lizenz"')[1].split("</section>")[0]
        self.assertIn("MdB-Stammdaten", layers)
        # No field about a person is credited to abgeordnetenwatch.de (schema 28), and the page says which ones the Bundestag's file gives.
        self.assertIn("MdB-Stammdaten: Mitgliedschaften, Wahlkreis und Landesliste, Geburtsjahr, Geschlecht, Beruf und Stand der Datei", layers)
        self.assertIn("abgeordnetenwatch.de: Profil-ID und Profil-Link", layers)
        self.assertIn("keine Lizenz zur Weiterverbreitung", layers)
        self.assertNotIn("in jedem Download", self.pages["sources.html"])
        self.assertIn("<code>LICENSE-DATA.md</code> liegt jedem Export bei", self.pages["sources.html"])
        # ADR 0003 questions 4 and 8: the legal bases, the recipients, the objection route and the storage statement.
        for needle in ("Art. 6 Abs. 1 lit. f DSGVO", "Art. 9 Abs. 2 lit. e DSGVO", "Art. 85 DSGVO", "Empfänger sind", "Art. 21 DSGVO prüfen wir"):
            self.assertIn(needle, persons)
        storage = self.pages["datenschutz.html"].split("<h2>Speicherung in Ihrem Browser</h2>")[1].split("</section>")[0]
        self.assertIn("(sessionStorage)", storage)
        self.assertIn("Abs. 2 Nr. 2 TDDDG", storage)
        # A duplicated tab copies sessionStorage, so the page says the values also hold in a copy of the tab.
        self.assertIn("in dem Sie den Schalter betätigt haben, oder in einer Kopie dieses Tabs, jeweils solange der Tab geöffnet ist", storage)
        self.assertNotIn("localStorage", self.pages["datenschutz.html"])

    # Value: protects=the Datenschutz page tells visitors what the access log holds, when it is deleted and what is kept of it; fails_when=the log, the seven days, the shortened address, the daily totals or the legal basis goes unsaid, or the host's own logs are passed off as this one; why_new=the access log is switched on at the host (decision 2026-12-19) and scripts/visit_totals.py counts from it; seam=datenschutz.page; no_claim=legal sufficiency, or that the host works as its manual says
    def test_datenschutz_describes_the_access_log_and_its_totals(self) -> None:
        page = datenschutz.page({**COMPLETE_OPERATOR, "hosting.log_retention": "14 Tage"}, data_base_url=None)
        logs = page.split("<h2>Hosting und Server-Logs</h2>")[1].split("</section>")[0]
        for needle in ("Zugriffsprotokoll", "gekürzte IP-Adresse", "nach sieben Tagen gelöscht", "Tagessummen", "wie oft jede Seite aufgerufen wurde",
                       "weder die IP-Adressen der Besucher noch Browserangaben", "so, wie sie eingegeben wurde", "Art. 6 Abs. 1 lit. f DSGVO", "eigene Server-Logs speichert: 14 Tage."):
            self.assertIn(needle, logs)
        self.assertIn("keine Analyse- oder Tracking-Werkzeuge", page)

    # Value: protects=the publication validator refuses an output tree without impressum.html or datenschutz.html; fails_when=a deployable tree can lack a legal page; why_new=ADR 0003 D4 makes both pages part of every public build; seam=validate_publication_directory; no_claim=page content
    def test_the_publication_validator_requires_both_legal_pages(self) -> None:
        import shutil

        for name in ("impressum.html", "datenschutz.html"):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                copy_dir = Path(tmp) / "site"
                shutil.copytree(self.output, copy_dir)
                publication.validate_publication_directory(copy_dir)
                (copy_dir / name).unlink()
                with self.assertRaisesRegex(publication.PublicationStateError, f"entry points are missing: {name}"):
                    publication.validate_publication_directory(copy_dir)

    # Value: protects=the Datenschutz page names exactly the sessionStorage keys the scripts of every built page use and no host is loaded that it does not name (none today); fails_when=a new stored setting (in the shared head and scripts or in a page-specific inline script such as the dossier runtime or a Fakt page) or a CDN font/script/style is added without a matching text change, or any page script reads localStorage, indexedDB or document.cookie; why_new=eng review D4 A, a false privacy statement is a correctness defect; the test read only page_head() and page_scripts(), so a key written by a page-specific script would slip past (TODOS "Impressum/licence build: deferred polish" item 1); seam=the demo build's HTML; no_claim=outbound links, which load nothing until clicked, and pages the demo does not build
    def test_datenschutz_names_every_stored_key_and_every_loaded_host(self) -> None:
        shared = pulse_html.page_head() + pulse_html.page_scripts()
        scripts = shared + "\n".join(
            body
            for markup in self.pages.values()
            for body in re.findall(r"<script\b[^>]*>(.*?)</script>", markup, flags=re.S | re.I)
        )
        self.assertIn("sessionStorage", scripts)
        used = set(re.findall(r'const key = "([^"]+)"', scripts))
        # A key passed as a literal to the storage API, outside the shared "const key" form.
        used |= set(re.findall(r"(?:getItem|setItem|removeItem)\(\s*[\"']([^\"']+)[\"']", scripts))
        self.assertEqual(scripts.count("sessionStorage"), scripts.count("window.sessionStorage"))
        named = {key for key, _ in datenschutz.STORAGE_KEYS}
        self.assertEqual(used, named)
        for key in named:
            self.assertIn(f"<code>{key}</code>", self.pages["datenschutz.html"])
        for word in ("localStorage", "indexedDB", "document.cookie"):
            self.assertNotIn(word, scripts)
        loaded = set()
        for relative, markup in self.pages.items():
            urls = re.findall(r'<(?:script|img|iframe|source|video|audio)\b[^>]*\ssrc="([^"]+)"', markup)
            urls += re.findall(r'<link\b[^>]*\shref="([^"]+)"', markup)
            urls += re.findall(r'@import\s+(?:url\()?["\']?([^"\')\s;]+)', markup)
            urls += re.findall(r'url\(["\']?((?:https?:)?//[^"\')]+)', markup)
            for url in urls:
                if re.match(r"(?:https?:)?//", url):
                    loaded.add(re.sub(r"^(?:https?:)?//", "", url).split("/")[0])
        # The shared stylesheet and script: every address in them, whatever it is for.
        shared_files = [path for path in sorted(self.output.rglob("*")) if path.suffix in {".css", ".js"}]
        self.assertEqual({path.suffix for path in shared_files}, {".css", ".js"})
        for path in shared_files:
            source = path.read_text(encoding="utf-8")
            loaded |= set(re.findall(r"//([\w-]+(?:\.[\w-]+)+)", source))
            self.assertNotIn("@import", source)
            for word in ("localStorage", "indexedDB", "document.cookie"):
                self.assertNotIn(word, source)
            if path.suffix == ".js":
                self.assertLessEqual(storage_keys(source), named)
        self.assertEqual(loaded, set(datenschutz.LOADED_HOSTS))

    def test_a_storage_key_that_cannot_be_read_fails(self) -> None:
        self.assertEqual(
            storage_keys("""const key = "a"; window.sessionStorage.getItem(key); sessionStorage.setItem('b', x); sessionStorage.removeItem( key );"""),
            {"a", "b"},
        )
        for script in (
            "sessionStorage.getItem(prefix + 'a')", "sessionStorage.getItem(`a${b}`)", "sessionStorage.setItem(key, 1)",
            "let key = 'a'; sessionStorage.getItem(key)", "const key = 'a'; { const key = 'b'; sessionStorage.getItem(key); }",
            "const key = f(); sessionStorage.getItem(key)", "sessionStorage[key] = 1", "sessionStorage.theme = 1",
            "const s = window.sessionStorage; s.setItem('a', 1)", "localStorage.getItem('a')",
        ):
            with self.subTest(script), self.assertRaises(ValueError):
                storage_keys(script)

    # Value: protects=the footer change added the legal span and nothing else on any page, and the database-unavailable page gained a footer with the links; fails_when=a footer link or sentence is lost, moved or altered while appending the span; why_new=eng review D5 A, 17 of 18 footers had no coverage; seam=build_demo rendered with render_legal_links patched to ""; no_claim=pages the demo does not build
    def test_the_legal_span_is_the_only_footer_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pulse_html, "render_legal_links", return_value=""):
            output = Path(tmp) / "site"
            demo.build_demo(output)
            without = _site_pages(output)
        self.assertEqual(set(without), set(self.pages))

        def normalise(markup: str) -> str:
            markup = LEGAL_SPAN_RE.sub("", markup)
            # sources.html writes its build time in words too, and a minute can pass between the two builds.
            markup = re.sub(r"(Erzeugt: <time [^>]*>)[^<]*", r"\1", markup)
            return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:\d{2}|Z)?", "<time>", markup)

        for relative, markup in self.pages.items():
            with self.subTest(page=relative):
                self.assertEqual(normalise(markup), normalise(without[relative]))
        unavailable = self.pages["database.html"]
        self.assertIn("Daten nicht erzeugt", unavailable)
        footer = unavailable.split("<footer>")[1].split("</footer>")[0]
        self.assertIn('<a href="sources.html">Quellen und Methode</a>', footer)
        self.assertIn('href="impressum.html"', footer)


class DemoSiteTests(unittest.TestCase):
    def test_official_demo_is_zero_network_and_matches_the_acceptance_case(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            socket, "create_connection", side_effect=AssertionError("demo attempted network access")
        ):
            output = Path(tmp) / "site"
            demo.build_demo(output)

            dossier = output / "protocols" / "plenarprotokoll-21-84.html"
            markup = dossier.read_text(encoding="utf-8")
            self.assertIn("Tagesordnungspunkt 32 a/b", markup)
            self.assertIn("21/6354", markup)
            self.assertIn("21/4833", markup)
            # Since A1 the Kurzintervention and its Erwiderung are Beiträge, not Reden.
            self.assertIn("14 Reden", markup)
            self.assertIn("nicht mitgezählt: 1 Kurzintervention, 1 Erwiderung, 1 Zwischenfrage.", markup)
            self.assertIn("Profilverknüpfungen wurden nicht abgerufen", markup)
            self.assertIn("keine namentliche Abstimmung verzeichnet", markup)
            self.assertNotIn("data-ai-generated", markup)
            publication.validate_publication_directory(output)
            manifest = json.loads((output / "data" / "features.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["domains"]["votes"]["acquisition_state"], "complete")
            self.assertEqual(manifest["domains"]["votes"]["presentation_state"], "domain_empty")
            self.assertTrue(manifest["domains"]["votes"]["attempted"])
            # render_site hands the store's newest Sitzung to the page, not only "lokaler Build".
            archive = Page((output / "votes" / "index.html").read_text(encoding="utf-8"))
            self.assertEqual([line.text() for line in archive.select(".stand")], ["lokaler Build · neueste Sitzung 21/84 vom 12.06.2026"])

    # Value: protects=the demo renders from a store built through the production rebuild: it holds the one sitting under the current speech rule with its 14 Reden and 3 Beiträge, its lock and staging stay in .site.private beside the output, and the Abgeordnete pages and the dossier's speaker links come out of it; fails_when=the demo renders store-less again, persists with bare persist_report (no person reconcile), or leaves the private files inside the published tree; why_new=A4 slice 1 needs a store-reading demo before the archive reads only the store; seam=build_demo; no_claim=which persons the reconcile merges
    def test_demo_renders_from_a_store_built_by_the_rebuild(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            demo.build_demo(output)
            database = output / "data" / "open-parlament.sqlite"
            conn = sqlite3.connect(database)
            try:
                self.assertEqual(
                    conn.execute("SELECT p.document_number, r.version FROM protocols p JOIN speech_rule_inputs r ON r.protocol_id = p.id").fetchall(),
                    [("21/84", speech_kinds.VERSION)],  # pregate-literal: VERSION=21 the Wahlperiode of 21/84, not the speech rule
                )
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM speeches").fetchone()[0], 14)
                self.assertEqual(
                    conn.execute("SELECT kind, COUNT(*) FROM contributions GROUP BY kind ORDER BY kind").fetchall(),
                    [("erwiderung", 1), ("kurzintervention", 1), ("zwischenfrage", 1)],
                )
            finally:
                conn.close()
            self.assertTrue((Path(tmp) / ".site.private").is_dir())
            self.assertEqual([path.name for path in output.rglob("*.private")], [])
            abg_mps, mp_lookup = _site_store_fixture.store_people(database)
            pages = sorted(path.name for path in (output / "abgeordnete").glob("person-*.html"))
            self.assertEqual(len(pages), len(abg_mps))
            self.assertGreater(len(pages), 0)
            dossier = (output / "protocols" / "plenarprotokoll-21-84.html").read_text(encoding="utf-8")
            linked = set(re.findall(r'href="\.\./abgeordnete/(person-[^"]+\.html)"', dossier))
            self.assertTrue(linked)
            self.assertLessEqual(linked, set(pages))
            # The analysis pages link a Tagesordnungspunkt by these places: each is an anchor of its Dossier, and none is missing.
            places = site.read_sitting_rows(database, date(2026, 6, 13)).agenda_places
            self.assertEqual(sorted(places.values()), [("21/84", int(number)) for number in re.findall(r'id="top-(\d+)"', dossier)])
            self.assertTrue(places)

    # Value: protects=the committed fixture's rule stamp and counts are what its own Reden and Beiträge give, so the version was not stamped onto counts made under an older rule; fails_when=the fixture's validation_summary says rule 6 while its xml_speakers or xml_contributions disagree with the counts, or the stamp is missing; why_new=the old fixture had no stamp and the store refused it; seam=the fixture file; no_claim=that the fixture equals a fresh parse of the XML (re-run scripts/extract_demo_fixture.py for that)
    def test_fixture_counts_follow_its_own_reden_and_beitraege(self) -> None:
        report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
        summary = report["validation_summary"]
        (item,) = report["agenda_items"]
        self.assertEqual(summary["speech_kinds_version"], speech_kinds.VERSION)
        self.assertEqual(summary["xml_speech_count"], len(item["xml_speakers"]))
        self.assertEqual(item["xml_speech_count"], len(item["xml_speakers"]))
        self.assertEqual(summary["xml_contribution_counts"], speech_kinds.kind_counts(item["xml_contributions"] + report["xml_contributions"]))

    # Value: protects=a fixture without the current speech-rule stamp stops the demo with a named error before any store is staged, and the CLI exits 1 with that message instead of a traceback; fails_when=the demo stamps the rule itself, persists the old counts, or crashes; why_new=the A4 plan forbids stamping the old fixture; seam=build_demo, build_demo_site.main; no_claim=the store's own refusal
    def test_a_fixture_under_an_old_speech_rule_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            del report["validation_summary"]["speech_kinds_version"]
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            output = root / "site"
            with self.assertRaisesRegex(demo.DemoFixtureError, r"speech rule \(none\), not the current rule"):
                demo.build_demo(output, fixture)
            self.assertFalse((output / "data" / "open-parlament.sqlite").exists())
            stderr = io.StringIO()
            with mock.patch("sys.argv", ["build_demo_site.py", "--output-dir", str(output), "--fixture", str(fixture)]), \
                    contextlib.redirect_stderr(stderr):
                self.assertEqual(demo.main(), 1)
            self.assertIn("extract_demo_fixture.py", stderr.getvalue())

    # Value: protects=a fixture without the current heading paragraphs stamp is refused with a message naming the cause; fails_when=build_demo_store has no reason for the "heading" cause and ends in a KeyError; why_new=stale_causes gained a cause and the demo keeps its own list of them; seam=build_demo
    def test_a_fixture_without_the_heading_paragraphs_version_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            report["validation_summary"].pop("heading_paragraphs_version", None)
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(demo.DemoFixtureError, r"before the current heading paragraphs"):
                demo.build_demo(root / "site", fixture)

    # Value: protects=a fixture whose DIP records were matched by an older rule is refused with a message naming the cause; fails_when=build_demo_store has no reason for the "matching" cause and ends in a KeyError; why_new=stale_causes gained a cause and the demo keeps its own list of them; seam=build_demo
    def test_a_fixture_matched_by_an_older_rule_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            report["api_records"] = {"aktivitaeten": [], "vorgangspositionen": []}
            report["validation_summary"].pop("dip_match_version", None)
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(demo.DemoFixtureError, r"matched with its items by an older rule"):
                demo.build_demo(root / "site", fixture)

    # Value: protects=a fixture that holds a vote's Drucksache number as misread ("20/20/123" as 20/20, E24) is refused with a message naming the cause; fails_when=build_demo_store has no reason for the "numbers" cause and ends in a KeyError; why_new=stale_causes gained a cause and the demo keeps its own list of them; seam=build_demo
    def test_a_fixture_with_a_misread_vote_number_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            report["sitting_votes"] = [
                {"id": "1", "description": "Antrag (Drucksache 20/20/123)", "document_numbers": ["20/20"]}]
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(demo.DemoFixtureError, r"vote's Drucksache number misread"):
                demo.build_demo(root / "site", fixture)

    # Value: protects=a fixture whose item lacks the reading of a Gesetz DIP names for one of its Reden is refused with a message naming the cause; fails_when=build_demo_store has no reason for the "readings" cause and ends in a KeyError; why_new=stale_causes gained a cause and the demo keeps its own list of them; seam=build_demo
    def test_a_fixture_without_the_reading_of_a_debate_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            speech = report["agenda_items"][0]["xml_speakers"][0]
            place = speech["source_page"]
            report["api_records"] = {"aktivitaeten": [], "vorgangspositionen": [{
                "id": "1", "vorgang_id": "2", "vorgangstyp": "Gesetzgebung", "vorgangsposition": "1. Beratung",
                "aktivitaet_anzeige": [{"aktivitaetsart": "Rede", "titel": speech["speaker"]["display_name"], "seite": f"{place['page']}{place['quadrant']}"}]}]}
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(demo.DemoFixtureError, r"lacks the DIP position of a debated reading"):
                demo.build_demo(root / "site", fixture)

    # Value: protects=a fixture whose votes were judged by an older outcome rule is refused with a message naming the cause; fails_when=build_demo_store has no reason for the "outcome" cause and ends in a KeyError; why_new=stale_causes gained a cause and the demo keeps its own list of them; seam=build_demo
    def test_a_fixture_judged_by_an_older_outcome_rule_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            report["validation_summary"].pop("vote_outcome_version", None)
            report["sitting_votes"] = [{"id": "1", "description": "Antrag", "document_numbers": []}]
            fixture = root / "old.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(demo.DemoFixtureError, r"votes judged by an older rule"):
                demo.build_demo(root / "site", fixture)

    # Value: protects=a missing scripts/reviewed_units.json stops the demo build with a message and exit 1
    #   before the store is touched, not a traceback from the stale-report check; fails_when=main does not
    #   call reviewed_units.load() first; why_new=TODOS "Withheld-Reden PRs A and B" B robustness; seam=reviewed_units.load patched
    def test_a_missing_reviewed_list_is_a_clean_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            stderr = io.StringIO()
            with mock.patch.object(reviewed_units, "load", side_effect=reviewed_units.ReviewedUnitsError("list is missing")), \
                    mock.patch("sys.argv", ["build_demo_site.py", "--output-dir", str(output)]), \
                    contextlib.redirect_stderr(stderr):
                self.assertEqual(demo.main(), 1)
            self.assertIn("ERROR [reviewed-units]: list is missing", stderr.getvalue())
            self.assertFalse((output / "data").exists())

    # Value: protects=a demo fixture parsed under other reviewed entries is refused and the message blames the reviewed list, not the speech rule (P3a/P3b); fails_when=build_demo_store names the rule for every stale fixture, or reads an absent reviewed_digest as current; why_new=test_a_fixture_under_an_old_speech_rule_is_refused covers only the rule cause; seam=none; no_claim=the production require_parsed_reports wording
    def test_a_fixture_under_other_reviewed_entries_is_refused_by_cause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, edit in (("other digest", lambda protocol: protocol.update(reviewed_digest="0" * 64)),
                                ("no digest", lambda protocol: protocol.pop("reviewed_digest"))):
                with self.subTest(label):
                    report = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
                    edit(report["protocol"])
                    fixture = root / "stale.json"
                    fixture.write_text(json.dumps(report), encoding="utf-8")
                    with self.assertRaises(demo.DemoFixtureError) as caught:
                        demo.build_demo(root / "site", fixture)
                    message = str(caught.exception)
                    self.assertIn("scripts/reviewed_units.json", message)
                    self.assertNotIn("speech rule", message)
                    self.assertIn("extract_demo_fixture.py", message)

    # Value: protects=the demo's grouped Antrag TOP lists each Antrag's own title at equal weight on puls.html, as a real build does; fails_when=the fixture or extractor copies the joint "a) … b) …" heading into both titles, which collapses them into one bold .radar-title block; why_new=the demo was the only place the four-line block appeared; seam=none; no_claim=wording of real DIP titles beyond these two Drucksachen
    def test_demo_radar_lists_each_antrag_title_not_the_joint_heading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            demo.build_demo(output)
            markup = (output / "puls.html").read_text(encoding="utf-8")
        row = markup.split('<li class="radar-row"')[1].split("</li>\n")[0]
        self.assertNotIn('class="radar-title"', row)
        # The joint heading stays only in the label link's tooltip.
        self.assertNotIn("b) Beratung", re.search(r'<ul class="radar-titles">(.*?)</ul>', row, re.S).group(1))
        self.assertEqual(
            re.findall(r'<li class="radar-group-title">(.*?)</li>', row),
            [
                "Deutschland in die KI-Zukunft bringen – Für einen nationalen Aufbruch an die digitale Weltspitze",
                "Technologische Souveränität durch deutsches Fachwissen sichern – Staatliche Koordination "
                "für ein europäisches KI-Kooperationsprojekt nach Vorbild von Airbus starten",
            ],
        )

    def test_development_demo_is_marked_and_not_deployable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site-dev"
            demo.build_demo(output, include_dev_view=True)
            manifest = json.loads((output / "data" / "features.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["build"]["development_output"])
            self.assertIn("dev-only", (output / "protocols" / "plenarprotokoll-21-84.html").read_text(encoding="utf-8"))
            with self.assertRaisesRegex(publication.PublicationStateError, "development output"):
                publication.validate_publication_directory(output)

    def test_real_render_omits_an_unsafe_protocol_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = json.loads(demo.DEFAULT_FIXTURE.read_text(encoding="utf-8"))
            fixture["protocol"]["xml_url"] = "javascript:alert(1)"
            fixture_path = root / "unsafe.json"
            fixture_path.write_text(json.dumps(fixture), encoding="utf-8")

            output = root / "site"
            demo.build_demo(output, fixture_path)
            generated = "\n".join(
                path.read_text(encoding="utf-8") for path in output.rglob("*.html")
            )
            self.assertNotIn('href="javascript:', generated)

    def test_interrupted_render_is_not_a_valid_publication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            original_write_text = Path.write_text

            def fail_on_sources(path: Path, *args: object, **kwargs: object) -> int:
                if path.name == "sources.html":
                    raise OSError("injected write failure")
                return original_write_text(path, *args, **kwargs)

            with mock.patch.object(Path, "write_text", new=fail_on_sources):
                with self.assertRaisesRegex(OSError, "injected write failure"):
                    demo.build_demo(output)
            with self.assertRaises(publication.PublicationStateError):
                publication.validate_publication_directory(output)

    def test_ten_copy_offline_build_is_linear_and_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            start = time.monotonic()
            one = self._build_copies(root / "one", 1)
            ten = self._build_copies(root / "ten", 10)
            elapsed = time.monotonic() - start

            one_size = self._presentation_size(one)
            ten_size = self._presentation_size(ten)
            self.assertLess(elapsed, 30.0)
            self.assertLessEqual(ten_size, one_size * 12)

    @staticmethod
    def _presentation_size(root: Path) -> int:
        return sum(
            path.stat().st_size
            for path in root.rglob("*")
            if path.is_file() and path.suffix in {".html", ".json"}
        )

    @staticmethod
    def _build_copies(output: Path, count: int) -> Path:
        for directory in ("data", "protocols", "bills", "abgeordnete"):
            (output / directory).mkdir(parents=True, exist_ok=True)
        base = demo.demo_report(demo.DEFAULT_FIXTURE)
        reports = []
        protocols = []
        for offset in range(count):
            report = copy.deepcopy(base)
            document_number = f"21/{84 + offset}"
            report["protocol"]["id"] = f"scale-{offset}"
            report["protocol"]["dokumentnummer"] = document_number
            report["protocol"]["titel"] = f"Skalierungsfixture {document_number}"
            report["protocol"]["reviewed_digest"] = reviewed_units.sitting_digest(document_number)
            reports.append(report)
            protocol = copy.deepcopy(report["protocol"])
            protocol["wahlperiode"] = "21"
            protocol["fundstelle"] = {
                "pdf_url": protocol.get("pdf_url"),
                "xml_url": protocol.get("xml_url"),
            }
            protocols.append(protocol)
        # The pages render from a store, built from the copies as the demo builds its own.
        database_path, abg_mps, mp_lookup, stored = demo.build_demo_store(output, reports)
        entries = [site.write_report_files(report, output, mp_lookup, stored=stored[str(report["protocol"]["id"])]) for report in reports]
        site.render_site(
            output_dir=output,
            database_path=database_path,
            protocols=protocols,
            entries=entries,
            abg_mps=abg_mps,
            mp_lookup=mp_lookup,
            enrichments=EnrichmentSelection(frozenset()),
            summary_mode="off",
            acquisition_attempted=False,
            include_dev_view=False,
        )
        return output


if __name__ == "__main__":
    unittest.main()
