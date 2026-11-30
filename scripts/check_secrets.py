#!/usr/bin/env python3
"""Limited, offline pattern scanner, not the full GitHub secret detection engine.

Reports rule, path and line/count only, never matching bytes or exception text.
Revision scans use local Git objects only. No credential activity is checked.
"""
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys

MAX_BYTES = 32 * 1024 * 1024
RULES = {
    "aws-access-key": re.compile(rb"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])"),
    "aws-secret-field": re.compile(
        rb"(?i)(?:aws[_-]?)?secret[_-]?(?:access[_-]?)?key[\\\"'\s]*[:=][\\\"'\s]*[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])"),
    "github-token": re.compile(rb"(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})(?![A-Za-z0-9_])"),
}


def findings(data):
    if len(data) > MAX_BYTES:
        raise ValueError("oversize")
    return [(rule, data.count(b"\n", 0, match.start()) + 1)
            for rule, pattern in RULES.items() for match in pattern.finditer(data)]


def recipe_nodes(data):
    """Extract only Recipe nodes; audit serialized output before returning it."""
    if len(data) > MAX_BYTES:
        raise ValueError("oversize")

    class Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.active = False
            self.chunks = []
            self.documents = []

        def handle_starttag(self, tag, attrs):
            if tag == "script":
                self.active = dict(attrs).get("type", "").lower() == "application/ld+json"
                self.chunks = []

        def handle_data(self, text):
            if self.active:
                self.chunks.append(text)

        def handle_endtag(self, tag):
            if tag == "script" and self.active:
                self.documents.append(json.loads("".join(self.chunks)))
                self.active = False

    parser = Parser()
    parser.feed(data.decode("utf-8"))
    nodes = []

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            types = value.get("@type", [])
            if types == "Recipe" or isinstance(types, list) and "Recipe" in types:
                nodes.append(value)
            else:
                for item in value.values():
                    visit(item)

    for document in parser.documents:
        visit(document)
    if not nodes or findings(json.dumps(nodes, ensure_ascii=True).encode()):
        raise ValueError("unsafe or missing recipe")
    return nodes


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"})


def scan(root, revision=None):
    count = 0
    failures = 0
    deleted = set()
    deleted_skipped = 0
    if revision:
        tree = git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{tree}").decode().strip()
        entries = []
        for entry in git(root, "ls-tree", "-r", "-z", tree).split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            mode, kind, oid = metadata.split()
            if kind != b"blob":
                raise ValueError("non-blob tree entry")
            entries.append((os.fsdecode(name), oid.decode()))
    else:
        names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
        deleted = {os.fsdecode(name) for name in git(root, "ls-files", "-z", "--deleted").split(b"\0") if name}
        entries = [(os.fsdecode(name), None) for name in sorted(set(names)) if name]
    for name, oid in entries:
        count += 1
        try:
            if oid:
                if int(git(root, "cat-file", "-s", oid)) > MAX_BYTES:
                    raise ValueError("oversize")
                data = git(root, "cat-file", "blob", oid)
            else:
                path = root / name
                if any(parent.is_symlink() for parent in path.parents):
                    raise ValueError("symlink")
                # The working tree may intentionally remove tracked files. Only
                # skip paths Git also reports deleted, never unreadable/existing
                # inputs or files absent from an actual revision tree.
                if name in deleted and not path.exists() and not path.is_symlink():
                    count -= 1
                    deleted_skipped += 1
                    continue
                if path.is_symlink():
                    data = os.fsencode(os.readlink(path))
                else:
                    with path.open("rb") as stream:
                        data = stream.read(MAX_BYTES + 1)
            hits = findings(data)
            for (rule, line), total in sorted(Counter(hits).items()):
                print(f"{rule} path={json.dumps(name, ensure_ascii=True)} line={line} count={total}")
            failures += len(hits)
        except (OSError, ValueError, subprocess.SubprocessError):
            print(f"unscannable path={json.dumps(name, ensure_ascii=True)} count=1")
            failures += 1
    if deleted_skipped:
        print(f"deleted_paths={deleted_skipped}")
    print(f"files={count} findings={failures}")
    return bool(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("command", nargs="?", choices=["extract-jsonld"])
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        if args.command:
            if args.revision or args.path is None:
                raise ValueError("invalid extraction arguments")
            with args.path.open("rb") as stream:
                nodes = recipe_nodes(stream.read(MAX_BYTES + 1))
            print(json.dumps(nodes, indent=2, ensure_ascii=True))
            return 0
        if args.path is not None:
            raise ValueError("unexpected path")
        return int(scan(args.root.resolve(), args.revision))
    except (OSError, ValueError, subprocess.SubprocessError, UnicodeError):
        print("scan-or-extraction-error count=1", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
