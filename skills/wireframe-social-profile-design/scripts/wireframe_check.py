#!/usr/bin/env python3
"""Check, screenshot, export, and compare wireframe pages. Standard library only.

    python3 wireframe_check.py lint PAGE.html
    python3 wireframe_check.py check PAGE.html --hash a--home,b--home --out shots/
    python3 wireframe_check.py export PAGE.html --selector '#card-a' --size 1200x630 --out a.png
    python3 wireframe_check.py export BOARD.html --all --only 'a-*' --out exports/
    python3 wireframe_check.py compare ORIGINAL.html COPY.html --hash a--home,b--home

lint     reads the source: hosts an artifact blocks, browser dialogs, deep links
         that do not survive publishing, filler copy, likely secrets.
check    runs lint, then opens the page in headless Chrome at each hash, width,
         and theme. Reports script errors, sideways overflow, low contrast,
         small touch targets, unlabeled controls, and broken images. Saves one
         screenshot per combination when --out is given.
export   writes one element as a PNG of exactly --size pixels, or with --all every
         element that carries data-wf-export="name" data-wf-size="1200x630".
compare  renders two pages the same way and says whether the pixels match.

check, export, and compare need Chrome, Chromium, or Edge (set CHROME to its
path if it is not found). The page itself is never modified. Elements inside
[data-wf-chrome] (prototype toolbars) are not judged.

Exit code: 0 clean or warnings only, 1 errors found, 2 could not run.
"""

from __future__ import annotations

import argparse
import base64
import fnmatch
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from urllib.parse import urlparse

SCRIPT_HOSTS = {"cdnjs.cloudflare.com", "cdn.jsdelivr.net", "unpkg.com",
                "cdn.tailwindcss.com", "code.jquery.com", "cdn.plot.ly"}
STYLE_HOSTS = {"fonts.googleapis.com", "cdnjs.cloudflare.com", "cdn.jsdelivr.net", "unpkg.com"}
MAX_BYTES = 16 * 1024 * 1024
WORKERS = max(1, min(4, (os.cpu_count() or 2) // 2))  # browsers open at once
MIN_WINDOW = 500  # desktop Chrome will not open a narrower window

CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                "chrome", "microsoft-edge", "msedge")
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)


class CannotRun(Exception):
    """The check could not be carried out (as opposed to: it found problems)."""


# ---------------------------------------------------------------- lint

def attr(tag: str, name: str) -> str:
    match = re.search(rf"""\s{name}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag, re.I)
    return next((g for g in match.groups() if g is not None), "") if match else ""


def lint(path: Path) -> list[tuple[str, str]]:
    html = path.read_text(encoding="utf-8", errors="replace")
    found: list[tuple[str, str]] = []

    def add(level: str, message: str, position: int | None = None) -> None:
        where = f" (line {html.count(chr(10), 0, position) + 1})" if position is not None else ""
        found.append((level, message + where))

    size = path.stat().st_size
    if size > MAX_BYTES:
        add("error", f"page is {size / 1048576:.1f} MB; an artifact holds 16 MB")
    elif size > 3 * 1024 * 1024:
        add("warn", f"page is {size / 1048576:.1f} MB; trim the sample data (aim for 3 MB)")

    if not re.match(r"\s*<!doctype html", html, re.I):
        add("error", "does not begin with <!DOCTYPE html>")
    if not re.search(r"<title>\s*\S", html, re.I):
        add("error", "has no <title>")
    if not re.search(r"<meta[^>]+name=[\"']?viewport", html, re.I):
        add("error", "has no viewport meta tag, so phones show a zoomed-out page")

    # Tags are looked up in the markup only: a "<img" inside a script is a template.
    markup = re.sub(r"(<(script|style)\b[^>]*>)(.*?)(</\2\s*>)|<!--.*?-->",
                    lambda m: (m[1] or "") + re.sub(r"[^\n]", " ", m[3] or m[0]) + (m[4] or ""),
                    html, flags=re.S | re.I)
    for match in re.finditer(r"<(script|link|img|iframe|object|embed|source|video|audio)\b[^>]*>", markup, re.I):
        tag, name = match[0], match[1].lower()
        url = attr(tag, "href") if name == "link" else attr(tag, "src") or attr(tag, "data")
        host = urlparse("https:" + url if url.startswith("//") else url).netloc.lower()
        if not host:
            if name == "iframe" and url.startswith("#"):
                add("error", "an iframe of the page itself (src=\"#…\") can be blocked as recursion; "
                             "render the frames in the same document", match.start())
            continue
        rel = attr(tag, "rel").lower()
        if name == "link" and "stylesheet" not in rel:
            continue
        allowed = {"script": SCRIPT_HOSTS, "link": STYLE_HOSTS}.get(name, set())
        if host not in allowed:
            add("error", f"<{name}> loads from {host}, which a published artifact blocks", match.start())
        elif name == "script" and host != "cdn.tailwindcss.com" and not re.search(r"\d+\.\d+", url):
            add("warn", f"<script> from {host} is not pinned to a version", match.start())

    code_rules = (
        ("error", r"(?<![\w.$])(?:window\.)?(?:alert|confirm|prompt)\s*\(\s*[\"'`]",
         "uses a browser dialog; artifacts ignore alert, confirm, and prompt"),
        ("error", r"\bwindow\.print\s*\(", "calls window.print, which an artifact ignores"),
        ("error", r"\bfetch\s*\(\s*[\"'`]https?:", "fetches from the network; embed sample data instead"),
        ("warn", r"(?:href=[\"']|location\.hash\s*=\s*[\"'`]|[\"'`])#/",
         "uses #/path links; only a plain #name survives in an artifact's shared link"),
        ("warn", r"\blorem ipsum\b", "contains lorem ipsum; use realistic domain copy"),
        ("error", r"\b(?:sk_live_|sk-ant-|ghp_|github_pat_|AKIA[0-9A-Z]{12}|xox[bp]-)[\w-]*",
         "looks like it holds a real credential"),
        ("warn", r"\bREPLACE_ME\b", "still holds a starter placeholder (REPLACE_ME)"),
    )
    for level, pattern, message in code_rules:
        hits = list(re.finditer(pattern, html, re.I if "lorem" in pattern else 0))
        if hits:
            extra = f", {len(hits)} times" if len(hits) > 1 else ""
            add(level, message + extra, hits[0].start())

    emails = {e for e in re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", re.sub(r"https?://\S+", "", html))
              if not re.search(r"(?:^|\.)(?:example(?:\.(?:com|org|net))?|test|invalid)$", e)
              and not re.match(r"[\d.]+$", e)}
    if emails:
        add("warn", "has email addresses outside example.com: check that none belongs to a real person ("
                    + ", ".join(sorted(emails)[:4]) + ")")
    if re.search(r"@keyframes|\btransition\s*:", html) and "prefers-reduced-motion" not in html:
        add("warn", "animates but never checks prefers-reduced-motion")
    return found


# ---------------------------------------------------------------- browser

def find_chrome() -> str:
    override = os.environ.get("CHROME")
    if override:
        if Path(override).exists() or shutil.which(override):
            return override
        raise CannotRun(f"CHROME is set to {override}, which does not exist")
    for path in CHROME_PATHS:
        if Path(path).exists():
            return path
    for name in CHROME_NAMES:
        found = shutil.which(name)
        # A package manager can leave a launcher behind whose browser is gone.
        if found and subprocess.run([found, "--version"], capture_output=True).returncode == 0:
            return found
    raise CannotRun("no Chrome, Chromium, or Edge found; set CHROME to its path, "
                    "or open the page yourself and say it was not checked automatically")


# Runs in a wrapper page that holds the wireframe in an iframe of the exact size,
# because desktop Chrome cannot open a window as narrow as a phone.
WRAPPER = """<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#fff;overflow:hidden}
iframe{display:block;border:0;width:%(w)dpx;height:%(h)dpx}</style><iframe id="f"></iframe><script>
const cfg = %(cfg)s, f = document.getElementById('f');
const say = (o) => { const b = new TextEncoder().encode(JSON.stringify(o)); let s = ''; b.forEach(c => s += String.fromCharCode(c)); console.log('WFCHECK:' + btoa(s)); };
f.onload = () => {
  if (cfg.theme) f.contentDocument.documentElement.dataset.theme = cfg.theme;
  setTimeout(() => { try { say(run(f.contentWindow, f.contentDocument)); } catch (e) { say({fatal: String(e && e.stack || e)}); } }, cfg.wait);
};
f.src = cfg.url;

function run(win, doc) {
  if (cfg.list) return {items: [...doc.querySelectorAll('[data-wf-export]')].map(e => [e.dataset.wfExport, e.dataset.wfSize])};
  if (cfg.selector) return isolate(win, doc);
  const out = {overflow: [], contrast: [], targets: [], labels: [], images: [], clipped: [], ids: [], coverage: null};
  const css = (e) => win.getComputedStyle(e);
  const name = (e) => {
    const cls = typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/)[0] : '';
    const text = (e.innerText || e.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 32);
    return e.tagName.toLowerCase() + (e.id ? '#' + e.id : cls) + (text ? ' "' + text + '"' : '');
  };
  const judged = (e) => !e.closest('[data-wf-chrome]');
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({opacityProperty: true, visibilityProperty: true}); };

  // Sideways overflow: the page, and any scroller the harness marks.
  const root = doc.documentElement;
  for (const [box, label] of [[root, 'page'], ...[...doc.querySelectorAll('[data-wf-scroller]')].map(e => [e, 'screen'])]) {
    const extra = Math.max(box.scrollWidth, box === root ? doc.body.scrollWidth : 0) - box.clientWidth;
    if (extra <= 1 || !seen(box === root ? doc.body : box)) continue;
    const edge = box === root ? win.innerWidth : box.getBoundingClientRect().right;
    const culprit = [...box.querySelectorAll('*')].filter(judged).filter(e => {
      if (e.getBoundingClientRect().right <= edge + 1) return false;
      for (let p = e.parentElement; p && p !== box; p = p.parentElement) if (css(p).overflowX !== 'visible') return false;
      return true;
    }).sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right)[0];
    out.overflow.push(label + ' is ' + extra + 'px too wide' + (culprit ? ', from ' + name(culprit) : ''));
  }

  // Contrast, against the nearest painted backgrounds. Text over an image is skipped.
  const px = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true});
  const memo = {};
  const rgba = (c) => memo[c] || (px.clearRect(0, 0, 1, 1), px.fillStyle = '#000', px.fillStyle = c, px.fillRect(0, 0, 1, 1), memo[c] = [...px.getImageData(0, 0, 1, 1).data].map((v, i) => i === 3 ? v / 255 : v));
  const over = (a, b) => a.slice(0, 3).map((v, i) => v * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = (c) => { const [r, g, b] = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  const reported = new Set(), walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const e = walker.currentNode.parentElement;
    if (!walker.currentNode.data.trim() || !e || reported.has(e) || !judged(e) || !seen(e)) continue;
    if (/^(SCRIPT|STYLE|TITLE|OPTION)$/.test(e.tagName) || e.closest('svg, :disabled, [aria-disabled="true"], [aria-hidden="true"]')) continue;
    reported.add(e);
    const s = css(e), layers = [], at = e.getBoundingClientRect(); let photo = false, done = false;
    const paint = (b) => {
      if (b.backgroundImage !== 'none') { photo = done = true; return; }
      const c = rgba(b.backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] === 1) done = true;
    };
    for (let p = e; p && !done; p = p.parentElement) {
      paint(css(p));
      // A positioned layer drawn earlier in the same parent also sits behind the text.
      for (let q = p.previousElementSibling; q && !done; q = q.previousElementSibling) {
        const b = css(q);
        if (!/absolute|fixed/.test(b.position) || b.display === 'none') continue;
        const r = q.getBoundingClientRect();
        if (r.left <= at.left + 1 && r.top <= at.top + 1 && r.right >= at.right - 1 && r.bottom >= at.bottom - 1) {
          if (/^(IMG|VIDEO|CANVAS|svg)$/.test(q.tagName)) photo = done = true; else paint(b);
        }
      }
    }
    if (photo) continue;
    const ground = layers.reverse().reduce((acc, c) => over(c, acc), [255, 255, 255, 1]);
    const a = lum(over(rgba(s.color), ground)), b = lum(ground), ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    const size = parseFloat(s.fontSize), large = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) out.contrast.push(name(e) + ' ' + ratio.toFixed(2) + ':1, needs ' + (large ? 3 : 4.5) + ':1');
  }

  for (const e of [...doc.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, summary, [role=button]')].filter(judged).filter(seen)) {
    const r = e.getBoundingClientRect(), box = e.closest('label') ? e.closest('label').getBoundingClientRect() : r;
    const inline = e.tagName === 'A' && css(e).display === 'inline';
    if (cfg.touch && !inline && (box.height < 39.5 || box.width < 39.5)) out.targets.push(name(e) + ' is ' + Math.round(box.width) + '×' + Math.round(box.height));
    const field = /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName);
    const labelled = e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title || (field ? (e.labels && e.labels.length) || /^(submit|button|reset)$/.test(e.type) : e.innerText.trim() || e.querySelector('img[alt]:not([alt=""]), svg title'));
    if (!labelled) out.labels.push(name(e) + (e.placeholder ? ' (placeholder "' + e.placeholder + '" is not a label)' : ''));
  }
  for (const e of doc.images) if (judged(e) && seen(e) && e.complete && !e.naturalWidth) out.images.push((e.getAttribute('src') || '').slice(0, 60));
  for (const e of doc.querySelectorAll('[data-wf-fixed], [data-wf-fixed] *')) {
    if (e.closest('svg') || !seen(e)) continue;
    const s = css(e), clips = s.overflowX === 'hidden' || s.overflowX === 'clip' || e.hasAttribute('data-wf-fixed');
    if (clips && s.textOverflow !== 'ellipsis' && (e.scrollWidth > e.clientWidth + 2 || e.scrollHeight > e.clientHeight + 2)) out.clipped.push(name(e));
  }
  const ids = {};
  doc.querySelectorAll('[id]').forEach(e => { ids[e.id] = (ids[e.id] || 0) + 1; });
  out.ids = Object.keys(ids).filter(k => ids[k] > 1);
  if (cfg.coverage && win.WF && win.WF.coverage) out.coverage = win.WF.coverage();
  return out;
}

// Leave only the chosen element, at the top left, at its natural size.
function isolate(win, doc) {
  const e = doc.querySelector(cfg.selector);
  if (!e) return {fatal: 'nothing matches ' + cfg.selector};
  const set = (el, props) => { for (const k in props) el.style.setProperty(k, props[k], 'important'); };
  for (let c = e; c.parentElement; c = c.parentElement) {
    for (const s of c.parentElement.children) if (s !== c && s.tagName !== 'HEAD') set(s, {display: 'none'});
    if (c !== e) set(c, {display: 'block', position: 'static', transform: 'none', zoom: '1', margin: '0', padding: '0', border: '0', width: 'auto', height: 'auto', 'max-width': 'none', 'max-height': 'none', 'min-height': '0', overflow: 'visible', filter: 'none', opacity: '1', contain: 'none', 'border-radius': '0', 'clip-path': 'none'});
  }
  set(doc.documentElement, {margin: '0', padding: '0', overflow: 'hidden', background: 'transparent'});
  set(doc.body, {background: 'transparent'});
  set(e, {position: 'absolute', left: '0', top: '0', margin: '0', transform: 'none', zoom: '1', 'border-radius': cfg.round ? '' : '0', 'box-shadow': 'none'});
  win.scrollTo(0, 0);
  const r = e.getBoundingClientRect();
  return {width: r.width, height: r.height};
}
</script>"""


def crop_png(data: bytes, width: int, height: int) -> bytes:
    """Keep the top-left width × height. PNG filters only look left and up, so
    truncated rows stay valid and nothing has to be decoded."""
    pos, idat, header = 8, b"", b""
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = body
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    full_w, full_h, depth, color = struct.unpack(">IIBB", header[:10])
    if full_w < width or full_h < height:
        raise CannotRun(f"Chrome drew {full_w}×{full_h}, smaller than the {width}×{height} asked for")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    step, keep = full_w * channels * depth // 8 + 1, width * channels * depth // 8 + 1
    raw = zlib.decompress(idat)
    rows = b"".join(raw[y * step:y * step + keep] for y in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (data[:8] + chunk(b"IHDR", struct.pack(">II", width, height) + header[8:])
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def render(chrome: str, page: Path, *, width: int, height: int, fragment: str = "", theme: str = "",
           wait: int = 900, scale: int = 1, shot: Path | None = None, **options) -> tuple[dict, list[str]]:
    url = page.resolve().as_uri() + (f"#{fragment}" if fragment else "")
    config = {"url": url, "theme": theme, "wait": wait, "touch": width < 600, **options}
    with tempfile.TemporaryDirectory(prefix="wfcheck-", ignore_cleanup_errors=True) as tmp:
        wrapper, png = Path(tmp) / "wrapper.html", Path(tmp) / "shot.png"
        payload = json.dumps(config).replace("<", "\\u003c")
        wrapper.write_text(WRAPPER % {"w": width, "h": height, "cfg": payload}, encoding="utf-8")
        command = [
            chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--hide-scrollbars", "--allow-file-access-from-files",
            f"--user-data-dir={tmp}/profile", "--enable-logging=stderr", "--v=0",
            f"--force-device-scale-factor={scale}", "--default-background-color=00000000",
            # Chrome takes some height for its own frame, so ask for more and crop.
            f"--window-size={max(width, MIN_WINDOW)},{height + 200}",
            f"--virtual-time-budget={wait + 4000}", f"--screenshot={png}",
        ]
        if theme:
            command.append(f"--blink-settings=preferredColorScheme={0 if theme == 'dark' else 1}")
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            command.append("--no-sandbox")
        try:
            done = subprocess.run(command + [wrapper.as_uri()], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired as error:
            raise CannotRun("Chrome did not finish within 90 seconds") from error
        log = done.stderr.decode("utf-8", "replace")
        report = re.search(r"WFCHECK:([\w+/=]+)", log)
        if not report:
            raise CannotRun("Chrome gave no report for " + url + "\n" + log[-600:])
        result = json.loads(base64.b64decode(report[1]))
        if "fatal" in result:
            raise CannotRun(result["fatal"])
        console = []
        for level, message, source in re.findall(
                r":(\w+):CONSOLE[^\]]*\]\s*\"(.*?)\", source: (.*?)(?= \(\d+\)|\n|$)", log, re.S):
            if "WFCHECK:" in message or "wrapper.html" in source:
                continue
            if level == "ERROR" or message.startswith("Uncaught"):
                console.append(message.strip()[:300])
        if not png.exists():
            raise CannotRun("Chrome wrote no screenshot")
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(crop_png(png.read_bytes(), width * scale, height * scale))
    return result, list(dict.fromkeys(console))


def render_all(jobs: list) -> list:
    """Run render calls side by side, a few at a time, and keep their order."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda job: job(), jobs))


# ---------------------------------------------------------------- commands

LABELS = {
    "console": ("error", "script error"), "overflow": ("error", "sideways overflow"),
    "images": ("error", "broken image"), "contrast": ("warn", "low contrast"),
    "targets": ("warn", "touch target under 40px"), "labels": ("warn", "control without a label"),
    "clipped": ("warn", "content cut off in a fixed-size asset"), "ids": ("warn", "duplicate id"),
}


def command_check(args: argparse.Namespace) -> int:
    page = Path(args.page)
    findings = [(level, message, []) for level, message in lint(page)]
    chrome = find_chrome()
    grouped: dict[tuple[str, str], list[str]] = {}
    fragments = [h.strip().lstrip("#") for h in args.hash.split(",")]
    themes = [t.strip() for t in args.themes.split(",")]
    screens = [(fragment, width, theme) for fragment in fragments for width in args.widths for theme in themes]
    names = [f"{fragment or 'start'}_{width}_{theme}" for fragment, width, theme in screens]
    rendered = render_all([partial(
        render, chrome, page, width=width, height=844 if width < 600 else 900, fragment=fragment, theme=theme,
        wait=args.wait, shot=Path(args.out) / f"{name}.png" if args.out else None, coverage=index == 0)
        for index, ((fragment, width, theme), name) in enumerate(zip(screens, names))])
    runs, coverage = len(screens), rendered[0][0].get("coverage")
    for name, (result, console) in zip(names, rendered):
        for kind in LABELS:
            for item in dict.fromkeys(console if kind == "console" else result[kind]):
                grouped.setdefault((kind, item), []).append(name)
    for (kind, item), where in grouped.items():
        level, title = LABELS[kind]
        findings.append((level, f"{title}: {item}", where))
    if coverage:
        for problem in coverage.get("problems", []):
            findings.append(("error", "coverage: " + problem, []))
    findings.sort(key=lambda f: f[0] != "error")
    errors = sum(1 for f in findings if f[0] == "error")
    if args.json:
        print(json.dumps({"errors": errors, "renders": runs, "coverage": coverage, "findings": [
            {"level": l, "message": m, "seen": w} for l, m, w in findings]}, indent=2, ensure_ascii=False))
        return 1 if errors else 0
    for level, message, where in findings:
        seen = f"  [{', '.join(where[:3])}{f' and {len(where) - 3} more' if len(where) > 3 else ''}]" if where else ""
        print(f"{level.upper():5} {message}{seen}")
    if coverage:
        print(f"Coverage: {coverage.get('rendered', 0)} page renders across variants, routes, roles, and states")
    print(f"{runs} screens opened · {errors} errors · {len(findings) - errors} warnings"
          + (f" · screenshots in {args.out}" if args.out else ""))
    return 1 if errors else 0


def command_lint(args: argparse.Namespace) -> int:
    findings = lint(Path(args.page))
    for level, message in sorted(findings, key=lambda f: f[0] != "error"):
        print(f"{level.upper():5} {message}")
    errors = sum(1 for level, _ in findings if level == "error")
    print(f"{errors} errors · {len(findings) - errors} warnings")
    return 1 if errors else 0


def command_export(args: argparse.Namespace) -> int:
    chrome, page = find_chrome(), Path(args.page)
    if args.all:
        listed, _ = render(chrome, page, width=1280, height=900, fragment=args.hash.lstrip("#"),
                           wait=args.wait, list=True)
        jobs = []
        for name, wanted in listed["items"]:
            if not re.fullmatch(r"[\w-]+", name):
                raise CannotRun(f"data-wf-export={name!r}: use only letters, digits, and hyphens")
            if not args.only or fnmatch.fnmatch(name, args.only):
                jobs.append((f'[data-wf-export="{name}"]', size(wanted or ""), Path(args.out) / f"{name}.png"))
        if not jobs:
            raise CannotRun("the page has no matching data-wf-export element")
    elif args.selector and args.size:
        jobs = [(args.selector, args.size, Path(args.out))]
    else:
        raise CannotRun("give --selector and --size, or --all")
    wrong = 0
    rendered = render_all([partial(
        render, chrome, page, width=width, height=height, fragment=args.hash.lstrip("#"), theme=args.theme,
        wait=args.wait, scale=args.scale, shot=out, selector=selector, round=args.keep_radius)
        for selector, (width, height), out in jobs])
    for (selector, (width, height), out), (result, console) in zip(jobs, rendered):
        for message in console:
            print(f"WARN  script error: {message}")
        if round(result["width"]) != width or round(result["height"]) != height:
            wrong += 1
            print(f"ERROR {selector} is {result['width']:g}×{result['height']:g}, not {width}×{height}; "
                  "the PNG is cropped or padded")
        print(f"{out} · {width * args.scale}×{height * args.scale} · {out.stat().st_size / 1024:.0f} KB")
    return 1 if wrong else 0


def command_compare(args: argparse.Namespace) -> int:
    chrome, different = find_chrome(), 0
    screens = [(h.strip().lstrip("#"), width) for h in args.hash.split(",") for width in args.widths]
    with tempfile.TemporaryDirectory(prefix="wfcompare-") as tmp:
        shots = [(Path(tmp) / f"{index}a.png", Path(tmp) / f"{index}b.png") for index in range(len(screens))]
        rendered = render_all([partial(
            render, chrome, Path(page), width=width, height=900, fragment=fragment, theme="light",
            wait=args.wait, shot=shot)
            for (fragment, width), pair in zip(screens, shots) for page, shot in zip((args.page, args.other), pair)])
        for index, (fragment, width) in enumerate(screens):
            before, after = rendered[index * 2][1], rendered[index * 2 + 1][1]
            new = [m for m in after if m not in before]
            first, second = (shot.read_bytes() for shot in shots[index])
            same = first == second and not new
            different += not same
            print(f"{'same' if same else 'DIFFERENT':9} #{fragment or 'start'} at {width}px"
                  + (f" · new script error: {new[0]}" if new else ""))
    print("identical" if not different else f"{different} screens differ")
    return 1 if different else 0


def size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)[x×](\d+)", text)
    if not match:
        raise argparse.ArgumentTypeError("write a size as WIDTHxHEIGHT, for example 1200x630")
    return int(match[1]), int(match[2])


def widths(text: str) -> list[int]:
    try:
        return [int(part) for part in text.split(",")]
    except ValueError as error:
        raise argparse.ArgumentTypeError("write widths as numbers, for example 390,1280") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, function, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(run=function)
        sub.add_argument("page")
        return sub

    add("lint", command_lint, "check the source only, no browser")
    check = add("check", command_check, "lint, then open the page in headless Chrome")
    check.add_argument("--hash", default="", help="comma-separated hashes to open, without #")
    check.add_argument("--widths", type=widths, default=[390, 768, 1280])
    check.add_argument("--themes", default="light,dark")
    check.add_argument("--out", help="folder for screenshots")
    check.add_argument("--json", action="store_true")
    export = add("export", command_export, "save one element as an exact-size PNG")
    export.add_argument("--selector")
    export.add_argument("--size", type=size, help="WIDTHxHEIGHT of the element")
    export.add_argument("--all", action="store_true", help="every element with data-wf-export")
    export.add_argument("--only", help="with --all: names to keep, for example 'a-*'")
    export.add_argument("--out", required=True, help="a PNG path, or a folder with --all")
    export.add_argument("--hash", default="")
    export.add_argument("--theme", default="light", choices=("light", "dark"))
    export.add_argument("--scale", type=int, default=1, help="2 doubles the pixel size")
    export.add_argument("--keep-radius", action="store_true", help="keep the element's rounded corners (transparent)")
    compare = add("compare", command_compare, "check that a copy renders like the original")
    compare.add_argument("other")
    compare.add_argument("--hash", default="")
    compare.add_argument("--widths", type=widths, default=[390, 1280])
    for sub in (check, export, compare):
        sub.add_argument("--wait", type=int, default=900, help="ms to let the page settle (default 900)")

    args = parser.parse_args()
    try:
        for path in (args.page, getattr(args, "other", args.page)):
            if not Path(path).is_file():
                raise CannotRun(f"no such file: {path}")
        return args.run(args)
    except (CannotRun, argparse.ArgumentTypeError) as error:
        print(f"could not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
