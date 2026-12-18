"""The design tokens of site.css, generated from DESIGN.md's front matter.

Run it after changing the front matter; ``--check`` exits 1 when the block in
site.css is out of date::

    uv run --python 3.13.18 python scripts/render/tokens.py

Every token is either mapped to a CSS variable here or named in ``IGNORED``, so a
new one cannot be left out by accident. This module imports only the standard
library, because it runs by path.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DESIGN_PATH = ROOT / "DESIGN.md"
CSS_PATH = Path(__file__).resolve().parent / "assets" / "site.css"

BEGIN = "/* tokens:begin: generated from DESIGN.md by scripts/render/tokens.py, do not edit */"
END = "/* tokens:end */"


class TokenError(ValueError):
    """Front matter this module does not read, or a token nothing maps."""


# ---------------------------------------------------------------------------
# Front matter
# ---------------------------------------------------------------------------

_LINE = re.compile(r"( *)([A-Za-z0-9][A-Za-z0-9-]*):(?: (.+))?")
_REFERENCE = re.compile(r"\{([\w-]+(?:\.[\w-]+)*)\}")


def _scalar(text: str, where: str) -> str:
    if text.startswith('"'):
        match = re.fullmatch(r'"([^"\\]*)"', text)
        if not match:
            raise TokenError(f"{where}: a quoted value must close on its line and hold no backslash")
        return match.group(1)
    if text[0] in "'[{&*!|>%@`#-?" and not re.match(r"-[\d.]", text) or re.search(r" #|: |:$", text):
        raise TokenError(f"{where}: {text!r} uses YAML this parser does not read")
    return text


def front_matter(markdown: str) -> dict[str, Any]:
    """The YAML between the file's first two ``---`` lines, as nested dicts of
    strings. Reads nested maps indented by two spaces, plain and double-quoted
    scalars, ``{group.name}`` references and whole-line comments; raises
    TokenError on anything else."""
    lines = markdown.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise TokenError("the file has no front matter between two --- lines")
    root: dict[str, Any] = {}
    stack = [root]  # stack[n] is the open map at depth n
    for number, line in enumerate(lines[1 : lines.index("---", 1)], 2):
        if not line.strip() or line.lstrip(" ").startswith("#"):
            continue
        match = _LINE.fullmatch(line.rstrip(" "))
        depth, odd = divmod(len(match.group(1)), 2) if match else (0, 0)
        if not match or odd or depth >= len(stack):
            raise TokenError(f"line {number}: {line!r} is not a key of an open map")
        del stack[depth + 1 :]
        key, text = match.group(2), match.group(3)
        if key in stack[depth]:
            raise TokenError(f"line {number}: {key} appears twice")
        if text is None:
            stack[depth][key] = {}
            stack.append(stack[depth][key])
        else:
            stack[depth][key] = _scalar(text.strip(), f"line {number}")
    return _resolved(root, root, "")


def _resolved(node: dict[str, Any], root: dict[str, Any], path: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in node.items():
        where = f"{path}{key}"
        if isinstance(value, dict):
            if not value:
                raise TokenError(f"{where} is empty")
            out[key] = _resolved(value, root, f"{where}.")
            continue
        match = _REFERENCE.fullmatch(value)
        if match:
            target: Any = root
            for part in match.group(1).split("."):
                target = target.get(part) if isinstance(target, dict) else None
            if not isinstance(target, str) or "{" in target:
                raise TokenError(f"{where}: {value} names no single value")
            value = target
        elif "{" in value or "}" in value:
            raise TokenError(f"{where}: a reference must be the whole value")
        out[key] = value
    return out


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------

#: Colour token -> variable. Each needs a "-dark" counterpart.
COLOURS = {
    "ground": "--ground",
    "slip": "--slip",
    "slip-edge": "--edge",
    "text": "--ink",
    "text-muted": "--ink-2",
    "hairline": "--hair",
    "ghost-line": "--ghost",
    "vote-yes": "--v-ja",
    "vote-no": "--v-nein",
    "vote-abstain-fill": "--v-enth-fill",
    "vote-abstain-line": "--v-enth-line",
    "vote-absent": "--v-abs",
    "fraktion-cdu-csu": "--f-cdu",
    "fraktion-afd": "--f-afd",
    "fraktion-spd": "--f-spd",
    "fraktion-gruene": "--f-gruene",
    "fraktion-linke": "--f-linke",
    "fraktion-fdp": "--f-fdp",
    "fraktion-bsw": "--f-bsw",
    "fraktion-none": "--f-none",
}

#: Font family -> (variable, what follows it in the stack). The family names are
#: also the ones the @font-face rules of site.css declare.
FAMILIES = {
    "D-DIN Condensed": ("--display", '"Arial Narrow", sans-serif'),
    "Atkinson Hyperlegible Next": ("--body", "Verdana, sans-serif"),
    "Atkinson Hyperlegible Mono": ("--mono", "ui-monospace, monospace"),
}

TYPE_PROPERTIES = {"fontFamily", "fontWeight", "fontSize", "lineHeight", "letterSpacing"}

#: The front matter gives these two no line height; they take that of figure-small.
LINE_HEIGHTS = {"figure": "1.35", "reference": "1.35"}

#: Any other single value -> variable. The four vote cards share one width, and
#: three of them one height, so several paths may name the same variable.
VALUES = {
    "rounded.card": "--r-card",
    "rounded.slip": "--r-slip",
    "rounded.control": "--r-control",
    "spacing.xs": "--s1",
    "spacing.sm": "--s2",
    "spacing.md": "--s3",
    "spacing.lg": "--s4",
    "spacing.xl": "--s5",
    "spacing.2xl": "--s6",
    "spacing.3xl": "--s7",
    "spacing.4xl": "--s8",
    "spacing.target": "--target",
    "components.vote-card-yes.width": "--cw",
    "components.vote-card-no.width": "--cw",
    "components.vote-card-abstain.width": "--cw",
    "components.vote-card-absent.width": "--cw",
    "components.vote-card-yes.height": "--ch",
    "components.vote-card-no.height": "--ch",
    "components.vote-card-abstain.height": "--ch",
    "components.vote-card-absent.height": "--ch-abs",
    "components.strip.height": "--strip-h",
}

#: Values that need no variable of their own.
IGNORED = {
    "name": "the name of the design",
    "description": "prose",
    # References to tokens that have a variable; the component rules of site.css
    # use that variable.
    "components.slip.backgroundColor": "--slip",
    "components.slip.textColor": "--ink",
    "components.slip.rounded": "--r-slip",
    "components.slip.padding": "--s5",
    "components.vote-card-yes.backgroundColor": "--v-ja",
    "components.vote-card-yes.rounded": "--r-card",
    "components.vote-card-no.backgroundColor": "--v-nein",
    "components.vote-card-no.rounded": "--r-card",
    "components.vote-card-abstain.backgroundColor": "--v-enth-fill",
    "components.vote-card-abstain.rounded": "--r-card",
    "components.vote-card-absent.backgroundColor": "--v-abs",
    "components.vote-card-absent.rounded": "--r-card",
    "components.strip.backgroundColor": "--slip",
    "components.control.textColor": "--ink",
    "components.control.rounded": "--r-control",
    "components.control.height": "--target",
}


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------


def _leaves(node: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update(_leaves(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = value
    return out


def _colours(tokens: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    names = {name.removesuffix("-dark") for name in tokens}
    if names != set(COLOURS):
        raise TokenError(f"colours without a variable, or variables without a colour: {sorted(names ^ set(COLOURS))}")
    light, dark = {}, {}
    for name, variable in COLOURS.items():
        for mode, key in ((light, name), (dark, f"{name}-dark")):
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?", tokens.get(key, "")):
                raise TokenError(f"colours.{key} is missing or no hex colour")
            mode[variable] = tokens[key]
    return light, dark


def _type(styles: dict[str, dict[str, str]]) -> dict[str, str]:
    out = {variable: f'"{family}", {fallback}' for family, (variable, fallback) in FAMILIES.items()}
    for name, style in styles.items():
        unknown = set(style) - TYPE_PROPERTIES
        if unknown or not {"fontFamily", "fontWeight", "fontSize"} <= set(style):
            raise TokenError(f"typography.{name}: unknown or missing properties {sorted(unknown) or sorted(style)}")
        if style["fontFamily"] not in FAMILIES:
            raise TokenError(f"typography.{name}: no stack for the family {style['fontFamily']}")
        if ("lineHeight" in style) == (name in LINE_HEIGHTS):
            raise TokenError(f"typography.{name}: the line height stands in the front matter or in LINE_HEIGHTS, not in both or neither")
        height = style.get("lineHeight") or LINE_HEIGHTS[name]
        family = FAMILIES[style["fontFamily"]][0]
        out[f"--t-{name}"] = f"{style['fontWeight']} {style['fontSize']}/{height} var({family})"
        out[f"--ls-{name}"] = style.get("letterSpacing", "normal")
    return out


def _values(leaves: dict[str, str]) -> dict[str, str]:
    expected = set(VALUES) | set(IGNORED)
    if set(leaves) != expected:
        raise TokenError(f"tokens neither mapped nor ignored, or mapped but gone: {sorted(set(leaves) ^ expected)}")
    out: dict[str, str] = {}
    for path, variable in VALUES.items():
        if out.setdefault(variable, leaves[path]) != leaves[path]:
            raise TokenError(f"{path} is {leaves[path]}, but {variable} is already {out[variable]}")
    return out


def _block(selector: str, scheme: str, values: dict[str, str], indent: str = "") -> str:
    lines = [f"{selector} {{", f"  color-scheme: {scheme};", *(f"  {name}: {value};" for name, value in values.items()), "}"]
    return "\n".join(indent + line for line in lines)


def css(design: dict[str, Any]) -> str:
    """The generated rules: light, then dark by system preference, then dark by
    the reader's choice. Both dark blocks are for screens, so print is light."""
    rest = {key: value for key, value in design.items() if key not in {"colors", "typography"}}
    light, dark = _colours(design.get("colors", {}))
    values = {**light, **_type(design.get("typography", {})), **_values(_leaves(rest))}
    for name, value in values.items():
        if re.search(r"[;{}<>\\]|/\*", value):
            raise TokenError(f"{name}: {value!r} is no plain CSS value")
    return "\n".join((
        _block(":root", "light", values),
        "@media screen and (prefers-color-scheme: dark) {",
        _block(':root:not([data-theme="light"])', "dark", dark, "  "),
        "}",
        "@media screen {",
        _block(':root[data-theme="dark"]', "dark", dark, "  "),
        "}",
    ))


def with_block(stylesheet: str, generated: str) -> str:
    """The stylesheet with the text between its two markers replaced."""
    if stylesheet.count(BEGIN) != 1 or stylesheet.count(END) != 1 or stylesheet.index(BEGIN) > stylesheet.index(END):
        raise TokenError("site.css must hold the two tokens markers once each, in order")
    before, rest = stylesheet.split(BEGIN)
    return f"{before}{BEGIN}\n{generated}\n{END}{rest.split(END)[1]}"


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the design tokens of site.css from DESIGN.md's front matter.")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 when the block is out of date")
    options = parser.parse_args(arguments)
    stylesheet = CSS_PATH.read_text(encoding="utf-8")
    try:
        current = with_block(stylesheet, css(front_matter(DESIGN_PATH.read_text(encoding="utf-8"))))
    except TokenError as exc:
        print(f"ERROR [design-tokens]: {exc}", file=sys.stderr)
        return 2
    if options.check:
        if current != stylesheet:
            print("ERROR [design-tokens]: the token block in site.css does not match DESIGN.md. Fix: run scripts/render/tokens.py", file=sys.stderr)
            return 1
        return 0
    CSS_PATH.write_text(current, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
