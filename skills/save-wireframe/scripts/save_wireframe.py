#!/usr/bin/env python3
"""Split a single-file wireframe into a static site under .wireframe/. Standard library only.

    python3 save_wireframe.py save SOURCE.html --name members --source URL --version ID
    python3 save_wireframe.py save SOURCE.html --name members --update
    python3 save_wireframe.py verify .wireframe/members
    python3 save_wireframe.py index

SOURCE is an HTML file, or a folder with an index.html (its other files are
copied as they are). Run it from the project root, or pass --root.

Every inline <style> and <script> becomes a file, linked from the exact spot it
came from, so cascade and execution order cannot change. Blocks are cut further
at banner comments (/* ===== Tokens ===== */) only where that is safe.

Exit code: 0 saved or verified, 1 problems found, 2 refused or could not run.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import html as html_lib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import unquote, unquote_to_bytes, urlparse

BLOCK = re.compile(r"<!--.*?-->|<(style|script)\b([^>]*)>(.*?)</\1\s*>", re.S | re.I)
BANNER = re.compile(r"^[ \t]*/\*[ \t]*={3,}[ \t]*(.+?)[ \t]*={3,}[ \t]*\*/", re.M)
DATA_SCRIPT = re.compile(r"\s*(?:/\*.*?\*/\s*)*(?:(?:var|let|const)\s+|window\.)?([A-Za-z_$][\w$]*)\s*=\s*[\[{].*[\]}]\s*;?\s*\Z", re.S)
JS_TYPES = {"", "text/javascript", "application/javascript"}
EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp",
              "image/svg+xml": "svg", "audio/mpeg": "mp3", "video/mp4": "mp4", "video/webm": "webm"}
INLINE_LIMIT = 4096


class Refused(Exception):
    pass


def attribute(tag: str, name: str) -> str:
    match = re.search(rf"""(?:^|\s){name}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag, re.I)
    return html_lib.unescape(next((g for g in match.groups() if g is not None), "")) if match else ""


def without_attributes(tag: str, *names: str) -> str:
    for name in names:
        tag = re.sub(rf"""\s{name}(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?(?=\s|$|/?>)""", "", tag, flags=re.I)
    return tag


def slug(text: str, fallback: str = "main") -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-") or fallback


# ---------------------------------------------------------------- reading

def unwrap(text: str) -> tuple[str, list[str]]:
    """Return the real document without the wrapper some publish or read tools add."""
    notes = []
    tagged = re.match(r"\s*<(untrusted-document[\w-]*)>\n?(.*)</\1>\s*\Z", text, re.S)
    if tagged:
        text = tagged[2]
        notes.append("removed the reading tool's wrapper tag")
    masked = BLOCK.sub(lambda m: " " * len(m[0]), text)
    starts = [m.start() for m in re.finditer(r"<!doctype\s+html[^>]*>", masked, re.I)]
    if len(starts) > 1:
        inner = text[starts[1]:]
        end = re.search(r"</html\s*>", masked[starts[1]:], re.I)
        # The skeleton's own reset still shapes the page, so its styles stay, first in order.
        resets = "".join(m[0] + "\n" for m in BLOCK.finditer(text[:starts[1]]) if (m[1] or "").lower() == "style")
        text = inner[:end.end()] + "\n" if end else inner
        if resets:
            text = re.sub(r"(<head\b[^>]*>)", lambda m: m[1] + "\n" + resets, text, count=1, flags=re.I)
        notes.append("removed the outer publish skeleton" + (", kept its reset styles" if resets else ""))
    elif not starts:
        if not re.search(r"<html\b", masked, re.I):
            text = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
                    '<meta name="viewport" content="width=device-width, initial-scale=1">\n</head>\n<body>\n'
                    + text.strip() + "\n</body>\n</html>\n")
            notes.append("the source was a fragment: added a document around it")
        else:
            text = "<!DOCTYPE html>\n" + text.lstrip()
            notes.append("added the missing doctype")
    if not re.search(r"<meta[^>]+charset", text[:2048], re.I):
        text = re.sub(r"(<head\b[^>]*>)", r'\1\n<meta charset="utf-8">', text, count=1, flags=re.I)
        notes.append("added the charset, which the host used to supply")
    return text, notes


# ---------------------------------------------------------------- cutting

def css_depths(css: str, positions: list[int]) -> dict[int, int]:
    """Brace depth at each position, ignoring comments and strings."""
    depths, depth, wanted = {}, 0, iter(sorted(positions))
    target = next(wanted, None)
    for token in re.finditer(r"/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|[{}]", css, re.S):
        while target is not None and token.start() >= target:
            depths[target] = depth
            target = next(wanted, None)
        depth += {"{": 1, "}": -1}.get(token[0], 0)
    while target is not None:
        depths[target] = depth
        target = next(wanted, None)
    return depths


def cut(code: str, positions: list[int]) -> list[tuple[str, str]]:
    """Slices of code, named after the banner each begins with. They join back exactly."""
    edges = [0, *[p for p in positions if code[:p].strip()], len(code)]
    pieces = []
    for start, end in zip(edges, edges[1:]):
        banner = BANNER.search(code[start:end])
        named = banner and not re.sub(r"/\*.*?\*/", "", code[start:start + banner.start()], flags=re.S).strip()
        pieces.append((slug(banner[1]) if named else "", code[start:end]))
    return pieces


def cut_css(css: str) -> list[tuple[str, str]]:
    positions = [m.start() for m in BANNER.finditer(css)]
    depths = css_depths(css, positions)
    return cut(css, [p for p in positions if depths[p] == 0])


def syntax_checker() -> list[str] | None:
    for command in (["node", "--check"], ["bun", "build", "--no-bundle"]):
        if shutil.which(command[0]):
            return command
    return None


def parses(code: str, checker: list[str]) -> bool:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "piece.cjs"
        path.write_text(code, encoding="utf-8")
        return subprocess.run([*checker, str(path)], capture_output=True).returncode == 0


def hoists_backwards(pieces: list[tuple[str, str]]) -> bool:
    """True when code that runs at load may call a function declared in a later piece.
    One script hoists its functions; separate files do not."""
    for index, (_, code) in enumerate(pieces):
        later = set()
        for _, other in pieces[index + 1:]:
            later |= set(re.findall(r"^(?:async\s+)?function\s*\*?\s*([\w$]+)", other, re.M))
        # Column-0 statements are what runs at load; bodies are indented.
        running = "\n".join(line for line in code.splitlines()
                            if line[:1].strip() and not re.match(r"(?:async\s+)?function\b|/[/*]|\*", line))
        if any(re.search(rf"(?<![\w$.]){re.escape(name)}\s*\(", running) for name in later):
            return True
        # An unindented or minified script gives no such hint, so do not guess.
        if max((len(line) for line in code.splitlines()), default=0) > 2000 and later:
            return True
    return False


def cut_js(code: str, checker: list[str] | None, notes: list[str]) -> list[tuple[str, str]]:
    pieces = cut(code, [m.start() for m in BANNER.finditer(code)])
    if len(pieces) == 1:
        return pieces
    reason = None
    if re.match(r"\s*(?:/\*.*?\*/\s*|//[^\n]*\n\s*)*[\"']use strict[\"']", code, re.S):
        reason = '"use strict" would cover only the first piece'
    elif not checker:
        reason = "neither node nor bun is installed to check the pieces"
    elif not all(parses(piece, checker) for _, piece in pieces):
        # Banners inside a function: keep only the cuts that leave whole statements.
        merged: list[tuple[str, str]] = []
        for name, piece in pieces:
            if merged and not parses(merged[-1][1], checker):
                merged[-1] = (merged[-1][0], merged[-1][1] + piece)
            else:
                merged.append((name, piece))
        pieces = merged
        if not all(parses(piece, checker) for _, piece in pieces):
            reason = "its sections are not whole statements"
    if not reason and hoists_backwards(pieces):
        reason = "code that runs at load uses a function from a later section"
    if reason:
        first = next((name for name, _ in pieces if name), "")
        notes.append(f"kept a script{f' ({first})' if first else ''} in one file: {reason}")
        return [(first, code)]
    return pieces


# ---------------------------------------------------------------- saving

class Site:
    def __init__(self, notes: list[str], vendor: bool):
        self.files: dict[str, bytes] = {}
        self.notes, self.vendor = notes, vendor
        self.counts = {"styles": 0, "scripts": 0, "data": 0}
        self.problems: list[str] = []
        self.checker = syntax_checker()

    def add(self, folder: str, name: str, extension: str, content: str) -> str:
        self.counts[folder] += 1
        path = f"{folder}/{self.counts[folder]:02d}-{name or 'main'}.{extension}"
        self.files[path] = content.encode("utf-8")
        return path

    def asset(self, uri: str) -> str | None:
        """Move a large data: URI to a file. Returns its path from the site root."""
        match = re.match(r"data:([\w/+.-]+)((?:;[\w=.-]+)*?)(;base64)?,(.*)\Z", uri, re.S)
        # Fonts stay inline: some browsers refuse font files opened from disk.
        if not match or len(uri) < INLINE_LIMIT or match[1] not in EXTENSIONS:
            return None
        raw = unquote(match[4])
        try:
            body = base64.b64decode(re.sub(r"\s", "", raw), validate=True) if match[3] else unquote_to_bytes(match[4])
        except ValueError:
            return None
        path = f"assets/{hashlib.sha256(body).hexdigest()[:10]}.{EXTENSIONS[match[1]]}"
        self.files[path] = body
        return path

    def fetch(self, url: str) -> str | None:
        name = re.sub(r"[^\w.@-]+", "-", unquote(urlparse(url).path).strip("/"))[-80:] or "library.js"
        path = f"vendor/{name}" + ("" if name.endswith((".js", ".css", ".mjs")) else ".js")
        try:
            request = urllib.request.Request("https:" + url if url.startswith("//") else url,
                                             headers={"User-Agent": "save-wireframe"})
            with urllib.request.urlopen(request, timeout=30) as response:
                self.files[path] = response.read()
        except (OSError, ValueError) as error:
            self.problems.append(f"could not download {url}: {error}")
            return None
        return path

    def style(self, attributes: str, css: str) -> str:
        if not css.strip():
            return ""

        def move(match: re.Match) -> str:
            url = match[2].strip()
            if url.startswith("data:"):
                path = self.asset(url)
                return f'url("../{path}")' if path else match[0]
            if re.match(r"[a-z][\w+.-]*:|//|/|#", url, re.I):
                return match[0]
            return f'url("../{url}")'  # the stylesheet now sits one folder down

        css = re.sub(r"url\(\s*([\"']?)(.*?)\1\s*\)", move, css, flags=re.S)
        keep = "".join(f' {name}="{html_lib.escape(attribute(attributes, name))}"'
                       for name in ("id", "media", "title") if attribute(attributes, name))
        links = []
        for index, (name, piece) in enumerate(cut_css(css)):
            path = self.add("styles", name, "css", piece)
            links.append(f'<link rel="stylesheet" href="{path}"{keep if index == 0 or "id=" not in keep else ""}>')
        return "\n".join(links)

    def script(self, attributes: str, code: str, original: str) -> str:
        kind, src = attribute(attributes, "type").lower(), attribute(attributes, "src")
        if src:
            if not re.match(r"https?:|//", src):
                return original
            if self.vendor:
                path = self.fetch(src)
                if path:
                    cleaned = without_attributes(attributes, "src", "integrity", "crossorigin")
                    return f'<script src="{path}"{cleaned}></script>'
            else:
                self.problems.append(f"loads {src} from the network: run again with --vendor, or rewrite that part")
            return original
        if not code.strip():
            return "" if not attribute(attributes, "id") else original
        if kind not in JS_TYPES:
            if kind == "module":
                self.notes.append("kept a module script inline: module files do not load from disk")
            return original
        if "document.currentScript" in code:
            self.notes.append("kept a script inline: it reads document.currentScript")
            return original
        rest = without_attributes(attributes, "type").rstrip()
        data = DATA_SCRIPT.match(code)
        if data and not re.search(r"\bfunction\b|=>", code):
            return f'<script src="{self.add("data", slug(data[1], "data"), "js", code)}"{rest}></script>'
        pieces = cut_js(code, self.checker, self.notes) if "id=" not in rest else [("", code)]
        return "\n".join(f'<script src="{self.add("scripts", name, "js", piece)}"{rest}></script>'
                         for name, piece in pieces)

    def page(self, document: str) -> str:
        output, position = [], 0
        for match in BLOCK.finditer(document):
            output.append(self.markup(document[position:match.start()]))
            if match[1] is None:
                output.append(match[0])
            elif match[1].lower() == "style":
                output.append(self.style(match[2], match[3]))
            else:
                output.append(self.script(match[2], match[3], match[0]))
            position = match.end()
        output.append(self.markup(document[position:]))
        return "".join(output)

    def markup(self, text: str) -> str:
        def move(match: re.Match) -> str:
            path = self.asset(html_lib.unescape(match[3]))
            return f"{match[1]}{match[2]}{path}{match[2]}" if path else match[0]

        text = re.sub(r"(\s(?:src|href|poster)\s*=\s*)([\"'])(data:.*?)\2", move, text, flags=re.S | re.I)
        if self.vendor:
            def vendor_link(match: re.Match) -> str:
                url = attribute(match[0], "href")
                if "stylesheet" not in attribute(match[0], "rel") or not re.match(r"https?:|//", url) \
                        or "fonts.googleapis.com" in url:
                    return match[0]
                path = self.fetch(url)
                return without_attributes(match[0], "integrity", "crossorigin").replace(url, path) if path else match[0]
            text = re.sub(r"<link\b[^>]*>", vendor_link, text, flags=re.I)
        return text


def inventory(document: str) -> tuple[list[str], list[str]]:
    """Variant names and route paths, read from the harness's own objects when present."""
    variants, routes = [], []
    block = re.search(r"\bVARIANTS\s*=\s*\{(.*?)\n\};", document, re.S)
    if block:
        for key, name in re.findall(r"^\s*[\"']?(\w)[\"']?\s*:\s*\{\s*name:\s*[\"']([^\"']+)", block[1], re.M):
            variants.append(name if "·" in name else f"{key.upper()} · {name}")
    block = re.search(r"\b(?:ROUTES|SITEMAP)\s*=\s*\[(.*?)\n\];", document, re.S)
    if block:
        routes = list(dict.fromkeys(re.findall(r"\bpath:\s*[\"']([^\"']*)", block[1])))
    return variants, routes


def digest(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name not in {"wireframe.json", "README.md", ".DS_Store"}}


def read_manifest(folder: Path) -> dict | None:
    try:
        return json.loads((folder / "wireframe.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def readme(manifest: dict) -> str:
    lines = [f"# {manifest['title']}", "", "A saved wireframe: exploration, not production code.", "",
             "Open `index.html` in a browser. No build step or server is needed.", ""]
    if manifest.get("variants"):
        lines += ["## Variants", "", *[f"- {v}" for v in manifest["variants"]], ""]
    if manifest.get("routes"):
        lines += ["## Pages", "", *[f"- `{r or '(start)'}`" for r in manifest["routes"]], ""]
    lines += ["The source, its version, and the save date are in `wireframe.json`.", ""]
    return "\n".join(lines)


def write_index(base: Path) -> int:
    entries = []
    for path in base.glob("*/wireframe.json"):
        manifest = read_manifest(path.parent)
        if manifest:
            entries.append((manifest, path.parent.name))
    entries.sort(key=lambda e: (e[0].get("savedAt", ""), e[1]), reverse=True)
    e = html_lib.escape
    items = "\n".join(
        f'  <li><a href="{e(folder)}/{e(m.get("entry", "index.html"))}">{e(m.get("title", folder))}</a>\n'
        f'    <p>{e(m.get("kind", "other").capitalize())}, saved {e(m.get("savedAt", "on an unknown date"))}'
        + (f'. {e(", ".join(m["variants"]))}' if m.get("variants") else "") + "</p></li>"
        for m, folder in entries)
    (base / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Saved wireframes</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 720px; margin: 0 auto; padding: 32px 16px; }}
h1 {{ font-size: 28px; }}
ul {{ list-style: none; padding: 0; }}
li {{ padding: 16px 0; border-top: 1px solid light-dark(#d5d8dc, #3b3f45); }}
a {{ font-size: 18px; font-weight: 600; color: light-dark(#1f5fd0, #8fb4ff); }}
p {{ margin: 4px 0 0; }}
</style>
</head>
<body>
<h1>Saved wireframes</h1>
<ul>
{items}
</ul>
</body>
</html>
""", encoding="utf-8")
    return len(entries)


def problems_in(folder: Path) -> list[str]:
    """References that would break once the folder stands alone."""
    found = []
    page = folder / "index.html"
    if not page.is_file():
        return ["index.html is missing"]
    markup = BLOCK.sub(lambda m: m[0][:m[0].find(">") + 1] if m[1] else "", page.read_text(encoding="utf-8"))
    for tag in re.findall(r"<(?:script|link|img|source|video|audio|iframe)\b[^>]*>", markup, re.I):
        is_link = tag[:5].lower() == "<link"
        url = attribute(tag, "href" if is_link else "src")
        if not url or url.startswith(("data:", "#", "blob:")):
            continue
        if re.match(r"https?:|//", url):
            if not is_link or ("stylesheet" in attribute(tag, "rel") and "fonts.googleapis.com" not in url):
                found.append(f"remote file: {url}")
        elif url.startswith("/"):
            found.append(f"absolute path, breaks from disk: {url}")
        elif not (folder / unquote(url.split("?")[0].split("#")[0])).is_file():
            found.append(f"missing file: {url}")
    for sheet in folder.glob("styles/*.css"):
        for url in re.findall(r"url\(\s*[\"']?(?!data:|https?:|//|#)([^\"')]+)", sheet.read_text(encoding="utf-8")):
            if not (sheet.parent / unquote(url.split("?")[0].split("#")[0])).is_file():
                found.append(f"missing file: {url} (in {sheet.name})")
    for script in [*folder.glob("scripts/*.js"), page]:
        code = script.read_text(encoding="utf-8")
        for pattern, why in ((r"\bfetch\(\s*[\"'](?!https?:|data:)", "fetches a local file, which fails from disk"),
                             (r"\bfetch\(\s*[\"']https?:", "fetches from the network"),
                             (r"\bwindow\.claude\.(?!\w+\?)", "calls window.claude without checking that it exists")):
            if re.search(pattern, code):
                found.append(f"{script.name} {why}")
    return found


def command_save(args: argparse.Namespace) -> int:
    source = Path(args.page)
    entry = source / "index.html" if source.is_dir() else source
    if not entry.is_file():
        raise Refused(f"no such page: {entry}")
    document, notes = unwrap(entry.read_text(encoding="utf-8-sig"))
    if re.search(r"<x-dc\b|data-dc-script", document):
        raise Refused("this is an artboard of a design canvas, which needs the canvas to run; "
                      "export it as HTML from the canvas, then save that file")
    title_match = re.search(r"<title>(.*?)</title>", document, re.S | re.I)
    title = html_lib.unescape(title_match[1]).strip() if title_match else (args.name or entry.stem)
    name = args.name or slug(title, "wireframe")
    if name != slug(name):
        raise Refused(f"--name must be lowercase words joined by hyphens, for example {slug(name)}")
    base = Path(args.root) / ".wireframe"
    target = base / name
    previous = read_manifest(target) if target.exists() else None
    if target.exists() and any(target.iterdir()):
        if not previous:
            raise Refused(f"{target} exists and was not made by this script; choose another --name")
        if not args.update:
            raise Refused(f"{target} already holds “{previous.get('title')}”, saved {previous.get('savedAt')}; "
                          "pass --update to replace it")
        now, then = digest(target), previous.get("files", {})
        edited = sorted(k for k in set(now) | set(then) if now.get(k) != then.get(k)) if then else []
        if edited and not args.force:
            raise Refused(f"{target} was edited by hand since it was saved ({', '.join(edited[:5])}); "
                          "pass --force to discard those edits")

    site = Site(notes, args.vendor)
    page = site.page(document)
    # Build beside the target and swap, so a failure never leaves half a folder.
    base.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=base))
    try:
        if source.is_dir():
            shutil.copytree(source, staging, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(".git", "node_modules", ".DS_Store"))
        (staging / "index.html").write_text(page, encoding="utf-8")
        for path, body in site.files.items():
            (staging / path).parent.mkdir(parents=True, exist_ok=True)
            (staging / path).write_bytes(body)
        variants, routes = inventory(document)
        manifest = {"name": name, "title": title, "source": args.source or (previous or {}).get("source"),
                    "sourceVersion": args.version, "savedAt": datetime.date.today().isoformat(),
                    "kind": args.kind or (previous or {}).get("kind", "other"), "entry": "index.html",
                    "variants": variants, "routes": routes, "files": digest(staging)}
        manifest = {k: v for k, v in manifest.items() if v not in (None, [], "")}
        (staging / "wireframe.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        old_readme = target / "README.md"
        (staging / "README.md").write_text(
            old_readme.read_text(encoding="utf-8") if old_readme.is_file() else readme(manifest), encoding="utf-8")
        staging.chmod(0o755)
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    total = write_index(base)

    files = [p for p in target.rglob("*") if p.is_file()]
    print(f"saved {target} · {len(files)} files · {sum(p.stat().st_size for p in files) / 1024:.0f} KB")
    print("  " + " · ".join(f"{site.counts[k]} {k}" for k in site.counts)
          + f" · {sum(p.startswith('assets/') for p in site.files)} assets"
          + f" · {sum(p.startswith('vendor/') for p in site.files)} vendored")
    if variants or routes:
        print(f"  variants: {', '.join(variants) or 'none found'} · {len(routes)} pages")
    for note in dict.fromkeys(notes):
        print("  note: " + note)
    problems = list(dict.fromkeys(site.problems + problems_in(target)))
    for problem in problems:
        print("  PROBLEM: " + problem)
    print(f"  {base / 'index.html'} lists {total} saved wireframe{'s' if total != 1 else ''}")
    return 1 if problems else 0


def command_verify(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    manifest = read_manifest(folder)
    if not manifest:
        raise Refused(f"{folder} has no readable wireframe.json")
    now, then = digest(folder), manifest.get("files", {})
    problems = problems_in(folder)
    for path in sorted(set(now) | set(then)):
        if now.get(path) != then.get(path):
            problems.append(("added" if path not in then else "deleted" if path not in now else "edited")
                            + f" since it was saved: {path}")
    for problem in problems:
        print("PROBLEM: " + problem)
    print("ok" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


def command_index(args: argparse.Namespace) -> int:
    base = Path(args.root) / ".wireframe"
    if not base.is_dir():
        raise Refused(f"{base} does not exist")
    print(f"{base / 'index.html'} lists {write_index(base)} saved wireframes")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("save", help="split a page into .wireframe/<name>/")
    save.add_argument("page", help="an HTML file, or a folder with an index.html")
    save.add_argument("--name", help="folder name (default: from the page title)")
    save.add_argument("--source", help="where it came from: the artifact URL or the original path")
    save.add_argument("--version", help="the artifact version")
    save.add_argument("--kind", choices=("feature", "redesign", "logo", "social-card", "social-profile", "other"))
    save.add_argument("--root", default=".", help="project root (default: current folder)")
    save.add_argument("--vendor", action="store_true", help="download CDN libraries into vendor/")
    save.add_argument("--update", action="store_true", help="replace an earlier save of the same name")
    save.add_argument("--force", action="store_true", help="with --update: discard hand edits")
    save.set_defaults(run=command_save)
    verify = commands.add_parser("verify", help="check references and hand edits in a saved folder")
    verify.add_argument("folder")
    verify.set_defaults(run=command_verify)
    index = commands.add_parser("index", help="rebuild .wireframe/index.html")
    index.add_argument("--root", default=".")
    index.set_defaults(run=command_index)
    args = parser.parse_args()
    try:
        return args.run(args)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
