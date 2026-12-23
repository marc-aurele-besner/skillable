#!/usr/bin/env python3
"""Fast technical check of a site's URLs, read-only and stdlib-only.

Takes a sitemap URL (follows sitemap indexes) or a file of URLs, fetches each
URL once with GET (redirects are not followed, so they show up), and reports
per URL: status, redirect target, X-Robots-Tag, meta robots, canonical (and
whether it is self), title, description, H1 count, raw-HTML word count,
internal link count, JSON-LD blocks (and parse errors), and <html lang>.
Then summarizes site-level problems: non-200 or noindex URLs listed in the
sitemap, canonicals pointing elsewhere, duplicate titles and descriptions,
missing tags, and thin raw HTML (a sign of client-only rendering).

Only URLs on the same host as the first URL are fetched.

Usage:
  python3 -I check_urls.py https://example.com/sitemap.xml [--limit 200] [--delay 1.0] [--json]
  python3 -I check_urls.py urls.txt --host https://example.com [--json]
"""
import argparse
import collections
import gzip
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (compatible; technical-seo-check/1.0)"
LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml;q=0.9,*/*;q=0.8"})
    try:
        resp = OPENER.open(req, timeout=timeout)
        status, headers, body = resp.status, resp.headers, resp.read(5_000_000)
    except urllib.error.HTTPError as err:
        status, headers, body = err.code, err.headers, err.read(1_000_000) if err.fp else b""
    except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
        return 0, {}, b"", str(err)
    if headers.get("Content-Encoding", "") == "gzip" or body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    return status, headers, body, None


def sitemap_urls(url, host, seen=None, limit=50_000):
    seen = seen if seen is not None else set()
    if url in seen or len(seen) > 200:
        return []
    seen.add(url)
    status, _, body, err = fetch(url)
    if status != 200:
        print(f"warning: sitemap {url} returned {status or err}", file=sys.stderr)
        return []
    text = body.decode("utf-8", "replace")
    locs = [html.unescape(u) for u in LOC_RE.findall(text)]
    if "<sitemapindex" in text[:2000].lower():
        out = []
        for child in locs:
            if same_host(child, host):
                out.extend(sitemap_urls(child, host, seen, limit))
            if len(out) >= limit:
                break
        return out[:limit]
    return locs[:limit]


def same_host(url, host):
    return urllib.parse.urlsplit(url).netloc.lower() == host


class PageParser(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.host = base, urllib.parse.urlsplit(base).netloc.lower()
        self.title, self.in_title, self.in_skip, self.in_jsonld = None, False, 0, False
        self.description = self.canonical = self.robots = self.lang = None
        self.canonical_count = self.h1 = self.internal_links = 0
        self.words, self.jsonld, self.jsonld_buf = 0, [], []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title" and self.title is None:
            self.in_title, self.title = True, ""
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description" and self.description is None:
                self.description = a.get("content", "")
            elif name in ("robots", "googlebot"):
                self.robots = ((self.robots + ", ") if self.robots else "") + a.get("content", "")
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical_count += 1
            if self.canonical is None:
                self.canonical = urllib.parse.urljoin(self.base, a.get("href", ""))
        elif tag == "h1":
            self.h1 += 1
        elif tag == "a":
            href = a.get("href", "")
            if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
                if urllib.parse.urlsplit(urllib.parse.urljoin(self.base, href)).netloc.lower() == self.host:
                    self.internal_links += 1
        elif tag == "script":
            if "ld+json" in a.get("type", "").lower():
                self.in_jsonld, self.jsonld_buf = True, []
            else:
                self.in_skip += 1
        elif tag in ("style", "noscript", "template"):
            self.in_skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "script":
            if self.in_jsonld:
                self.in_jsonld = False
                self.jsonld.append("".join(self.jsonld_buf))
            elif self.in_skip:
                self.in_skip -= 1
        elif tag in ("style", "noscript", "template") and self.in_skip:
            self.in_skip -= 1

    def handle_data(self, data):
        if self.in_jsonld:
            self.jsonld_buf.append(data)
        elif self.in_title:
            self.title += data
        elif not self.in_skip:
            self.words += len(data.split())


def norm(url):
    if not url:
        return url
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", p.query, ""))


def check(url):
    status, headers, body, err = fetch(url)
    row = {"url": url, "status": status, "error": err,
           "location": headers.get("Location") if headers else None,
           "x_robots_tag": ", ".join(headers.get_all("X-Robots-Tag") or []) or None if headers else None}
    ctype = headers.get("Content-Type", "") if headers else ""
    if status == 200 and "html" in ctype.lower():
        p = PageParser(url)
        p.feed(body.decode("utf-8", "replace"))
        errors = 0
        for block in p.jsonld:
            try:
                json.loads(block)
            except ValueError:
                errors += 1
        row.update({
            "title": (p.title or "").strip() or None,
            "description": (p.description or "").strip() or None,
            "robots": p.robots, "canonical": p.canonical, "canonical_count": p.canonical_count,
            "self_canonical": p.canonical is not None and norm(p.canonical) == norm(url),
            "h1": p.h1, "words": p.words, "internal_links": p.internal_links,
            "jsonld_blocks": len(p.jsonld), "jsonld_errors": errors, "lang": p.lang,
        })
    return row


def noindex(row):
    vals = " ".join(v for v in (row.get("robots"), row.get("x_robots_tag")) if v).lower()
    return "noindex" in vals or "none" in vals.split(", ")


def summarize(rows, from_sitemap, thin):
    issues = collections.OrderedDict()
    def add(key, url):
        issues.setdefault(key, []).append(url)
    titles, descs = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows:
        u = r["url"]
        if r["status"] != 200:
            add(f"status {r['status'] or r['error']}" + (" (listed in sitemap)" if from_sitemap else ""), u)
            continue
        if "title" not in r:
            continue
        if noindex(r):
            add("noindex" + (" but listed in sitemap" if from_sitemap else ""), u)
        if r["canonical"] is None:
            add("missing canonical", u)
        elif not r["self_canonical"]:
            add("canonical points elsewhere", u)
        if r["canonical_count"] > 1:
            add("more than one canonical", u)
        if not r["title"]:
            add("missing title", u)
        else:
            titles[r["title"]].append(u)
        if not r["description"]:
            add("missing description", u)
        else:
            descs[r["description"]].append(u)
        if r["h1"] != 1:
            add(f"h1 count is not 1", u)
        if not r["lang"]:
            add("missing html lang", u)
        if r["words"] < thin:
            add(f"thin raw HTML (< {thin} words, client rendering?)", u)
        if r["internal_links"] == 0:
            add("no internal links in raw HTML", u)
        if r["jsonld_errors"]:
            add("invalid JSON-LD", u)
    for t, us in titles.items():
        if len(us) > 1:
            for u in us:
                add("duplicate title", u)
    for d, us in descs.items():
        if len(us) > 1:
            for u in us:
                add("duplicate description", u)
    return issues


def sample(urls, limit):
    """Spread the limit over the whole list: sitemaps group URLs by template, so
    the first N would check one page type and miss the others."""
    if limit <= 0 or len(urls) <= limit:
        return urls
    return [urls[i * len(urls) // limit] for i in range(limit)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="sitemap URL, or a file with one URL per line")
    ap.add_argument("--host", help="site URL when SOURCE is a file (defaults to the first URL's host)")
    ap.add_argument("--limit", type=int, default=200, help="max URLs to fetch, spread evenly over the list (default 200; 0 for all)")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1.0)")
    ap.add_argument("--thin", type=int, default=150, help="word count under which raw HTML counts as thin")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    from_sitemap = args.source.startswith(("http://", "https://"))
    if from_sitemap:
        host = urllib.parse.urlsplit(args.source).netloc.lower()
        urls = sitemap_urls(args.source, host)
    else:
        with open(args.source, encoding="utf-8") as fh:
            urls = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
        host = urllib.parse.urlsplit(args.host or (urls[0] if urls else "")).netloc.lower()
    total = len(urls)
    urls = sample([u for u in urls if same_host(u, host)], args.limit)

    rows = []
    for i, u in enumerate(urls):
        rows.append(check(u))
        if i + 1 < len(urls):
            time.sleep(args.delay)

    issues = summarize(rows, from_sitemap, args.thin)
    if args.json:
        json.dump({"listed": total, "checked": len(rows), "rows": rows,
                   "issues": {k: v for k, v in issues.items()}}, sys.stdout, indent=2)
        print()
        return 0
    print(f"URLs listed: {total}; checked: {len(rows)} (limit {args.limit})")
    if not issues:
        print("No issues found in the checked URLs.")
    for key, us in issues.items():
        print(f"\n{key}: {len(us)}")
        for u in us[:10]:
            print(f"  {u}")
        if len(us) > 10:
            print(f"  ... and {len(us) - 10} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
