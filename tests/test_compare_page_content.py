"""scripts/compare_page_content.py reports what a restyle must not move, through main() with captured output."""

from __future__ import annotations

import contextlib
import hashlib
import io
import random
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_demo_site as demo
import compare_page_content as compare
from render.components.charts import chart_key
from render.components.lists import fact_list, share_line, tally
from render.components.votes import Counts, strip

KINDS = r"text|label|link|data|state|cell|id|style|number"


def run_cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = compare.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


def compare_pages(old: str, new: str, *flags: str) -> tuple[int, str, str]:
    """Two page files holding ``old`` and ``new`` markup, compared."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "old.html").write_text(old, encoding="utf-8")
        (Path(tmp) / "new.html").write_text(new, encoding="utf-8")
        return run_cli(Path(tmp) / "old.html", Path(tmp) / "new.html", *flags)


def differences(output: str) -> list[tuple[str, str]]:
    """The (kind, detail) of every difference line of a report."""
    return [(m[1], m[2]) for m in re.finditer(rf"^  ({KINDS}): (.*)$", output, re.M)]


def kinds(old: str, new: str, *flags: str) -> list[str]:
    code, out, err = compare_pages(old, new, *flags)
    found = [kind for kind, _ in differences(out)]
    if found and code != 1:
        raise AssertionError(f"differences with exit code {code}: {out}{err}")
    if not found and code != 0:
        raise AssertionError(f"no difference but exit code {code}: {out}{err}")
    return found


class TextTests(unittest.TestCase):
    def test_the_same_page_reports_nothing_and_exits_0(self) -> None:
        code, out, err = compare_pages("<p>SPD 12</p>", "<p>SPD 12</p>")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No difference", out)
        self.assertEqual(differences(out), [])

    def test_a_changed_figure_is_one_difference_naming_old_and_new(self) -> None:
        code, out, _ = compare_pages("<p>SPD: <b>12</b> Reden</p>", "<p>SPD: <b>13</b> Reden</p>")
        self.assertEqual(code, 1)
        [(kind, detail)] = differences(out)
        self.assertEqual(kind, "text")
        self.assertIn("12", detail)
        self.assertIn("13", detail)
        self.assertIn("SPD", detail)  # a few words of context

    def test_a_changed_label_word_is_reported(self) -> None:
        self.assertEqual(kinds("<p>Ergebnis: angenommen</p>", "<p>Ergebnis: abgelehnt</p>"), ["text"])

    def test_added_and_removed_words_are_differences(self) -> None:
        self.assertEqual(kinds("<p>a b c d e f</p>", "<p>a b c d e f g h</p>"), ["text"])
        self.assertEqual(kinds("<p>a b c d e f g h</p>", "<p>a b c d e f</p>"), ["text"])

    def test_whitespace_nbsp_thin_spaces_and_line_breaks_are_normalised(self) -> None:
        old = "<p>12 Reden in dieser Sitzung</p><p>SPD : 3</p>"
        new = "<p>12&nbsp;Reden   in\n\t dieser\nSitzung</p>\n\n<p>SPD :&#8239;3</p>"
        self.assertEqual(kinds(old, new), [])

    def test_a_wrapper_element_a_layout_class_and_a_stylesheet_are_not_content(self) -> None:
        old = (
            '<html><head><title>T</title><link rel="stylesheet" href="a.css"><style>p{color:red}</style></head>'
            '<body><p class="card">SPD 12</p></body></html>'
        )
        new = (
            '<html><head><title>T</title><link rel="stylesheet" href="b/other.css"><style>.x{--c:blue}</style></head>'
            '<body><div class="page"><section class="grid wide"><p class="panel">SPD 12</p></section></div></body></html>'
        )
        self.assertEqual(kinds(old, new), [])

    def test_text_after_the_last_tag_counts(self) -> None:
        self.assertEqual(kinds("<p>a</p>Ende 1", "<p>a</p>Ende 2"), ["text"])

    def test_title_and_details_text_count(self) -> None:
        self.assertEqual(kinds("<title>Sitzung 1</title>", "<title>Sitzung 2</title>"), ["text"])
        self.assertEqual(
            kinds("<details><summary>Mehr</summary>versteckt 5</details>", "<details><summary>Mehr</summary>versteckt 6</details>"),
            ["text"],
        )

    def test_a_word_split_by_a_tag_stays_two_words(self) -> None:
        # An element boundary ends a token: "Carolin" <em>nein</em> is not one word.
        self.assertEqual(kinds("<p>Carolin<em>nein</em></p>", "<p>Carolin <em>nein</em></p>"), [])
        self.assertEqual(kinds("<p>Carolin<em>nein</em></p>", "<p>Carolinnein</p>"), ["text"])

    # Value: protects=text a comment splits reads as the one run a browser shows; fails_when=each text piece around a comment is cut into tokens on its own, so "1<!-- -->2" (shown "12") equals "1 2"; why_new=no test put a comment inside text; seam=none; no_claim=none beyond protects
    def test_text_split_by_a_comment_is_one_run(self) -> None:
        self.assertEqual(kinds("<p>1<!-- note -->2</p>", "<p>12</p>"), [])
        self.assertEqual(kinds("<p>1<!-- note -->2</p>", "<p>1 2</p>"), ["text"])

    def test_table_cells_are_not_run_together(self) -> None:
        def cells(*values) -> str:
            return "<table><tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr></table>"
        self.assertEqual(kinds(cells("1", "23"), cells("12", "3")), ["text"])
        # 23 moved into the first cell: both cells now cover other text.
        self.assertEqual(kinds(cells("1", "23"), cells("1 23", "")), ["text", "cell", "cell"])
        self.assertEqual(kinds(cells("1", "23"), cells("1", "23")), [])

    def test_an_empty_cell_is_content(self) -> None:
        def cells(*values) -> str:
            return "<table><tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr></table>"
        self.assertEqual(kinds(cells("a", "b", "c"), cells("a", "", "c")), ["text"])
        self.assertEqual(kinds(cells("a", "", "c"), cells("a", "<span></span>", "c")), [])
        # Value: protects=an empty header cell is a token too, so a header that moves to another column is a difference; fails_when=th is dropped from the cell tags and only td yields the empty-cell token; why_new=the rows above use td only; seam=none; no_claim=none beyond protects
        header = "<table><tr><th></th><th>Ja</th></tr></table>"
        self.assertEqual(kinds(header, header.replace("<th></th><th>Ja</th>", "<th>Ja</th><th></th>")), ["text"])

    def test_a_figure_moved_between_cells_with_text_is_reported(self) -> None:
        def row(header, cell) -> str:
            return f'<table><tr><th scope="row">{header}</th><td class="num">{cell}</td></tr></table>'
        found = kinds(row("KW 51 2026", "12"), row("KW 51", "2026 12"))
        self.assertTrue(found)
        self.assertEqual(set(found), {"cell"})
        self.assertEqual(kinds(row("KW 51 2026", "12"), row("<span>KW 51 2026</span>", "<b>12</b>")), [])
        self.assertEqual(kinds(row("KW 51 2026", "12"), '<table><tr><td>KW 51 2026</td><td>12</td></tr></table>'), ["cell"])

    # Value: protects=a figure that moves into another table row is a difference even when every cell keeps its text; fails_when=only td/th are placed and tr is not; why_new=the review of 2026-12-18 found KW 51 and its 7 regrouped in render_sparkline_table's shape exit 0; seam=none; no_claim=li and thead/tbody boundaries
    def test_a_cell_moved_into_another_row_is_reported(self) -> None:
        old = "<table><tr><th>KW 50</th><td>12</td></tr><tr><th>KW 51</th><td>7</td></tr></table>"
        regrouped = "<table><tr><th>KW 50</th><td>12</td><th>KW 51</th></tr><tr><td>7</td></tr></table>"
        self.assertEqual(set(kinds(old, regrouped)), {"cell"})
        wrapped = old.replace("<td>12</td>", "<td><b>12</b></td>").replace("<table>", '<table class="x"><tbody>')
        self.assertEqual(kinds(old, wrapped), [])

    def test_script_style_and_dev_only_text_is_not_compared(self) -> None:
        old = '<p>a</p><script>var n = 1;</script><div class="dev-only">API 12</div><style>p{}</style>'
        new = '<p>a</p><script>var n = 2;</script><div class="x dev-only">API 99</div><style>q{}</style>'
        self.assertEqual(kinds(old, new), [])


class WalkTests(unittest.TestCase):
    def test_two_edits_far_apart_are_two_differences(self) -> None:
        body = " ".join(f"w{i}" for i in range(40))
        old = f"<p>12 {body} 7</p>"
        new = f"<p>13 {body} 8</p>"
        code, out, _ = compare_pages(old, new)
        self.assertEqual((code, [kind for kind, _ in differences(out)]), (1, ["text", "text"]))

    def test_an_inserted_stretch_is_one_difference_and_the_rest_still_lines_up(self) -> None:
        body = " ".join(f"w{i}" for i in range(30))
        old = f"<p>{body} 12</p>"
        new = f"<p>neu eingefügte Zeile {body} 13</p>"
        self.assertEqual(kinds(old, new), ["text", "text"])

    def test_after_a_long_inserted_or_deleted_stretch_the_rest_still_lines_up(self) -> None:
        pills = (
            '<div>Antrag A <span class="vote-result-accepted"></span></div>'
            '<div>Antrag B <span class="vote-result-rejected"></span></div>'
        )
        swapped = pills.replace("accepted", "@").replace("rejected", "accepted").replace("@", "rejected")
        for length in (500, 5000):
            stretch = " ".join(f"neu{i}" for i in range(length))
            with self.subTest(inserted=length):
                self.assertEqual(kinds(f"<p>Kopf</p>{pills}", f"<p>Kopf {stretch}</p>{swapped}"), ["text", "state", "state"])
            with self.subTest(deleted=length):
                self.assertEqual(kinds(f"<p>Kopf {stretch}</p>{pills}", f"<p>Kopf</p>{swapped}"), ["text", "state", "state"])

    # Value: protects=a link, data value, state and id after inserted or deleted text keep their place: only the text is reported; fails_when=PlaceMap stops shifting places after a change by the length it added or removed; why_new=every placed test either changes no token count before the entry or swaps the entries anyway; seam=none; no_claim=none beyond protects
    def test_entries_after_inserted_or_deleted_text_keep_their_place(self) -> None:
        row = '<p>vor <a href="#x" data-id="7" id="r1" class="muted">mehr</a> Ende</p>'
        short, longer = f"<p>Kopf</p>{row}", f"<p>Kopf neu eingefügt hier</p>{row}"
        self.assertEqual(kinds(short, longer), ["text"])
        self.assertEqual(kinds(longer, short), ["text"])

    def test_texts_that_never_agree_again_are_one_difference(self) -> None:
        old = "<p>" + "alpha " * 500 + "</p>"
        new = "<p>" + "beta " * 500 + "</p>"
        code, out, _ = compare_pages(old, new)
        self.assertEqual(code, 1)
        [(kind, detail)] = differences(out)
        self.assertEqual(kind, "text")
        self.assertIn("alpha", detail)
        self.assertIn("beta", detail)
        self.assertIn("500 words", detail)

    def test_every_difference_is_found_in_a_long_page(self) -> None:
        words = [f"w{i}" for i in range(20000)]
        edited = list(words)
        for index in (10, 5000, 12000, 19999):
            edited[index] = "X" + edited[index]
        code, out, _ = compare_pages(f"<p>{' '.join(words)}</p>", f"<p>{' '.join(edited)}</p>")
        self.assertEqual((code, len(differences(out))), (1, 4))


    def test_a_difference_is_reported_exactly_when_the_words_differ(self) -> None:
        rng = random.Random(20261217)
        for _ in range(120):
            old = [rng.choice("abcde") for _ in range(rng.randint(0, 25))]
            new = list(old)
            for _ in range(rng.randint(0, 3)):
                where = rng.randint(0, len(new))
                new[where:where + rng.randint(0, 3)] = [rng.choice("abcdex") for _ in range(rng.randint(0, 3))]
            code, out, _ = compare_pages(f"<p>{' '.join(old)}</p>", f"<p>{' '.join(new)}</p>")
            self.assertEqual(code, 0 if old == new else 1, (old, new, out))


class HostileInputTests(unittest.TestCase):
    def test_long_runs_in_text_and_attributes_take_linear_time(self) -> None:
        digits = "1" * 100_000
        hostile = (
            f'<p style="width:{digits}">{digits} {"1." * 50_000} {"-" * 100_000} {"&amp;" * 50_000}</p>'
            f'<a href="{"a" * 100_000}" title="{digits}" data-x="{digits}">{"a " * 50_000}</a>'
            f'<meta http-equiv="refresh" content="url={"=" * 100_000}">'
        )
        started = time.process_time()
        code, _, _ = compare_pages(hostile, hostile + " ")
        self.assertEqual(code, 0)
        # gstack-timing-ok: the bound is the contract, a backtracking regex takes minutes on this page
        self.assertLess(time.process_time() - started, 10)

    # Value: protects=many elements without text in one owner, nested or side by side, are placed and matched in linear time; fails_when=each element looks through every group or every equal bar, or copies its ancestors; why_new=40,000 nested bars took minutes before the group pass and the slot index; seam=none; no_claim=none beyond protects
    def test_many_bars_without_text_in_one_owner_take_linear_time(self) -> None:
        n = 40_000
        nested = '<p>x<span class="mini-bars">' + "".join(f'<i style="width:{i % 100}%">' for i in range(n)) + "</i>" * n + "</span></p>"
        pairs = "<p>x" + '<span><i style="width:1%"></i><i style="width:2%"></i></span>' * n + "</p>"
        started = time.process_time()
        self.assertEqual(kinds(nested, nested + " "), [])
        self.assertEqual(kinds(pairs, pairs + " "), [])
        # gstack-timing-ok: the bound is the contract, a quadratic placement takes minutes on these pages
        self.assertLess(time.process_time() - started, 20)

    def test_a_deeply_nested_page_is_compared(self) -> None:
        deep = "<div>" * 20_000 + "12"
        self.assertEqual(kinds(deep, deep.replace("12", "13")), ["text"])


class ReportTests(unittest.TestCase):
    def test_more_than_25_differences_of_a_kind_say_how_many_are_left_out(self) -> None:
        sep = " ".join(f"s{i}" for i in range(5))
        old = "".join(f"<p>{sep} {i}</p>" for i in range(40))
        new = "".join(f"<p>{sep} {i}x</p>" for i in range(40))
        code, out, _ = compare_pages(old, new)
        self.assertEqual(code, 1)
        self.assertEqual(len(differences(out)), 25)
        self.assertIn("15 more text differences not shown", out)
        self.assertIn("40 differences", out)

    def test_the_summary_counts_pages_and_differences(self) -> None:
        _, out, _ = compare_pages("<p>a 1</p>", "<p>a 2</p>")
        self.assertIn("1 page compared, 1 with differences, 1 difference", out)


class LabelTests(unittest.TestCase):
    def test_a_changed_title_figure_or_hover_text_or_date_is_reported(self) -> None:
        for attr, old, new in (
            ("title", "SPD: 12", "SPD: 13"),
            ("data-tip", "3 von 41 Reden in dieser Sitzung", "4 von 41 Reden in dieser Sitzung"),
            ("aria-label", "Sitzung 12", "Sitzung 13"),
            ("alt", "Diagramm A", "Diagramm B"),
            ("placeholder", "Suche", "Finden"),
        ):
            with self.subTest(attr=attr):
                self.assertEqual(kinds(f'<span {attr}="{old}">x</span>', f'<span {attr}="{new}">x</span>'), ["label"])
        self.assertEqual(kinds('<time datetime="2026-12-14">14.12.</time>', '<time datetime="2026-12-15">14.12.</time>'), ["label"])

    def test_which_attribute_holds_a_label_does_not_matter(self) -> None:
        self.assertEqual(kinds('<span title="SPD: 12">x</span>', '<span data-tip="SPD: 12">x</span>'), [])
        self.assertEqual(kinds('<span title="SPD:  12">x</span>', '<span aria-label="SPD:&nbsp;12">x</span>'), [])

    def test_a_label_moved_to_another_cell_is_reported(self) -> None:
        self.assertEqual(kinds('<table><tr><td title="SPD: 12">a</td><td>b</td></tr></table>',
                               '<table><tr><td>a</td><td title="SPD: 12">b</td></tr></table>'), ["label"])

    def test_a_label_moved_from_one_bar_to_the_next_is_reported(self) -> None:
        def top(first, second) -> str:
            return (f'<div><label>Redeanteil</label><div class="bar"{first}><span style="width:66.67%"></span></div><p>2 von 3</p></div>'
                    f'<div><label>Textumfang</label><div class="bar alt"{second}><span style="width:80.56%"></span></div><p>5 von 9</p></div>')
        tip = ' title="2 von 3 Reden in dieser Sitzung"'
        self.assertEqual(kinds(top(tip, ""), top("", tip)), ["label"])
        self.assertEqual(kinds(top(tip, ""), top(tip, "")), [])

    def test_two_bars_of_one_row_that_swap_labels_are_reported(self) -> None:
        self.assertEqual(kinds('<p>x<i title="a 1"></i><i title="b 2"></i></p>',
                               '<p>x<i title="b 2"></i><i title="a 1"></i></p>'), ["label", "label"])

    def test_a_label_may_move_between_a_track_and_its_fill_or_a_wrapper(self) -> None:
        track = '<div class="bar" title="2 von 3"><span style="width:66.67%"></span></div>'
        fill = '<div class="bar"><span style="width:66.67%" title="2 von 3"></span></div>'
        merged = '<div class="bar" style="width:66.67%" title="2 von 3"></div>'
        for old, new in ((track, fill), (fill, track), (track, merged), (merged, fill)):
            with self.subTest(old=old, new=new):
                self.assertEqual(kinds(f"<p>Anteil {old} 12</p>", f"<p>Anteil {new} 12</p>"), [])
        self.assertEqual(kinds('<td title="SPD: 12">a</td>', '<td><span title="SPD: 12">a</span></td>'), [])
        bar = '<span class="bar" title="SPD: 12"></span>'
        self.assertEqual(kinds(f"<li>{bar}<b>12</b></li>", f"<li><b>12</b>{bar}</li>"), [])

    def test_a_lost_label_is_reported(self) -> None:
        self.assertEqual(kinds('<span title="SPD: 12">x</span>', "<span>x</span>"), ["label"])


class LinkTests(unittest.TestCase):
    def test_a_changed_link_target_is_reported_alone(self) -> None:
        self.assertEqual(kinds('<a href="a.html">mehr</a>', '<a href="b.html">mehr</a>'), ["link"])
        self.assertEqual(kinds('<img src="a.png">', '<img src="b.png">'), ["link"])
        self.assertEqual(kinds('<form action="/a"></form>', '<form action="/b"></form>'), ["link"])

    def test_a_meta_refresh_target_is_a_link(self) -> None:
        def refresh(target) -> str:
            return f'<meta http-equiv="refresh" content="0; url={target}">'
        self.assertEqual(kinds(refresh("a.html"), refresh("b.html")), ["link"])
        self.assertEqual(kinds(refresh("a.html"), refresh("a.html")), [])

    # Value: protects=a refresh target is read whole, semicolons and quotes as the browser reads them; fails_when=the target is cut at its first ";"; why_new=no refresh target held a ";"; seam=none; no_claim=a refresh without "url="
    def test_a_meta_refresh_target_is_read_whole(self) -> None:
        def refresh(content) -> str:
            return f'<meta http-equiv="refresh" content="{content}">'
        self.assertEqual(kinds(refresh("0; url=/view;id=1"), refresh("0; url=/view;id=2")), ["link"])
        self.assertEqual(kinds(refresh("0; url='a.html'"), refresh("0;URL = a.html")), [])
        self.assertEqual(kinds(refresh("0; url='a;b.html'"), refresh("0; url=a;b.html")), [])

    # Value: protects=an empty href is a link (to the page itself) and only ASCII whitespace is trimmed from a target, as URL parsing does; fails_when=a target is dropped when empty or trimmed with str.strip(); why_new=no test had an empty or space-padded target; seam=none; no_claim=none beyond protects
    def test_an_empty_target_is_a_link_and_only_ascii_whitespace_is_trimmed(self) -> None:
        self.assertEqual(kinds('<a href="">Neu laden</a>', "<a>Neu laden</a>"), ["link"])
        self.assertEqual(kinds('<a href="">Neu laden</a>', '<a href="">Neu laden</a>'), [])
        self.assertEqual(kinds('<a href="/report&#160;">mehr</a>', '<a href="/report">mehr</a>'), ["link"])
        self.assertEqual(kinds('<a href=" /report\n">mehr</a>', '<a href="/report">mehr</a>'), [])

    def test_a_link_that_moves_to_another_row_is_reported(self) -> None:
        def rows(a, b) -> str:
            return f'<ul><li>Alpha <a href="{a}">mehr</a></li><li>Beta <a href="{b}">mehr</a></li></ul>'
        found = kinds(rows("#a", "#b"), rows("#b", "#a"))
        self.assertEqual(set(found), {"link"})
        self.assertEqual(kinds(rows("#a", "#b"), rows("#a", "#b")), [])

    # Value: protects=a link is placed by its end too, so a link that now also covers the next figure is a difference; fails_when=the end check is dropped and a link matches on its start alone; why_new=no link test changes what text a link covers; seam=none; no_claim=none beyond protects
    def test_a_link_that_now_covers_other_text_is_reported(self) -> None:
        self.assertEqual(kinds('<p><a href="#a">SPD</a> 12 CDU 7</p>', '<p><a href="#a">SPD 12</a> CDU 7</p>'), ["link"])
        self.assertEqual(kinds('<p><a href="#a">SPD 12</a> CDU 7</p>', '<p><a href="#a">SPD</a> 12 CDU 7</p>'), ["link"])
        _, out, _ = compare_pages('<p><a href="#a">SPD</a> 12 CDU 7</p>', '<p><a href="#a">SPD 12</a> CDU 7</p>')
        self.assertEqual(differences(out), [("link", '#a now covers "SPD 12" (was "SPD")')])

    def test_an_edited_figure_inside_a_link_is_one_difference(self) -> None:
        self.assertEqual(kinds('<p>Seite <a href="#x">12 Reden</a> hier</p>', '<p>Seite <a href="#x">13 Reden</a> hier</p>'), ["text"])

    def test_a_lost_and_an_added_link_are_reported(self) -> None:
        self.assertEqual(kinds('<p>Quelle <a href="#x">DIP</a></p>', "<p>Quelle DIP</p>"), ["link"])
        self.assertEqual(kinds("<p>Quelle DIP</p>", '<p>Quelle <a href="#x">DIP</a></p>'), ["link"])

    def test_a_target_on_an_element_that_does_not_link_is_not_a_link(self) -> None:
        self.assertEqual(kinds('<p><a href="/x.html">Mehr</a></p>', '<p><span href="/x.html">Mehr</span></p>'), ["link"])
        self.assertEqual(kinds('<img src="/a.png" alt="A">', '<span src="/a.png" title="A"></span>'), ["link"])
        self.assertEqual(kinds('<form action="/s"><p>x</p></form>', '<form action="/s"><p>x</p></form>'), [])

    def test_a_wrapper_that_moves_a_link_with_its_text_is_not_a_difference(self) -> None:
        self.assertEqual(kinds('<p>a <a href="#x">b</a> c</p>', '<div><p>a</p><section><a href="#x">b</a></section><p>c</p></div>'), [])

    def test_stylesheet_icon_and_preload_links_are_not_content(self) -> None:
        old = '<link rel="stylesheet" href="a.css"><link rel="icon" href="a.ico"><link rel="preload" href="a.woff" as="font">'
        new = '<link rel="stylesheet" href="s/b.css"><link rel="shortcut icon" href="b.ico"><link rel="modulepreload" href="b.js">'
        self.assertEqual(kinds(old, new), [])
        self.assertEqual(kinds('<link rel="canonical" href="a">', '<link rel="canonical" href="b">'), ["link"])


class DataTests(unittest.TestCase):
    def test_a_changed_data_value_is_reported_with_its_attribute(self) -> None:
        code, out, _ = compare_pages('<li data-id="1">a</li>', '<li data-id="2">a</li>')
        self.assertEqual(code, 1)
        [(kind, detail)] = differences(out)
        self.assertEqual(kind, "data")
        self.assertIn("data-id", detail)
        # Value: protects=a changed data-* value is paired with the old value of the same attribute, whatever the attribute order; fails_when=the family check is dropped and data-id="1" is shown as becoming data-date="..."; why_new=the case above has one attribute only; seam=none; no_claim=none beyond protects
        code, out, _ = compare_pages('<li data-id="1" data-date="2026-12-14">a</li>', '<li data-date="2026-12-15" data-id="2">a</li>')
        self.assertEqual(code, 1)
        pairs = [detail.split(" (")[0].split(" -> ") for kind, detail in differences(out) if kind == "data"]
        self.assertEqual(len(pairs), 2, out)
        for before, after in pairs:
            self.assertEqual(before.split("=")[0], after.split("=")[0], out)

    def test_a_lost_added_or_moved_data_attribute_is_reported(self) -> None:
        self.assertEqual(kinds('<li data-id="1">a</li>', "<li>a</li>"), ["data"])
        self.assertEqual(kinds("<li>a</li>", '<li data-id="1">a</li>'), ["data"])
        def rows(first, second) -> str:
            return f"<ul><li {first}>a</li><li {second}>b</li></ul>"
        self.assertEqual(set(kinds(rows('data-x="7"', ""), rows("", 'data-x="7"'))), {"data"})

    # Value: protects=a data-* value is compared as the page's script reads it, whitespace included; fails_when=data values are whitespace-squashed like text; why_new=the review of 2026-12-18 found data-search "anna meier" against "anna  meier" exit 0, while the search matches it with includes(q); seam=none; no_claim=none beyond protects
    def test_whitespace_inside_a_data_value_is_content(self) -> None:
        self.assertEqual(kinds('<li data-search="anna meier">a</li>', '<li data-search="anna  meier">a</li>'), ["data"])
        self.assertEqual(kinds('<li data-search="anna meier">a</li>', '<li data-search="anna\u00a0meier">a</li>'), ["data"])
        self.assertEqual(kinds('<li data-search="anna meier">a</li>', '<li  data-search="anna meier"\n>a</li>'), [])
        self.assertEqual(kinds('<li data-search="anna\\xa0meier">a</li>', '<li data-search="anna\u00a0meier">a</li>'), ["data"])

    def test_data_component_is_skipped_and_data_tip_is_a_label(self) -> None:
        self.assertEqual(kinds("<p>a</p>", '<p data-component="vote-strip">a</p>'), [])
        self.assertEqual(kinds('<p data-component="a">a</p>', '<p data-component="b">a</p>'), [])
        self.assertEqual(kinds('<p data-tip="12">a</p>', '<p data-tip="13">a</p>'), ["label"])


class StyleTests(unittest.TestCase):
    def test_a_changed_bar_width_is_reported(self) -> None:
        self.assertEqual(kinds('<span style="width:34%"></span>', '<span style="width:35%"></span>'), ["style"])
        self.assertEqual(kinds('<span style="width:34%"></span>', "<span></span>"), ["style"])

    def test_the_property_name_does_not_matter(self) -> None:
        self.assertEqual(kinds('<span style="width:34%"></span>', '<span style="--share:34.0%"></span>'), [])
        self.assertEqual(kinds('<span style="width: 34%; height:2px"></span>', '<span style="height:9px;--w:34%"></span>'), [])

    def test_a_bar_before_or_after_its_count_is_the_same_content(self) -> None:
        bar = '<span class="bar" style="width:34%" title="SPD: 12"></span>'
        self.assertEqual(kinds(f"{bar}<b>12</b>", f"<b>12</b>{bar}"), [])

    def test_a_bar_with_a_state_before_or_after_its_count_is_the_same_content(self) -> None:
        bar = '<span class="spark-bar open" style="height:34%"></span>'
        self.assertEqual(kinds(f"<li>{bar}<b>12</b></li>", f"<li><b>12</b>{bar}</li>"), [])

    # Value: protects=wrapping a bar together with its count, or moving it into its label, is a restyle, not a move; fails_when=a bar must find its old owner's exact place; why_new=the review of 2026-12-18 found the week bar wrapped with its count reported as moved, a false positive 2b1234a brought in; seam=none; no_claim=none beyond protects
    def test_a_bar_wrapped_together_with_its_count_is_the_same_content(self) -> None:
        bar = '<span class="week-bar"><span style="width:28.57%"></span></span>'
        old = f"<ul><li>SPD {bar}<strong>12</strong></li><li>CDU 7</li></ul>"
        self.assertEqual(kinds(old, f"<ul><li>SPD <div>{bar}<strong>12</strong></div></li><li>CDU 7</li></ul>"), [])
        self.assertEqual(kinds(old, f"<ul><li><span>SPD {bar}</span><strong>12</strong></li><li>CDU 7</li></ul>"), [])
        self.assertTrue(kinds(old, f"<ul><li>SPD <strong>12</strong></li><li>{bar}CDU 7</li></ul>"))

    def test_a_bar_moved_to_another_row_is_reported(self) -> None:
        def bar(width) -> str:
            return f'<span class="week-bar"><span style="width:{width}%;background:#000"></span></span>'
        old = f"<ul><li>SPD {bar(12)} 12</li><li>CDU {bar(7)} 7</li></ul>"
        new = f"<ul><li>SPD 12</li><li>CDU {bar(12)}{bar(7)} 7</li></ul>"
        found = kinds(old, new)
        self.assertTrue(found)
        self.assertEqual(set(found), {"style"})

    def test_two_bars_of_one_row_that_swap_widths_are_reported(self) -> None:
        self.assertEqual(kinds('<p>x<i style="width:1%"></i><i style="width:2%"></i></p>',
                               '<p>x<i style="width:2%"></i><i style="width:1%"></i></p>'), ["style", "style"])

    def test_the_two_mini_bars_keep_their_metric(self) -> None:
        def mini(first, second) -> str:
            return f'<a href="#t">TOP 1 <span class="mini-bars">{first}{second}</span> 2 Reden</a>'
        old = mini('<i style="width:66.67%"></i>', '<b style="width:80.56%"></b>')
        self.assertEqual(kinds(old, old), [])
        found = kinds(old, mini('<b style="width:66.67%"></b>', '<i style="width:80.56%"></i>'))
        self.assertTrue(found)
        self.assertEqual(set(found), {"style"})
        # Value: protects=a plain wrapper around each mini-bar keeps its metric name; fails_when=the metric is read from the immediate parent only; why_new=the review of 2026-12-18 found "Redeanteil 66.67% -> 66.67%" for a wrapped bar; seam=none; no_claim=none beyond protects
        wrapped = mini('<span><i style="width:66.67%"></i></span>', '<span class="track"><b style="width:80.56%"></b></span>')
        self.assertEqual(kinds(old, wrapped), [])

    def test_a_width_written_without_a_leading_zero_or_with_a_sign_is_read_whole(self) -> None:
        self.assertEqual(kinds('<i style="left:.5%"></i>', '<i style="left:0.5%"></i>'), [])
        self.assertEqual(kinds('<i style="left:.5%"></i>', '<i style="left:5%"></i>'), ["style"])
        self.assertEqual(kinds('<i style="left:-2%"></i>', '<i style="left:2%"></i>'), ["style"])

    # Value: protects=a width in exponent notation is read as its whole number; fails_when=the percentage pattern starts at the exponent, so 1e2% reads 2%; why_new=no width had an exponent; seam=none; no_claim=calc() and declaration order
    def test_a_width_in_exponent_notation_is_read_whole(self) -> None:
        self.assertEqual(kinds('<i style="width:1e2%"></i>', '<i style="width:100%"></i>'), [])
        self.assertEqual(kinds('<i style="width:1e2%"></i>', '<i style="width:9e2%"></i>'), ["style"])
        self.assertEqual(kinds('<i style="width:2.5E-1%"></i>', '<i style="width:.25%"></i>'), [])

    # Value: protects=a bar the new design draws from --n and --of is the width the old page printed; fails_when=every
    #   restyled share bar reads as lost, or its changed value as nothing; why_new=TODOS, "Page content compare", correct
    #   restyles it reports; seam=main on two page files
    def test_a_share_drawn_from_a_value_and_its_whole_is_its_percentage(self) -> None:
        def row(style: str) -> str:
            return f'<p>SPD <i style="{style}"></i> 1</p>'

        self.assertEqual(compare_pages(row("width:33.33%"), row("--n:1;--of:3"))[0], 0)
        code, out, _ = compare_pages(row("--n:1;--of:3"), row("--n:2;--of:3"))
        self.assertEqual(code, 1)
        self.assertIn("33.33%", out)
        self.assertIn("66.67%", out)
        # The pages print 23 of 160 as 14.37 (23 / 160 * 100 is just below the tie); 100 * 23 / 160 would give 14.38.
        bar = re.search(r'<i style="(--n[^"]*)"', str(share_line("SPD", 23, 160, "23 von 160")))
        self.assertEqual(compare_pages(row("width:14.37%"), row(bar[1]))[0], 0)
        for no_share in ("--n:1;--of:0", f"--n:{'9' * 400};--of:3"):
            self.assertEqual(compare_pages(row(no_share), row(f"{no_share};color:red"))[0], 0)

    # Value: protects=content a page hides in another way than the hidden attribute is reported, and inert, which the
    #   reader still sees, is not taken for hidden; fails_when=a restyle hides a figure with inline CSS, or swaps hidden
    #   for inert, and the tool prints no difference; why_new=TODOS, "Attributes never read";
    #   seam=as above; no_claim=hiding by a class of the stylesheet
    def test_inline_hiding_reads_as_hidden_and_inert_as_a_state_of_its_own(self) -> None:
        self.assertEqual(compare_pages("<p>SPD 3</p>", "<p inert>SPD 3</p>")[0], 1)
        self.assertEqual(compare_pages("<p hidden>SPD 3</p>", "<p inert>SPD 3</p>")[0], 1)
        for how in ('style="display:none"', 'style="display:none !important"', 'style="color:red; Visibility : hidden"'):
            with self.subTest(how):
                self.assertEqual(compare_pages("<p>SPD 3</p>", f"<p {how}>SPD 3</p>")[0], 1)
                self.assertEqual(compare_pages("<p hidden>SPD 3</p>", f"<p {how}>SPD 3</p>")[0], 0)

    def test_colours_and_pixel_values_are_not_compared(self) -> None:
        self.assertEqual(kinds('<span style="color:#b91c1c;margin:4px">x</span>', '<span class="tone">x</span>'), [])
        self.assertEqual(kinds('<span style="height:12px">x</span>', '<span style="height:14px">x</span>'), [])


class FraktionTests(unittest.TestCase):
    """The Fraktion in effect on each bar and dot: an inline colour of the old page, a class of the new one."""

    SPD, CDU, AFD = "#d71920", "var(--party-cdu, #222222)", "#2f6fb4"

    @staticmethod
    def week_row(name: str, share: int, colour: str = "", row: str = "", bar: str = "") -> str:
        style = f"width:{share}%" + (f";background:{colour}" if colour else "")
        return (f'<li class="week-row{row}"><span class="week-label">{name}</span>'
                f'<span class="week-bar"><span{bar} style="{style}"></span></span><strong>{share} %</strong></li>')

    def rows(self, *rows: str) -> str:
        return f'<ul class="week-list">{"".join(rows)}</ul>'

    def stack(self, first: str, second: str) -> str:
        return (f'<div class="stack"><span{first[0]} style="width:60%{first[1]}" title="SPD: 6"></span>'
                f'<span{second[0]} style="width:40%{second[1]}" title="CDU/CSU: 4"></span></div><p>SPD 6 CDU/CSU 4</p>')

    def test_swapped_inline_colours_are_reported(self) -> None:
        old = self.rows(self.week_row("SPD", 30, self.SPD), self.week_row("CDU/CSU", 20, self.CDU))
        new = self.rows(self.week_row("SPD", 30, self.CDU), self.week_row("CDU/CSU", 20, self.SPD))
        self.assertEqual(kinds(old, new), ["state", "state"])
        self.assertEqual(kinds(old, old), [])
        stack = self.stack(("", f";background:{self.SPD}"), ("", f";background:{self.CDU}"))
        swapped = self.stack(("", f";background:{self.CDU}"), ("", f";background:{self.SPD}"))
        self.assertEqual(kinds(stack, swapped), ["state", "state"])
        dots = (f'<p><i class="party-dot" style="background:{self.SPD}"></i><i class="party-dot" style="background:{self.CDU}"></i> x</p>')
        swapped_dots = (f'<p><i class="party-dot" style="background:{self.CDU}"></i><i class="party-dot" style="background:{self.SPD}"></i> x</p>')
        self.assertEqual(kinds(dots, swapped_dots), ["state", "state"])

    def test_the_wrong_class_on_a_bar_or_a_row_is_reported(self) -> None:
        old = self.rows(self.week_row("SPD", 30, self.SPD))
        self.assertEqual(kinds(old, self.rows(self.week_row("SPD", 30, bar=' class="f-spd"'))), [])
        self.assertEqual(kinds(old, self.rows(self.week_row("SPD", 30, bar=' class="f-cdu"'))), ["state"])
        self.assertEqual(kinds(old, self.rows(self.week_row("SPD", 30, row=" f-cdu"))), ["state"])
        self.assertEqual(kinds(old, self.rows(self.week_row("SPD", 30, row=" f-spd", bar=' class="f-cdu"'))), ["state"])
        _, out, _ = compare_pages(old, self.rows(self.week_row("SPD", 30, row=" f-cdu")))
        self.assertIn("Fraktion spd -> Fraktion cdu", out)

    def test_a_class_only_on_the_name_beside_the_bar_leaves_the_bar_uncoloured(self) -> None:
        old = self.rows(self.week_row("SPD", 30, self.SPD))
        new = old.replace(f";background:{self.SPD}", "").replace('<span class="week-label">', '<span class="week-label f-spd">')
        _, out, _ = compare_pages(old, new)
        self.assertEqual(kinds(old, new), ["state"])
        self.assertIn("no Fraktion", out)

    def test_two_dots_in_one_paragraph_with_swapped_classes_are_reported(self) -> None:
        old = (f'<p><i class="dot" style="background:{self.SPD}"></i> Anna <i class="dot" style="background:{self.CDU}"></i> Berta</p>')
        right = '<p><span class="f-spd"><i class="dot"></i> Anna</span> <span class="f-cdu"><i class="dot"></i> Berta</span></p>'
        swapped = '<p><span class="f-cdu"><i class="dot"></i> Anna</span> <span class="f-spd"><i class="dot"></i> Berta</span></p>'
        self.assertEqual(kinds(old, right), [])
        self.assertEqual(kinds(old, swapped), ["state", "state"])

    def test_a_colour_that_moves_to_an_uncoloured_neighbour_is_reported(self) -> None:
        old = f'<p><i class="dot" style="background:{self.SPD}"></i><i class="dot"></i> x</p>'
        self.assertEqual(kinds(old, '<p><i class="dot"></i><i class="dot f-spd"></i> x</p>'), ["state"])
        self.assertEqual(kinds(old, '<p><i class="dot f-spd"></i><i class="dot"></i> x</p>'), [])
        bar = f'<p><i class="dot" style="background:{self.SPD}"></i><i class="bar" style="width:5%"></i> x</p>'
        self.assertEqual(kinds(bar, '<p><i class="dot"></i><i class="bar f-spd" style="width:5%"></i> x</p>'), ["state"])
        stack = self.stack(("", f";background:{self.SPD}"), ("", ""))
        self.assertEqual(kinds(stack, self.stack(("", ""), (' class="f-spd"', ""))), ["state"])

    def test_nested_classes_colour_what_lies_inside_the_nearest_one(self) -> None:
        def section(outer: str, inner: str) -> str:
            return (f'<section class="{outer}"><ul class="{inner}">'
                    f'{self.week_row("SPD", 30)}{self.week_row("AfD", 20)}</ul></section>')
        old = self.rows(self.week_row("SPD", 30, self.SPD), self.week_row("AfD", 20, self.AFD))
        right = (f'<ul>{self.week_row("SPD", 30, row=" f-spd")}{self.week_row("AfD", 20, row=" f-afd")}</ul>')
        self.assertEqual(kinds(old, right), [])
        self.assertEqual(kinds(old, section("f-spd", "f-afd")), ["state"])

    def test_a_colour_lost_without_a_class_is_reported(self) -> None:
        old = self.rows(self.week_row("SPD", 30, self.SPD))
        self.assertEqual(kinds(old, self.rows(self.week_row("SPD", 30))), ["state"])
        dot = f'<p><i class="dot" style="background:{self.SPD}"></i> x</p>'
        self.assertEqual(kinds(dot, '<p><i class="dot"></i> x</p>'), ["state"])

    # Value: protects=a minister or fraktionslos member never turns into a Fraktion unseen; fails_when=a colour known to be no Fraktion's is read like an unknown colour; why_new=ADR 0001: a Rede in a Sprechrolle counts for its side, not for the speaker's Fraktion.
    def test_a_role_or_fraktionslos_colour_that_becomes_a_fraktion_is_reported(self) -> None:
        for colour in ("#b06b00", "#7a8699"):
            dot = f'<li><i class="party-dot" style="background:{colour}"></i><b>Anna</b></li>'
            bar = self.rows(self.week_row("x", 30, colour))
            stack = self.stack(("", f";background:{self.SPD}"), ("", f";background:{colour}"))
            with self.subTest(colour=colour):
                self.assertEqual(kinds(dot, '<li class="f-cdu"><i class="party-dot"></i><b>Anna</b></li>'), ["state"])
                self.assertEqual(kinds(dot, dot.replace(colour, self.SPD)), ["state"])
                self.assertEqual(kinds(bar, self.rows(self.week_row("x", 30, row=" f-cdu"))), ["state"])
                self.assertEqual(kinds(bar, self.rows(self.week_row("x", 30, self.SPD))), ["state"])
                self.assertEqual(kinds(stack, self.stack((' class="f-spd"', ""), (' class="f-afd"', ""))), ["state"])
                _, out, _ = compare_pages(bar, self.rows(self.week_row("x", 30, row=" f-cdu")))
                self.assertIn("no Fraktion -> Fraktion cdu", out)

    def test_a_role_or_fraktionslos_colour_may_become_f_none_or_no_class(self) -> None:
        for cls in ("", "f-none"):
            dot = '<li><i class="party-dot" style="background:#b06b00"></i><b>Anna</b></li>'
            with self.subTest(cls=cls):
                self.assertEqual(kinds(dot, f'<li class="{cls}"><i class="party-dot"></i><b>Anna</b></li>'), [])
                self.assertEqual(kinds(dot, f'<li class="{cls}"><b>Anna</b></li>'), [])
                self.assertEqual(kinds(self.rows(self.week_row("x", 30, "#7a8699")), self.rows(self.week_row("x", 30, row=f" {cls}"))), [])

    def speaker(self, name: str, colour: str = "", row: str = "", after: str = "") -> str:
        style = f' style="background:{colour}"' if colour else ""
        return f'<li class="speaker-row{row}"><span class="party-dot"{style}></span><strong>{name}</strong>{after}</li>'

    def test_two_speaker_rows_with_swapped_classes_are_reported(self) -> None:
        old = f'<ul>{self.speaker("Anna", self.SPD)}{self.speaker("Berta", self.CDU)}</ul>'
        self.assertEqual(kinds(old, f'<ul>{self.speaker("Anna", row=" f-spd")}{self.speaker("Berta", row=" f-cdu")}</ul>'), [])
        self.assertEqual(kinds(old, f'<ul>{self.speaker("Anna", row=" f-cdu")}{self.speaker("Berta", row=" f-spd")}</ul>'), ["state", "state"])

    # Value: protects=a speaker's dot in the wrong Fraktion's colour is reported even beside marks in the right one; fails_when=any coloured empty element whose owner holds the row stands in for the row's dot; why_new=on a real dossier with the party stack outside its block, 36 of 40 wrong dots passed.
    def test_a_mark_elsewhere_does_not_stand_in_for_a_wrong_dot(self) -> None:
        def page(stack: str, *rows: str) -> str:
            return f'<article><h2>TOP 1</h2>{stack}<ul>{"".join(rows)}</ul></article>'
        inline = (f'<div class="stack"><span style="width:60%;background:{self.SPD}"></span>'
                  f'<span style="width:40%;background:{self.CDU}"></span></div>')
        classed = '<div class="stack"><span class="f-spd" style="width:60%"></span><span class="f-cdu" style="width:40%"></span></div>'
        legend = '<i class="f-spd"></i><i class="f-cdu"></i>'
        old = page(inline, self.speaker("Anna", self.SPD), self.speaker("Berta", self.CDU))
        for extra in ("", legend):
            with self.subTest(extra=extra):
                self.assertEqual(kinds(old, page(classed + extra, self.speaker("Anna", row=" f-spd"), self.speaker("Berta", row=" f-cdu"))), [])
                self.assertEqual(kinds(old, page(classed + extra, self.speaker("Anna", row=" f-cdu"), self.speaker("Berta", row=" f-spd"))), ["state", "state"])
                self.assertEqual(kinds(old, page(classed + extra, self.speaker("Anna"), self.speaker("Berta"))), ["state", "state"])

    def test_rows_merged_into_one_paragraph_keep_each_dot_at_its_place(self) -> None:
        old = f'<div><p><i style="background:{self.SPD}"></i> Anna</p><p><i style="background:{self.CDU}"></i> Berta</p></div>'
        self.assertEqual(kinds(old, '<p><i class="f-spd"></i> Anna <i class="f-cdu"></i> Berta</p>'), [])
        self.assertEqual(kinds(old, '<p><i class="f-cdu"></i> Anna <i class="f-spd"></i> Berta</p>'), ["state", "state"])
        # The dots are gone; a legend after the names is no dot of either.
        self.assertEqual(kinds(old + "<p>Stand heute</p>", '<p>Anna Berta Stand heute <i class="f-spd"></i><i class="f-cdu"></i></p>'), ["state", "state"])

    def test_a_mark_beside_the_fraktions_name_does_not_stand_in_for_a_wrong_dot(self) -> None:
        old = self.speaker("Anna", self.SPD, after="<span>SPD</span>")
        bar = '<span class="frak f-spd"><i class="fbar"></i>SPD</span>'
        self.assertEqual(kinds(old, self.speaker("Anna", row=" f-cdu", after=bar)), ["state"])
        self.assertEqual(kinds(old, self.speaker("Anna", row=" f-spd", after=bar)), [])
        # The dot may go where the mark takes its place.
        self.assertEqual(kinds(old, f'<li class="speaker-row"><strong>Anna</strong>{bar}</li>'), [])

    def test_every_party_colour_moves_to_its_right_class_anywhere(self) -> None:
        import render_html
        from render.common import fraktion_slug
        for name, colour in render_html.PARTY_COLORS.items():
            slug = fraktion_slug(name)
            if slug == "none":
                continue
            cls = f"f-{slug}"
            old = self.rows(self.week_row(name, 30, colour))
            with self.subTest(name=name):
                for new in (
                    self.week_row(name, 30, bar=f' class="{cls}"'),
                    self.week_row(name, 30, row=f" {cls}"),
                    self.week_row(name, 30, row=f" frak {cls}", bar=f' class="frak {cls}"'),
                    self.week_row(name, 30).replace('<span class="week-bar">', f'<span class="week-bar {cls}">'),
                ):
                    self.assertEqual(kinds(old, self.rows(new)), [], new)
                dot = f'<p><i class="dot" style="background:{colour}"></i> x</p>'
                self.assertEqual(kinds(dot, f'<p class="{cls}"><i class="dot"></i> x</p>'), [])

    def test_one_row_class_covers_a_dot_and_a_bar_and_names_may_take_the_class_too(self) -> None:
        old = (f'<li class="row"><i class="party-dot" style="background:{self.SPD}"></i><b>Anna</b>'
               f'<span class="week-bar"><span style="width:30%;background:{self.SPD}"></span></span></li>')
        new = ('<li class="row f-spd"><i class="party-dot"></i><b>Anna</b>'
               '<span class="week-bar"><span style="width:30%"></span></span></li>')
        self.assertEqual(kinds(old, new), [])
        stack = self.stack(("", f";background:{self.SPD}"), ("", f";background:{self.CDU}"))
        classed = (f'<div class="stack"><span class="f-spd" style="width:60%" title="SPD: 6"></span>'
                   f'<span class="f-cdu" style="width:40%" title="CDU/CSU: 4"></span></div><p><b class="f-spd">SPD</b> 6 <b class="f-cdu">CDU/CSU</b> 4</p>')
        self.assertEqual(kinds(stack, classed), [])

    def test_a_speaker_row_dot_may_become_a_row_class_beside_a_labelled_icon(self) -> None:
        old = (f'<li class="speaker-row"><span class="party-dot" style="background:{self.SPD}"></span>'
               '<strong>Anna</strong><span class="icon" title="Profil"></span></li>')
        new = ('<li class="speaker-row f-spd"><span class="party-dot"></span>'
               '<strong>Anna</strong><span class="icon" title="Profil"></span></li>')
        self.assertEqual(kinds(old, new), [])

    def test_a_colour_that_is_no_fraktion_colour_stays_an_inline_value(self) -> None:
        old = '<ul><li><span style="width:30%;background:var(--teal)"></span> x</li></ul>'
        new = '<ul><li><span class="f-spd" style="width:30%"></span> x</li></ul>'
        code, out, _ = compare_pages(old, new)
        self.assertEqual(code, 0, out)
        self.assertIn("inline value 1 / 0", out)
        # A known colour is no longer skipped.
        _, out, _ = compare_pages(f'<p><i style="background:{self.SPD}"></i> x</p>', '<p><i class="f-spd"></i> x</p>')
        self.assertNotIn("inline value", out)

    def test_the_tool_knows_every_party_colour_and_the_fallback(self) -> None:
        import render_html
        from render.common import fraktion_slug
        for name, colour in render_html.PARTY_COLORS.items():
            norm = re.sub(r"\s+", "", colour.lower())
            with self.subTest(name=name):
                self.assertEqual(compare.FRAKTION_COLOURS.get(norm), fraktion_slug(name))
        stack = render_html.render_party_stack(compare_counter("Unbekannte Gruppe"), 1)
        colour = re.search(r"background:([^\";]+)", stack)[1]
        self.assertEqual(compare.FRAKTION_COLOURS.get(colour), "none")


def compare_counter(name: str):
    from collections import Counter
    return Counter({name: 1})


class StateTests(unittest.TestCase):
    def test_a_changed_result_pill_is_reported(self) -> None:
        def pill(name) -> str:
            return f'<span class="vote-result-{name} pill">angenommen</span>'
        self.assertEqual(kinds(pill("accepted"), pill("rejected")), ["state"])
        self.assertEqual(kinds(pill("accepted"), pill("accepted")), [])

    def test_the_forms_of_a_stimme_mean_the_same(self) -> None:
        self.assertEqual(kinds('<span class="vote-yes">Ja</span>', '<span class="vote-no">Ja</span>'), ["state"])
        # The new design's one Stimme (render.components.votes.cast).
        def cast(mark: str) -> str:
            return f'<p class="cast {mark}"><i class="swatch {mark}" aria-hidden="true"></i>X</p>'

        for old, new in (("yes", "v-ja"), ("no", "v-nein"), ("abstain", "v-enth"), ("absent", "v-abs")):
            self.assertEqual(kinds(f'<span class="vote-{old}">X</span>', cast(new)), [])
        self.assertEqual(kinds('<span class="vote-yes">X</span>', cast("v-nein")), ["state"])
        # The badge of the person pages before the redesign. No page has it now; the builds a redesign is compared with do.
        def badge(stimme: str) -> str:
            return f'<span class="badge vote-badge {stimme}">X</span>'

        for old, new in (("yes", "v-ja"), ("no", "v-nein"), ("abstain", "v-enth"), ("absent", "v-abs")):
            self.assertEqual(kinds(badge(old), cast(new)), [])
        self.assertEqual(kinds(badge("yes"), cast("v-nein")), ["state"])
        self.assertEqual(kinds(badge("yes"), badge("no")), ["state"])

    def test_muted_is_gained_and_lost(self) -> None:
        self.assertEqual(kinds("<p>a</p>", '<p class="muted">a</p>'), ["state"])
        self.assertEqual(kinds('<p class="muted">a</p>', '<p class="note">a</p>'), ["state"])
        self.assertEqual(kinds('<p class="muted">a</p>', '<div class="note muted">a</div>'), [])

    def test_week_figures_and_source_status(self) -> None:
        self.assertEqual(kinds('<span class="week-delta up">+3</span>', '<span class="week-delta down">+3</span>'), ["state"])
        self.assertEqual(kinds('<li class="status-row status-ready">a</li>', '<li class="status-row status-partial">a</li>'), ["state"])
        self.assertEqual(kinds('<li class="status-row status-ready">a</li>', '<li class="row status-ready">a</li>'), [])

    def test_aria_current_moves_with_its_item(self) -> None:
        def nav(first, second) -> str:
            return f'<nav><a href="#a" {first}>Eins</a><a href="#b" {second}>Zwei</a></nav>'
        self.assertEqual(kinds(nav('aria-current="page"', ""), nav("", 'aria-current="page"')), ["state"])
        self.assertEqual(kinds(nav('aria-current="page"', ""), nav('aria-current="page"', "")), [])

    def test_a_state_or_data_value_that_now_covers_other_text_is_reported(self) -> None:
        self.assertEqual(kinds("<div hidden><p>A</p><p>B</p></div>", "<div><p hidden>A</p><p>B</p></div>"), ["state"])
        self.assertEqual(kinds('<tr class="muted"><td>A</td><td>B</td></tr>', '<tr><td class="muted">A</td><td>B</td></tr>'), ["state"])
        self.assertEqual(kinds('<article data-bill-row="1"><h3>T</h3><p>x</p></article>',
                               '<article><h3 data-bill-row="1">T</h3><p>x</p></article>'), ["data"])
        self.assertEqual(kinds('<p class="muted">A <b>B</b></p>', '<p><span class="muted">A <b>B</b></span></p>'), [])

    # Value: protects=a state or data-* value that moves between an element with text and an empty element inside it is a difference; fails_when=an empty element's entries take its owner's place as if they were the owner's own; why_new=the review of 2026-12-18 found hidden moved off a figure onto an empty child, and data-bill-search moved off the search input onto its wrapper, exit 0; seam=none; no_claim=none beyond protects
    def test_a_value_moved_between_an_element_and_an_empty_element_inside_it_is_reported(self) -> None:
        self.assertEqual(kinds("<div><p hidden>12</p></div>", "<div><p>12<span hidden></span></p></div>"), ["state"])
        control = '<div class="bill-control"{outer}><label>Suche</label><input{inner} disabled></div>'
        self.assertEqual(kinds(control.format(outer="", inner=" data-bill-search"),
                               control.format(outer=" data-bill-search", inner="")), ["data"])
        self.assertEqual(kinds(control.format(outer="", inner=" data-bill-search"),
                               control.format(outer="", inner=' class="field" data-bill-search')), [])

    def test_hidden_is_lost_or_gained(self) -> None:
        self.assertEqual(kinds("<p hidden>a</p>", "<p>a</p>"), ["state"])
        self.assertEqual(kinds("<p>a</p>", "<p hidden>a</p>"), ["state"])

    def test_open_moves_between_two_textless_bars(self) -> None:
        def bars(first, second) -> str:
            return (
                f'<span class="spark-bar{first}" style="height:30%" title="W1"></span>'
                f'<span class="spark-bar{second}" style="height:55%" title="W2"></span>'
            )
        found = kinds(bars(" open", ""), bars("", " open"))
        self.assertEqual(found, ["state"])  # "open" with the first bar's figures became "open" with the second's
        self.assertEqual(kinds(bars(" open", ""), bars(" open", "")), [])

    # Value: protects=a sparkline cap or open marker that moves to another week is a difference, while plain wrappers are not; fails_when=empty elements of one owner are told apart only by their order per kind; why_new=the review of 2026-12-18 found the cap moved to the end of the previous week, and open moved to a week of equal height, exit 0 on render_sparkline's markup; seam=none; no_claim=none beyond protects
    def test_a_sparkline_mark_moved_to_another_week_is_reported(self) -> None:
        def chart(*weeks: str) -> str:
            return f'<article><h3>Reden je Woche</h3><div class="week-spark">{"".join(weeks)}</div></article>'
        def week(*marks: str) -> str:
            return f'<span class="spark-week">{"".join(marks)}</span>'
        gap = '<span class="spark-gap" style="height:10.0%"></span>'
        def bar(height, state="") -> str:
            return f'<span class="spark-bar{state}" style="height:{height}%"></span>'
        old = chart(week(bar(40)), week(gap, bar(50)))
        self.assertTrue(kinds(old, chart(week(bar(40), gap), week(bar(50)))))
        opened = chart(week(bar(50, " open")), week(bar(50)))
        self.assertTrue(kinds(opened, chart(week(bar(50)), week(bar(50, " open")))))
        self.assertEqual(kinds(old, chart(f"<span>{week(bar(40))}</span>", week(f"<i>{gap}</i>", bar(50)))), [])
        in_figure = old.replace('<div class="week-spark">', '<figure><div class="week-spark">').replace("</div></article>", "</div></figure></article>")
        self.assertEqual(kinds(old, in_figure), [])

    def test_a_gap_cap_and_a_class_only_layout_rename_are_not_confused(self) -> None:
        self.assertEqual(kinds('<span class="spark-gap"></span>', '<span class="spark-gap"></span>'), [])
        self.assertEqual(kinds('<span class="spark-gap"></span>', "<span></span>"), ["state"])

    def test_fraktion_classes_are_compared_once_the_old_page_has_them(self) -> None:
        old = '<li class="f-spd">SPD</li><li class="f-cdu">CDU</li>'
        self.assertEqual(kinds(old, '<li class="f-spd">SPD</li><li>CDU</li>'), ["state"])
        self.assertEqual(kinds(old, '<li class="x f-spd">SPD</li><li class="f-cdu y">CDU</li>'), [])

    def test_fraktion_classes_only_the_new_page_has_are_skipped_and_counted(self) -> None:
        code, out, _ = compare_pages("<li>SPD</li><li>CDU</li>", '<li class="f-spd">SPD</li><li class="f-cdu">CDU</li>')
        self.assertEqual((code, differences(out)), (0, []))
        self.assertRegex(out, r"Fraktion class 0 / 2")


class MarkTests(unittest.TestCase):
    """What an element without text says by its colour or its number alone."""

    # Value: protects=the ballot colour of a mark without text (a swatch beside a Stimme, a segment of the vote strip, a
    #   card of the wall); fails_when=a page prints "Ja" beside a red card and the tool prints no difference;
    #   why_new=the classes were read only next to cast; seam=main on two page files; no_claim=v-* on an element with text
    def test_a_ballot_colour_on_a_mark_without_text_is_compared(self) -> None:
        swatch = '<p class="cast v-ja"><i class="swatch v-ja" aria-hidden="true"></i><span>Ja</span></p>'
        self.assertEqual(kinds(swatch, swatch.replace("swatch v-ja", "swatch v-nein")), ["state"])
        self.assertEqual(kinds(swatch, swatch.replace("swatch v-ja", "mark v-ja")), [])

    # Value: protects=the number of cards a wall draws, one difference per run; fails_when=a Fraktion's row draws one Ja
    #   card fewer than the count beside it, silently, or every later card is reported as moved; why_new=as above;
    #   seam=as above; no_claim=how the cards are grouped
    def test_a_run_of_ballot_cards_is_compared_as_its_number(self) -> None:
        def row(yes: int, no: int) -> str:
            cards = '<i class="v-ja"></i>' * yes + '<i class="v-nein"></i>' * no
            return f'<div>SPD <p>40 Ja</p><div class="cards" aria-hidden="true">{cards}</div></div>'

        code, out, _ = compare_pages(row(40, 2), row(39, 2))
        self.assertEqual((code, len(differences(out))), (1, 1), out)
        self.assertIn("40 x Stimme yes -> 39 x Stimme yes", out)
        self.assertEqual(kinds(row(40, 2), row(39, 3)), ["state", "state"])
        self.assertEqual(kinds(row(40, 2), row(40, 2).replace("><", ">\n<")), [])

    # Value: protects=the number of strokes a tally draws; fails_when=render.components.lists.tally draws one stroke
    #   fewer than before and the tool prints no difference; why_new=a stroke has neither class nor style; seam=as above;
    #   no_claim=strokes a page gains when it had none
    def test_the_strokes_of_a_tally_are_compared_as_their_number(self) -> None:
        old = str(tally("SPD", 7, "Rede", "Reden"))
        self.assertEqual(old.count("<i></i>"), 7)
        code, out, _ = compare_pages(old, old.replace("<i></i>", "", 1))
        self.assertEqual((code, len(differences(out))), (1, 1), out)
        self.assertIn("7 x stroke -> 6 x stroke", out)
        # site.css draws ".ticks i" and nothing else.
        self.assertIn("7 x stroke -> 6 x stroke", compare_pages(old, old.replace("<i></i>", "<span></span>", 1))[1])
        # A page that had none gains them without a difference.
        code, out, _ = compare_pages(re.sub(r'<div class="ticks".*?</div>', "", old), old)
        self.assertEqual((code, differences(out)), (0, []))
        self.assertIn("stroke 0 / 7", out)

    # Value: protects=the share of the vote strip each count draws; fails_when=a segment is drawn for 215 No votes beside
    #   a printed 214, two segments swap their counts, or a restyle that first draws a strip is reported for it;
    #   why_new=TODOS, "A lone --n"; seam=as above; no_claim=the width in pixels, which site.css gives by flex
    def test_the_count_a_segment_of_the_vote_strip_draws_is_compared(self) -> None:
        old = str(strip(Counts(382, 214, 3, 35), direction="direct"))
        code, out, _ = compare_pages(old, old.replace("--n:214", "--n:215"))
        self.assertEqual(code, 1)
        self.assertIn("--n 214 -> --n 215", out)
        self.assertEqual(set(kinds(old, old.replace("--n:382", "--n:x").replace("--n:214", "--n:382").replace("--n:x", "--n:214"))), {"style", "state"})
        self.assertEqual(kinds(old, old.replace("--n:214", " --n : 214 ")), [])
        text = re.sub(r"<i [^>]*></i>", "", old)
        code, out, _ = compare_pages(text, old)
        self.assertEqual((code, differences(out)), (0, []))
        self.assertIn("inline value 0 / 4", out)

    # Value: protects=the port that first draws ballot marks beside the text it had prints no difference;
    #   fails_when=every swatch of a page ported to the new components is reported as added; why_new=no old page had
    #   these marks; seam=as above; no_claim=marks a page gains when it already had others
    def test_marks_only_the_new_page_has_are_skipped_and_counted(self) -> None:
        code, out, _ = compare_pages("<p>Ja 3</p>", '<p><i class="swatch v-ja"></i>Ja 3</p>')
        self.assertEqual((code, differences(out)), (0, []))
        self.assertIn("Stimme mark 0 / 1", out)

    # Value: protects=a mark that says more than its colour, and what stands between two marks; fails_when=a run swallows a
    #   bar, or a card's data, state, width or hover text, and its change prints no difference; why_new=only runs of bare
    #   cards were tested; seam=main on two page files; no_claim=a mark that moves past a name
    def test_a_run_holds_only_bare_marks_that_stand_side_by_side(self) -> None:
        card = '<i class="v-ja"></i>'

        def row(*marks: str) -> str:
            return f"<p>SPD {''.join(marks)}</p>"

        def bar(width: int) -> str:
            return f'<i style="width:{width}%"></i>'

        self.assertEqual(kinds(row(card, bar(5), card), row(card, bar(6), card)), ["style"])
        for extra, kind in (('data-id="1"', "data"), ("hidden", "state"), ('style="width:5%"', "style"), ('title="Ada"', "state")):
            with self.subTest(extra):
                more = card.replace("<i ", f"<i {extra} ")
                self.assertIn(kind, kinds(row(card, more, card), row(card, card, more)))

    # Value: protects=the reading of a ballot class on text, which only "cast" makes a Stimme, and of an empty "cast", which
    #   is one Stimme and not two; fails_when=a class on a word is reported as a mark; why_new=no test noticed the edit;
    #   seam=as above; no_claim=that such a class on text is right
    def test_a_ballot_class_on_text_or_on_an_empty_cast_is_no_mark(self) -> None:
        self.assertEqual(kinds('<p class="v-ja">Ja</p>', '<p class="v-nein">Ja</p>'), [])
        code, out, _ = compare_pages('<p>Ja <i class="cast v-ja"></i></p>', '<p>Ja <i class="cast v-nein"></i></p>')
        self.assertEqual(code, 1)
        self.assertIn("Stimme yes -> Stimme no", out)
        self.assertNotIn("+", " ".join(detail for _, detail in differences(out)))


class ListItemTests(unittest.TestCase):
    # Value: protects=which list item, term or description a figure stands in; fails_when=a figure moves into the next
    #   item and the tool prints no difference; why_new=TODOS, "Attributes never read": only table cells and rows were
    #   placed; seam=main on two page files; no_claim=an item whose whole content moves inside one element of its own
    def test_a_figure_moved_into_the_next_item_is_reported(self) -> None:
        items = "<ul><li>SPD <b>12</b></li><li><b>13</b> CDU <b>7</b></li></ul>"
        moved = "<ul><li>SPD <b>12</b> <b>13</b></li><li>CDU <b>7</b></li></ul>"
        code, out, _ = compare_pages(items, moved)
        self.assertEqual(code, 1)
        self.assertEqual({kind for kind, _ in differences(out)}, {"cell"})
        self.assertIn('list item "SPD 12"', out)
        terms = "<dl><dt>Ja</dt><dd>1 <b>2</b></dd><dt>Nein</dt><dd>3</dd></dl>"
        code, out, _ = compare_pages(terms, "<dl><dt>Ja</dt><dd>1</dd><dt><b>2</b> Nein</dt><dd>3</dd></dl>")
        self.assertEqual({kind for kind, _ in differences(out)}, {"cell"})
        self.assertIn('description "1 2"', out)
        self.assertIn('term "Nein"', out)

    # Value: protects=the port of a list to cards from a line per item; fails_when=an item that stands whole in another
    #   element, or whose words changed in place, is reported as gone; why_new=only failing pairs were tested; seam=main
    #   on two page files; no_claim=items that lose their element altogether
    def test_an_item_may_become_a_card_or_change_its_words(self) -> None:
        items = "<ul><li>SPD <b>12</b></li><li>CDU <b>7</b></li></ul>"
        cards = "<div><article>SPD <b>12</b></article><section>CDU <b>7</b></section></div>"
        self.assertEqual(kinds(items, cards), [])
        self.assertEqual(kinds(items, items.replace("12", "14")), ["text"])

    # Value: protects=which name a figure of a fact list stands with; fails_when=the 5 beside "Reden" moves into the group
    #   of "Stimmen" and the tool prints no difference; why_new=each dt and dd keeps an element of its own; seam=as above;
    #   no_claim=a dl without a group around each pair
    def test_a_figure_moved_into_the_next_group_of_a_fact_list_is_reported(self) -> None:
        old = str(fact_list([("Reden", "5"), ("Stimmen", "3")]))
        figure = re.search(r"<dd>5</dd>", old).group()
        moved = re.sub(r"(</div>\s*<div>)", rf"\1{figure}", old.replace(figure, ""), count=1)
        self.assertNotEqual(old, moved)
        code, out, _ = compare_pages(old, moved)
        self.assertEqual(code, 1)
        self.assertIn('group "Reden 5"', out)


class ElementStateTests(unittest.TestCase):
    # Value: protects=content folded away in a closed details; fails_when=a restyle closes a group that stood open, or
    #   folds a figure that stood on the page, and the tool prints no difference; why_new=TODOS, "Attributes never read";
    #   seam=main on two page files; no_claim=what a script opens
    def test_content_that_a_closed_details_folds_away_is_reported(self) -> None:
        shut = "<details><summary>SPD</summary><p>12 Reden</p></details>"
        self.assertEqual(kinds(shut.replace("<details>", "<details open>"), shut), ["state"])
        self.assertEqual(kinds(shut, shut.replace("<details>", "<details open>")), ["state"])
        # To the reader an open group and a plain section are the same.
        self.assertEqual(kinds(shut.replace("<details>", "<details open>"), "<section><h3>SPD</h3><p>12 Reden</p></section>"), [])
        # The summary stands on the page: a figure that moves between it and the body appears or vanishes.
        for body in ("<p>Liste</p>", ""):
            with self.subTest(body):
                seen = f"<details><summary>SPD <b>12 Reden</b></summary>{body}</details>"
                folded = f"<details><summary>SPD</summary><b>12 Reden</b>{body}</details>"
                self.assertEqual(set(kinds(seen, folded)), {"state"})
                self.assertEqual(set(kinds(folded, seen)), {"state"})
        # What stands before the summary (a stretch of its own), or in a second one, is folded too.
        for body, stretches in (("<p>12 Reden</p><summary>SPD</summary>", 2), ("<summary>SPD</summary><summary>12 Reden</summary>", 1)):
            with self.subTest(body):
                self.assertEqual(kinds(f"<details open>{body}</details>", f"<details>{body}</details>"), ["state"] * stretches)
        bars = '<details><summary>SPD</summary><i style="width:10%"></i></details>'
        self.assertEqual(kinds(bars, bars.replace("<details>", "<details open>")), ["state"])

    # Value: protects=text a screen reader is told to pass over; fails_when=a restyle puts aria-hidden on a figure, or on
    #   an element around it, and the tool prints no difference; why_new=as above; seam=as above; no_claim=aria-hidden on
    #   an element without text (a bar, an icon), which is decoration
    def test_aria_hidden_on_text_is_reported_and_on_decoration_is_not(self) -> None:
        old = "<p>SPD <b>12</b><i></i></p>"
        self.assertEqual(kinds(old, old.replace("<b>", '<b aria-hidden="true">')), ["state"])
        self.assertEqual(kinds(old, old.replace("<b>", '<b aria-hidden="TRUE">')), ["state"])
        self.assertEqual(kinds(old, old.replace("<b>", '<b aria-hidden="false">')), [])
        self.assertEqual(kinds(old, old.replace("<i>", '<i aria-hidden="true">')), [])

    # Value: protects=a page is read as a browser reads it where a tag holds an attribute twice: the first one counts;
    #   fails_when=a component's own class and a second one from its caller leave a red card that the tool reads as blue;
    #   why_new=the parser kept the last; seam=as above; no_claim=that the page is valid HTML
    def test_of_a_repeated_attribute_the_first_counts(self) -> None:
        old = '<p class="cast v-ja">Ja</p>'
        self.assertEqual(kinds(old, '<p class="cast v-nein" class="cast v-ja">Ja</p>'), ["state"])
        self.assertEqual(kinds(old, '<p class="cast v-ja" class="cast v-nein">Ja</p>'), [])

    # Value: protects=the port agents from two more lines on every page that gets the new header; fails_when=an icon or a
    #   menu that went with its words is reported as unhidden and unfolded beside the text difference that names it;
    #   why_new=measured on the ports of 22e1e8a9, 95ca142d and 5fb89da8; seam=as above; no_claim=text that partly stays
    def test_hidden_or_folded_text_that_is_gone_is_a_text_difference_only(self) -> None:
        old = '<p>Start hier</p><p><span aria-hidden="true">☾</span></p><details><summary>Mehr</summary>Daten</details><p>SPD hat 12 Reden</p>'
        self.assertEqual(kinds(old, "<p>Start hier</p><p>SPD hat 12 Reden</p>"), ["text"])
        self.assertEqual(kinds("<p>Start hier</p><p>SPD hat 12 Reden</p>", old), ["text"])
        self.assertEqual(kinds(old, old.replace("<details>", "<details open>").replace("Start", "Beginn")), ["text", "state"])
        # A figure that changes and is hidden in one step is both.
        figure, hidden = "<p>SPD <b>12</b> Reden</p>", '<p>SPD <b aria-hidden="true">13</b> Reden</p>'
        self.assertEqual(kinds(figure, hidden), ["text", "state"])
        self.assertEqual(kinds(hidden, hidden.replace("13", "14")), ["text"])

    # Value: protects=which filter stands pressed, which option is chosen and which control is out of use when a page
    #   opens; fails_when=one of them changes and the tool prints no difference; why_new=as above; seam=as above;
    #   no_claim=aria-pressed or aria-expanded "false" against no attribute, which read alike
    def test_the_state_a_control_opens_in_is_compared(self) -> None:
        def page(first: str, second: str) -> str:
            return f"<p><button {first}>Alle</button> <button {second}>21</button></p>"

        for state, off in (('aria-pressed="true"', 'aria-pressed="false"'), ('aria-expanded="true"', 'aria-expanded="false"'), ("disabled", "")):
            with self.subTest(state):
                self.assertEqual(kinds(page(state, off), page(off, state)), ["state"])
                self.assertEqual(kinds(page(off, off), page(off, state)), ["state"])
                self.assertEqual(kinds(page(off, off), page("", "")), [])
        choice = "<select><option>Neu</option><option selected>Alt</option></select>"
        self.assertEqual(kinds(choice, choice.replace(" selected", "")), ["state"])
        self.assertEqual(kinds("<p>a<input checked></p>", "<p>a<input></p>"), ["state"])

    # Value: protects=what an option of the bill search sorts or filters by, and what a field holds; fails_when=the option
    #   "Zuletzt erfasst" gets the value of "Älteste zuerst" and the tool prints no difference; why_new=as above;
    #   seam=as above; no_claim=the name of a field
    def test_the_value_of_an_option_or_field_is_compared(self) -> None:
        old = '<select><option value="date-desc">Zuletzt</option><option value="2024">2024</option></select>'
        self.assertEqual(kinds(old, old.replace("date-desc", "date-asc")), ["data"])
        self.assertEqual(kinds(old, old.replace('"2024"', '"2023"')), ["data"])
        # Without a value an option stands for its text.
        self.assertEqual(kinds(old, old.replace(' value="2024"', "")), [])
        self.assertEqual(kinds(old, old.replace(' value="2024">2024<', ">\n  2024\n<")), [])
        # The script reads the value as written, and new words beside an old value are a text difference only.
        self.assertEqual(kinds(old, old.replace('"2024"', '"2024 "')), ["data"])
        renamed = old.replace(">2024<", ">Jahr 2024<")
        self.assertEqual(kinds(old, renamed), ["text"])
        self.assertEqual(compare_pages(old, renamed, "--multiset")[0], 0)
        self.assertEqual(kinds('<p>Sitzung <input value="21"></p>', '<p>Sitzung <input value="20"></p>'), ["data"])

    # Value: protects=which states go with a text that is gone; fails_when=the page loses a hidden text and the report no
    #   longer says it was hidden, or a new text that is only folded is reported as no longer aria-hidden;
    #   why_new=no test noticed the edit; seam=main on two page files; no_claim=the order of the two lines
    def test_hidden_stays_a_difference_and_folded_and_aria_hidden_count_apart(self) -> None:
        self.assertEqual(kinds("<p>SPD</p><p hidden>12 Reden</p>", "<p>SPD</p>"), ["text", "state"])
        both = '<p>SPD</p><details><p aria-hidden="true">12 Reden</p></details>'
        code, out, _ = compare_pages(both, both.replace("12", "13").replace("Reden", "Worte").replace(' aria-hidden="true"', ""))
        self.assertEqual(code, 1)
        self.assertEqual([kind for kind, _ in differences(out)], ["text"])
        shown = both.replace("<details>", "<section>").replace("</details>", "</section>").replace(' aria-hidden="true"', "")
        code, out, _ = compare_pages(shown, both.replace("12 Reden", "13 Worte"))
        self.assertEqual([kind for kind, _ in differences(out)], ["text", "state", "state"])
        self.assertIn("folded", out)
        self.assertIn("aria-hidden", out)


class IdTests(unittest.TestCase):
    def test_a_lost_id_is_reported(self) -> None:
        self.assertEqual(kinds('<h2 id="top-1">Eins</h2>', "<h2>Eins</h2>"), ["id"])

    def test_an_added_id_is_not_reported(self) -> None:
        self.assertEqual(kinds("<h2>Eins</h2>", '<h2 id="top-1">Eins</h2>'), [])

    def test_two_swapped_ids_are_reported(self) -> None:
        def both(a, b) -> str:
            return f'<h2 id="{a}">Eins</h2><p>Text</p><h2 id="{b}">Zwei</h2>'
        self.assertEqual(set(kinds(both("top-1", "top-2"), both("top-2", "top-1"))), {"id"})

    def test_an_id_that_moves_to_other_content_is_reported(self) -> None:
        self.assertEqual(kinds('<h2 id="a">Eins</h2><h2>Zwei</h2>', '<h2>Eins</h2><h2 id="a">Zwei</h2>'), ["id"])

    def test_an_id_that_now_stands_twice_is_reported(self) -> None:
        self.assertEqual(kinds('<h2 id="a">Eins</h2><h2>Zwei</h2>', '<h2 id="a">Eins</h2><h2 id="a">Zwei</h2>'), ["id"])

    def test_a_renamed_wrapper_around_an_id_is_not_a_difference(self) -> None:
        self.assertEqual(kinds('<h2 id="a">Eins</h2>', '<section><div id="a"><h2>Eins</h2></div></section>'), [])


class SkippedTests(unittest.TestCase):
    def test_what_was_skipped_is_counted_per_side(self) -> None:
        old = '<script>1</script><style>a{}</style><div class="dev-only">x</div><p style="color:red;margin:2px">a</p>'
        new = (
            '<script>1</script><script>2</script><style>a{}</style><div class="dev-only">x</div>'
            '<p data-component="c" style="color:blue">a</p><svg><path d="M0 0L1 1"/><circle cx="1"/></svg>'
            '<link rel="stylesheet" href="x.css">'
        )
        code, out, _ = compare_pages(old, new)
        self.assertEqual((code, differences(out)), (0, []))
        for counted in (
            "script 1 / 2", "style 1 / 1", "dev-only 1 / 1", "data-component 0 / 1",
            "inline value 2 / 1", "SVG shape 0 / 2", "asset link 0 / 1",
        ):
            self.assertIn(counted, out)

    def test_nothing_skipped_says_so(self) -> None:
        _, out, _ = compare_pages("<p>a</p>", "<p>a</p>\n")
        self.assertIn("Skipped: nothing", out)

    def test_svg_shape_coordinates_are_not_compared_but_text_in_a_chart_is(self) -> None:
        def shape(d, label) -> str:
            return f'<svg><path d="{d}"/><text>{label}</text></svg>'
        self.assertEqual(kinds(shape("M0 0", "12"), shape("M5 5", "12")), [])
        self.assertEqual(kinds(shape("M0 0", "12"), shape("M0 0", "13")), ["text"])

    # Value: protects=what a chart mark says beside its position: complete, thin or short, its Fraktion, its id;
    #   fails_when=the dot of a period with missing parts is drawn as complete, or the key shows the wrong mark beside its
    #   words, and the tool prints no difference; why_new=shapes were skipped whole; seam=main on two page files;
    #   no_claim=coordinates, so a dot drawn at the wrong height passes
    def test_what_an_svg_shape_says_beside_its_coordinates_is_compared(self) -> None:
        def chart(shape: str) -> str:
            return f'<figure class="f-spd">SPD<svg>{shape}<circle data-mark="full"/></svg></figure>'

        dot = '<circle class="mark thin" cx="3" data-mark="thin" id="a"/>'
        self.assertEqual(kinds(chart(dot), chart(dot.replace('data-mark="thin"', 'data-mark="full"'))), ["data"])
        self.assertEqual(kinds(chart(dot), chart(dot.replace(' id="a"', ""))), ["id"])
        self.assertEqual(kinds(chart(dot.replace("mark", "f-cdu mark", 1)), chart(dot.replace("mark", "f-afd mark", 1))), ["state"])
        self.assertEqual(kinds(chart(dot), chart(dot.replace('cx="3"', 'cx="4"'))), [])
        key = str(chart_key([("full", "vollständig"), ("thin", "mit Lücken")]))
        swapped = str(chart_key([("thin", "vollständig"), ("full", "mit Lücken")]))
        self.assertEqual(set(kinds(key, swapped)), {"state"})
        # site.css dashes a ".line.thin", whatever its data-join says.
        join = '<line class="line thin" data-join="thin"/>'
        self.assertEqual(kinds(chart(join), chart(join.replace("line thin", "line full"))), ["state"])

    # Value: protects=a lost Fraktion dot beside a chart; fails_when=an element of the chart passes for the dot, or "full" on
    #   any element reads as a chart mark; why_new=no test noticed the edit; seam=as above; no_claim=a dot redrawn as svg
    def test_an_element_of_a_chart_is_no_dot_and_full_needs_a_mark(self) -> None:
        chart = '<svg><use x="3"/></svg>'
        old = f'<p>SPD<i style="background:#d71920"></i>{chart}</p>'
        self.assertEqual(kinds(old, f'<p class="f-spd">SPD<i></i>{chart}</p>'), [])
        self.assertEqual(kinds(old, f'<p class="f-spd">SPD{chart}</p>'), ["state"])
        self.assertEqual(kinds('<p class="full">12</p>', '<p class="thin">12</p>'), [])


NOT_COMPARED = "Not compared: wording, order, place, table cells, labels that are no number, ids, bar widths, states and Fraktion classes"


def numbers(old: str, new: str) -> list[str]:
    return kinds(old, new, "--multiset")


class MultisetTests(unittest.TestCase):
    def test_it_says_what_it_compares_and_what_not(self) -> None:
        _, out, _ = compare_pages("<p>a 1</p>", "<p>b 1</p>", "--multiset")
        self.assertIn(NOT_COMPARED, out)
        self.assertIn("numeric tokens (text and labels), link targets and data-* values", out)

    def test_reordered_and_reworded_copy_passes(self) -> None:
        old = '<p>SPD hat 12 Reden und die Union 41 Reden.</p><a href="#a">mehr</a><li data-id="7">x</li>'
        new = '<section><h2>Union: 41</h2><p>Dazu kommen 12 Reden der Sozialdemokraten</p></section><li data-id="7">y</li><a href="#a">Details</a>'
        self.assertEqual(numbers(old, new), [])

    def test_a_changed_number_is_reported(self) -> None:
        self.assertEqual(numbers("<p>12 Reden</p>", "<p>13 Reden</p>"), ["number", "number"])
        # Without --multiset the wording decides; with it only the figure does.
        self.assertEqual(kinds("<p>12 Reden</p>", "<p>12 Beiträge</p>"), ["text"])
        self.assertEqual(numbers("<p>12 Reden</p>", "<p>12 Beiträge</p>"), [])

    def test_a_changed_sign_decimal_fraction_or_date_is_reported(self) -> None:
        for old, new in (
            ("+3 Abweichler", "-3 Abweichler"), ("−3 Sitze", "3 Sitze"), ("1.234 Wörter", "1.243 Wörter"),
            ("12,5 Prozent", "12,6 Prozent"), ("21/84 Stimmen", "21/48 Stimmen"), ("am 14.12.2026", "am 15.12.2026"),
        ):
            with self.subTest(old=old):
                self.assertNotEqual(numbers(f"<p>{old}</p>", f"<p>{new}</p>"), [])

    def test_numbers_in_labels_count(self) -> None:
        self.assertNotEqual(numbers('<span title="3 von 41 Reden">x</span>', '<span title="4 von 41 Reden">x</span>'), [])
        self.assertNotEqual(numbers('<time datetime="2026-12-14">x</time>', '<time datetime="2026-12-15">x</time>'), [])
        self.assertEqual(numbers('<span title="3 von 41">x</span>', '<span data-tip="3 von 41">x</span>'), [])

    def test_a_lost_duplicate_is_reported(self) -> None:
        self.assertNotEqual(numbers("<p>12</p><p>12</p>", "<p>12</p>"), [])
        self.assertNotEqual(numbers('<a href="#a">1</a><a href="#a">2</a>', '<a href="#a">1</a>'), [])
        self.assertNotEqual(numbers('<i data-x="1"></i><i data-x="1"></i>', '<i data-x="1"></i>'), [])

    def test_a_changed_link_target_or_data_value_is_reported(self) -> None:
        self.assertEqual(numbers('<a href="a">x</a>', '<a href="b">x</a>'), ["link", "link"])
        self.assertEqual(numbers('<i data-x="1">x</i>', '<i data-x="2">x</i>'), ["data", "data"])

    def test_widths_states_and_order_are_not_compared(self) -> None:
        self.assertEqual(numbers('<i style="width:34%"></i><p class="muted">1 2</p>', '<i style="width:50%"></i><p>2 1</p>'), [])
        self.assertEqual(numbers('<a href="a">1</a><a href="b">2</a>', '<a href="b">2</a><a href="a">1</a>'), [])


def write_tree(root: Path, pages: dict[str, str | bytes]) -> Path:
    for name, content in pages.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


class DirectoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def trees(self, old: dict[str, str | bytes], new: dict[str, str | bytes]) -> tuple[Path, Path]:
        return write_tree(self.root / "old", old), write_tree(self.root / "new", new)

    def test_pages_are_matched_by_relative_path_and_only_differing_ones_print(self) -> None:
        old, new = self.trees(
            {"index.html": "<p>a 1</p>", "protocols/p1.html": "<p>b 2</p>", "protocols/p2.html": "<p>c 3</p>"},
            {"index.html": "<p>a 1</p>", "protocols/p1.html": "<p>b 9</p>", "protocols/p2.html": "<p>c 3</p>"},
        )
        code, out, err = run_cli(old, new)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("protocols/p1.html\n  text:", out)
        self.assertNotIn("index.html", out)
        self.assertNotIn("protocols/p2.html", out)
        self.assertIn("3 pages compared (2 byte-identical, not parsed), 1 with differences, 1 difference", out)

    def test_identical_trees_report_no_difference_and_exit_0(self) -> None:
        old, new = self.trees({"a.html": "<p>1</p>", "d/b.html": "<p>2</p>"}, {"a.html": "<p>1</p>", "d/b.html": "<p>2</p>"})
        code, out, _ = run_cli(old, new)
        self.assertEqual(code, 0)
        self.assertIn("No difference in 2 pages (2 byte-identical, not parsed)", out)

    def test_a_page_on_one_side_only_is_named_and_is_a_difference(self) -> None:
        old, new = self.trees({"a.html": "<p>1</p>", "gone.html": "<p>x</p>"}, {"a.html": "<p>1</p>", "d/new.html": "<p>y</p>"})
        code, out, _ = run_cli(old, new)
        self.assertEqual(code, 1)
        self.assertIn("Only in old: gone.html", out)
        self.assertIn("Only in new: d/new.html", out)
        self.assertIn("1 only in old, 1 only in new", out)

    def test_files_other_than_pages_are_ignored(self) -> None:
        old, new = self.trees({"a.html": "<p>1</p>", "data/x.csv": "1"}, {"a.html": "<p>1</p>", "data/x.csv": "2", "style.css": "p{}"})
        self.assertEqual(run_cli(old, new)[0], 0)

    def test_skipped_counts_add_up_over_the_pages(self) -> None:
        def page(n) -> str:
            return f"<script>{n}</script><p>a</p>"
        old, new = self.trees({"a.html": page(1), "b.html": page(2)}, {"a.html": page(3), "b.html": page(4) + "<style></style>"})
        code, out, _ = run_cli(old, new)
        self.assertEqual(code, 0)
        self.assertIn("script 2 / 2", out)
        self.assertIn("style 0 / 1", out)

    def test_two_page_files_are_compared_whatever_their_names(self) -> None:
        code, out, _ = compare_pages("<p>1</p>", "<p>2</p>")
        self.assertEqual(code, 1)
        self.assertIn("new.html", out)

    def test_the_inputs_stay_unchanged(self) -> None:
        old, new = self.trees({"a.html": "<p>1</p><script>x</script>"}, {"a.html": "<div><p>2</p></div>", "b.html": "<p>b</p>"})
        before = (tree_hash(old), tree_hash(new))
        run_cli(old, new)
        run_cli(old, new, "--multiset")
        self.assertEqual((tree_hash(old), tree_hash(new)), before)

    def test_unusable_input_exits_2_and_says_why(self) -> None:
        old, new = self.trees({"a.html": "<p>1</p>"}, {"a.html": "<p>1</p>"})
        empty = self.root / "empty"
        empty.mkdir()
        (empty / "notes.txt").write_text("no page", encoding="utf-8")
        cases = {
            "missing path": (old, self.root / "missing"),
            "missing old": (self.root / "missing", new),
            "empty directory": (old, empty),
            "empty old directory": (empty, new),
            "file against directory": (old / "a.html", new),
            "directory against file": (old, new / "a.html"),
            "empty old path": ("", new),
            "empty new path": (old, ""),
        }
        for name, (first, second) in cases.items():
            with self.subTest(name):
                code, out, err = run_cli(first, second)
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("ERROR [compare]: "), err)
                self.assertNotIn("No difference", out)

    def test_a_page_that_is_not_utf8_exits_2_and_names_the_page(self) -> None:
        old, new = self.trees({"a.html": b"<p>caf\xe9</p>"}, {"a.html": "<p>caf\u00e9</p>"})
        code, _, err = run_cli(old, new)
        self.assertEqual(code, 2)
        self.assertIn("a.html", err)
        self.assertIn("UTF-8", err)
        code, _, err = run_cli(new, old)
        self.assertEqual(code, 2)


class MeaningClassTests(unittest.TestCase):
    def test_every_meaning_class_has_a_css_rule_in_the_scripts(self) -> None:
        css = "\n".join(path.read_text(encoding="utf-8") for path in sorted(_support.SCRIPTS.rglob("*.py")) if path.name != "compare_page_content.py")
        css += (_support.SCRIPTS / "render" / "assets" / "site.css").read_text(encoding="utf-8")
        missing = [selector for selector in compare.MEANING_SELECTORS if f".{selector}" not in css]
        self.assertEqual(missing, [], "a class the compare reads as a meaning, with no rule in any renderer: renamed or removed?")


class DemoBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls.build = cls.root / "build"
        with contextlib.redirect_stdout(io.StringIO()):
            demo.build_demo(cls.build)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def copy(self, name: str, spread: bool = False) -> Path:
        target = self.root / name
        shutil.copytree(self.build, target)
        if spread:
            # The same pages with a line break between every two tags: parsed, not skipped as identical.
            for path in target.rglob("*.html"):
                path.write_text(path.read_text(encoding="utf-8").replace("><", ">\n<"), encoding="utf-8")
        return target

    def test_a_demo_build_against_itself_reports_no_difference(self) -> None:
        code, out, err = run_cli(self.build, self.copy("same"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No difference in", out)
        self.assertIn("byte-identical", out)

    def test_the_same_pages_with_other_whitespace_report_no_difference_after_parsing(self) -> None:
        code, out, err = run_cli(self.build, self.copy("spread", spread=True))
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("byte-identical", out)

    def test_one_edited_figure_is_exactly_one_difference(self) -> None:
        edited = self.copy("edited")
        page = edited / "abgeordnete" / "index.html"
        markup = page.read_text(encoding="utf-8")
        match = re.search(r"<strong>(\d+)</strong>", markup) or re.search(r">(\d+)<", markup)
        self.assertIsNotNone(match, "the page holds no figure to edit")
        page.write_text(markup[:match.start(1)] + str(int(match[1]) + 1) + markup[match.end(1):], encoding="utf-8")
        code, out, _ = run_cli(self.build, edited)
        self.assertEqual(code, 1)
        self.assertEqual(len(differences(out)), 1, out)
        self.assertIn("abgeordnete/index.html", out)
        self.assertIn(f'"{match[1]}" -> "{int(match[1]) + 1}"', out)


if __name__ == "__main__":
    unittest.main()
