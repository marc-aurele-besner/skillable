#!/usr/bin/env python3
"""Check a set of logo marks and build the comparison page. Standard library only.

    python3 logo_board.py init logos/          # write a logos.json to fill in
    python3 logo_board.py check logos/
    python3 logo_board.py build logos/ --out board.html

The folder holds logos.json and marks/A1.svg … marks/<letter>8.svg. A mark is a
64 × 64 SVG that uses only currentColor, var(--accent), var(--ground), and none,
so one file serves every tile: light, dark, one color, and app icon.

build refuses to run while check reports an error. Exit code: 0 clean or
warnings only, 1 errors, 2 could not run.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PER_DIRECTION = 8
PAINTS = {"currentcolor", "var(--accent)", "var(--ground)", "none", "inherit"}
SHAPES = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"}
ALLOWED = SHAPES | {"svg", "g", "title", "desc", "defs", "clipPath", "mask", "use"}
EXAMPLE = {
    "brand": "Fieldnote",
    "wordmark": {"family": "Inter", "weight": 700, "spacing": "-0.02em",
                 "stylesheet": "https://fonts.googleapis.com/css2?family=Inter:wght@700&display=swap"},
    "radius": "22%",
    "palette": {"light": {"ground": "#ffffff", "ink": "#17191c", "accent": "#1c6b4a"},
                "dark": {"ground": "#14161a", "ink": "#eceef1", "accent": "#7fd6a6"}},
    "current": None,
    "directions": [{"letter": "A", "name": "Direction name", "thesis": "One sentence.",
                    "logos": [{"name": "Logo name", "why": "One line."} for _ in range(PER_DIRECTION)]}],
}


class CannotRun(Exception):
    pass


def luminance(color: str) -> float | None:
    match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color.strip(), re.I)
    if not match:
        return None
    digits = match[1] if len(match[1]) == 6 else "".join(c * 2 for c in match[1])
    channels = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def number(text: str | None) -> float | None:
    match = re.fullmatch(r"\s*(-?[\d.]+)(?:px)?\s*", text or "")
    return float(match[1]) if match else None


def bounds(element: ET.Element, tag: str) -> list[float]:
    """Outer x and y values of a simple shape. Paths are judged by eye."""
    get = lambda name: number(element.get(name)) or 0.0  # noqa: E731
    if tag == "rect":
        return [get("x"), get("y"), get("x") + get("width"), get("y") + get("height")]
    if tag in {"circle", "ellipse"}:
        rx, ry = (get("r"), get("r")) if tag == "circle" else (get("rx"), get("ry"))
        return [get("cx") - rx, get("cy") - ry, get("cx") + rx, get("cy") + ry]
    if tag == "line":
        return [get("x1"), get("y1"), get("x2"), get("y2")]
    if tag in {"polygon", "polyline"}:
        return [float(n) for n in re.findall(r"-?\d*\.?\d+", element.get("points", ""))]
    return []


def check_mark(path: Path) -> tuple[list[tuple[str, str]], str]:
    issues: list[tuple[str, str]] = []
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
    except (OSError, ET.ParseError) as error:
        return [("error", f"cannot be read: {error}")], ""
    if (root.get("viewBox") or "").split() != ["0", "0", "64", "64"]:
        issues.append(("error", 'needs viewBox="0 0 64 64"'))
    geometry, moved = [], False

    def walk(element: ET.Element, inherited: dict, hidden: bool, moved: bool) -> None:
        tag = element.tag.split("}")[-1]
        moved = moved or bool(element.get("transform"))
        if tag not in ALLOWED:
            issues.append(("error", f"<{tag}> is not allowed: marks are plain shapes"))
            return
        styles = dict(p.split(":", 1) for p in (element.get("style") or "").replace(" ", "").split(";") if ":" in p)
        here = dict(inherited)
        for name in ("fill", "stroke", "stroke-width"):
            value = styles.get(name, element.get(name))
            if value is not None:
                here[name] = value
                if name != "stroke-width" and value.replace(" ", "").lower() not in PAINTS and not hidden:
                    issues.append(("error", f'{name}="{value}": use currentColor, var(--accent), or var(--ground)'))
        for name in ("opacity", "fill-opacity", "stroke-opacity", "filter"):
            if styles.get(name, element.get(name)) not in (None, "1", "none"):
                issues.append(("error", f"uses {name}: it does not survive one-color printing"))
        hidden = hidden or tag in {"mask", "clipPath", "defs"}
        if tag in SHAPES:
            shape = {k: " ".join(v.split()) for k, v in element.attrib.items()
                     if k not in {"fill", "stroke", "class", "id", "style"}}
            geometry.append(tag + json.dumps(shape, sort_keys=True))
            if not hidden and here.get("fill") is None and here.get("stroke") is None:
                issues.append(("error", f"<{tag}> has no fill or stroke, so it stays black on the dark tile"))
            stroked = here.get("stroke", "none") != "none"
            width = (number(here.get("stroke-width")) or 1.0) if stroked else 0.0
            if stroked and width < 4 and not moved:
                issues.append(("error", f"stroke of {width:g} units vanishes at 16 px: use 4 to 6"))
            edge = bounds(element, tag)
            if edge and not moved and not hidden and (min(edge) - width / 2 < 3.9 or max(edge) + width / 2 > 60.1):
                issues.append(("warn", f"<{tag}> enters the 4-unit margin"))
        for child in element:
            walk(child, here, hidden, moved)

    walk(root, {}, False, moved)
    if not geometry:
        issues.append(("error", "draws nothing"))
    if len(geometry) > 12:
        issues.append(("warn", f"{len(geometry)} shapes: probably too detailed for 16 px"))
    return list(dict.fromkeys(issues)), ";".join(sorted(geometry))


def load(folder: Path) -> dict:
    try:
        return json.loads((folder / "logos.json").read_text(encoding="utf-8"))
    except OSError as error:
        raise CannotRun(f"{folder / 'logos.json'} is missing: run init first") from error
    except ValueError as error:
        raise CannotRun(f"logos.json is not valid JSON: {error}") from error


def check(folder: Path) -> tuple[dict, list[tuple[str, str]]]:
    data, issues, drawn = load(folder), [], {}
    try:
        for theme, colors in data["palette"].items():
            ground = luminance(colors["ground"])
            for role in ("ink", "accent"):
                value = luminance(colors[role])
                if ground is None or value is None:
                    issues.append(("warn", f"{theme} {role}: contrast not checked, write palette colors as hex"))
                    continue
                ratio = (max(ground, value) + 0.05) / (min(ground, value) + 0.05)
                if ratio < 3:
                    issues.append(("error", f"{theme} {role} on ground is {ratio:.1f}:1, needs 3:1"))
        for direction in data["directions"]:
            letter, logos = direction["letter"], direction["logos"]
            if len(logos) != PER_DIRECTION:
                issues.append(("error", f"direction {letter} has {len(logos)} logos, needs {PER_DIRECTION}"))
            for index, logo in enumerate(logos, 1):
                key = f"{letter}{index}"
                found, shape = check_mark(folder / "marks" / f"{key}.svg")
                issues += [(level, f"{key}: {text}") for level, text in found]
                if shape and shape in drawn:
                    issues.append(("error", f"{key} draws the same shapes as {drawn[shape]}"))
                drawn.setdefault(shape, key)
                if not logo.get("name") or not logo.get("why"):
                    issues.append(("error", f"{key} needs a name and a reason"))
    except (KeyError, TypeError, AttributeError) as error:
        raise CannotRun(f"logos.json is missing a field: {error}. Run init in an empty folder to see the shape") from error
    return data, sorted(issues, key=lambda i: i[0] != "error")


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@BRAND@ logo directions</title>
<meta name="claude:search" content="Logo concepts in several directions of eight, each shown on light and dark, at small sizes, as a lockup with the name, and as an app icon. Shortlist favorites and compare them.">
@FONT@
<style>
/* ===== Tokens ===== */
.light { --ground: @LG@; --ink: @LI@; --accent: @LA@; }
.dark { --ground: @DG@; --ink: @DI@; --accent: @DA@; }
/* ===== Board ===== */
:root { color-scheme: light dark; --bg: light-dark(#e9eaec, #1b1c1f); --text: light-dark(#17181b, #ededee); --soft: light-dark(#4d535b, #aab0b8); --line: light-dark(#c5c8cd, #3f4249); }
:root[data-theme="light"] { color-scheme: light; } :root[data-theme="dark"] { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.5 system-ui, sans-serif; }
#bar { position: sticky; top: 0; z-index: 2; display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; padding: 8px 16px; background: var(--bg); border-bottom: 1px solid var(--line); }
button { font: inherit; font-size: 15px; min-height: 40px; min-width: 40px; padding: 0 14px; border: 1px solid var(--line); border-radius: 6px; background: transparent; color: inherit; cursor: pointer; }
button[aria-pressed="true"] { background: var(--text); color: var(--bg); }
:focus-visible { outline: 3px solid #3d7bea; outline-offset: 2px; }
main { max-width: 1440px; margin: 0 auto; padding: 24px 16px 64px; }
section { padding-bottom: 48px; } [hidden] { display: none !important; }
h1, h2, p { margin: 0; } h1 { font-size: 28px; line-height: 1.2; } h2 { font-size: 16px; }
.lead, .why { color: var(--soft); max-width: 68ch; }
.grid { display: grid; gap: 32px 20px; margin-top: 20px; grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr)); }
.logo { display: grid; gap: 8px; align-content: start; min-width: 0; }
.logo header { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.tiles { display: grid; grid-template-columns: 1fr 1fr; }
.tile { background: var(--ground); color: var(--ink); display: flex; align-items: center; justify-content: center; gap: 20px; min-height: 140px; padding: 16px; overflow: hidden; }
.tile.wide { grid-column: 1 / -1; min-height: 88px; }
.tile svg { flex: none; display: block; }
.mono { --accent: var(--ink); }
.icon { width: 64px; height: 64px; border-radius: @RADIUS@; --field: var(--accent); --figure: var(--ground); background: var(--field); color: var(--figure); display: grid; place-items: center; }
.icon svg { --accent: var(--figure); --ground: var(--field); }
.lockup { display: flex; align-items: center; gap: 12px; font-family: @FAMILY@; font-weight: @WEIGHT@; letter-spacing: @SPACING@; font-size: 32px; line-height: 1; white-space: nowrap; }
.current { display: inline-flex; margin-bottom: 16px; }
#none { padding: 48px 0; }
</style>
</head>
<body>
<div id="bar" role="toolbar" aria-label="Board controls">@BUTTONS@<button data-show="shortlist">Shortlist (<span id="count">0</span>)</button></div>
<main>@CURRENT@@SECTIONS@<p id="none" hidden>Nothing shortlisted yet. Press “Shortlist” on any logo to compare it here.</p></main>
<script>
var KEY = 'logo-board-' + @KEY@, picks = [];
try { picks = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { /* storage may be off */ }
var show = 'all', shows = [...document.querySelectorAll('#bar button')].map(function (b) { return b.dataset.show; });
function apply() {
  var only = show === 'shortlist', any = false;
  document.querySelectorAll('.logo').forEach(function (l) { var on = picks.includes(l.dataset.logo); l.hidden = only && !on; any = any || on; l.querySelector('button').setAttribute('aria-pressed', on); });
  document.querySelectorAll('section').forEach(function (s) { s.hidden = only ? !s.querySelector('.logo:not([hidden])') : show !== 'all' && s.dataset.direction !== show; });
  document.querySelectorAll('#bar button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.show === show); });
  document.getElementById('count').textContent = document.querySelectorAll('.logo button[aria-pressed="true"]').length;
  document.getElementById('none').hidden = !only || any;
}
document.addEventListener('click', function (e) {
  var b = e.target.closest('button'); if (!b) return;
  if (b.dataset.show) { show = b.dataset.show; location.hash = show; }
  if (b.dataset.pick) { picks = picks.includes(b.dataset.pick) ? picks.filter(function (p) { return p !== b.dataset.pick; }) : picks.concat(b.dataset.pick); try { localStorage.setItem(KEY, JSON.stringify(picks)); } catch (err) { /* storage may be off */ } }
  apply();
});
function fromHash() { var h = location.hash.slice(1); if (shows.includes(h)) show = h; apply(); }
addEventListener('hashchange', fromHash); fromHash();
</script>
</body>
</html>
"""


def inline(path: Path, prefix: str, size: int, label: str = "") -> str:
    """The mark's own markup, with ids made unique for the page."""
    svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<!DOCTYPE.*?>|<title>.*?</title>", "", path.read_text(encoding="utf-8"), flags=re.S).strip()
    svg = re.sub(r'\bid="([^"]+)"', rf'id="{prefix}-\1"', svg)
    svg = re.sub(r"url\(#([^)]+)\)", rf"url(#{prefix}-\1)", svg)
    svg = re.sub(r'href="#([^"]+)"', rf'href="#{prefix}-\1"', svg)
    opening = re.match(r"<svg\b[^>]*>", svg)[0]
    kept = re.sub(r'\s(?:width|height|role|aria-[\w-]+)="[^"]*"', "", opening)
    named = f'role="img" aria-label="{html.escape(label)}"' if label else 'aria-hidden="true"'
    return kept[:-1] + f' width="{size}" height="{size}" {named}>' + svg[len(opening):]


def build(folder: Path, data: dict) -> str:
    e, brand, word = html.escape, data["brand"], data.get("wordmark", {})
    sections, buttons = [], ['<button data-show="all">All</button>']
    for direction in data["directions"]:
        letter, cards = direction["letter"], []
        buttons.append(f'<button data-show="{e(letter.lower())}">{e(letter)}</button>')
        for index, logo in enumerate(direction["logos"], 1):
            key, count = f"{letter}{index}", 0
            path = folder / "marks" / f"{key}.svg"

            def mark(size: int, label: str = "") -> str:
                nonlocal count
                count += 1
                return inline(path, f"{key}-{count}", size, label)

            lockup = lambda: f'<div class="lockup">{mark(44)}<span>{e(brand)}</span></div>'  # noqa: E731
            cards.append(
                f'<article class="logo" data-logo="{key}"><header><h2>{key} · {e(logo["name"])}</h2>'
                f'<button data-pick="{key}" aria-label="Shortlist {key}">Shortlist</button></header><div class="tiles">'
                f'<div class="tile light">{mark(96, f"{brand}, mark {key}")}</div><div class="tile dark">{mark(96)}</div>'
                f'<div class="tile light wide">{lockup()}</div><div class="tile dark wide">{lockup()}</div>'
                f'<div class="tile light mono">{mark(48)}{mark(32)}{mark(16)}</div>'
                f'<div class="tile light"><div class="icon">{mark(40)}</div></div></div>'
                f'<p class="why">{e(logo["why"])}</p></article>')
        sections.append(f'<section data-direction="{e(letter.lower())}"><h1>{e(letter)} · {e(direction["name"])}</h1>'
                        f'<p class="lead">{e(direction["thesis"])}</p><div class="grid">{"".join(cards)}</div></section>')
    current = ""
    if data.get("current"):
        path = folder / data["current"]
        if path.suffix.lower() != ".svg" or not path.is_file():
            raise CannotRun(f"current logo {path} must be an SVG file in the folder")
        encoded = base64.b64encode(path.read_bytes()).decode()
        current = f'<div class="current"><div class="tile light"><img alt="Current logo" height="64" src="data:image/svg+xml;base64,{encoded}"></div></div>'
    sheet = word.get("stylesheet") or ""
    palette = data["palette"]
    dark = palette.get("dark") or {"ground": palette["light"]["ink"], "ink": palette["light"]["ground"], "accent": palette["light"]["ground"]}
    values = {"BRAND": e(brand), "FONT": f'<link rel="stylesheet" href="{e(sheet)}">' if sheet else "",
              "LG": palette["light"]["ground"], "LI": palette["light"]["ink"], "LA": palette["light"]["accent"],
              "DG": dark["ground"], "DI": dark["ink"], "DA": dark["accent"], "RADIUS": data.get("radius", "22%"),
              "FAMILY": f'"{word.get("family", "system-ui")}", system-ui, sans-serif', "WEIGHT": str(word.get("weight", 700)),
              "SPACING": word.get("spacing", "0"), "BUTTONS": "".join(buttons), "CURRENT": current,
              "SECTIONS": "".join(sections), "KEY": json.dumps(brand).replace("<", "\\u003c")}
    return re.sub(r"@([A-Z]+)@", lambda m: values[m[1]], PAGE)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("init", "check", "build"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, help="page to write (default: <folder>/board.html)")
    args = parser.parse_args()
    try:
        if args.command == "init":
            target = args.folder / "logos.json"
            if target.exists():
                raise CannotRun(f"{target} already exists")
            (args.folder / "marks").mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(EXAMPLE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"wrote {target}: fill it in, then draw marks/A1.svg to marks/A{PER_DIRECTION}.svg")
            return 0
        data, issues = check(args.folder)
        errors = sum(level == "error" for level, _ in issues)
        for level, text in issues:
            print(f"{level.upper():5} {text}")
        print(f"{sum(len(d['logos']) for d in data['directions'])} logos · {errors} errors · {len(issues) - errors} warnings")
        if errors or args.command == "check":
            return 1 if errors else 0
        out = args.out or args.folder / "board.html"
        out.write_text(build(args.folder, data), encoding="utf-8")
        print(f"wrote {out}")
        return 0
    except CannotRun as error:
        print(f"could not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
