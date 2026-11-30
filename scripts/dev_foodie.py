#!/usr/bin/env python3
"""Docker-only Foodie UI development; local data and caches survive down."""

import argparse
import os
from pathlib import Path
import subprocess

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = REPO_ROOT / "deploy/dev/compose.json"
COMMANDS = {
    "up": ["up", "--detach"],
    "logs": ["logs", "--follow", "--tail", "100"],
    "down": ["down"],
    "check": ["config", "--quiet"],
    "test": ["run", "--rm", "--no-deps", "frontend", "test"],
    "lint": ["run", "--rm", "--no-deps", "frontend", "lint"],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args(argv)
    command = [
        "docker", "compose", "--project-name", "foodie-dev",
        "--project-directory", str(REPO_ROOT), "--env-file", os.devnull,
        "--file", str(COMPOSE_FILE),
    ]
    env = dict(os.environ, FOODIE_DEV_UID=str(os.getuid()), FOODIE_DEV_GID=str(os.getgid()))
    try:
        if args.command in {"test", "lint"}:
            # Prepare volume permissions without starting a backend or dev server.
            result = subprocess.run(
                command + ["run", "--rm", "--no-deps", "init"], cwd=REPO_ROOT, env=env,
            )
            if result.returncode:
                return result.returncode
        return subprocess.run(command + COMMANDS[args.command], cwd=REPO_ROOT, env=env).returncode
    except FileNotFoundError:
        parser.exit(1, "Docker with the Compose plugin is required.\n")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
