"""Keep checked-in deployment sources separate from private runtime state."""

import os
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
STATE_ROOT = Path(os.environ.get("FOODIE_STATE_DIR", str(Path.home() / ".local/share/foodie/state"))).expanduser()
if not STATE_ROOT.is_absolute():
    raise ValueError("FOODIE_STATE_DIR must be an absolute path")
if STATE_ROOT.resolve().is_relative_to(REPO_ROOT):
    raise ValueError("FOODIE_STATE_DIR must stay outside the source checkout")


def private_directory(path):
    """Create missing ancestors privately too; Path.mkdir's mode only covers the leaf."""
    path = Path(path)
    if path.is_symlink() or path.resolve().is_relative_to(REPO_ROOT):
        raise ValueError("Private output directories must not be symlinks or resolve inside the checkout")
    previous = os.umask(0o077)
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    finally:
        os.umask(previous)
