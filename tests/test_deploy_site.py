from __future__ import annotations

import contextlib
import fcntl
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import _support
import deploy_site
import features
import publication_state
from render import shell

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
PAGES = {
    "index.html": '<a href="votes/index.html">Abstimmungen</a> <a href="impressum.html#kontakt">Impressum</a>'
                  '<a href="https://www.bundestag.de/">Bundestag</a><a href="mailto:a@example.org">E-Mail</a>',
    "impressum.html": "<p>Vorname Nachname</p>",
    "datenschutz.html": "<p>Hoster</p>",
    "database.html": "<p>Daten</p>",
    "overview.html": "<p>Sitzungen</p>",
    "puls.html": "<p>Puls</p>",
    "sources.html": "<p>Quellen</p>",
    "votes/index.html": '<link rel="stylesheet" href="../assets/site.0123456789ab.css"><a href="../protocols/plenarprotokoll-21-1.html?x=1#top-1">21/1</a>',
    "protocols/plenarprotokoll-21-1.html": '<a href="../votes/">Abstimmungen</a><a href="#top-1">TOP 1</a>',
    "abgeordnete/index.html": "<p>Abgeordnete</p>",
    "bills/index.html": "<p>Gesetze</p>",
    "assets/site.0123456789ab.css": "body{}",
    "assets/site.0123456789ab.js": "1;",
    "assets/fonts/schrift.woff2": "font",
    "assets/fonts/schrift-LICENSE.txt": "OFL",
    "feeds/week-radar.json": "{}",
}


def manifest(*, development_output: bool = False) -> str:
    """data/features.json, by which the publication check knows a developer build."""
    return json.dumps(publication_state.manifest(
        generated_at="2026-12-20T08:00:00Z", version="test", development_output=development_output,
        domains=[publication_state.DomainFacts(name, "not_requested", "bundestag-dip", 0, counters=dict.fromkeys(
            ("eligible", "generated", "omitted", "failed", "fallbacks") if name == "summaries" else (), 0)) for name in publication_state.DOMAIN_IDS]))


#: What a build writes beside the pages, and what could land there by accident.
PRIVATE = {
    "data/features.json": manifest(),
    "data/plenarprotokoll-21-1.json": "ZURÜCKGEHALTENER REDETEXT",
    "data/open-parlament.sqlite": "ZURÜCKGEHALTENER REDETEXT",
    "dev/komponenten.html": "dev",
    "notizen.html": "privat",
    "protocols/plenarprotokoll-21-1.json": "privat",
    "protocols/.entwurf.html": "privat",
    "feeds/intern.json": "privat",
    ".DS_Store": "privat",
}
#: Plays the server: drops ssh's options and the host and runs the command here.
#: FAIL_AT=n breaks the connection before the n-th command, FAIL_AT=n+ after it. DURING_UPLOAD runs while rsync does.
SSH = """#!/bin/sh
echo "$*" >> "$SERVER_HOME/../ssh.log"
count=$(wc -l < "$SERVER_HOME/../ssh.log" | tr -d ' ')
while [ $# -gt 0 ]; do case "$1" in -p|-o|-l) shift 2;; -*) shift;; *) break;; esac; done
shift
case "$*" in *"rsync --server"*) eval "$DURING_UPLOAD";; esac
[ "$FAIL_AT" = "$count" ] && { echo "Connection refused" >&2; exit 255; }
cd "$SERVER_HOME" || exit 1
sh -c "$*"
code=$?
[ "$FAIL_AT" = "$count+" ] && exit 255
exit $code
"""


@unittest.skipUnless(shutil.which("rsync"), "needs rsync")
class DeployTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.site = self.work / "context" / "site"
        self.fill({**PAGES, **PRIVATE})
        self.home = self.work / "server" / "home"
        self.www = self.work / "server" / "www"
        self.home.mkdir(parents=True)
        self.www.mkdir()
        (self.work / "server" / "ssh.log").touch()
        self.web = self.www / "html"
        programs = self.work / "bin"
        programs.mkdir()
        (programs / "ssh").write_text(SSH)
        (programs / "ssh").chmod(0o755)
        patch = mock.patch.dict(os.environ, {"PATH": f"{programs}:{os.environ['PATH']}", "SERVER_HOME": str(self.home), "FAIL_AT": "", "DURING_UPLOAD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        checkout = mock.patch.object(deploy_site, "main_checkout", return_value=self.work)
        checkout.start()
        self.addCleanup(checkout.stop)
        self.settings = self.work / "deploy.json"
        self.settings.write_text(json.dumps({"host": "server.example.org", "user": "op", "port": 222, "web_folder": str(self.web)}))
        self.now = NOW

    def fill(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        publication_state.mark_build_finished(self.site)  # the last thing a build does

    def deploy(self, *args: str, expected: int = 0) -> str:
        self.now += timedelta(minutes=1)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = deploy_site.main([*args, "--output-dir", str(self.site), "--settings", str(self.settings)], now=self.now)
        self.assertEqual(code, expected, output.getvalue())
        return output.getvalue()

    @staticmethod
    def files(folder: Path) -> dict[str, str]:
        """Every file under a folder, links followed, with its text."""
        return {str(Path(root, name).relative_to(folder)): Path(root, name).read_text(encoding="utf-8")
                for root, _, names in os.walk(folder, followlinks=True) for name in names}

    def everything(self) -> dict[str, tuple[int, int]]:
        return {str(path): (path.lstat().st_mtime_ns, path.lstat().st_ino) for path in self.work.rglob("*") if path.name != "ssh.log"}

    def calls(self) -> int:
        return len((self.work / "server" / "ssh.log").read_text().splitlines())


class WhatIsSentTests(DeployTestCase):
    # Value: protects=withheld speech text stays off the server; fails_when=any file outside the list of public ones is sent, a page added by accident among them; why_new=data/ beside the pages holds that text; seam=main with a real rsync to a local folder; no_claim=what the public pages themselves say
    def test_only_the_public_files_reach_the_server(self) -> None:
        output = self.deploy("--publish")
        self.assertEqual(self.files(self.web), PAGES)
        self.assertNotIn("ZURÜCKGEHALTENER", "".join(self.files(self.work / "server").values()))
        for name in ("data/", "dev/", "notizen.html", "protocols/plenarprotokoll-21-1.json", "feeds/intern.json"):
            self.assertIn(f"  {name}\n", output)

    # Value: protects=the site can be uploaded at all; fails_when=a page in a navigation lies in a folder the list of public files lacks, which refuses every page that links it; why_new=analysen/ joined the navigation and not the list (review of 2026-12-28); seam=PUBLIC over both navigations; no_claim=links outside the navigation
    def test_every_page_of_the_navigation_is_public(self) -> None:
        for item in (*features.NAV_ITEMS, *shell.NAV, *shell.FOOTER):
            self.assertIsNotNone(deploy_site.PUBLIC.fullmatch(item.path), item.path)

    # Value: protects=a link in the site folder cannot pull a private file in; fails_when=a public name that points into data/ is followed; why_new=the walk decides by name; seam=main with a real rsync; no_claim=none
    def test_a_link_to_a_private_file_is_not_sent(self) -> None:
        (self.site / "votes" / "alt.html").symlink_to(self.site / "data" / "plenarprotokoll-21-1.json")
        (self.site / "bills" / "data").symlink_to(self.site / "data")
        output = self.deploy("--publish")
        self.assertEqual(self.files(self.web), PAGES)
        self.assertIn("  bills/data/\n", output)
        self.assertIn("  votes/alt.html\n", output)


class RefusalTests(DeployTestCase):
    # Value: protects=no site goes public without the operator's details; fails_when=a page still says "Angabe folgt." and is sent; why_new=§ 18 MStV, the deploy gate of TODOS.md; seam=main's exit code and output, the server folder; no_claim=that the details given are right
    def test_missing_operator_details_are_named(self) -> None:
        self.fill({"impressum.html": '<span data-operator-missing="street">Angabe folgt.</span>',
                   "datenschutz.html": '<span data-operator-missing="hosting.provider">Angabe folgt.</span><b data-operator-missing=street>'})
        output = self.deploy("--publish", expected=2)
        self.assertIn("hosting.provider, street", output)
        self.assertIn("impressum.html", output)
        self.assertFalse(self.web.exists())
        self.assertEqual(self.calls(), 0)

    # Value: protects=no page goes online with a link to a file that is not there; fails_when=a link into data/ or to a missing page is sent without a word; why_new=data/ stays here, and no option may put a link into it online; seam=main's exit code and output; no_claim=links a script builds in the browser
    def test_dead_links_are_refused_and_named(self) -> None:
        self.fill({"database.html": '<a href="data/exports/g-1/votes.csv.gz">CSV</a><a href="data/open-parlament.sqlite">DB</a>'})
        output = self.deploy("--publish", expected=2)
        self.assertIn("database.html: 2 links", output)
        self.assertIn("data/ is never sent", output)
        self.assertIn("--data-base-url", output)
        self.fill({"database.html": "<h1>Daten</h1>", "bills/index.html": '<a href="/votes/weg.html">weg</a><a href="../protocols/plenarprotokoll-21-1.json">x</a>'})
        output = self.deploy("--publish", expected=2)
        self.assertIn("bills/index.html: 2 links", output)
        self.assertNotIn("data/ is never sent", output)
        self.assertEqual(self.calls(), 0)

    # Value: protects=a page with developer sections or a path of this computer never goes online; fails_when=the publication check every ordinary build ends with is not asked, so a build made with --include-dev-view, or one that failed the check, is sent; why_new=review of 2026-12-19, only dev/ was left out; seam=main's exit code and output with and without --publish; no_claim=what the publication check itself looks for
    def test_a_site_the_publication_check_refuses_is_refused(self) -> None:
        for files, reason in (({"data/features.json": manifest(development_output=True)}, "development output is not deployable"),
                              ({"votes/index.html": '<a href="file:///Users/x">x</a>'}, "votes/index.html:1: file-url")):
            with self.subTest(reason=reason):
                self.fill({**PAGES, **PRIVATE, **files})
                for args in ((), ("--publish",)):
                    self.assertIn(reason, self.deploy(*args, expected=2))
                self.assertFalse(self.web.exists())

    # Value: protects=a wrong or half-built folder cannot replace the site; fails_when=an empty folder, or one without the legal pages, is published; why_new=the new version replaces the whole site; seam=main's exit code; no_claim=none
    def test_a_folder_that_is_not_the_whole_site_is_refused(self) -> None:
        (self.site / "impressum.html").unlink()
        self.assertIn("impressum.html", self.deploy("--publish", expected=2))
        shutil.rmtree(self.site)
        self.assertIn("there is no built site", self.deploy("--publish", expected=2))


    # Value: protects=a build that stopped halfway, whose old and new pages all link to files that are there, cannot be
    #   published; fails_when=the deploy takes any folder without a dead link for a finished site; why_new=TODOS, "Add
    #   atomic/versioned publication promotion"; seam=main with a page newer than the build's last act; no_claim=pages
    #   changed by hand with their old time kept
    def test_a_build_that_did_not_finish_is_refused(self) -> None:
        later = (self.site / publication_state.BUILD_FINISHED).stat().st_mtime_ns + 1
        page = self.site / "protocols/index.html" if (self.site / "protocols/index.html").exists() else self.site / "index.html"
        os.utime(page, ns=(later, later))
        said = self.deploy("--publish", expected=2)
        self.assertIn("the last build of the site did not finish", said)
        self.assertIn(page.name, said)
        self.assertFalse(self.web.exists())
        publication_state.mark_build_finished(self.site)
        self.deploy("--publish")
        (self.site / publication_state.BUILD_FINISHED).unlink()
        self.assertIn("nothing says that a build of the site finished", self.deploy("--publish", expected=2))


class DryRunTests(DeployTestCase):
    # Value: protects=looking first is safe; fails_when=a run without --publish writes anything here or on the server; why_new=the run is made to be tried; seam=main, every file and time before and after; no_claim=none
    def test_without_publish_nothing_changes(self) -> None:
        for published in (False, True):
            before = self.everything()
            output = self.deploy()
            self.assertEqual(self.everything(), before)
            self.assertIn("16 files", output)
            self.assertIn("Nothing was changed", output)
            if not published:
                self.deploy("--publish")

    # Value: protects=the dry run says what a publish would do; fails_when=a new, changed or removed page is missing from its list, or an unchanged one is in it; why_new=it is the only look before the switch; seam=main's output over a site that is online; no_claim=none
    def test_it_names_what_would_change(self) -> None:
        self.deploy("--publish")
        self.fill({"bundestag.html": "neu", "bills/index.html": "<p>Gesetze!</p>", "votes/index.html": PAGES["votes/index.html"]})
        (self.site / "assets/site.0123456789ab.js").unlink()
        output = self.deploy()
        self.assertIn("1 new: bundestag.html\n", output)
        self.assertIn("1 changed: bills/index.html\n", output)
        self.assertIn("1 removed: assets/site.0123456789ab.js\n", output)

    # Value: protects=the checks can be tried before there is a server; fails_when=the dry run stops for want of the settings file; why_new=the account is made last; seam=main's exit code and output; no_claim=none
    def test_it_runs_without_settings(self) -> None:
        self.settings.unlink()
        output = self.deploy()
        self.assertIn("16 files", output)
        self.assertIn("deploy.json", output)
        self.assertIn("no settings file", self.deploy("--publish", expected=2))


class GoingOnlineTests(DeployTestCase):
    # Value: protects=an update sends and stores only what changed, and the version before stays; fails_when=each upload fills the host's space with whole copies, or every file is sent again; why_new=a build rewrites every file, so times say nothing; seam=main twice with a real rsync, the server folder; no_claim=the speed of a real line
    def test_an_update_sends_only_changed_files_and_keeps_one_old_version(self) -> None:
        self.deploy("--publish")
        self.assertTrue(self.web.is_symlink())
        first = self.web.resolve()
        self.fill({**PAGES, "bills/index.html": "<p>Gesetze!</p>"})
        for name in PAGES:
            os.utime(self.site / name, (1, 1))
        self.assertIn("16 files, 1 of them sent", self.deploy("--publish"))
        second = self.web.resolve()
        self.assertEqual(self.files(self.web), {**PAGES, "bills/index.html": "<p>Gesetze!</p>"})
        self.assertEqual(self.files(first), PAGES)
        self.assertEqual((first / "index.html").stat().st_ino, (second / "index.html").stat().st_ino)
        (self.site / "database.html").unlink()
        self.deploy("--publish")
        self.assertNotIn("database.html", self.files(self.web))
        self.assertEqual(sorted(path.name for path in second.parent.iterdir()), [second.name, self.web.resolve().name])

    # Value: protects=the web server may read what was sent; fails_when=a file keeps the rights it has on this computer; why_new=the host asks for 0755 and 0644 (its manual); seam=main with a real rsync, the rights on the server; no_claim=who owns the files there
    def test_folders_and_files_are_readable_by_the_web_server(self) -> None:
        (self.site / "index.html").chmod(0o600)
        (self.site / "votes").chmod(0o700)
        umask = os.umask(0o077)
        self.addCleanup(os.umask, umask)
        self.deploy("--publish")
        version = self.web.resolve()
        rights = {path.stat().st_mode & 0o777 for path in version.rglob("*") if path.is_file()}
        self.assertEqual(rights, {0o644})
        self.assertEqual({path.stat().st_mode & 0o777 for path in (version.parent, version, *version.rglob("*")) if path.is_dir()}, {0o755})

    # Value: protects=what the host put into the web folder is moved aside once, not deleted; fails_when=the first upload destroys it, or mixes with it; why_new=a new account starts with a plain folder; seam=main with a real rsync, the server folder; no_claim=that the host lets the folder be renamed
    def test_a_plain_web_folder_is_moved_aside(self) -> None:
        self.web.mkdir()
        (self.web / "willkommen.html").write_text("Uberspace")
        self.assertIn("html-before", self.deploy("--publish"))
        self.assertEqual(self.files(self.web), PAGES)
        self.assertEqual(self.files(self.www / "html-before"), {"willkommen.html": "Uberspace"})
        self.web.unlink()
        self.web.mkdir()
        for args in (("--publish",), ()):  # the dry run says it too
            before = self.calls()
            self.assertIn("html-before", self.deploy(*args, expected=2))
            self.assertEqual(self.calls(), before + 1)
        self.web.rmdir()
        self.web.write_text("a file")
        for args in (("--publish",), ()):
            self.assertIn("neither", self.deploy(*args, expected=2))

    # Value: protects=a link the host or a person made is not replaced unseen; fails_when=the script takes any link for its own, reports success and visitors see nothing new; why_new=review of 2026-12-19; seam=main with a real rsync, both with and without --publish; no_claim=which folder a host serves
    def test_a_link_the_script_did_not_make_is_refused(self) -> None:
        (self.www / "real").mkdir()
        self.web.symlink_to("real")
        for args in ((), ("--publish",)):
            self.assertIn("real", self.deploy(*args, expected=2))
        self.assertEqual(os.readlink(self.web), "real")
        self.assertEqual([path.name for path in self.www.iterdir() if path.name not in ("html", "real")], [])

    # Value: protects=the version that was online can still be gone back to after a rollback by hand; fails_when=the slash the Tab key adds hides it and the next upload deletes it; why_new=review of 2026-12-19; seam=main after a link set by hand as the README says; no_claim=none
    def test_a_rollback_by_hand_is_understood(self) -> None:
        self.deploy("--publish")
        first = self.web.resolve().name
        self.fill({"bundestag.html": "neu"})
        self.deploy("--publish")
        self.web.unlink()
        self.web.symlink_to(f"html-versions/{first}/")
        self.deploy("--publish")
        self.assertEqual(sorted(path.name for path in (self.www / "html-versions").iterdir()), [first, self.web.resolve().name])

    # Value: protects=the version to go back to survives a publish that changes nothing; fails_when=running it again, as README says to after a lost connection, leaves two versions with the same content; why_new=review of 2026-12-19, an upload also fetches the totals, so unchanged ones happen; seam=main twice with a real rsync, the server folder; no_claim=none
    def test_publishing_the_same_site_again_keeps_the_version_before(self) -> None:
        self.deploy("--publish")
        first = self.web.resolve()
        self.fill({"bills/index.html": "<p>Kaputt</p>"})
        self.deploy("--publish")
        second = self.web.resolve()
        self.assertIn("is online already", self.deploy("--publish"))
        self.assertEqual(self.web.resolve(), second)
        self.assertEqual(self.files(first), PAGES)
        self.assertTrue((self.home / "open-parlament" / "visit_totals.py").exists())

    # Value: protects=a site whose version was deleted by hand on the server can be published again; fails_when=the comparison with what is online ends the run because there is nothing to compare with; why_new=review of 2026-12-19; seam=main with the version folder gone and the link left; no_claim=none
    def test_a_link_to_a_deleted_version_does_not_stop_the_next_upload(self) -> None:
        self.deploy("--publish")
        shutil.rmtree(self.web.resolve())
        self.assertIn("Nothing is online", self.deploy())
        self.deploy("--publish")
        self.assertEqual(self.files(self.web), PAGES)

    # Value: protects=the old versions outlive a mistake made by hand on the server; fails_when=the link names no version, so nothing counts as the one before, and the next upload deletes them all; why_new=red team of 2026-12-19; seam=main with two versions there and the link mistyped, gone, or replaced by the host's folder; no_claim=none
    def test_no_old_version_is_deleted_when_the_link_names_none(self) -> None:
        self.web.mkdir()
        for mistake in ("mistyped", "gone", "folder"):
            with self.subTest(mistake=mistake):
                for text in ("gut", f"kaputt {mistake}"):
                    self.fill({"puls.html": text})
                    self.deploy("--publish")
                there = {path.name for path in (self.www / "html-versions").iterdir()}
                self.web.unlink()
                if mistake == "mistyped":
                    self.web.symlink_to("html-versions/20261220T090099Z")
                elif mistake == "folder":
                    (self.www / "html-before").rename(self.web)
                self.fill({"puls.html": f"neu {mistake}"})
                self.deploy("--publish")
                self.assertLessEqual(there, {path.name for path in (self.www / "html-versions").iterdir()})
                self.assertEqual(self.files(self.web)["puls.html"], f"neu {mistake}")

    # Value: protects=the pages online while an upload that was cut off is taken up again; fails_when=a file of the unfinished version, shared with the version online, is written to in place; why_new=red team of 2026-12-19, macOS's rsync on the server empties it; seam=main cut off after the upload, then run with that page changed; no_claim=which rsync the host has
    def test_taking_up_an_upload_does_not_touch_the_version_online(self) -> None:
        self.deploy("--publish")
        first = self.web.resolve()
        self.fill({"puls.html": "neu"})
        with mock.patch.dict(os.environ, {"DURING_UPLOAD": f"echo x > '{self.site}/votes/index.html'"}):
            self.deploy("--publish", expected=2)  # uploaded, not switched over
        self.fill({"votes/index.html": PAGES["votes/index.html"], "bills/index.html": "<p>Gesetze!</p>"})
        self.deploy("--publish")
        self.assertEqual(self.files(first), PAGES)
        self.assertEqual(self.files(self.web), {**PAGES, "puls.html": "neu", "bills/index.html": "<p>Gesetze!</p>"})

    # Value: protects=visitors see a whole version at any moment, and a broken upload is made good by the next; fails_when=a connection lost at any step leaves a mixed or missing site; why_new=home connections drop; seam=main with the stand-in server cut off before and after each call; no_claim=a server that stops in the middle of one script
    def test_a_lost_connection_never_leaves_a_mixed_site(self) -> None:
        new = {**PAGES, "bills/index.html": "<p>Gesetze!</p>", "bundestag.html": "neu"}
        self.deploy("--publish")
        start = self.calls()
        self.fill(new)
        self.deploy("--publish")
        steps = self.calls() - start
        self.assertGreater(steps, 4)
        for step in range(1, steps + 1):
            for when in ("", "+"):
                with self.subTest(step=step, when=when):
                    self.fill(PAGES)
                    (self.site / "bundestag.html").unlink(missing_ok=True)
                    self.deploy("--publish")
                    self.fill({**new, "votes/kurz.html": "nur in diesem Versuch"})
                    with mock.patch.dict(os.environ, {"FAIL_AT": f"{self.calls() + step}{when}"}):
                        self.deploy("--publish", expected=2)
                    self.assertIn(self.files(self.web), (PAGES, {**new, "votes/kurz.html": "nur in diesem Versuch"}))
                    (self.site / "votes/kurz.html").unlink()
                    self.deploy("--publish")
                    self.assertEqual(self.files(self.web), new)

    # Value: protects=a build running during the upload cannot put half its pages online; fails_when=a page written after the checks is switched over unchecked; why_new=the daily update replaces the site folder; seam=main with the site changed while rsync runs; no_claim=none
    def test_a_site_that_changes_during_the_upload_is_not_switched_over(self) -> None:
        self.deploy("--publish")
        self.fill({"bills/index.html": "<p>Gesetze!</p>"})
        with mock.patch.dict(os.environ, {"DURING_UPLOAD": f"echo halb > '{self.site}/votes/index.html'"}):
            self.assertIn("changed during the upload", self.deploy("--publish", expected=2))
        self.assertEqual(self.files(self.web), PAGES)

    # Value: protects=two uploads cannot work in one folder; fails_when=a second run starts while one is at work; why_new=both write to the same folder on the server; seam=main with the lock held; no_claim=an upload from another computer; the site lies outside .context, so a lock beside the site would not be seen
    def test_a_second_upload_at_the_same_time_is_refused(self) -> None:
        work = self.work / ".context" / "site-deploy"
        work.mkdir(parents=True)
        with (work / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("another upload", self.deploy("--publish", expected=2))
        self.assertEqual(self.calls(), 0)


class SettingsTests(DeployTestCase):
    # Value: protects=a typo in the settings cannot reach a shell or the wrong folder; fails_when=a value with a space, a quote, an option or a way out of its folder is used; why_new=the values go into commands on the server; seam=main's exit code and output, no call to the server; no_claim=that the server named is the right one
    def test_settings_it_cannot_use_are_refused(self) -> None:
        good = json.loads(self.settings.read_text())
        bad = [
            "null", "[]", "{", "[" * 200_000, "", '"x"', '{"host": NaN}', json.dumps({"host": "server.example.org"}), json.dumps({**good, "password": "x"}),
            *(json.dumps({**good, key: value}) for key, values in {
                "host": (None, "", "-oProxyCommand=x", "a b", "a;b", "h/../x", "user@h", 5, "ä.de"),
                "user": (None, "", "-l", "a b", "$(id)", "a@b", []),
                "port": (None, "22", 0, 70000, True, 22.5),
                "web_folder": (None, "", "html", "/", "/www", "/var/../etc", "/var/www/", "/var//www/html", "/var/www/h t", "/var/www/$x", "/var/www/'x", "/var/www/html\n", 3),
                "job_folder": (None, "", "../x", "a b", "/", "-x", 1),
            }.items() for value in values),
        ]
        for text in bad:
            with self.subTest(text=text[:200]):
                self.settings.write_text(text)
                self.assertIn("deploy.json", self.deploy("--publish", expected=2))
                self.assertIn("deploy.json", self.deploy(expected=2))
        self.assertEqual(self.calls(), 0)

    # Value: protects=the totals never lie where everybody can read them, nor where the next upload deletes them; fails_when=a job folder given from the home folder, or through a link, ends in the web folder; why_new=review of 2026-12-19, the settings file alone cannot show it; seam=main with the web folder inside the home folder; no_claim=other public folders of the host
    def test_a_job_folder_inside_the_web_folder_is_refused(self) -> None:
        web = self.home / "html"
        (self.home / "kurz").symlink_to("html")
        for published in (False, True):
            for job in ("html", "html/stats", "html-versions/stats", f"{web}/stats", str(self.home / "kurz" / "stats")):
                with self.subTest(job=job, published=published):
                    self.settings.write_text(json.dumps({"host": "server.example.org", "user": "op", "web_folder": str(web), "job_folder": job}))
                    for args in (("--publish",), ()):
                        self.assertIn("job_folder", self.deploy(*args, expected=2))
            self.settings.write_text(json.dumps({"host": "server.example.org", "user": "op", "web_folder": str(web), "job_folder": "stats/tage"}))
            self.deploy("--publish")
        self.assertTrue((self.home / "stats/tage/visit_totals.py").exists())

    # Value: protects=the totals folder itself is not the public one; fails_when=the web folder is the folder "totals" inside the job folder, so the job writes into the site and the next upload drops its only copy; why_new=Codex review of 2026-12-20, only the job folder was compared; seam=main before and after a first version is online; no_claim=none
    def test_a_web_folder_where_the_totals_go_is_refused(self) -> None:
        web = self.home / "open-parlament" / "totals"
        self.settings.write_text(json.dumps({"host": "server.example.org", "user": "op", "web_folder": str(web)}))
        for args in ((), ("--publish",)):
            self.assertIn("job_folder", self.deploy(*args, expected=2))
        self.assertFalse(web.parent.exists())

    # Value: protects=a server whose login prints a line is said in words; fails_when=the answer is taken apart by line number and the run ends in a traceback; why_new=review of 2026-12-19, bash reads .bashrc for a command over SSH too; seam=main with a stand-in server that greets; no_claim=that Uberspace prints anything
    def test_a_server_that_prints_a_greeting_is_reported(self) -> None:
        program = self.work / "bin" / "ssh"
        program.write_text(SSH.replace('cd "$SERVER_HOME"', 'echo "Willkommen"\ncd "$SERVER_HOME"', 1))
        for args in ((), ("--publish",)):
            output = self.deploy(*args, expected=2)
            self.assertIn("Willkommen", output)
            self.assertIn(".bashrc", output)
        self.assertFalse(self.web.exists())

    # Value: protects=a server that cannot be reached is said in words; fails_when=ssh's failure ends in a traceback or looks like a publish; why_new=the key or the address is wrong the first time; seam=main's exit code and output; no_claim=ssh's own messages
    def test_a_server_that_refuses_is_reported(self) -> None:
        with mock.patch.dict(os.environ, {"FAIL_AT": "1"}):
            self.assertIn("Connection refused", self.deploy("--publish", expected=2))
        self.settings.write_text(json.dumps({"host": "server.example.org", "user": "op", "web_folder": str(self.web)}))
        self.deploy("--publish")
        self.assertIn("-p 22 ", (self.work / "server" / "ssh.log").read_text().splitlines()[-1])


class TotalsTests(DeployTestCase):
    def day(self, date: str, requests: int) -> str:
        return json.dumps({"date": date, "requests": requests, "views": {"puls.html": requests}}, indent=1) + "\n"

    # Value: protects=the daily totals, which exist only on the server, are copied here with each upload; fails_when=they are not fetched, a day the server lost is deleted here, or a smaller count replaces a larger; why_new=the raw log is gone after seven days; seam=main with a real rsync, the local totals folder; no_claim=a disk failure here
    def test_the_totals_are_copied_back(self) -> None:
        remote, local = self.home / "open-parlament" / "totals", self.work / ".context" / "site-deploy" / "totals"
        self.assertIn("once the daily job is set up", self.deploy("--publish"))
        remote.mkdir()  # the job ran, and kept nothing: nobody reads its log on the server
        output = self.deploy("--publish")
        self.assertIn("kept no totals", output)
        self.assertIn("open-parlament/totals.log", output)
        self.assertNotIn("is set up", output)
        (remote / "2026-12-18.json").write_text(self.day("2026-12-18", 5))
        (remote / "2026-12-19.json").write_text(self.day("2026-12-19", 7))
        self.assertIn("2 days copied, the newest 2026-12-19", self.deploy("--publish"))
        (remote / "2026-12-18.json").unlink()
        (remote / "2026-12-19.json").write_text(self.day("2026-12-19", 2))
        (remote / "2026-12-20.json").write_text(self.day("2026-12-20", 1))
        self.deploy("--publish")
        self.assertEqual(self.files(local), {
            f"{date}.json": self.day(date, number) for date, number in (("2026-12-18", 5), ("2026-12-19", 7), ("2026-12-20", 1))})

    # Value: protects=a broken totals file does not pass for a kept one, nor write outside its folder; fails_when=what the server sends is trusted as it is; why_new=the files come from another computer; seam=main's exit code and output; no_claim=none
    def test_totals_that_are_broken_are_reported_after_the_site_is_online(self) -> None:
        remote = self.home / "open-parlament" / "totals"
        remote.mkdir(parents=True)
        (remote / "2026-12-18.json").write_text("{")
        (remote / "2026-12-19.json").write_text(self.day("../../../weg", 1))
        (remote / "2026-12-20.json").write_text(self.day("2026-12-20", 1))
        output = self.deploy("--publish", expected=2)
        self.assertIn("The site is online", output)
        self.assertIn("2026-12-18.json", output)
        self.assertIn("2026-12-19.json", output)
        self.assertEqual(self.files(self.web), PAGES)
        self.assertEqual(list(self.files(self.work / ".context" / "site-deploy" / "totals")), ["2026-12-20.json"])
        self.assertFalse((self.work / "weg.json").exists())

    # Value: protects=the server runs the job of this version of the code; fails_when=the script is missing there or an old one stays; why_new=the job is one file copied over; seam=main with a real rsync, then the copied script run over a log; no_claim=that a timer runs it
    def test_the_job_is_sent_and_runs_there(self) -> None:
        self.settings.write_text(json.dumps({**json.loads(self.settings.read_text()), "job_folder": "zahlen"}))
        self.deploy("--publish")
        job = self.home / "zahlen" / "visit_totals.py"
        self.assertEqual(job.read_bytes(), (_support.SCRIPTS / "visit_totals.py").read_bytes())
        job.write_text("old")
        self.deploy("--publish")
        self.assertEqual(job.read_bytes(), (_support.SCRIPTS / "visit_totals.py").read_bytes())


if __name__ == "__main__":
    unittest.main()
