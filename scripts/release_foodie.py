#!/usr/bin/env python3
"""Build/package UI releases, or deploy a verified handoff through gcloud/IAP.

Deploy defaults to upload + read-only VM preflight. Production changes require
both --apply and --confirm-off-vm-backup. --ci-safe-output keeps private rollout
output/journals off shared CI logs. This file alone can run on the SDK
workstation: build modules are imported only for build/package commands.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import uuid

PROJECT = "jamallin"
ZONE = "us-east1-b"
INSTANCE = "foodie"
LIMIT = 250 * 1024**2

# Executed as the SDK user's SSH account, not root. Only the checked, packaged
# rollout runs under sudo. No Compose model, credentials or database is downloaded.
REMOTE = r'''
import hashlib, json, os, pathlib, shutil, subprocess, tarfile, tempfile
p = json.loads(PARAMETERS)
home = pathlib.Path.home()
upload = home / p["upload"]
if upload.is_symlink() or not upload.is_file() or upload.stat().st_size > 250 * 1024**2:
    raise SystemExit("Invalid upload")
upload.chmod(0o600)
with upload.open("rb") as stream:
    actual = hashlib.file_digest(stream, "sha256").hexdigest()
if actual != p["sha256"]:
    raise SystemExit("Uploaded handoff checksum mismatch; no rollout started")
parent = home / ".foodie-releases"
if parent.is_symlink() or parent.resolve() != parent.absolute():
    raise SystemExit("Release parent must not contain symlinks")
parent.mkdir(mode=0o700, exist_ok=True)
if parent.stat().st_mode & 0o077:
    raise SystemExit("Release parent must be private (0700)")
release = pathlib.Path(tempfile.mkdtemp(prefix=p["release_id"] + "-", dir=parent))
print("Private release: " + str(release), flush=True)
try:
    total, count, seen = 0, 0, set()
    with tarfile.open(upload, "r:gz") as archive:
        for member in archive:
            name = pathlib.PurePosixPath(member.name)
            count += 1
            if (count > 50000 or name.is_absolute() or ".." in name.parts
                    or name.as_posix() != member.name or "\\" in member.name
                    or not member.name or member.name in seen
                    or not (member.isdir() or member.isfile())):
                raise ValueError("Unsafe archive member")
            seen.add(member.name)
            total += member.size
            if total > 250 * 1024**2:
                raise ValueError("Expanded handoff exceeds limit")
            target = release.joinpath(*name.parts)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if member.isdir():
                target.mkdir(mode=0o700, exist_ok=True)
            else:
                with archive.extractfile(member) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o600)
                # Preserve static HTTP cache validators from the build.
                os.utime(target, (member.mtime, member.mtime))
    manifest = json.loads((release / "manifest.json").read_text())
    if manifest["release_id"] != p["release_id"]:
        raise ValueError("Manifest release ID differs from handoff name")
except BaseException:
    shutil.rmtree(release)
    raise
upload.unlink()
command = ["sudo", "/usr/bin/python3", str(release / "rollout.py"), "--release-dir", str(release)]
# Historical packaged rollout scripts may print private audits. Suppress at the
# subprocess boundary, not by trying to redact known strings in their output.
private_output = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if p.get("ci_safe_output") else {}
subprocess.run(command + ["--check"], check=True, **private_output)
print("Preflight passed.", flush=True)
if not p["apply"]:
    print("Preflight only. Production was not changed. Private extracted payload retained for apply.")
else:
    unit = p["unit"]
    print("Rollout service: " + unit, flush=True)
    print("If SSH disconnects, inspect this unit's journal before trying another deployment.", flush=True)
    try:
        subprocess.run(["sudo", "systemd-run", "--unit=" + unit, "--wait",
                        "--property=Type=exec", "--property=After=docker.service",
                        "--property=Requires=docker.service", "--property=TimeoutStopSec=600",
                        *command[1:], "--apply", "--confirm-off-vm-backup"], check=True, **private_output)
    finally:
        if p.get("ci_safe_output"):
            print("Private rollout output retained on VM. Inspect the reported service journal before retrying.", flush=True)
        else:
            subprocess.run(["sudo", "journalctl", "--unit=" + unit, "--no-pager", "--lines=80"], check=True)
'''


def gcloud(*args):
    return ["gcloud", "compute", *args, "--project=" + PROJECT,
            "--zone=" + ZONE, "--tunnel-through-iap"]


def verify_archive(archive, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected SHA-256 must be 64 lowercase hexadecimal characters")
    if archive.is_symlink() or not archive.is_file() or archive.stat().st_size > LIMIT:
        raise ValueError("Handoff must be a regular file of at most 250 MiB")
    match = re.fullmatch(r"foodie-(identity-[0-9a-f]{20})\.tar\.gz", archive.name)
    if not match:
        raise ValueError("Use the packager's foodie-identity-<revision>.tar.gz filename")
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Local handoff SHA-256 mismatch; nothing uploaded")
    return match[1]


def deploy(archive, expected, apply=False, confirmed=False, ci_safe_output=False):
    if apply != confirmed:
        raise ValueError("Production apply requires both --apply and --confirm-off-vm-backup")
    release_id = verify_archive(archive, expected)
    if shutil.which("gcloud") is None:
        raise ValueError("Run deploy on a workstation with an installed, authenticated gcloud SDK")
    token = uuid.uuid4().hex
    upload = "foodie-upload-" + token + ".tar.gz"
    unit = "foodie-identity-" + token
    parameters = {"upload": upload, "sha256": expected, "release_id": release_id,
                  "apply": apply, "unit": unit, "ci_safe_output": ci_safe_output}
    script = REMOTE.replace("PARAMETERS", repr(json.dumps(parameters)))
    remote_command = "umask 077; exec /usr/bin/python3 -c " + shlex.quote(script)
    print("Target: jamallin / us-east1-b / foodie; release: " + release_id, flush=True)
    if apply:
        print("Pause recipe edits. Planned rollout service: " + unit, flush=True)
    subprocess.run(gcloud("scp", str(archive.absolute()), INSTANCE + ":" + upload), check=True)
    subprocess.run(gcloud("ssh", INSTANCE, "--command", remote_command), check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="Build/test frontend and package a new immutable handoff (Docker workstation)")
    package_parser = commands.add_parser("package", help="Package an existing successful build")
    package_parser.add_argument("release", type=Path)
    deploy_parser = commands.add_parser("deploy", help="Upload and preflight; production apply is opt-in")
    deploy_parser.add_argument("--archive", type=Path, required=True)
    deploy_parser.add_argument("--sha256", required=True, help="Trusted hash printed by packaging")
    deploy_parser.add_argument("--apply", action="store_true")
    deploy_parser.add_argument("--confirm-off-vm-backup", action="store_true")
    deploy_parser.add_argument("--ci-safe-output", action="store_true",
                              help="Suppress remote preflight/rollout output and do not print private journals")
    status_parser = commands.add_parser("status", help="Read a previously reported rollout service journal")
    status_parser.add_argument("--unit", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command in {"build", "package"}:
            from package_identity_release import package
            if args.command == "build":
                from build_identity_release import build
                release = build()
            else:
                release = args.release
            package(release)
        elif args.command == "deploy":
            deploy(args.archive, args.sha256, args.apply, args.confirm_off_vm_backup, args.ci_safe_output)
        else:
            if not re.fullmatch(r"foodie-identity-[0-9a-f]{32}", args.unit):
                raise ValueError("Use the exact rollout service name printed by deploy")
            subprocess.run(gcloud("ssh", INSTANCE, "--command",
                                  "sudo journalctl --unit=" + shlex.quote(args.unit) + " --no-pager --lines=80"), check=True)
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        # CalledProcessError can include the remote script; report the exit code
        # without dumping the command or implying that the service was stopped.
        detail = ("Command exited " + str(error.returncode) + "; inspect rollout status before retrying"
                  if isinstance(error, subprocess.CalledProcessError) else str(error))
        print("Release workflow failed: " + detail, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. A started VM rollout may still be running; inspect its journal before retrying.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
