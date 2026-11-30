#!/usr/bin/env python3
"""Check the pinned Foodie application source; build only with explicit --build.

The upstream production Dockerfile builds both frontend and backend. Do not build
on the e2-micro deployment VM. This helper never pushes images or deploys them.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from foodie_paths import REPO_ROOT
from source_contract import validate_source


MINIMUM_DOCKER_MEMORY = 4 * 1024 ** 3


def git(directory: Path, *arguments: str) -> str:
    result = subprocess.run(["git", "-C", str(directory), *arguments],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, check=False)
    if result.returncode:
        raise ValueError("Source Git check failed: " + arguments[0])
    return result.stdout.strip()


def inspect_source(root: Path = REPO_ROOT, tag: str | None = None) -> dict:
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise ValueError("Build requires the parent repository root")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Source checkout is dirty (uncommitted files); build a reviewed clean parent Git commit")
    commit = git(root, "rev-parse", "HEAD")
    entries = git(root, "ls-files", "--stage", "--", "client", "server", "upstream/mealie").splitlines()
    if any(line.startswith("160000 ") for line in entries):
        raise ValueError("Source must use ordinary client/server files, not gitlinks")
    if not all(any(line.split("\t")[-1].startswith(prefix) for line in entries)
               for prefix in ("client/", "server/src/")):
        raise ValueError("Client and server source must be tracked ordinary files")
    provenance = validate_source(root)
    source = root
    dockerfile = root / "server/docker/Dockerfile"
    image = tag or ("foodie:source-" + commit[:12])
    if not image or image.startswith("-") or any(c.isspace() for c in image):
        raise ValueError("Invalid image tag")
    return {
        "fork_url": provenance["fork_url"], "source_commit": commit,
        "baseline_tag": provenance["baseline_tag"], "baseline_commit": provenance["baseline_commit"],
        "source_path": str(source), "dockerfile": str(dockerfile),
        "image": image, "push": False, "deploy": False,
    }


def build_command(details: dict) -> list[str]:
    return ["docker", "build", "--file", details["dockerfile"], "--target", "production",
            "--build-arg", "COMMIT=" + details["source_commit"],
            "--label", "org.opencontainers.image.title=Foodie",
            "--label", "org.opencontainers.image.source=https://github.com/Noswad123/foodie",
            "--label", "org.opencontainers.image.revision=" + details["source_commit"],
            "--tag", details["image"], details["source_path"]]


def ensure_builder_capacity() -> None:
    result = subprocess.run(["docker", "info", "--format", "{{.MemTotal}}"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, check=False)
    if result.returncode:
        raise ValueError("Docker is not available on this builder")
    if int(result.stdout.strip()) < MINIMUM_DOCKER_MEMORY:
        raise ValueError("Use a workstation/CI builder with at least 4 GiB Docker memory, not the e2-micro VM")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="Validate source only (default); no Docker calls")
    modes.add_argument("--build", action="store_true", help="Explicitly build the production image locally")
    parser.add_argument("--tag", help="Local image tag; no registry push is performed")
    args = parser.parse_args(argv)
    try:
        details = inspect_source(tag=args.tag)
        if args.build:
            ensure_builder_capacity()
            result = subprocess.run(build_command(details), cwd=REPO_ROOT, check=False)
            if result.returncode:
                return result.returncode
        print(json.dumps(dict(details, built=bool(args.build)), indent=2))
        return 0
    except (ValueError, OSError, KeyError) as error:
        print("Foodie source/build check failed: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
