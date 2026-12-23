#!/usr/bin/env python3
"""Build the internal link graph of a built or saved website.

Read-only and stdlib-only. Point it at a folder of HTML: a static build output
(dist/, out/, build/, public/, _site/) or pages saved with curl, one file per
URL at <path>/index.html. Give the production origin so absolute links match:

    python3 -I link_graph.py dist --base-url https://example.com
    python3 -I link_graph.py dist --base-url https://example.com --json > graph.json
    python3 -I link_graph.py dist --base-url https://example.com --sitemap dist/sitemap-index.xml

Every <a href> is classified by where it sits:
  chrome     inside <nav>, <header>, <footer>, <aside>, or role=navigation,
             banner, contentinfo, complementary, or a class/id containing
             nav, menu, footer, header, sidebar, breadcrumb
  body       everywhere else (the main content)

A class such as "has-sidebar" on <html>, <body>, or a wrapper around <main> does
not count: chrome is judged from the nearest <main> inward. Links with
rel=nofollow are listed but do not count as inbound links or toward depth.

Per page: inbound links from other pages (body and chrome, counted once per
source page), outbound links, click depth from the home page (breadth-first
over all followable links), noindex, canonical target, generic anchors.
Site level: orphans (in the sitemap or the build, indexable, no inbound link
from another page), chrome-only pages (linked only from nav, header, footer),
unreachable pages, deep pages, broken internal links, pages linked but not in
the sitemap, anchor texts that point to several different pages, and pages
whose body holds more links than --max-body-links.

Exit code is 0 even when issues are found; it reports, it does not judge.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import defaultdict, deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from xml.etree import ElementTree

CHROME_TAGS = {"nav", "header", "footer", "aside"}
CHROME_ROLES = {"navigation", "banner", "contentinfo", "complementary"}
CHROME_HINT = re.compile(r"(^|[-_ ])(nav|navbar|menu|footer|header|sidebar|breadcrumbs?)([-_ ]|$)", re.I)
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
    "param", "source", "track", "wbr",
}
SKIP_TEXT_TAGS = {"script", "style", "noscript", "template"}
SKIP_DIRS = {"node_modules", ".git", "_next", "_astro", "assets", "static"}
SKIP_FILES = {"404.html", "500.html", "200.html", "_offline.html"}  # error and fallback pages
PAGE_EXT = {"", ".html", ".htm", ".php", ".asp", ".aspx"}
GENERIC_ANCHORS = {
    "click here", "here", "read more", "more", "learn more", "this", "link",
    "this page", "continue", "continue reading", "details", "more info", "go",
    "see more", "view more", "find out more",
}


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []  # (tag, is_chrome)
        self.links: list[dict] = []
        self.noindex = False
        self.canonical: str | None = None
        self.title_parts: list[str] = []
        self._in_title = False
        self._anchor: dict | None = None
        self._skip = 0

    def _in_chrome(self) -> bool:
        for tag, flag in reversed(self.stack):
            if flag:
                return True
            if tag == "main":
                return False
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            name = (a.get("name") or "").lower()
            if name in ("robots", "googlebot") and "noindex" in a.get("content", "").lower():
                self.noindex = True
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = a.get("href") or None
        elif tag == "title":
            self._in_title = True
        if tag in SKIP_TEXT_TAGS:
            self._skip += 1
        if tag in VOID_TAGS:
            return
        hint = f"{a.get('class', '')} {a.get('id', '')}"
        is_chrome = (
            tag in CHROME_TAGS
            or a.get("role", "").lower() in CHROME_ROLES
            or (tag not in ("html", "body", "main") and bool(CHROME_HINT.search(hint)))
        )
        if tag == "a":
            href = a.get("href", "").strip()
            self._anchor = {
                "href": href,
                "region": "chrome" if self._in_chrome() or is_chrome else "body",
                "nofollow": "nofollow" in a.get("rel", "").lower().split(),
                "text": [],
                "aria": a.get("aria-label", "") or a.get("title", ""),
            }
        self.stack.append((tag, is_chrome))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag in SKIP_TEXT_TAGS and self._skip:
            self._skip -= 1
        if tag == "a" and self._anchor is not None:
            text = " ".join("".join(self._anchor.pop("text")).split())
            self._anchor["text"] = text or self._anchor["aria"]
            del self._anchor["aria"]
            self.links.append(self._anchor)
            self._anchor = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._anchor is not None and not self._skip:
            self._anchor["text"].append(data)


def norm_path(path: str) -> str:
    """Normalize a URL path so /a, /a/, /a/index.html and /a.html match."""
    path = re.sub(r"/{2,}", "/", unquote(path or "/"))
    for suffix in ("/index.html", "/index.htm"):
        if path.endswith(suffix):
            path = path[: -len(suffix) + 1]
    if path in ("/index.html", "/index.htm"):
        path = "/"
    if len(path) > 1:
        path = path.rstrip("/")
    for ext in (".html", ".htm"):
        if path.endswith(ext):
            path = path[: -len(ext)]
    if len(path) > 1:
        path = path.rstrip("/")
    return path or "/"


def file_to_path(root: Path, file: Path) -> str:
    return norm_path("/" + file.relative_to(root).as_posix())


def internal_target(href: str, page_url: str, host: str) -> str | None:
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    absolute = urljoin(page_url, href)
    parsed = urlparse(absolute)
    if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != host:
        return None
    if Path(parsed.path).suffix.lower() not in PAGE_EXT:
        return None
    return norm_path(parsed.path)


def read_sitemap(source: str, root: Path, base: str, seen: set[str] | None = None) -> list[str]:
    """Read a sitemap or sitemap index from a local file. Remote children are mapped into root."""
    seen = seen if seen is not None else set()
    if source in seen:
        return []
    seen.add(source)
    path = Path(source)
    if not path.is_file():
        local = root / urlparse(source).path.lstrip("/")
        if not local.is_file():
            return []
        path = local
    try:
        data = path.read_bytes()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        tree = ElementTree.fromstring(data)
    except (ElementTree.ParseError, OSError, EOFError) as exc:
        print(f"warning: could not read sitemap {path}: {exc}", file=sys.stderr)
        return []
    is_index = tree.tag.endswith("sitemapindex")
    urls: list[str] = []
    for el in tree.iter():
        if not el.tag.endswith("loc") or not el.text:
            continue
        loc = el.text.strip()
        if is_index:
            urls.extend(read_sitemap(loc, root, base, seen))
        else:
            urls.append(loc)
    return urls


def build(root: Path, base: str, sitemap: str | None, home: str, max_depth: int, max_body: int) -> dict:
    host = urlparse(base).netloc.lower()
    pages: dict[str, dict] = {}
    for file in sorted(root.rglob("*.htm*")):
        if any(part in SKIP_DIRS for part in file.relative_to(root).parts):
            continue
        if file.suffix.lower() not in (".html", ".htm"):
            continue
        if file.name in SKIP_FILES:
            continue
        path = file_to_path(root, file)
        parser = LinkParser()
        try:
            parser.feed(file.read_text(encoding="utf-8", errors="replace"))
        except Exception as exc:  # malformed HTML should not stop the run
            print(f"warning: could not parse {file}: {exc}", file=sys.stderr)
            continue
        rel = file.relative_to(root).as_posix()
        if file.name.lower() in ("index.html", "index.htm"):
            rel = rel[: -len(file.name)]
        page_url = urljoin(base, rel)  # the URL relative links resolve against
        canonical = None
        if parser.canonical:
            c = urlparse(urljoin(page_url, parser.canonical))
            if c.netloc.lower() == host:
                canonical = norm_path(c.path)
        pages[path] = {
            "file": str(file.relative_to(root)),
            "title": " ".join("".join(parser.title_parts).split()),
            "noindex": parser.noindex,
            "canonical": canonical,
            "links": [
                dict(link, target=internal_target(link["href"], page_url, host))
                for link in parser.links
            ],
        }

    if sitemap is None:
        for name in ("sitemap-index.xml", "sitemap_index.xml", "sitemap.xml"):
            if (root / name).is_file():
                sitemap = str(root / name)
                break
    sitemap_paths: set[str] = set()
    if sitemap:
        for loc in read_sitemap(sitemap, root, base):
            parsed = urlparse(loc)
            if parsed.netloc.lower() in (host, ""):
                sitemap_paths.add(norm_path(parsed.path))

    inbound_body: dict[str, set[str]] = defaultdict(set)
    inbound_chrome: dict[str, set[str]] = defaultdict(set)
    graph: dict[str, set[str]] = defaultdict(set)
    broken: list[dict] = []
    generic: list[dict] = []
    anchor_targets: dict[str, set[str]] = defaultdict(set)
    heavy: list[dict] = []
    for src, page in pages.items():
        body_targets: set[str] = set()
        for link in page["links"]:
            tgt = link["target"]
            if tgt is None:
                continue
            if tgt not in pages:
                broken.append({"from": src, "href": link["href"]})
                continue
            if tgt == src or link["nofollow"]:
                continue
            graph[src].add(tgt)
            if link["region"] == "body":
                inbound_body[tgt].add(src)
                body_targets.add(tgt)
                text = link["text"].lower().strip(" .:!?")
                if text in GENERIC_ANCHORS or not text:
                    generic.append({"from": src, "to": tgt, "text": link["text"]})
                elif len(text) <= 80:
                    anchor_targets[text].add(tgt)
            else:
                inbound_chrome[tgt].add(src)
        if len(body_targets) > max_body:
            heavy.append({"page": src, "body_links": len(body_targets)})

    home_path = norm_path(home)
    depth: dict[str, int] = {}
    if home_path in pages:
        depth[home_path] = 0
        queue = deque([home_path])
        while queue:
            cur = queue.popleft()
            for nxt in sorted(graph[cur]):
                if nxt not in depth:
                    depth[nxt] = depth[cur] + 1
                    queue.append(nxt)

    report_pages = []
    orphans, chrome_only, unreachable, deep, not_in_sitemap, sitemap_missing_file = [], [], [], [], [], []
    for path, page in sorted(pages.items()):
        canonicalized = page["canonical"] is not None and page["canonical"] != path
        indexable = not page["noindex"] and not canonicalized
        ib, ic = inbound_body[path], inbound_chrome[path] - inbound_body[path]
        row = {
            "path": path,
            "title": page["title"],
            "in_sitemap": path in sitemap_paths,
            "indexable": indexable,
            "noindex": page["noindex"],
            "canonical_to": page["canonical"] if canonicalized else None,
            "inbound_body": len(ib),
            "inbound_chrome_only": len(ic),
            "outbound_body": len({l["target"] for l in page["links"] if l["region"] == "body" and l["target"] in pages and l["target"] != path}),
            "outbound_total": len(graph[path]),
            "depth": depth.get(path),
        }
        report_pages.append(row)
        if not indexable or path == home_path:
            continue
        if not ib and not ic:
            orphans.append(path)
        elif not ib:
            chrome_only.append(path)
        if path not in depth:
            unreachable.append(path)
        elif depth[path] > max_depth:
            deep.append({"path": path, "depth": depth[path]})
        if sitemap_paths and path not in sitemap_paths:
            not_in_sitemap.append(path)
    for path in sorted(sitemap_paths - set(pages)):
        sitemap_missing_file.append(path)

    ambiguous = [
        {"text": t, "targets": sorted(ts)} for t, ts in sorted(anchor_targets.items()) if len(ts) > 1
    ]
    depth_hist: dict[str, int] = defaultdict(int)
    for row in report_pages:
        if row["indexable"]:
            depth_hist["unreachable" if row["depth"] is None else str(row["depth"])] += 1

    return {
        "root": str(root),
        "base_url": base,
        "home": home_path,
        "sitemap": sitemap,
        "pages_total": len(pages),
        "sitemap_urls": len(sitemap_paths),
        "depth_histogram": dict(sorted(depth_hist.items(), key=lambda kv: (kv[0] == "unreachable", kv[0].zfill(4)))),
        "orphans": orphans,
        "chrome_only": chrome_only,
        "unreachable_from_home": unreachable,
        "deep_pages": deep,
        "indexable_not_in_sitemap": not_in_sitemap,
        "sitemap_urls_without_file": sitemap_missing_file,
        "broken_internal_links": broken,
        "generic_anchors": generic,
        "ambiguous_anchors": ambiguous,
        "heavy_body_link_pages": heavy,
        "pages": report_pages,
    }


def print_text(r: dict, limit: int) -> None:
    def section(title: str, items: list, fmt=str) -> None:
        print(f"\n## {title} ({len(items)})")
        for item in items[:limit]:
            print(f"- {fmt(item)}")
        if len(items) > limit:
            print(f"- ... {len(items) - limit} more (use --json for all)")

    print(f"# Link graph: {r['base_url']}")
    print(f"Pages parsed: {r['pages_total']}  Sitemap: {r['sitemap'] or 'none found'} ({r['sitemap_urls']} URLs)  Home: {r['home']}")
    print("\n## Click depth of indexable pages")
    for k, v in r["depth_histogram"].items():
        print(f"- {k}: {v}")
    section("Orphans: indexable, no inbound link from any other page", r["orphans"])
    section("Chrome-only: linked only from nav, header, footer, or sidebar", r["chrome_only"])
    section("Unreachable from home", r["unreachable_from_home"])
    section("Deep pages", r["deep_pages"], lambda d: f"{d['path']} (depth {d['depth']})")
    section("Indexable but not in sitemap", r["indexable_not_in_sitemap"])
    section("Sitemap URLs with no page in the build (SSR, redirect, or stale)", r["sitemap_urls_without_file"])
    section("Broken internal links", r["broken_internal_links"], lambda b: f"{b['from']} -> {b['href']}")
    section("Generic or empty body anchors", r["generic_anchors"], lambda g: f"{g['from']} -> {g['to']} \"{g['text']}\"")
    section("Same anchor text, different targets", r["ambiguous_anchors"], lambda a: f"\"{a['text']}\" -> {', '.join(a['targets'])}")
    section("Pages over the body link cap", r["heavy_body_link_pages"], lambda h: f"{h['page']} ({h['body_links']} body links)")
    weakest = sorted(
        (p for p in r["pages"] if p["indexable"]),
        key=lambda p: (p["inbound_body"], p["inbound_chrome_only"]),
    )
    section(
        "Weakest indexable pages by inbound body links",
        weakest,
        lambda p: f"{p['path']} body={p['inbound_body']} chrome={p['inbound_chrome_only']} depth={p['depth']}",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path, help="Folder of built or saved HTML")
    ap.add_argument("--base-url", required=True, help="Production origin, e.g. https://example.com")
    ap.add_argument("--sitemap", help="Sitemap or sitemap index file (default: look in root)")
    ap.add_argument("--home", default="/", help="Path of the home page (default /)")
    ap.add_argument("--max-depth", type=int, default=3, help="Flag pages deeper than this (default 3)")
    ap.add_argument("--max-body-links", type=int, default=100, help="Flag pages with more unique body links (default 100)")
    ap.add_argument("--limit", type=int, default=25, help="Items per section in text output (default 25)")
    ap.add_argument("--json", action="store_true", help="Print JSON instead of text")
    args = ap.parse_args()
    if not args.root.is_dir():
        ap.error(f"{args.root} is not a folder")
    base = args.base_url if args.base_url.endswith("/") else args.base_url + "/"
    result = build(args.root, base, args.sitemap, args.home, args.max_depth, args.max_body_links)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_text(result, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
