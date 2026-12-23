#!/usr/bin/env python3
"""Check a folder of HTML emails and build the comparison board. Standard library only.

    python3 email_board.py check emails/
    python3 email_board.py build emails/ --out board.html
    python3 email_board.py check emails/ --final       # before the files are really sent

The folder holds board.json and one real HTML email per file:
<variant>/<email>.html, for example a/welcome.html. The folder current/ holds what
the product sends today. Each file's <title> is its subject line. Images are local
files with relative paths; build embeds them and drops every remote one, so opening
the board never calls a tracking pixel.

check reports what email clients break. Problems in current/ are listed but never
fail the run: they are shown on the board. --final also wants absolute https image
URLs. build refuses to run while a variant has an error.

Exit code: 0 clean or warnings only, 1 errors, 2 could not run.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "email-board.html"
CLIP = 102 * 1024        # Gmail hides the rest of a longer message
STYLE_LIMIT = 8192       # Gmail drops style blocks past this, counted together
SUBJECT_LIMIT = 60
VOID = set("area base br col embed hr img input link meta source track wbr".split())
INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u034f\u200b\u200c\u200d\u2060\u2007\ufeff"))
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MERGE_TAG = re.compile(r"\{\{|\{%|<%|\*\|")
FONT_HOST = re.compile(r"https://fonts\.(?:googleapis|gstatic)\.com/", re.I)


class CannotRun(Exception):
    pass


class Email(HTMLParser):
    """Collects what the checks and the inbox preview need from one email."""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.title, self.css, self.preheader = "", "", ""
        self.filler = 0                # invisible characters that pad the preheader
        self.text: list[str] = []      # everything an inbox can preview, in order
        self.visible: list[str] = []   # what a reader sees
        self.links: list[dict] = []
        self.link: dict | None = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag: str, attrs: list) -> None:
        found = {k: v or "" for k, v in attrs}
        self.tags.append((tag, found))
        if tag == "a":
            self.link = {"href": found.get("href", "").strip(), "text": ""}
            self.links.append(self.link)
        if tag == "img" and self.link is not None:
            self.link["text"] += found.get("alt", "")
        if tag not in VOID:
            hidden = bool(re.search(r"display\s*:\s*none", found.get("style", ""), re.I))
            self.stack.append((tag, hidden or bool(self.stack and self.stack[-1][1])))

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self.link = None
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data: str) -> None:
        inside = {name for name, _ in self.stack}
        if "title" in inside:
            self.title += data
        elif "style" in inside:
            self.css += data
        elif not inside & {"head", "script"}:
            text = " ".join(data.translate(INVISIBLE).split())
            if self.stack and self.stack[-1][1]:
                self.filler += sum(1 for c in data if ord(c) in INVISIBLE or c == "\u00a0")
            if not text:
                return
            self.text.append(text)
            if self.stack and self.stack[-1][1]:
                self.preheader += text + " "
            else:
                self.visible.append(text)
            if self.link is not None:
                self.link["text"] += text

    def preview(self) -> str:
        """What an inbox shows after the subject: the preheader, then the body unless padding fills the line."""
        padded = self.preheader.strip() and self.filler >= 60
        return (self.preheader.strip() if padded else " ".join(self.text))[:160]


def inspect(source: str, email: Email, kind: str, final: bool) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    def error(message: str) -> None:
        found.append(("error", message))

    def warn(message: str) -> None:
        found.append(("warn", message))

    names = [tag for tag, _ in email.tags]
    size = len(source.encode("utf-8"))
    if size > CLIP:
        error(f"HTML is {size / 1024:.0f} KB; Gmail clips a message past about 102 KB")
    elif size > CLIP * 0.8:
        warn(f"HTML is {size / 1024:.0f} KB; tracking links added on sending can push it past Gmail's 102 KB")
    if len(email.css) > STYLE_LIMIT:
        error(f"<style> holds {len(email.css)} characters; Gmail drops blocks past {STYLE_LIMIT} in total")

    # Structure
    if not re.match(r"\s*<!doctype html", source, re.I):
        error("does not begin with <!DOCTYPE html>")
    if not any(tag == "html" and a.get("lang") for tag, a in email.tags):
        warn("<html> has no lang, so screen readers guess the language")
    if not any(a.get("name", "").lower() == "viewport" for tag, a in email.tags if tag == "meta"):
        warn("has no viewport meta tag, so phones may zoom out")
    bare = sum(1 for tag, a in email.tags if tag == "table" and a.get("role") not in ("presentation", "none"))
    if bare:
        warn(f'{bare} <table> without role="presentation"; correct only for a real data table')
    for tag in ("script", "iframe", "object", "embed"):
        if tag in names:
            error(f"uses <{tag}>, which email clients remove")
    for tag in ("form", "video", "svg"):
        if tag in names:
            warn(f"uses <{tag}>, which many clients remove; give it a fallback")
    if any(tag == "link" and "stylesheet" in a.get("rel", "").lower()
           and not FONT_HOST.match(a.get("href", "")) for tag, a in email.tags):
        error("links an external stylesheet, which clients ignore; put the styles inline")

    # CSS
    inline = ";".join(a["style"] for _, a in email.tags if a.get("style"))
    layout = re.findall(r"(?:display\s*:\s*(?:inline-)?(flex|grid)|position\s*:\s*(absolute|fixed|sticky))", inline, re.I)
    if layout:
        error("lays out with " + ", ".join(sorted({(a or b).lower() for a, b in layout}))
              + "; classic Outlook ignores it, so use tables")
    if re.search(r"\bvar\(", inline):
        error("uses var() inline; many clients drop the whole declaration, so write the value")
    if re.search(r"[\d.](?:rem|vw|vh)\b", inline):
        warn("uses rem, vw, or vh inline; use px")
    if not any(a.get("name", "").lower() == "color-scheme" for tag, a in email.tags if tag == "meta"):
        warn('has no <meta name="color-scheme">, so dark mode is left to the client')
    if "prefers-color-scheme" not in email.css:
        warn("has no dark styles (prefers-color-scheme)")

    # Images
    images = [a for tag, a in email.tags if tag == "img"]
    for image in images:
        src = image.get("src", "").strip()
        label = f"image {src[:48] or '(no src)'}"
        if "alt" not in image:
            error(f'{label} has no alt; write one, or alt="" if it is decoration')
        if not image.get("width", "").rstrip("%").isdigit():
            warn(f"{label} has no width attribute; classic Outlook then draws it at its full pixel size")
        kind_of = re.split(r"[?#]", src.lower())[0]
        if kind_of.endswith(".svg") or src.lower().startswith("data:image/svg"):
            error(f"{label} is SVG, which Gmail and Outlook do not draw; use PNG")
        elif kind_of.endswith((".webp", ".avif")):
            warn(f"{label} is WebP or AVIF, which some clients do not draw; use PNG or JPEG")
        if final and not (src.startswith("https://") or MERGE_TAG.match(src)):
            error(f"{label} is not an absolute https URL")
    words = sum(len(text.split()) for text in email.visible)
    if images and words < 20:
        error(f"has {words} words of real text; with images off there is no message")

    # Inbox and links
    subject = " ".join(email.title.split())
    if not subject:
        error("has no <title>; it holds the subject line")
    elif len(subject) > SUBJECT_LIMIT:
        warn(f"subject is {len(subject)} characters; phones show roughly the first 40")
    if not email.preheader.strip():
        warn(f'has no hidden preheader, so the inbox previews "{email.preview()[:50]}"')
    for link in email.links:
        href, text = link["href"], link["text"].strip()
        if not href or href == "#" or href.lower().startswith("javascript:"):
            error(f'link "{text[:32]}" goes nowhere')
        if not text:
            error(f"link to {href[:48]} has no text")
        elif re.fullmatch(r"(?:click )?here|read more|learn more|link", text, re.I):
            warn(f'link text "{text}" says nothing out of context')
    if kind == "marketing" and not any(
            re.search(r"unsubscribe|preferences|opt.?out", link["text"] + link["href"], re.I) for link in email.links):
        error("is marketing but has no unsubscribe link")
    if not final and MERGE_TAG.search(source):
        warn("still holds template tags; show sample data in a wireframe")
    return found


def embed(source: str, folder: Path, root: Path) -> tuple[str, list[str]]:
    """Inline local images and drop remote ones. Returns the HTML and the notes."""
    notes: list[str] = []

    def resolve(url: str) -> str:
        url = url.strip()
        if not url or url.startswith("data:"):
            return url
        if re.match(r"(?:[a-z][a-z0-9+.-]*:|//)", url, re.I):
            if FONT_HOST.match(url):
                return url
            notes.append(f"remote file not loaded: {url[:80]}")
            return "data:,"
        path = (folder / unquote(re.split(r"[?#]", url)[0])).resolve()
        if root.resolve() not in path.parents:
            raise CannotRun(f"{url} is outside {root}")
        if not path.is_file():
            notes.append(f"missing file: {url[:80]}")
            return "data:,"
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"

    def quoted(match: re.Match) -> str:
        return f'{match[1]}"{resolve(match[2] or match[3] or match[4] or "")}"'

    def tag(match: re.Match) -> str:
        text = re.sub(r"\ssrcset\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", match[0], flags=re.I)
        return re.sub(r"(\s(?:src|background|poster)\s*=\s*)(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))",
                      quoted, text, flags=re.I)

    source = re.sub(r"<script\b.*?</script\s*>", "", source, flags=re.S | re.I)
    source = re.sub(r"<meta\b[^>]*http-equiv\s*=\s*[\"']?refresh[^>]*>", "", source, flags=re.I)
    source = re.sub(r"<link\b[^>]*>", lambda m: m[0] if re.search(FONT_HOST.pattern, m[0], re.I) else "",
                    source, flags=re.I)
    source = re.sub(r"<(?:img|table|td|th|tr|body|video|source|input)\b(?:\"[^\"]*\"|'[^']*'|[^'\">])*>",
                    tag, source, flags=re.I)
    source = re.sub(r"url\(\s*(?:&quot;|[\"'])?(.*?)(?:&quot;|[\"'])?\s*\)",
                    lambda m: f"url({resolve(m[1])})", source, flags=re.I)
    return source, list(dict.fromkeys(notes))


def load(folder: Path) -> dict:
    try:
        config = json.loads((folder / "board.json").read_text(encoding="utf-8"))
        for key in ("brand", "sender", "emails", "variants"):
            if not config[key]:
                raise KeyError(key)
        ids = [email["id"] for email in config["emails"]] + [v["id"] for v in config["variants"]]
        for item in config["emails"] + config["variants"]:
            item["name"]
    except FileNotFoundError as problem:
        raise CannotRun(f"no board.json in {folder}; copy assets/starter to begin") from problem
    except (json.JSONDecodeError, KeyError, TypeError) as problem:
        raise CannotRun(f"board.json is not usable: {problem!r}") from problem
    bad = [i for i in ids if not isinstance(i, str) or not SLUG.fullmatch(i) or i in ("current", "compare", "inbox")]
    if bad or len(set(ids)) != len(ids):
        raise CannotRun(f"ids must be unique lowercase words joined by hyphens, not a view name: {bad or ids}")
    return config


def survey(folder: Path, config: dict, final: bool) -> tuple[list[dict], int]:
    """Check every file, print the result, and return one record per file."""
    records, errors, warnings = [], 0, 0
    for variant in ["current"] + [v["id"] for v in config["variants"]]:
        for entry in config["emails"]:
            path = folder / variant / f"{entry['id']}.html"
            label = f"{variant}/{entry['id']}"
            if not path.is_file():
                if variant != "current":
                    print(f"ERROR {label}: no such file")
                    errors += 1
                continue
            source = path.read_text(encoding="utf-8", errors="replace")
            email = Email(source)
            found = inspect(source, email, entry.get("kind", "transactional"), final and variant != "current")
            print(f"{label}: {len(source.encode()) / 1024:.1f} KB · subject {len(' '.join(email.title.split()))} "
                  f"characters · {sum(len(t.split()) for t in email.visible)} words · {len(email.links)} links")
            for level, message in found:
                shown = "NOTE" if variant == "current" else level.upper()
                errors += shown == "ERROR"
                warnings += shown == "WARN"
                print(f"  {shown:5} {message}")
            records.append({"variant": variant, "email": entry["id"], "path": path, "source": source,
                            "subject": " ".join(email.title.split()), "preview": email.preview(),
                            "issues": [message for _, message in found] if variant == "current" else []})
    print(f"{len(records)} emails · {errors} errors · {warnings} warnings")
    return records, errors


def build(folder: Path, config: dict, records: list[dict], out: Path) -> None:
    for record in records:
        path = record.pop("path")
        record["source"], notes = embed(record["source"], path.parent, folder)
        for note in notes:
            print(f"NOTE  {record['variant']}/{record['email']}: {note}")
    data = json.dumps({**config, "files": records}, ensure_ascii=False).replace("<", "\\u003c")
    data = data.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    title = f"{config['brand']} emails".replace("&", "&amp;").replace("<", "&lt;")
    page = TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("__TITLE__", title).replace("__DATA__", data)
    out.write_text(page, encoding="utf-8")
    print(f"{out} · {out.stat().st_size / 1024:.0f} KB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="report what email clients break")
    check.add_argument("--final", action="store_true", help="also want absolute https image URLs")
    make = commands.add_parser("build", help="check, then write the board")
    make.add_argument("--out", required=True)
    for sub in (check, make):
        sub.add_argument("folder")
    args = parser.parse_args()
    try:
        folder = Path(args.folder)
        config = load(folder)
        records, errors = survey(folder, config, getattr(args, "final", False))
        if errors:
            return 1
        if args.command == "build":
            build(folder, config, records, Path(args.out))
        return 0
    except (CannotRun, OSError) as problem:
        print(f"could not run: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
