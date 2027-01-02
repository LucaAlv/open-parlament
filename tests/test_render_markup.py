"""The escaping markup kit of scripts/render/ (docs/plans/render-layer-and-order.md L2, L3)."""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

import _support
from render.markup import Attrs, Html, MarkupError, Template, Url, attrs, esc, href, join, trusted

RENDER = _support.SCRIPTS / "render"
HOSTILE = "\"><script>alert('x')</script>&"
HOSTILE_ESCAPED = "&quot;&gt;&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;&amp;"


class HtmlTests(unittest.TestCase):
    def test_plus_escapes_a_plain_string_on_either_side(self) -> None:
        right = Html("<b>") + HOSTILE
        left = HOSTILE + Html("<b>")
        self.assertEqual(right, "<b>" + HOSTILE_ESCAPED)
        self.assertEqual(left, HOSTILE_ESCAPED + "<b>")
        self.assertIsInstance(right, Html)
        self.assertIsInstance(left, Html)

    def test_augmented_plus_escapes_and_stays_html(self) -> None:
        markup = Html("<p>")
        markup += "a & b"
        markup += Html("</p>")
        self.assertEqual(markup, "<p>a &amp; b</p>")
        self.assertIsInstance(markup, Html)

    def test_two_html_values_join_unescaped(self) -> None:
        self.assertEqual(Html("<b>") + Html("</b>"), "<b></b>")

    def test_no_string_method_returns_html_holding_an_unescaped_argument(self) -> None:
        results = {
            "format": Html("<b>{}</b>").format(HOSTILE),
            "format_map": Html("<b>{x}</b>").format_map({"x": HOSTILE}),
            "percent": Html("<b>%s</b>") % HOSTILE,
            "join": Html("<br>").join([HOSTILE, HOSTILE]),
            "join one": Html("").join([HOSTILE]),
            "replace": Html("<b>x</b>").replace("x", HOSTILE),
            "ljust": Html("<b>").ljust(9, "<"),
            "translate": Html("x").translate({ord("x"): HOSTILE}),
            "f-string": f"{Html('<b>')}{HOSTILE}",
        }
        for name, result in results.items():
            with self.subTest(name):
                self.assertNotIsInstance(result, Html)

    def test_esc_passes_html_and_refuses_what_could_print_a_wrong_value(self) -> None:
        self.assertEqual(esc(HOSTILE), HOSTILE_ESCAPED)
        self.assertEqual(esc(Html("<b>")), "<b>")
        self.assertEqual(esc(1234), "1234")
        for value in (None, True, 1.5, ["a"]):
            with self.subTest(value=value), self.assertRaises(TypeError):
                esc(value)

    def test_join_escapes_items_and_separator(self) -> None:
        self.assertEqual(join([Html("<i>"), "a<b", 3], " & "), "<i> &amp; a&lt;b &amp; 3")
        self.assertIsInstance(join([]), Html)

    def test_trusted_needs_a_reason(self) -> None:
        self.assertIsInstance(trusted("<b>", "legacy helper"), Html)
        for reason in ("", "  "):
            with self.assertRaises(MarkupError):
                trusted("<b>", reason)


class TemplateImportTests(unittest.TestCase):
    """A wrong template raises where it is built, which is at import."""

    def assert_refused(self, fields: str, literal: str, message: str) -> None:
        with self.assertRaisesRegex(MarkupError, message):
            Template(fields, literal)

    def test_field_list_and_literal_must_agree(self) -> None:
        self.assert_refused("", "<b>{label}</b>", "label")
        self.assert_refused("label extra", "<b>{label}</b>", "extra")
        self.assert_refused("label label", "<b>{label}</b>", "label")

    def test_stray_braces_positional_fields_conversions_and_specs(self) -> None:
        for literal in ("<b>{</b>", "<b>}</b>", "<b>{}</b>", "<b>{0}</b>", "<b>{x.y}</b>", "<b>{x[0]}</b>", "<b>{x!r}</b>", "<b>{x:>4}</b>"):
            with self.subTest(literal), self.assertRaises(MarkupError):
                Template("x", literal)

    def test_doubled_braces_print_one(self) -> None:
        self.assertEqual(Template("x", "<b>{{{x}}}</b>").render(x=1), "<b>{1}</b>")

    def test_positions_no_value_may_stand_in(self) -> None:
        rows = {
            "unquoted attribute": "<a class={x}>",
            "unquoted attribute, after text": "<a class=a{x}>",
            "tag name": "<{x}>",
            "part of a tag name": "<h{x}>",
            "end tag": "</{x}>",
            "attribute name": '<a data-{x}="1">',
            "event handler": '<a onclick="{x}">',
            "event handler, upper case": "<a ONCLICK='{x}'>",
            "srcset": '<img srcset="{x}">',
            "srcdoc": '<iframe srcdoc="{x}"></iframe>',
            "comment": "<!-- {x} -->",
            "declaration": "<!doctype {x}>",
            "script": "<script>let a = '{x}';</script>",
            "style element": "<style>a {{ color: {x} }}</style>",
            "script, upper case": "<SCRIPT>{x}</SCRIPT>",
            "style property": '<i style="color:{x}"></i>',
            "style custom property after another declaration": '<i style="color:red;--n:{x}"></i>',
            "style custom property beside another declaration": '<i style="--n:{x};color:red"></i>',
        }
        for name, literal in rows.items():
            with self.subTest(name):
                self.assert_refused("x", literal, "x")

    def test_text_after_a_closed_script_accepts_a_value_again(self) -> None:
        self.assertEqual(Template("x", "<script>a < b</script>{x}").render(x="<"), "<script>a < b</script>&lt;")

    def test_a_url_attribute_is_one_field_or_fully_literal(self) -> None:
        for attribute in ("href", "src", "action", "formaction", "poster", "xlink:href", "HREF"):
            for literal in (f'<a {attribute}="x/{{x}}">', f"<a {attribute}='{{x}}#a'>"):
                with self.subTest(literal):
                    self.assert_refused("x", literal, "x")
        Template("", '<a href="index.html">Start</a>')

    def test_a_template_may_not_end_inside_a_tag(self) -> None:
        for literal in ("<a", '<a href="x', "<a class=x", "<!-- a", "<script>a"):
            with self.subTest(literal):
                self.assert_refused("", literal, "ends inside")


class TemplateRenderTests(unittest.TestCase):
    def test_text_escapes_strings_and_passes_html(self) -> None:
        template = Template("a b c", "<p>{a}{b}{c}</p>")
        result = template.render(a=HOSTILE, b=Html("<br>"), c=7)
        self.assertEqual(result, f"<p>{HOSTILE_ESCAPED}<br>7</p>")
        self.assertIsInstance(result, Html)

    def test_render_needs_exactly_the_declared_fields(self) -> None:
        template = Template("a", "<p>{a}</p>")
        with self.assertRaisesRegex(TypeError, "a"):
            template.render()
        with self.assertRaisesRegex(TypeError, "b"):
            template.render(a="x", b="y")

    def test_absent_and_ambiguous_values_are_refused_by_name(self) -> None:
        template = Template("count", "<p>{count}</p>")
        for value in (None, True, False, 1.5, [], b"x"):
            with self.subTest(value=value), self.assertRaisesRegex(TypeError, r"<p>.*count"):
                template.render(count=value)

    def test_an_attribute_escapes_quotes_and_refuses_html(self) -> None:
        for quote in "\"'":
            template = Template("x", f"<a title={quote}{{x}}{quote}>")
            self.assertEqual(template.render(x=HOSTILE), f"<a title={quote}{HOSTILE_ESCAPED}{quote}>")
            with self.assertRaises(TypeError):
                template.render(x=Html('" onclick="y'))

    def test_a_url_attribute_accepts_only_what_href_returns(self) -> None:
        template = Template("x", '<a href="{x}">')
        self.assertEqual(template.render(x=href("a?b=1&c=2")), '<a href="a?b=1&amp;c=2">')
        for value in ("a.html", Html("a.html"), 1):
            with self.subTest(value=value), self.assertRaises(TypeError):
                template.render(x=value)

    def test_inside_a_tag_only_attrs_is_accepted(self) -> None:
        template = Template("extra", '<button type="button" {extra}>')
        self.assertEqual(template.render(extra=attrs({"disabled": True})), '<button type="button" disabled>')
        self.assertEqual(template.render(extra=attrs({})), '<button type="button">')
        for value in ("disabled", Html("disabled")):
            with self.assertRaises(TypeError):
                template.render(extra=value)

    def test_style_takes_whole_numbers_as_custom_properties(self) -> None:
        template = Template("n of", '<i style="--n:{n};--of:{of}"></i>')
        self.assertEqual(template.render(n=3, of=736), '<i style="--n:3;--of:736"></i>')
        for value in ("3", "1;color:red", True, Html("3")):
            with self.subTest(value=value), self.assertRaises(TypeError):
                template.render(n=value, of=1)

    def test_only_html_whitespace_separates_tag_parts(self) -> None:
        # HTML splits on tab, LF, FF, CR and space; NBSP, \v and U+001C..1F belong to the name or value.
        for c in ("\u00a0", "\v", "\x1c", "\x1f", "\u2009"):
            for literal in (
                f'<a class=y{c}title="{{x}}">',
                f'<a class={c}"{{x}}">',
                f'<a{c}title="{{x}}">',
                f'<a class="y"{c}title="{{x}}">',
            ):
                with self.subTest(literal=literal), self.assertRaises(MarkupError):
                    Template("x", literal)
        for c in ("\t", "\n", "\f", "\r", " "):
            template = Template("x", f'<a class=y{c}title="{{x}}">')
            self.assertEqual(template.render(x='"'), f'<a class=y{c}title="&quot;">')

    def test_attrs_keeps_a_no_break_space_before_it(self) -> None:
        template = Template("x", "<a class=y\u00a0 {x}>")
        self.assertEqual(template.render(x=attrs({"disabled": True})), "<a class=y\u00a0 disabled>")
        self.assertEqual(template.render(x=attrs({})), "<a class=y\u00a0>")

    def test_attrs_may_not_stand_in_text(self) -> None:
        # Attrs is not Html: in text it is escaped like any other string.
        self.assertNotIsInstance(attrs({"disabled": True}), Html)
        self.assertEqual(Template("x", "{x}").render(x=attrs({"id": "a"})), "id=&quot;a&quot;")


class AttrsTests(unittest.TestCase):
    def test_values_are_escaped_and_false_is_left_out(self) -> None:
        result = attrs({"aria-label": HOSTILE, "data-n": 3, "disabled": True, "open": False})
        self.assertEqual(result, f'aria-label="{HOSTILE_ESCAPED}" data-n="3" disabled')
        self.assertIsInstance(result, Attrs)

    def test_unknown_names_are_refused(self) -> None:
        for name in ("onclick", "href", "style", "src", "data-", "aria-x y", "DATA-x", 'data-x"', ""):
            with self.subTest(name), self.assertRaises(MarkupError):
                attrs({name: "x"})

    def test_values_that_would_print_wrongly_are_refused(self) -> None:
        rows = ({"data-x": None}, {"data-x": 1.5}, {"data-x": Html("x")}, {"aria-pressed": True})
        for row in rows:
            with self.subTest(row), self.assertRaises(TypeError):
                attrs(row)


class HrefTests(unittest.TestCase):
    def test_accepted(self) -> None:
        for value in (
            "https://www.bundestag.de/a?b=c#d", "http://example.org", "HTTPS://example.org/", "mailto:a@example.org",
            "index.html", "../votes/index.html", "./a", "/a/b", "?q=1:2", "#a:b", "a/b:c", "https://example.org/a@b",
        ):
            with self.subTest(value):
                result = href(value)
                self.assertEqual(result, value)
                self.assertIsInstance(result, Url)

    def test_refused(self) -> None:
        for value in (
            "javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,x", "file:///etc/passwd", "ftp://example.org", "vbscript:x",
            "//example.org", "///example.org", "https:example.org", "https://", "https:///example.org", "https://?a",
            "https://a@b.example", "https://a:b@b.example", "https://b.example:port/", "https://a b.example/",
            "\\\\example.org", "/\\example.org", "java\nscript:alert(1)", "a\tb", "a\x00b", "a\x7fb", "a\x85b",
            " index.html", "index.html ", " index.html", "", "mailto:", "x:y",
        ):
            with self.subTest(value), self.assertRaises(MarkupError):
                href(value)

    def test_only_a_plain_string_is_a_link(self) -> None:
        for value in (None, 1, Html("a&amp;b")):
            with self.subTest(value=value), self.assertRaises(TypeError):
                href(value)


#: Every trusted() call in scripts/render/: (file, function, reason). A new row is
#: a hole in the escaping, so a reviewer checks that the markup holds no data.
TRUSTED_CALLS: set[tuple[str, str, str]] = {
    ("shell.py", "page", "fixed script, holds no data"),
    ("pages/_dossier_votes.py", "_committees", "features.votes escapes each number and checks each link"),
    ("pages/_dossier_votes.py", "_vote", "features.votes escapes each number and checks each link"),
    ("pages/_dossier_votes.py", "_vote", "features.votes escapes the outcome and its note"),
    ("pages/dossier.py", "_item", "render_html escapes the records; only the development view prints them"),
    ("pages/dossier.py", "page", "render_html escapes the records; only the development view prints them"),
    ("pages/votes_archive.py", "_details", "features.votes escapes each number and checks each link"),
    ("pages/votes_archive.py", "_details", "features.votes escapes the outcome and its note"),
}


def render_sources() -> list[tuple[str, ast.Module]]:
    return [
        (path.relative_to(RENDER).as_posix(), ast.parse(path.read_text(encoding="utf-8")))
        for path in sorted(RENDER.rglob("*.py"))
        if "__pycache__" not in path.parts
    ]


def called_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    return node.func.attr if isinstance(node.func, ast.Attribute) else ""


def source_problems(file: str, tree: ast.Module) -> list[str]:
    """What the source rules of scripts/render/ refuse in one file."""
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = called_name(node)
            if name == "Template":
                arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
                if not all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in arguments):
                    problems.append(f"{file}:{node.lineno}: a Template is built from string literals only")
            if name == "Html" and file != "markup.py":
                problems.append(f"{file}:{node.lineno}: Html(...) is called only in markup.py; use Template, join or trusted")
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name in {"Html", "trusted", "Template"} and alias.asname:
                    problems.append(f"{file}:{node.lineno}: {alias.name} is imported under another name")
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in {"Html", "trusted", "Template"}:
            problems.append(f"{file}:{node.lineno}: {node.value.id} is bound to another name")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and file not in _support.NOT_RESTYLED:
            if re.search(r"(?<![&\w])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b", node.value):
                problems.append(f"{file}:{node.lineno}: a hex colour belongs in DESIGN.md and site.css")
    return problems


def trusted_calls(file: str, tree: ast.Module) -> set[tuple[str, str, str]]:
    found = set()
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.Module)):
            continue
        # Nearest enclosing function only: nested ones are walked on their own.
        stack = list(ast.iter_child_nodes(function))
        while stack:
            node = stack.pop()
            if isinstance(node, ast.FunctionDef):
                continue
            stack.extend(ast.iter_child_nodes(node))
            if isinstance(node, ast.Call) and called_name(node) == "trusted":
                values = [*node.args[1:2], *(keyword.value for keyword in node.keywords if keyword.arg == "reason")]
                reason = values[0].value if values and isinstance(values[0], ast.Constant) else "(not a literal)"
                found.add((file, getattr(function, "name", "(module)"), reason))
    return found


class SourceRuleTests(unittest.TestCase):
    def test_the_render_package_keeps_the_source_rules(self) -> None:
        problems = [problem for file, tree in render_sources() for problem in source_problems(file, tree)]
        self.assertEqual(problems, [])

    def test_a_page_waiting_for_its_restyle_still_prints_its_own_css(self) -> None:
        for file in sorted(_support.NOT_RESTYLED):
            with self.subTest(file):
                self.assertIn("<style>", (RENDER / file).read_text(encoding="utf-8"), "restyled: remove its line from _support.NOT_RESTYLED")

    def test_the_rules_see_what_they_forbid(self) -> None:
        for source in (
            "Template('x', f'<b>{x}</b>')", "Template('x', BODY)", "markup.Template('x', literal=a + b)",
            "Html(value)", "markup.Html(value)", "from render.markup import Html as H", "from render.markup import trusted as t",
            "H = Html", "COLOUR = '#2456BE'", "x = 'color:#fff'",
        ):
            with self.subTest(source):
                self.assertEqual(len(source_problems("shell.py", ast.parse(source))), 1)
        self.assertEqual(source_problems("shell.py", ast.parse("Template('x', '<b>' '{x}</b>')\ny = '&#8212; #abschnitt'")), [])

    def test_every_trusted_call_is_listed(self) -> None:
        found = set().union(*(trusted_calls(file, tree) for file, tree in render_sources()))
        self.assertEqual(found, TRUSTED_CALLS)


if __name__ == "__main__":
    unittest.main()
