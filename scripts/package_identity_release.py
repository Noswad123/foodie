#!/usr/bin/env python3
"""Attach reviewed rollout tools and make a private, registry-free VM handoff."""

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile

from build_identity_release import write_manifest
from foodie_paths import REPO_ROOT


def verify_existing_inventory(release, manifest):
    expected = manifest.get("files", {})
    actual = {path.relative_to(release).as_posix() for path in release.rglob("*") if path.is_file()}
    if actual != set(expected) | {"manifest.json", "SHA256SUMS"}:
        raise ValueError("Release contains missing or unreviewed files")
    for name, info in expected.items():
        path = release / name
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != info["bytes"]
                or hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]):
            raise ValueError("Built payload changed before packaging")


def archive_entry(path, release, archive):
    info = archive.gettarinfo(str(path), arcname=path.relative_to(release).as_posix())
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    public_payload = path.relative_to(release).parts[0] in {"frontend", "backend", "branding"}
    info.mode = (0o755 if path.is_dir() else 0o644) if public_payload else 0o600
    # Static FileResponse validators use size and mtime. Preserve build times so
    # changed same-length service workers/assets do not reuse an old HTTP ETag.
    info.mtime = int(path.stat().st_mtime)
    return info


def package(release):
    release = Path(release).resolve()
    manifest = json.loads((release / "manifest.json").read_text())
    if not manifest.get("frontend_build") or manifest.get("failure"):
        raise ValueError("Only a successful frontend/image release can be packaged")
    verify_existing_inventory(release, manifest)
    for name in ("rollout.py", "audit.py"):
        content = (REPO_ROOT / "deploy" / "identity" / name).read_bytes()
        target = release / name
        target.write_bytes(content)
        target.chmod(0o600)
    write_manifest(release, manifest)
    spec = importlib.util.spec_from_file_location("foodie_rollout_packaging", release / "rollout.py")
    rollout = importlib.util.module_from_spec(spec)
    # The release is inventoried already. Importing normally would add a .pyc
    # inside it and invalidate that inventory on ordinary (non -B) invocations.
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(rollout)
    finally:
        sys.dont_write_bytecode = previous
    manifest, _ = rollout.validate_release(release)
    destination = release.parent / ("foodie-" + manifest["release_id"] + ".tar.gz")
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode="w") as archive:
                    for path in sorted(release.rglob("*")):
                        info = archive_entry(path, release, archive)
                        if path.is_dir():
                            archive.addfile(info)
                        else:
                            with path.open("rb") as stream:
                                archive.addfile(info, stream)
            raw.flush()
            os.fsync(raw.fileno())
    except BaseException:
        destination.unlink()
        raise
    with destination.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    result = {"archive": str(destination), "sha256": checksum,
              "bytes": destination.stat().st_size,
              "release_id": manifest["release_id"], "image": manifest["image_tag"]}
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    package(parser.parse_args().release)
