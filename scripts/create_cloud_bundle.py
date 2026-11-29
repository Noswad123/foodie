#!/usr/bin/env python3
"""Make a fresh backup and a private, allowlisted Cloud Shell handoff archive."""

from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import uuid

from backup_mealie import backup
from foodie_paths import REPO_ROOT, STATE_ROOT, private_directory
from mealie_api import MealieClient


CONFIGS = ("compose.yaml", "Caddyfile", "setup-vm.sh")


def package(backup_manifest, destination, root=REPO_ROOT / "deploy" / "gcloud"):
    """Only package the three deployment files, backup, and generated metadata."""
    metadata = json.loads(Path(backup_manifest).read_text(encoding="utf-8"))
    archive = Path(metadata["backupFile"])
    content = archive.read_bytes()
    if hashlib.sha256(content).hexdigest() != metadata["sha256"]:
        raise ValueError("Backup checksum mismatch")
    members = {name: (root / name).read_bytes() for name in CONFIGS}
    members["mealie-backup.zip"] = content
    manifest = {
        "project": "jamallin", "vm": "foodie", "zone": "us-east1-b",
        "public_ip": "34.75.106.75", "hostname": "foodie.jamal-dawson.com",
        "created_at": datetime.now(timezone.utc).isoformat(), "source_version": "v3.31.0",
        "recipe_count": metadata["recipeCountBefore"],
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in members.items()},
        "contains_account_data": True, "restore_performed": False,
    }
    members["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    members["SHA256SUMS"] = "".join(
        hashlib.sha256(data).hexdigest() + "  " + name + "\n"
        for name, data in members.items()).encode()
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            with tarfile.open(fileobj=stream, mode="w:gz") as output:
                for name, data in members.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = 0o700 if name == "setup-vm.sh" else 0o600
                    info.mtime = 0
                    output.addfile(info, io.BytesIO(data))
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        Path(destination).unlink()
        raise
    return manifest


def main():
    client = MealieClient()
    if client.request("GET", "/api/app/about").get("version") != "v3.31.0":
        raise ValueError("Source Mealie version differs from the pinned cloud image; review before packaging")
    manifest = backup(client, "pre-cloud")
    root = STATE_ROOT / "exports"
    private_directory(root)
    destination = root / ("foodie-cloud-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                          + "-" + uuid.uuid4().hex[:6] + ".tar.gz")
    data = package(manifest, destination)
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    print("Private deployment bundle:", destination)
    print("SHA256:", digest)
    print("Recipes in fresh source backup:", data["recipe_count"])
    print("Treat this file as sensitive account data. No API-token files are included.")


if __name__ == "__main__":
    main()
