"""tests/_page.py reads a page the way a content test needs it: text, links, attribute values and
element selection, without depending on the markup around them."""

from __future__ import annotations

import unittest

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from _page import Page


class TextTests(unittest.TestCase):
    def test_inline_elements_join_and_blocks_are_separated_by_one_space(self) -> None:
        page = Page("<p>Das ist <b>fett</b>ge<i>druckt</i>.</p><p>Zweiter   Absatz</p><ul><li>eins</li><li>zwei</li></ul>")
        self.assertEqual(page.text(), "Das ist fettgedruckt. Zweiter Absatz eins zwei")

    def test_table_cells_and_line_breaks_separate_words(self) -> None:
        page = Page("<table><tr><td>1</td><td>23</td></tr></table>a<br>b")
        self.assertEqual(page.text(), "1 23 a b")

    def test_whitespace_collapses_including_nbsp_and_thin_space(self) -> None:
        self.assertEqual(Page("<p> a\n\t b&nbsp;c d e </p>").text(), "a b c d e")

    def test_script_and_style_are_not_text_but_details_and_title_are(self) -> None:
        page = Page(
            "<title>Titel</title><style>p { color: red }</style><script>var x = 1 < 2;</script>"
            "<details><summary>Mehr</summary>versteckt</details>"
        )
        self.assertEqual(page.text(), "Titel Mehr versteckt")

    def test_text_after_the_last_tag_is_kept(self) -> None:
        self.assertEqual(Page("<p>eins</p>danach").text(), "eins danach")
        self.assertEqual(Page("nur Text").text(), "nur Text")

    def test_entities_are_decoded(self) -> None:
        self.assertEqual(Page("<p>A &amp; B &lt;c&gt;</p>").text(), "A & B <c>")


class LinksAndDataTests(unittest.TestCase):
    def test_links_are_the_hrefs_in_order(self) -> None:
        page = Page('<a href="#a">1</a><link rel="stylesheet" href="x.css"><p><a href="b.html">2</a><a>no href</a></p>')
        self.assertEqual(page.links(), ["#a", "b.html"])

    def test_data_lists_the_values_of_one_attribute_in_order(self) -> None:
        page = Page('<div data-id="x"><span data-id="y" data-other="1"></span></div><p data-id="">z</p><b data-other="2"></b>')
        self.assertEqual(page.data("data-id"), ["x", "y", ""])
        self.assertEqual(page.data("data-other"), ["1", "2"])
        self.assertEqual(page.data("data-none"), [])

    def test_a_boolean_attribute_has_an_empty_value(self) -> None:
        self.assertEqual(Page("<input data-flag disabled>").data("data-flag"), [""])


class SelectTests(unittest.TestCase):
    MARKUP = (
        '<article class="card wide" id="a" data-x="1"><h2 class="t">Eins</h2><a class="t" href="#a">link</a></article>'
        '<article class="card" id="b" data-x="2" data-component="vote"><h2>Zwei</h2></article>'
    )

    def setUp(self) -> None:
        self.page = Page(self.MARKUP)

    def ids(self, selector: str) -> list[str | None]:
        return [element.attrs.get("id") for element in self.page.select(selector)]

    def test_tag(self) -> None:
        self.assertEqual([e.tag for e in self.page.select("h2")], ["h2", "h2"])

    def test_class_matches_one_token_of_several(self) -> None:
        self.assertEqual(self.ids(".card"), ["a", "b"])
        self.assertEqual(self.ids(".wide"), ["a"])
        self.assertEqual(self.ids(".car"), [])

    def test_attribute_presence_and_value(self) -> None:
        self.assertEqual(self.ids("[data-x]"), ["a", "b"])
        self.assertEqual(self.ids('[data-x="2"]'), ["b"])
        self.assertEqual(self.ids("[data-x=1]"), ["a"])
        self.assertEqual(self.ids("[data-component]"), ["b"])
        self.assertEqual(self.ids('[data-component="vote"]'), ["b"])
        self.assertEqual(self.ids('[data-component="other"]'), [])

    def test_tag_class_and_attribute_combine_on_one_element(self) -> None:
        self.assertEqual([e.tag for e in self.page.select(".t")], ["h2", "a"])
        self.assertEqual([e.tag for e in self.page.select("a.t")], ["a"])
        self.assertEqual(self.ids('article.card[data-x="2"]'), ["b"])
        self.assertEqual(self.ids('article.wide[data-x="2"]'), [])

    def test_a_selected_element_reads_like_a_page_for_its_own_content(self) -> None:
        first = self.page.select("article")[0]
        self.assertEqual(first.attrs["id"], "a")
        self.assertEqual(first.text(), "Eins link")
        self.assertEqual(first.links(), ["#a"])
        self.assertEqual(first.data("data-x"), ["1"])  # its own attribute counts
        self.assertEqual(self.page.select("a")[0].links(), ["#a"])
        # A descendant selector is select() on a result.
        self.assertEqual([e.text() for e in first.select(".t")], ["Eins", "link"])
        self.assertEqual(self.page.select("article")[1].links(), [])

    def test_select_on_an_element_does_not_return_the_element_itself(self) -> None:
        self.assertEqual(self.page.select("article")[0].select("article"), [])

    def test_a_descendant_selector_is_refused(self) -> None:
        for selector in ("article h2", "article > h2", "h2, a", "", ".", "[data-x"):
            with self.subTest(selector=selector), self.assertRaises(ValueError):
                self.page.select(selector)


class MarkupShapeTests(unittest.TestCase):
    def test_a_fragment_is_a_page(self) -> None:
        page = Page('<li class="x"><a href="h">k</a></li>')
        self.assertEqual(page.select("li.x")[0].links(), ["h"])

    def test_void_elements_take_no_children(self) -> None:
        page = Page('<p>a<br>b<img src="i.png" alt="x"><input data-v="1">c</p><span>d</span>')
        # <img> and <input> are inline: only <br> breaks the line.
        self.assertEqual(page.text(), "a bc d")
        self.assertEqual(page.select("p")[0].text(), "a bc")
        self.assertEqual(page.select("img")[0].text(), "")

    def test_an_unmatched_end_tag_is_ignored(self) -> None:
        page = Page("<p>a</b></div>b</p><span>c</span>")
        self.assertEqual(page.select("p")[0].text(), "ab")
        self.assertEqual(page.text(), "ab c")

    def test_an_end_tag_closes_back_to_its_match(self) -> None:
        # The unclosed <b> ends with the paragraph; the span is a sibling of the paragraph.
        page = Page("<p>a<b>b</p><span>c</span>")
        self.assertEqual(page.select("p")[0].text(), "ab")
        self.assertEqual(page.select("span")[0].text(), "c")

    def test_a_deeply_unclosed_page_does_not_overflow_the_stack(self) -> None:
        page = Page("<div>" * 5000 + "x")
        self.assertEqual(page.text(), "x")
        self.assertEqual(len(page.select("div")), 5000)

    def test_an_attribute_without_value_and_duplicate_ids_are_kept(self) -> None:
        page = Page('<p id="a" hidden>x</p><p id="a">y</p>')
        self.assertEqual(page.data("id"), ["a", "a"])
        self.assertEqual(page.select("[hidden]")[0].attrs["hidden"], "")


if __name__ == "__main__":
    unittest.main()
