#!/usr/bin/env python3
"""Create and download a full Mealie backup; optionally make new recipes private."""

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import time
from urllib.parse import quote
import uuid
import zipfile

from foodie_paths import STATE_ROOT, private_directory
from mealie_api import MealieClient


def private_file(path, content):
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def backup(client, label="pre-import"):
    profile = client.request("GET", "/api/users/self")
    if not profile.get("admin"):
        raise RuntimeError("An administrator token is needed for a full backup")
    prefs = client.request("GET", "/api/households/preferences")
    before = {entry["name"] for entry in client.request("GET", "/api/admin/backups")["imports"]}
    recipe_count = len(client.all_recipes())
    result = client.request("POST", "/api/admin/backups", timeout=180)
    if isinstance(result, dict) and result.get("error"):
        raise RuntimeError("Mealie reported a backup creation error")
    for _ in range(60):
        entries = client.request("GET", "/api/admin/backups")["imports"]
        names = {entry["name"] for entry in entries} - before
        if len(names) == 1:
            filename = names.pop()
            break
        if len(names) > 1:
            raise RuntimeError("Multiple backups appeared; refusing to guess")
        time.sleep(1)
    else:
        raise RuntimeError("Backup did not appear within 60 seconds")
    token = client.request("GET", "/api/admin/backups/" + quote(filename, safe=""))["fileToken"]
    content = client.request("GET", "/api/utils/download?token=" + quote(token, safe=""), binary=True)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if not archive.infolist() or archive.testzip() is not None:
            raise RuntimeError("Downloaded backup failed ZIP integrity checks")
    root = STATE_ROOT / "backups"
    private_directory(root)
    now = datetime.now(timezone.utc)
    directory = root / (label + "-" + now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6])
    directory.mkdir(mode=0o700)
    try:
        target = directory / "mealie-backup.zip"
        private_file(target, content)
        manifest = {
            "backupFile": str(target),
            "sha256": hashlib.sha256(content).hexdigest(),
            "createdAt": now.isoformat(),
            "serverFilename": filename,
            "recipeCountBefore": recipe_count,
            "groupId": profile["groupId"],
            "householdId": profile["householdId"],
            "preferencesBefore": prefs,
        }
        manifest_path = directory / "backup-manifest.json"
        private_file(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode())
    except BaseException:
        shutil.rmtree(directory)
        raise
    return manifest_path


def make_private(client):
    prefs = client.request("GET", "/api/households/preferences")
    if prefs.get("recipePublic") is False:
        return
    if prefs.get("recipePublic") is not True:
        raise RuntimeError("Unrecognized household visibility preference")
    updated = dict(prefs, recipePublic=False)
    updated.pop("id", None)
    client.request("PUT", "/api/households/preferences", data=updated)
    actual = client.request("GET", "/api/households/preferences")
    if any(actual.get(key) != value for key, value in updated.items()):
        raise RuntimeError("Household preferences did not match the requested private default")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", choices=["pre-import", "post-import"], default="pre-import")
    parser.add_argument("--private-default", action="store_true")
    args = parser.parse_args()
    client = MealieClient()
    manifest = backup(client, args.label)
    print("Verified backup manifest:", manifest, flush=True)
    if args.private_default:
        make_private(client)
        print("Household default for new recipes is private; other preferences are unchanged.")


if __name__ == "__main__":
    main()
