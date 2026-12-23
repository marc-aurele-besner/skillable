#!/usr/bin/env python3
"""Report what a page's share card is today and what is wrong with it. Standard library only.

    python3 og_audit.py https://example.com https://example.com/pricing
    python3 og_audit.py dist/index.html --public public
    python3 og_audit.py --image public/og.png

Reads the Open Graph and Twitter Card tags from built HTML or a public URL, opens
each image to read its real size and weight, and lists the issues. With --public,
image URLs are also looked up as files in that folder. Requests are plain GETs.

Exit code: 0 no errors, 1 errors found, 2 nothing could be read.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

MAX_READ = 12 * 1024 * 1024
MB = 1024 * 1024


class Head(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: dict[str, list[str]] = {}
        self.title, self._in_title = "", False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        values = {k: v or "" for k, v in attrs}
        if tag == "title" and not self.title:
            self._in_title = True
        if tag == "meta":
            name = (values.get("property") or values.get("name") or "").lower()
            if name.startswith(("og:", "twitter:")) or name in {"description", "theme-color"}:
                self.tags.setdefault(name, []).append(values.get("content", "").strip())
        if tag == "link" and values.get("rel", "").lower() == "canonical":
            self.tags["canonical"] = [values.get("href", "")]

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; og-audit)"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(MAX_READ)


def image_info(data: bytes) -> tuple[str, int, int] | None:
    """Format, width, and height from the file's own header."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("PNG", *struct.unpack(">II", data[16:24]))
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ("GIF", *struct.unpack("<HH", data[6:10]))
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8X":
            return ("WebP", int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
        if kind == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return ("WebP", (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1)
        if kind == b"VP8 ":
            width, height = struct.unpack("<HH", data[26:30])
            return ("WebP", width & 0x3FFF, height & 0x3FFF)
    if data[:2] == b"\xff\xd8":
        position = 2
        while position + 9 < len(data):
            if data[position] != 0xFF:
                position += 1
                continue
            marker = data[position + 1]
            if marker == 0xFF:
                position += 1
            elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[position + 5:position + 9])
                return ("JPEG", width, height)
            elif marker == 0x01 or 0xD0 <= marker <= 0xD9:
                position += 2
            else:
                position += 2 + struct.unpack(">H", data[position + 2:position + 4])[0]
    if b"<svg" in data[:2048].lower():
        return ("SVG", 0, 0)
    return None


def judge_image(data: bytes, large: bool) -> tuple[str, list[tuple[str, str]]]:
    info, issues = image_info(data), []
    if not info:
        return "not an image", [("error", "the URL does not return a PNG, JPEG, GIF, or WebP image")]
    kind, width, height = info
    if kind == "SVG":
        return "SVG", [("error", "SVG is not accepted as a share image by most platforms; export a PNG")]
    ratio = width / height if height else 0
    if width <= 400:
        issues.append(("error", f"{width}px wide: LinkedIn and others show it as a thumbnail (use 1200 × 630)"))
    elif width < 1200:
        issues.append(("warn", f"{width}px wide: soft on sharp screens (use 1200 × 630)"))
    if large and not 1.85 <= ratio <= 2.05:
        issues.append(("warn", f"ratio is {ratio:.2f}:1, so it gets cropped to about 1.91:1"))
    if len(data) > 5 * MB:
        issues.append(("error", f"{len(data) / MB:.1f} MB: over the 5 MB limit of LinkedIn and X"))
    elif len(data) > MB:
        issues.append(("warn", f"{len(data) / MB:.1f} MB: some chat apps give up on slow images (aim under 1 MB)"))
    return f"{kind}, {width} × {height}, {len(data) / 1024:.0f} KB", issues


def audit(page: str, public: Path | None) -> dict:
    remote = page.startswith(("http://", "https://"))
    html = (get(page) if remote else Path(page).read_bytes()).decode("utf-8", "replace")
    head = Head()
    head.feed(html)
    tags = {name: values[0] for name, values in head.tags.items()}
    issues: list[tuple[str, str]] = []

    def need(name: str, level: str, effect: str) -> None:
        if not tags.get(name):
            issues.append((level, f"no {name}: {effect}"))

    need("og:title", "warn", "platforms fall back to the page title")
    need("og:description", "warn", "Slack and Discord show no text under the title")
    need("og:url", "warn", "shares of the same page through different URLs are counted apart")
    card = tags.get("twitter:card", "")
    if not card:
        issues.append(("error", "no twitter:card: X shows a small square thumbnail at most"))
    elif card == "summary":
        issues.append(("warn", "twitter:card is summary: X crops the image to a small square"))
    images = {name: tags[name] for name in ("og:image", "twitter:image") if tags.get(name)}
    if not images:
        issues.append(("error", "no og:image: links show no picture"))
    else:
        for name in ("og:image:width", "og:image:height"):
            need(name, "warn", "the first share can appear without its picture")
        if not (tags.get("og:image:alt") or tags.get("twitter:image:alt")):
            issues.append(("warn", "no og:image:alt: screen-reader users get nothing"))
    described = {}
    for name, url in images.items():
        if url in described:
            continue
        parts = urlparse(url)
        if not parts.scheme:
            issues.append(("error", f"{name} is a relative URL ({url}); most platforms need https://…"))
        elif parts.scheme == "http":
            issues.append(("warn", f"{name} uses http, not https"))
        if parts.hostname in {"localhost", "127.0.0.1"} or (parts.hostname or "").endswith((".vercel.app", ".netlify.app")):
            issues.append(("warn", f"{name} points at {parts.hostname}, not the production domain"))
        data, local = None, public / unquote(parts.path).lstrip("/") if public else None
        try:
            if local and local.is_file():
                data = local.read_bytes()
            elif remote:
                data = get(urljoin(page, url))
        except (OSError, ValueError) as error:
            issues.append(("error", f"{name} did not load: {error}"))
        if data is None:
            described.setdefault(url, "not opened")
            continue
        described[url], found = judge_image(data, card != "summary")
        issues += [(level, f"{name}: {text}") for level, text in found]
        if info := image_info(data):
            for tag, real in (("og:image:width", info[1]), ("og:image:height", info[2])):
                if name == "og:image" and real and tags.get(tag, "").isdigit() and int(tags[tag]) != real:
                    issues.append(("warn", f"{tag} says {tags[tag]}, but the file is {real}"))
    title = tags.get("og:title") or head.title.strip()
    if len(title) > 70:
        issues.append(("warn", f"the title is {len(title)} characters; previews cut it near 70"))
    return {"page": page, "title": title, "description": tags.get("og:description") or tags.get("description", ""),
            "site": tags.get("og:site_name", ""), "card": card or None, "themeColor": tags.get("theme-color"),
            "alt": tags.get("og:image:alt") or tags.get("twitter:image:alt"),
            "images": [{"tag": n, "url": u, "file": described[u]} for n, u in images.items()],
            "issues": [{"level": l, "text": t} for l, t in sorted(issues, key=lambda i: i[0] != "error")]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pages", nargs="*", help="public URLs or built HTML files")
    parser.add_argument("--image", action="append", default=[], help="judge an image file on its own")
    parser.add_argument("--public", type=Path, help="folder the site serves static files from")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.pages and not args.image:
        parser.error("give a page or --image")
    reports, failed = [], 0
    for page in args.pages:
        try:
            reports.append(audit(page, args.public))
        except (OSError, ValueError) as error:
            failed += 1
            print(f"could not read {page}: {error}", file=sys.stderr)
    for path in args.image:
        try:
            described, issues = judge_image(Path(path).read_bytes(), True)
            reports.append({"page": path, "images": [{"tag": "file", "url": path, "file": described}],
                            "issues": [{"level": l, "text": t} for l, t in issues]})
        except OSError as error:
            failed += 1
            print(f"could not read {path}: {error}", file=sys.stderr)
    if len({r["images"][0]["url"] for r in reports if r["images"]}) == 1 and len(args.pages) > 1 and not failed:
        reports[0]["issues"].append({"level": "warn", "text": "every page checked shares one image, so links look alike in a feed"})
    if args.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))
    else:
        for report in reports:
            print(report["page"])
            for key in ("title", "description", "card", "alt"):
                if key in report:
                    print(f"  {key}: {report[key] or '(none)'}")
            for image in report["images"]:
                print(f"  {image['tag']}: {image['url']} ({image['file']})")
            for issue in report["issues"]:
                print(f"  {issue['level'].upper():5} {issue['text']}")
    if not reports:
        return 2
    return 1 if any(i["level"] == "error" for r in reports for i in r["issues"]) else 0


if __name__ == "__main__":
    sys.exit(main())
