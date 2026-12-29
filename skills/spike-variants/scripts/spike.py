#!/usr/bin/env python3
"""Prepare, measure, and clean up the worktrees of a spike.

Stdlib-only, needs `git`. Run it from the repo.

    python3 -I spike.py setup <feature> --variants 3
    python3 -I spike.py measure <feature> --contract tests/spike \\
        --check acceptance="npm test -- tests/spike" --check suite="npm test" \\
        --check lint="npm run lint" --bench "node bench.js" --out spike.json
    python3 -I spike.py clean <feature>          # shows what would go
    python3 -I spike.py clean <feature> --yes

`setup` creates branches spike/<feature>-a, -b, ... from spike/<feature>, each in
its own worktree next to the repo. Commit the shared tests on spike/<feature>
first. `measure` runs the same commands in every worktree, one after another so
timings are comparable, on the base branch too, and prints one scorecard.
--check and --bench run through the shell: pass only the project's own commands.
The bench command prints a number; the last one on its output counts.
`clean` deletes only this spike's worktrees and local branches. It keeps a
worktree with uncommitted changes. No command pushes.

Exit codes: 0 done, 1 bad input or a failed git command.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

LOCKFILES = (
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock",
    "bun.lockb", "deno.lock", "poetry.lock", "uv.lock", "pdm.lock", "Pipfile.lock", "Cargo.lock",
    "Gemfile.lock", "composer.lock", "go.sum", "mix.lock", "pubspec.lock",
)
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


class Failed(Exception):
    """A git command or an argument was wrong."""


def git(*args: str, cwd: Path | None = None) -> str:
    proc = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    if proc.returncode:
        raise Failed(" ".join((proc.stderr or proc.stdout).split())[:300])
    return proc.stdout


def worktrees() -> dict[str, Path]:
    """Branch name -> worktree path."""
    found, path = {}, None
    for line in git("worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = Path(line[9:])
        elif line.startswith("branch refs/heads/"):
            found[line[18:]] = path
    return found


def spike_branches(feature: str) -> list[str]:
    names = git("for-each-ref", "--format=%(refname:short)", "refs/heads/spike/").split()
    return [n for n in names if re.fullmatch(rf"spike/{re.escape(feature)}-[a-z]", n)]


def tree_path(feature: str, suffix: str) -> Path:
    # The first entry is the main checkout, also when run from a worktree.
    main = Path(git("worktree", "list", "--porcelain").splitlines()[0][9:])
    return main.parent / f"{main.name}-spike-{feature}-{suffix}"


def setup(args: argparse.Namespace) -> int:
    base = f"spike/{args.feature}"
    git("rev-parse", "--verify", f"refs/heads/{base}")
    taken = spike_branches(args.feature)
    free = [c for c in "abcdefghijklmnopqrstuvwxyz" if f"{base}-{c}" not in taken]
    for letter in free[:args.variants]:
        path = tree_path(args.feature, letter)
        git("worktree", "add", "-b", f"{base}-{letter}", str(path), base)
        print(f"{letter.upper()}: {base}-{letter} in {path}")
    return 0


def shell(command: str, cwd: Path, timeout: int) -> tuple[int, float, str]:
    start = time.monotonic()
    try:
        proc = subprocess.run(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                              errors="replace")
        code, out = proc.returncode, proc.stdout
    except subprocess.TimeoutExpired:
        code, out = 124, f"timed out after {timeout}s"
    return code, round(time.monotonic() - start, 2), out


def dependencies(tree: Path, ref: str) -> set[str]:
    """Runtime and dev dependency names declared in the manifests of a commit."""
    names = set()
    for path in git("ls-tree", "-r", "--name-only", ref, cwd=tree).splitlines():
        name = path.rsplit("/", 1)[-1]
        if name not in ("package.json", "go.mod", "Cargo.toml", "pyproject.toml", "requirements.txt"):
            continue
        text = git("show", f"{ref}:{path}", cwd=tree)
        if name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            for key in ("dependencies", "devDependencies", "optionalDependencies"):
                names |= {f"{pkg}@{version}" for pkg, version in (data.get(key) or {}).items()}
        elif name == "go.mod":
            names |= {f"{m[1]}@{m[2]}" for m in re.finditer(r"^\s*(?:require\s+)?(\S+\.\S+/\S+)\s+(v\S+)", text, re.M)}
        elif name == "requirements.txt":
            names |= {ln.split("#")[0].strip() for ln in text.splitlines() if re.match(r"[A-Za-z0-9]", ln)}
        elif name == "Cargo.toml":
            for block in re.findall(r"^\[[^\]\n]*dependencies\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S):
                names |= {" ".join(ln.split()) for ln in block.splitlines() if re.match(r"[\w-]+\s*=", ln)}
        else:
            for block in re.findall(r"^\s*(?:[\w-]+\s*=\s*)?\[\s*\n(.*?)^\s*\]", text, re.M | re.S):
                names |= set(re.findall(r"^\s*[\"']([A-Za-z0-9][^\"']*)[\"']", block, re.M))
            for block in re.findall(r"^\[tool\.poetry[^\]\n]*dependencies\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S):
                names |= {" ".join(ln.split()) for ln in block.splitlines() if re.match(r"[\w-]+\s*=", ln)}
    return names


def measure_one(tree: Path, branch: str, base: str, args: argparse.Namespace) -> dict:
    row: dict = {"branch": branch, "worktree": str(tree),
                 "commit": git("rev-parse", "--short", "HEAD", cwd=tree).strip(),
                 "uncommitted": bool(git("status", "--porcelain", cwd=tree).strip())}
    if branch != base:
        leave_out = [f":(exclude,glob)**/{name}" for name in LOCKFILES]
        leave_out += [f":(exclude){path}" for path in args.contract]
        stat = git("diff", "--numstat", f"{base}...{branch}", "--", ".", *leave_out, cwd=tree)
        lines = [line.split("\t") for line in stat.splitlines()]
        row["files"] = [line[2] for line in lines]
        row["added"] = sum(int(line[0]) for line in lines if line[0] != "-")
        row["removed"] = sum(int(line[1]) for line in lines if line[1] != "-")
        row["contract_edited"] = bool(args.contract) and bool(
            git("diff", "--name-only", f"{base}...{branch}", "--", *args.contract, cwd=tree).strip())
        before = git("merge-base", base, branch, cwd=tree).strip()
        row["new_dependencies"] = sorted(dependencies(tree, branch) - dependencies(tree, before))
    row["checks"] = {}
    for name, command in args.check:
        code, seconds, out = shell(command, tree, args.timeout)
        row["checks"][name] = {"exit": code, "seconds": seconds, "tail": out.splitlines()[-15:]}
        print(f"{branch}: {name} exited {code} in {seconds}s", file=sys.stderr, flush=True)
    if args.bench:
        values, error = [], None
        for turn in range(args.runs + 1):
            code, _, out = shell(args.bench, tree, args.timeout)
            numbers = NUMBER.findall(out)
            if code or not numbers:
                error = f"exit {code}" if code else "printed no number"
                break
            if turn:  # the first run is the warm-up
                values.append(float(numbers[-1]))
        row["bench"] = {"error": error} if error else {
            "median": statistics.median(values), "min": min(values), "max": max(values)}
        print(f"{branch}: bench {row['bench']}", file=sys.stderr, flush=True)
    return row


def measure(args: argparse.Namespace) -> int:
    base = f"spike/{args.feature}"
    trees = worktrees()
    branches = [b for b in spike_branches(args.feature) if b in trees]
    if not branches:
        raise Failed(f"no worktree has a branch {base}-<letter> checked out")
    scratch = None
    if base not in trees:
        scratch = tree_path(args.feature, "base")
        git("worktree", "add", str(scratch), base)
        trees[base] = scratch
    try:
        if args.install:
            code, _, out = shell(args.install, trees[base], args.timeout)
            if code:
                raise Failed(f"install failed on {base}: " + " ".join(out.splitlines()[-3:]))
        rows = [measure_one(trees[b], b, base, args) for b in [base, *branches]]
    finally:
        if scratch:
            git("worktree", "remove", "--force", str(scratch))
    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=2), encoding="utf-8")

    checks = [name for name, _ in args.check]
    head = ["Variant", *checks, "Diff", "Files", "New deps", *(["Bench"] if args.bench else []), "Flags"]
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for row in rows:
        name = "baseline" if row["branch"] == base else row["branch"].rsplit("-", 1)[1].upper()
        cells = [name]
        for check in checks:
            result = row["checks"][check]
            cells.append(f"{'ok' if not result['exit'] else 'FAILED'} ({result['seconds']}s)")
        if name == "baseline":
            cells += ["", "", ""]
        else:
            cells += [f"+{row['added']}/-{row['removed']}", str(len(row["files"])),
                      ", ".join(row["new_dependencies"]) or "none"]
        if args.bench:
            bench = row["bench"]
            cells.append(bench.get("error") or f"{bench['median']:g} ({bench['min']:g} to {bench['max']:g})")
        cells.append(", ".join(text for text, on in (
            ("contract edited", row.get("contract_edited")), ("uncommitted changes", row["uncommitted"])) if on))
        print("| " + " | ".join(cells) + " |")
    return 0


def clean(args: argparse.Namespace) -> int:
    base = f"spike/{args.feature}"
    trees = worktrees()
    names = git("for-each-ref", "--format=%(refname:short)", f"refs/heads/{base}").split()
    main = Path(git("worktree", "list", "--porcelain").splitlines()[0][9:])
    for branch in [*spike_branches(args.feature), *(n for n in names if n == base)]:
        tree = trees.get(branch)
        if tree == main:
            print(f"kept {branch}: checked out in the main checkout")
            continue
        if tree and git("status", "--porcelain", cwd=tree).strip():
            print(f"kept {branch}: uncommitted changes in {tree}")
            continue
        commit = git("rev-parse", "--short", branch).strip()
        if args.yes:
            if tree:
                git("worktree", "remove", str(tree))
            git("branch", "-D", branch)
        print(f"{'removed' if args.yes else 'would remove'} {branch} (was {commit})"
              + (f" and {tree}" if tree else ""))
    if args.yes:
        git("worktree", "prune")
    return 0


def check_pair(text: str) -> tuple[str, str]:
    name, sep, command = text.partition("=")
    if not sep or not command.strip() or not re.fullmatch(r"[\w-]+", name):
        raise argparse.ArgumentTypeError('expected name="command"')
    return name, command


def slug(text: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", text):
        raise argparse.ArgumentTypeError("expected lowercase words joined by hyphens")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("setup", help="create one branch and worktree per variant")
    sub.add_argument("feature", type=slug)
    sub.add_argument("--variants", type=int, choices=range(1, 6), default=3, metavar="N")
    sub.set_defaults(func=setup)
    sub = commands.add_parser("measure", help="run the same checks everywhere, print a scorecard")
    sub.add_argument("feature", type=slug)
    sub.add_argument("--check", type=check_pair, action="append", default=[], metavar='NAME="CMD"')
    sub.add_argument("--contract", action="append", default=[], metavar="PATH",
                     help="shared tests: left out of the diff size, edits are flagged (repeatable)")
    sub.add_argument("--install", metavar="CMD", help="run once in the baseline worktree first")
    sub.add_argument("--bench", metavar="CMD")
    sub.add_argument("--runs", type=int, default=5, help="bench runs after the warm-up (default 5)")
    sub.add_argument("--timeout", type=int, default=1200, help="seconds per command (default 1200)")
    sub.add_argument("--out", metavar="FILE", help="also write the raw results as JSON")
    sub.set_defaults(func=measure)
    sub = commands.add_parser("clean", help="remove the spike's worktrees and local branches")
    sub.add_argument("feature", type=slug)
    sub.add_argument("--yes", action="store_true", help="really remove them")
    sub.set_defaults(func=clean)
    args = parser.parse_args()
    try:
        return args.func(args)
    except Failed as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
