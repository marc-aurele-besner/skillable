#!/usr/bin/env python3
"""Collect the facts an architecture map needs from a git repo.

Stdlib-only and read-only. Only tracked files are read, nothing is run.

    python3 -I map_repo.py survey [--root <repo>] [--months 12]
        Files and lines per folder, languages, manifests and entry-point
        files, and the hotspots: lines x commits, with the number of authors
        and whether a test file has the same name.

    python3 -I map_repo.py graph [--root <repo>] \\
            --module web=apps/web --module core=packages/core [--json]
        The dependency graph between modules from real import statements, with
        an example path:line per edge, and the cycles. Reads JavaScript,
        TypeScript, Vue, Svelte, Astro, Python, and Go. Aliases come from
        tsconfig.json paths and from the package names of the workspaces.

Imports built at run time and other languages are not seen: for those use the
stack's own tool. Exit codes: 0 done, 1 bad input.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

SKIP = re.compile(
    r"(^|/)(node_modules|vendor|dist|build|\.next|__snapshots__|third_party)/|\.min\.(js|css)$|"
    r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|poetry\.lock|uv\.lock|"
    r"Cargo\.lock|go\.sum|composer\.lock|Gemfile\.lock)$")
JS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro")
CODE = (*JS, ".py", ".go", ".rs", ".rb", ".java", ".kt", ".swift", ".php", ".cs", ".c", ".cc",
        ".cpp", ".h", ".sol", ".ex", ".exs", ".scala", ".dart", ".sql", ".tf")
KEY_FILES = re.compile(
    r"(^|/)(package\.json|pyproject\.toml|go\.(mod|work)|Cargo\.toml|Gemfile|composer\.json|pom\.xml|"
    r"build\.gradle(\.kts)?|pnpm-workspace\.yaml|turbo\.json|nx\.json|Dockerfile[^/]*|"
    r"(docker-)?compose[^/]*\.ya?ml|wrangler\.(toml|jsonc?)|vercel\.json|netlify\.toml|fly\.toml|"
    r"Procfile|serverless\.ya?ml|\.env\.example|(main|manage|wsgi|asgi)\.(py|go|rs|ts|js)|"
    r"(server|worker|cli)\.(ts|js|py|mjs))$")
# Names that many files share: a test called page.test.tsx proves nothing.
GENERIC = {"index", "page", "route", "layout", "main", "mod", "__init__", "types", "utils"}
JS_IMPORT = re.compile(
    r"""(?:^|[;\s}])(?:import|export)\s+(?:type\s+)?(?:[\w*${},\s]+?\s+from\s+)?["']([^"'\n]+)["']"""
    r"""|\b(?:require|import)\(\s*["']([^"'\n]+)["']\s*\)""")
PY_IMPORT = re.compile(r"^[ \t]*(?:from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]+)|import[ \t]+([\w., \t]+))", re.M)
GO_IMPORT = re.compile(r'^\s*(?:import\s+)?(?:[\w.]+\s+)?"([\w.\-/]+)"\s*$', re.M)


def git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True)
    if proc.returncode:
        raise ValueError(proc.stderr.decode("utf-8", "replace").strip() or "git failed")
    return proc.stdout.decode("utf-8", "replace")


def tracked(root: Path) -> list[str]:
    return [p for p in git(root, "ls-files", "-z").split("\0")
            if p and not SKIP.search(p) and (root / p).is_file() and not (root / p).is_symlink()]


def read(root: Path, path: str) -> str:
    return (root / path).read_text(encoding="utf-8", errors="replace")


def is_test(path: str) -> bool:
    return bool(re.search(r"(^|/)(tests?|__tests__|spec|e2e)/|[._-](test|spec)\.|(^|/)test_", path))


def survey(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    paths = tracked(root)
    code = [p for p in paths if p.endswith(CODE)]
    lines = {p: read(root, p).count("\n") + 1 for p in code}

    folders: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for path in code:
        parts = path.split("/")[:-1]
        for depth in range(min(len(parts), 2) + 1):
            entry = folders["/".join(parts[:depth]) or "."]
            entry[0] += 1
            entry[1] += lines[path]
    print(f"Commit {git(root, 'rev-parse', '--short', 'HEAD').strip()}, {len(paths)} files, "
          f"{len(code)} code files, {sum(lines.values())} lines of code")
    print("\nFolders (code files, lines), two levels:")
    for name, (count, total) in sorted(folders.items(), key=lambda kv: -kv[1][1])[:args.top]:
        print(f"  {name}: {count}, {total}")
    print("\nLanguages (files): " + ", ".join(
        f"{ext} {n}" for ext, n in Counter(Path(p).suffix for p in code).most_common(8)))
    keys = [p for p in paths if KEY_FILES.search(p)]
    print(f"\nManifests, deploy files, likely entry points ({len(keys)}):")
    for path in keys[:args.top * 2]:
        print(f"  {path}")

    commits: Counter = Counter()
    authors: dict[str, set] = defaultdict(set)
    author = ""
    for line in git(root, "log", f"--since={args.months}.months", "--no-merges", "--name-only",
                    "--format=%x01%aN").splitlines():
        if line.startswith("\x01"):
            author = line[1:]
        elif line in lines:
            commits[line] += 1
            authors[line].add(author)
    tested = {re.sub(r"^test_|[._-](test|spec)$", "", Path(p).stem) for p in code if is_test(p)}
    spots = sorted((p for p in commits if not is_test(p)), key=lambda p: -commits[p] * lines[p])
    print(f"\nHotspots, last {args.months} months (commits x lines, authors, test file):")
    for path in spots[:args.top]:
        stem = Path(path).stem
        test = ("look for a test by hand" if stem in GENERIC else
                "has a test" if stem in tested else "no test of that name")
        print(f"  {path}: {commits[path]} x {lines[path]}, {len(authors[path])} author(s), {test}")
    if not spots:
        print("  no history in this period (a shallow clone has none)")
    return 0


class Resolver:
    """Turns an import written in one file into a path inside the repo."""

    def __init__(self, root: Path, paths: list[str]) -> None:
        self.files = set(paths)
        self.folders = {"/".join(p.split("/")[:i]) for p in paths for i in range(1, p.count("/") + 1)}
        self.aliases: list[tuple[str, str, str]] = []  # (folder in scope, prefix, target)
        self.packages: dict[str, str] = {}
        self.go: list[tuple[str, str]] = []
        for path in paths:
            name, folder = posixpath.basename(path), posixpath.dirname(path)
            if name in ("tsconfig.json", "jsconfig.json", "tsconfig.base.json"):
                text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", read(root, path), flags=re.S)
                try:
                    options = json.loads(re.sub(r",(\s*[}\]])", r"\1", text)).get("compilerOptions") or {}
                except (json.JSONDecodeError, AttributeError):
                    continue
                base = posixpath.join(folder, options.get("baseUrl") or ".")
                for alias, targets in (options.get("paths") or {}).items():
                    if targets and alias != "*":
                        target = posixpath.normpath(posixpath.join(base, targets[0].rstrip("*")))
                        self.aliases.append((folder, alias.rstrip("*"), target))
            elif name == "package.json":
                try:
                    package = json.loads(read(root, path)).get("name")
                except (json.JSONDecodeError, AttributeError):
                    continue
                if isinstance(package, str) and folder:
                    self.packages[package] = folder
            elif name == "go.mod":
                match = re.search(r"^module\s+(\S+)", read(root, path), re.M)
                if match:
                    self.go.append((match[1], folder))
        self.aliases.sort(key=lambda a: (-len(a[0]), -len(a[1])))

    def exists(self, path: str) -> str | None:
        path = posixpath.normpath(path)
        stem = re.sub(r"\.(js|jsx|mjs|cjs)$", "", path)
        for name in (path, *(stem + ext for ext in JS), *(f"{path}/index{ext}" for ext in JS)):
            if name in self.files:
                return name
        return path if path in self.folders else None

    def js(self, source: str, name: str) -> str | None:
        folder = posixpath.dirname(source)
        if name.startswith("."):
            return self.exists(posixpath.join(folder, name))
        for scope, prefix, target in self.aliases:
            inside = not scope or folder == scope or folder.startswith(scope + "/")
            if inside and name.startswith(prefix):
                hit = self.exists(posixpath.join(target, name[len(prefix):]))
                if hit:
                    return hit
        for size in (2, 1):
            package = "/".join(name.split("/")[:size])
            if package in self.packages:
                return self.packages[package]
        return None

    def python(self, source: str, name: str) -> str | None:
        folder = posixpath.dirname(source)
        dots = len(name) - len(name.lstrip("."))
        tail = name.lstrip(".").replace(".", "/")
        if dots:
            for _ in range(dots - 1):
                folder = posixpath.dirname(folder)
            starts = [folder]
        else:  # absolute: any parent folder may be on the path (src/, a service root)
            starts = [folder]
            while starts[-1]:
                starts.append(posixpath.dirname(starts[-1]))
            starts += ["src", "lib"]
        for start in starts:
            path = posixpath.normpath(posixpath.join(start, tail)) if tail else start
            for hit in (f"{path}.py", f"{path}/__init__.py"):
                if hit in self.files:
                    return hit
            if tail and path in self.folders and any(f.startswith(path + "/") and f.endswith(".py") for f in self.files):
                return path
        return None

    def golang(self, name: str) -> str | None:
        for module, folder in self.go:
            if name == module or name.startswith(module + "/"):
                return posixpath.normpath(posixpath.join(folder, name[len(module):].lstrip("/")))
        return None

    def imports(self, path: str, text: str):
        """(line, target path) for each import that stays inside the repo."""
        if path.endswith(JS):
            found = [(m, self.js(path, m[1] or m[2])) for m in JS_IMPORT.finditer(text)]
        elif path.endswith(".py"):
            found = []
            for m in PY_IMPORT.finditer(text):
                if m[3]:
                    found += [(m, self.python(path, part.split()[0])) for part in m[3].split(",") if part.split()]
                    continue
                for part in re.findall(r"(\w+)(?:[ \t]+as[ \t]+\w+)?", m[2]):
                    joined = m[1] + ("" if m[1].endswith(".") else ".") + part
                    found.append((m, self.python(path, joined) or self.python(path, m[1])))
        elif path.endswith(".go"):
            found = [(m, self.golang(m[1])) for m in GO_IMPORT.finditer(text)]
        else:
            return
        for match, target in found:
            if target:
                start = match.start() + len(match[0]) - len(match[0].lstrip(" \t\r\n;}"))
                yield text.count("\n", 0, start) + 1, target


def cycles(edges: dict[str, set[str]]) -> list[list[str]]:
    """Strongly connected groups of more than one module."""
    reach = {}
    for node in edges:
        seen, queue = set(), [node]
        while queue:
            for target in edges.get(queue.pop(), ()):
                if target not in seen:
                    seen.add(target)
                    queue.append(target)
        reach[node] = seen
    groups = {tuple(sorted(b for b in edges if b in reach[a] and a in reach[b]))
              for a in edges if a in reach[a]}
    return [list(group) for group in sorted(groups)]


def graph(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    modules = sorted(((path.strip("/"), name) for name, path in args.module), key=lambda m: -len(m[0]))

    def owner(path: str) -> str | None:
        return next((name for folder, name in modules
                     if folder in ("", ".") or path == folder or path.startswith(folder + "/")), None)

    paths = tracked(root)
    for folder, name in modules:
        if folder not in ("", ".") and not any(p == folder or p.startswith(folder + "/") for p in paths):
            raise ValueError(f"module {name}: no tracked file under {folder}")
    resolver = Resolver(root, paths)
    counts: Counter = Counter()
    example: dict[tuple[str, str], str] = {}
    sizes: Counter = Counter()
    unread: Counter = Counter()
    for path in paths:
        source = owner(path)
        if source is None or not path.endswith(CODE):
            continue
        sizes[source] += 1
        if not path.endswith((*JS, ".py", ".go")):
            unread[Path(path).suffix] += 1
            continue
        if is_test(path) and not args.tests:
            continue
        for line, target in dict.fromkeys(resolver.imports(path, read(root, path))):
            goal = owner(target)
            if goal and goal != source:
                counts[source, goal] += 1
                example.setdefault((source, goal), f"{path}:{line}")
    edges: dict[str, set[str]] = {name: set() for _, name in modules}
    for source, goal in counts:
        edges[source].add(goal)
    loops = cycles(edges)
    if args.json:
        print(json.dumps({"modules": {name: {"path": folder, "files": sizes[name]} for folder, name in modules},
                          "edges": [{"from": a, "to": b, "imports": n, "example": example[a, b]}
                                    for (a, b), n in counts.most_common()],
                          "cycles": loops}, indent=2))
        return 0
    for folder, name in modules:
        print(f"{name} ({folder}, {sizes[name]} code files)")
        for (source, goal), n in counts.most_common():
            if source == name:
                print(f"  -> {goal}: {n} imports, e.g. {example[source, goal]}")
    print("Cycles: " + ("; ".join(" <-> ".join(loop) for loop in loops) or "none"))
    if unread:
        print("Imports not read in: " + ", ".join(f"{ext} ({n} files)" for ext, n in unread.most_common()))
    return 0


def module(text: str) -> tuple[str, str]:
    name, sep, path = text.partition("=")
    if not sep or not name:
        raise argparse.ArgumentTypeError("expected name=folder")
    return name, path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("survey", help="sizes, key files, hotspots")
    sub.add_argument("--root", default=".")
    sub.add_argument("--months", type=int, default=12)
    sub.add_argument("--top", type=int, default=20)
    sub.set_defaults(func=survey)
    sub = commands.add_parser("graph", help="module dependencies from imports")
    sub.add_argument("--root", default=".")
    sub.add_argument("--module", type=module, action="append", required=True, metavar="NAME=FOLDER")
    sub.add_argument("--tests", action="store_true", help="count imports made by test files too")
    sub.add_argument("--json", action="store_true")
    sub.set_defaults(func=graph)
    args = parser.parse_args()
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
