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


MINIMUM_DOCKER_MEMORY = 4 * 1024 ** 3


def git(directory: Path, *arguments: str) -> str:
    result = subprocess.run(["git", "-C", str(directory), *arguments],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, check=False)
    if result.returncode:
        raise ValueError("Source Git check failed: " + arguments[0])
    return result.stdout.strip()


def inspect_source(root: Path = REPO_ROOT, tag: str | None = None) -> dict:
    provenance = json.loads((root / "app" / "upstream.json").read_text(encoding="utf-8"))
    source = root / provenance["source_path"]
    if Path(git(source, "rev-parse", "--show-toplevel")).resolve() != source.resolve():
        raise ValueError("Initialize the Mealie submodule before checking/building")
    commit = git(source, "rev-parse", "HEAD")
    index = git(root, "ls-files", "--stage", "--", provenance["source_path"]).split()
    if len(index) != 4 or index[0] != "160000" or index[1] != commit or index[2] != "0":
        raise ValueError("The submodule HEAD must match Foodie's indexed gitlink; review the pin before building")
    if git(source, "status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Application source has uncommitted files; build a reviewed source commit")
    git(source, "merge-base", "--is-ancestor", provenance["baseline_commit"], commit)
    if git(source, "remote", "get-url", "origin") != provenance["fork_url"]:
        raise ValueError("Application origin does not match the declared Foodie fork")
    dockerfile = source / "docker" / "Dockerfile"
    if not dockerfile.is_file() or not (source / "LICENSE").is_file():
        raise ValueError("Missing upstream production Dockerfile or license")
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
