#!/usr/bin/env python3
"""VM-only, stdlib identity rollout. Default is read-only preflight, not apply."""
import argparse
import copy
import datetime
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import urllib.request
import uuid

BASE_IMAGE = "ghcr.io/mealie-recipes/mealie:v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f"
BASE_COMMIT = "c87f20d1293b6e7732afe1b25d07ed79152b75a8"
ENV = {"BRANDING_NAME": "Foodie", "BRANDING_LOGO_PATH": "/app/branding/foodie-icon.svg",
       "THEME_LIGHT_PRIMARY": "#142C38", "THEME_LIGHT_ACCENT": "#6ED8C3",
       "THEME_LIGHT_SECONDARY": "#F4C66A", "THEME_DARK_PRIMARY": "#6ED8C3",
       "THEME_DARK_ACCENT": "#6ED8C3", "THEME_DARK_SECONDARY": "#F4C66A"}
ROOT = Path("/opt/foodie")
COMPOSE = ROOT / "compose.yaml"
VOLUME = "foodie-cloud_mealie-data"
LIMIT = 250 * 1024**2
RESERVE_BYTES = 256 * 1024**2
RECOVERY_FLOOR = 1024**3


class RolloutError(ValueError):
    """An operator-safe error, containing no captured private output."""


def require(condition, message):
    if not condition:
        raise RolloutError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_path(name):
    path = PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and path.as_posix() == name and "\\" not in name


def dockerfile_check(text):
    logical = text.replace("\\\n", " ").splitlines()
    copies, env, args, sources = [], {}, [], []
    for line in logical:
        require(not re.match(r"\s*#\s*(syntax|escape|check)\s*=", line, re.I), "Dockerfile parser directives forbidden")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        words = shlex.split(line)
        directive, values = words[0].upper(), words[1:]
        require(directive in {"FROM", "ARG", "ENV", "LABEL", "COPY"}, "Dockerfile instruction forbidden")
        if directive == "FROM":
            sources.append(values)
        elif directive == "COPY":
            copies.append(values)
        elif directive == "ENV":
            for value in values:
                key, sep, content = value.partition("=")
                require(sep and key not in env, "Invalid Dockerfile environment")
                env[key] = content
        elif directive == "ARG":
            args.extend(values)
    prefix = "/opt/mealie/lib/python3.14/site-packages/mealie/"
    require(sources == [[BASE_IMAGE]], "Dockerfile base must be pinned, single-stage")
    require(copies == [["frontend/", prefix + "frontend/"],
                       ["backend/manifest.py", prefix + "routes/spa/manifest.py"],
                       ["branding/", "/app/branding/"]], "Dockerfile COPY targets forbidden")
    require(env == ENV and args == ["RELEASE_ID", "SOURCE_SHA256", "BASE_COMMIT"], "Dockerfile branding/build arguments differ")


def validate_release(root):
    require(not root.is_symlink() and root.is_dir(), "Release must be an extracted directory")
    require(root.stat().st_mode & 0o077 == 0 and root.resolve() == root.absolute(), "Release must be private, without symlink ancestors")
    actual, total = set(), 0
    for path in root.rglob("*"):
        require(not path.is_symlink(), "Release symlink forbidden")
        if path.is_dir():
            continue
        require(path.is_file() and stat.S_ISREG(path.stat().st_mode), "Release special file forbidden")
        total += path.stat().st_size
        require(total <= LIMIT, "Release exceeds 250 MiB bound")
        actual.add(path.relative_to(root).as_posix())
    require("manifest.json" in actual, "Missing manifest")
    manifest = json.loads((root / "manifest.json").read_text())
    rid = manifest.get("release_id", "")
    require(re.fullmatch(r"identity-[0-9a-f]{20}", rid), "Invalid release ID")
    require(manifest.get("image_tag") == "foodie:" + rid and manifest.get("base_image") == BASE_IMAGE
            and manifest.get("base_commit") == BASE_COMMIT and manifest.get("backend_version") == "v3.31.0"
            and manifest.get("platform") == "linux/amd64", "Unexpected release baseline")
    for key in ("source_sha256", "snapshot_sha256"):
        require(re.fullmatch(r"[0-9a-f]{64}", manifest.get(key, "")), "Invalid source digest")
    tests = manifest.get("frontend_tests", {})
    typecheck = tests.get("typecheck", {})
    inherited = typecheck.get("baseline_inherited") is True
    if inherited:
        baseline, modified, new = (typecheck.get(key) for key in ("baseline_errors", "modified_errors", "new_errors"))
        documentation = typecheck.get("documentation")
        require(isinstance(documentation, str) and documentation.strip()
                and all(type(value) is int and value >= 0 for value in (baseline, modified, new))
                and new == 0 and modified <= baseline, "Inherited typecheck evidence incomplete or regressed")
    require(manifest.get("frontend_build") is True and tests.get("vitest", {}).get("passed") is True
            and (typecheck.get("passed") is True or inherited), "Frontend evidence incomplete")
    files = manifest.get("files", {})
    require(isinstance(files, dict) and set(files) == actual - {"manifest.json", "SHA256SUMS"}, "Inventory mismatch")
    for name, item in files.items():
        require(safe_path(name), "Unsafe inventory path")
        path = root / name
        require(path.stat().st_size == item["bytes"] and sha(path) == item["sha256"], "Payload checksum mismatch")
    required = {"Dockerfile", "backend/manifest.py", "frontend/foodie-source.tar.gz", "rollout.py", "audit.py"}
    required.update("branding/" + n for n in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg"))
    required.update("frontend/icons/" + n for n in ("android-chrome-192x192.png", "android-chrome-512x512.png",
                    "android-chrome-maskable-192x192.png", "android-chrome-maskable-512x512.png"))
    require(required <= files.keys(), "Required release payload absent")
    require(files["frontend/foodie-source.tar.gz"]["sha256"] == manifest["source_sha256"], "Source archive digest differs")
    dockerfile_check((root / "Dockerfile").read_text())
    return manifest, total


def prepare_build_context(release):
    require(not release.is_symlink() and release.is_dir() and release.resolve() == release.absolute()
            and release.stat().st_mode & 0o077 == 0, "Build context root must remain private without symlink ancestors")
    payload = []
    for name in ("frontend", "backend", "branding"):
        tree = release / name
        require(stat.S_ISDIR(tree.lstat().st_mode), "Build payload directory missing or symlinked")
        for path in [tree, *sorted(tree.rglob("*"))]:
            info = path.lstat()
            directory = stat.S_ISDIR(info.st_mode)
            require(directory or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                    "Build payload symlink, hardlink or special file forbidden")
            payload.append((path, 0o755 if directory else 0o644, info))
    # Validate every tree before changing modes. Descriptor checks reject a
    # replaced leaf rather than following a symlink or chmodding a linked file.
    for path, mode, original in payload:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(path, flags | (os.O_DIRECTORY if stat.S_ISDIR(original.st_mode) else 0))
        try:
            current = os.fstat(fd)
            require((current.st_dev, current.st_ino, current.st_mode, current.st_nlink)
                    == (original.st_dev, original.st_ino, original.st_mode, original.st_nlink), "Build payload changed during preparation")
            if stat.S_IMODE(current.st_mode) != mode:
                os.fchmod(fd, mode)
        finally:
            os.close(fd)


def run(command, *, data=None, absent_ok=False, audit_error=False):
    # Never echo commands, captured environment, SQL, or Docker error output.
    result = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
    if result.returncode and audit_error and len(result.stdout) <= 4096:
        try:
            failure = json.loads(result.stdout)
            kind = failure.get("exception_type", "")
            code = failure.get("sqlite_errorname", "")
            if "error" in failure and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", kind):
                detail = kind + ("/" + code if re.fullmatch(r"SQLITE_[A-Z_]+", code) else "")
                site = failure.get("exception_site", "")
                if isinstance(site, str) and re.fullmatch(r"[A-Za-z0-9_.<>-]+:[0-9]+", site):
                    detail += " at " + site
                cause = failure.get("cause_type", "")
                if isinstance(cause, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", cause):
                    detail += " caused by " + cause
                if type(failure.get("errno")) is int:
                    detail += " errno=" + str(failure["errno"])
                raise RolloutError("Container audit failed: " + detail)
        except (ValueError, AttributeError, TypeError) as error:
            if isinstance(error, RolloutError):
                raise
    require(result.returncode == 0 or (absent_ok and b"No such container" in result.stderr), "Operation failed: " + " ".join(command[:3]))
    return result.stdout


def compose(*args):
    return ["docker", "compose", "-p", "foodie-cloud", "-f", str(COMPOSE), "--profile", "public", *args]


def inspect(kind, ref):
    return json.loads(run(["docker", kind, "inspect", ref]))[0]


def metadata_check():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for key, expected in {"project/project-id": "jamallin", "instance/name": "foodie",
                          "instance/zone": "us-east1-b", "instance/machine-type": "e2-micro"}.items():
        request = urllib.request.Request("http://169.254.169.254/computeMetadata/v1/" + key,
                                         headers={"Metadata-Flavor": "Google"})
        with opener.open(request, timeout=3) as response:
            value = response.read(1024).decode().strip().split("/")[-1]
            require(response.headers.get("Metadata-Flavor") == "Google" and value == expected, "Wrong VM metadata")


def model_check(model, container):
    require(model.get("name") == "foodie-cloud", "Wrong Compose project")
    service = model["services"]["mealie"]
    env = service.get("environment", {})
    require(env.get("DB_ENGINE") == "sqlite" and str(env.get("ALLOW_SIGNUP")).lower() == "false"
            and env.get("BASE_URL") == "https://foodie.jamal-dawson.com", "Unknown database/domain/signup model")
    volumes = service.get("volumes", [])
    require(len(volumes) == 1 and volumes[0].get("type") == "volume"
            and volumes[0].get("target") == "/app/data" and not volumes[0].get("read_only")
            and model["volumes"][volumes[0]["source"]].get("name") == VOLUME, "Unexpected Compose data mount")
    labels = container["Config"].get("Labels", {})
    require(labels.get("com.docker.compose.project") == "foodie-cloud"
            and labels.get("com.docker.compose.service") == "mealie", "Wrong running project/service")
    mounts = container.get("Mounts", [])
    require(len(mounts) == 1 and mounts[0].get("Type") == "volume" and mounts[0].get("Name") == VOLUME
            and mounts[0].get("Destination") == "/app/data" and mounts[0].get("RW") is True, "Unexpected running mounts")
    actual_env = dict(v.split("=", 1) for v in container["Config"].get("Env", []) if "=" in v)
    require(all(actual_env.get(k) == str(env[k]) for k in ("DB_ENGINE", "BASE_URL", "ALLOW_SIGNUP")), "Running environment differs")
    require(container["State"].get("Running") and container["State"].get("Health", {}).get("Status") == "healthy", "Current app not healthy")
    for key, expected in (("mem_limit", 768 * 1024**2), ("memswap_limit", 1536 * 1024**2)):
        value = service.get(key)
        require(type(value) is int or (type(value) is str and re.fullmatch(r"0|[1-9][0-9]*", value)), "Unknown resource model")
        require(int(value) == expected, "Unknown resource model")
    require(float(service.get("cpus", 0)) == 1, "Unknown resource model")
    ports = service.get("ports", [])
    require(len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1"
            and str(ports[0].get("published")) == "9925" and ports[0].get("target") == 9000, "Unknown app port")
    require(any(n.get("ipv4_address") == "172.30.50.2" for n in service.get("networks", {}).values()), "Unknown app network")
    host = container.get("HostConfig", {})
    require(host.get("Memory") == 768 * 1024**2 and host.get("MemorySwap") == 1536 * 1024**2
            and host.get("NanoCpus") == 10**9, "Running resource limits differ")
    require(host.get("PortBindings") == {"9000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "9925"}]}, "Running port differs")
    networks = container.get("NetworkSettings", {}).get("Networks", {})
    require(len(networks) == 1 and next(iter(networks.values())).get("IPAddress") == "172.30.50.2", "Running network differs")


def planned_model(model, image):
    result = copy.deepcopy(model)
    service = result["services"]["mealie"]
    service["image"] = image
    service["environment"].update(ENV)
    return result


def image_check(image, base):
    layers = base["RootFS"]["Layers"]
    require(layers and image["RootFS"]["Layers"][:len(layers)] == layers, "Image is not based on pinned backend")
    for key in ("Entrypoint", "Cmd", "Healthcheck", "Volumes", "User", "WorkingDir"):
        require(image["Config"].get(key) == base["Config"].get(key), "Image runtime contract changed")
    require(image.get("Architecture") == "amd64" and image.get("Os") == "linux", "Wrong image platform")
    volumes = {PurePosixPath(path).as_posix() for path in (base["Config"].get("Volumes") or {})}
    require(volumes <= {"/app/data"}, "Unexpected anonymous base volumes")


def private_write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def backup_budget(backup):
    name = "foodie-size-" + uuid.uuid4().hex
    try:
        output = run(["docker", "run", "--name", name, "--rm", "--pull=never", "--network=none", "--read-only",
                      "--user=0", "--entrypoint", "du", "--mount",
                      "type=volume,source=" + VOLUME + ",target=/app/data,readonly", BASE_IMAGE,
                      "--apparent-size", "--block-size=1", "-s", "/app/data"])
    finally:
        run(["docker", "rm", "--force", name], absent_ok=True)
    match = re.fullmatch(rb"([0-9]+)\s+/app/data/?\n?", output) if len(output) <= 128 else None
    require(match is not None, "Invalid read-only data size estimate")
    apparent = int(match[1])
    # Allow growth, gzip expansion and tar headers; cap archive output at this
    # budget too, since live metadata can change before the app stops.
    estimate = max(2 * apparent + 64 * 1024**2, 512 * 1024**2)
    require(shutil.disk_usage(backup).free >= estimate + RECOVERY_FLOOR + RESERVE_BYTES,
            "Post-build disk space insufficient for cold backup and recovery reserve")
    private_write(backup / "storage-budget.json", json.dumps({"apparent_bytes": apparent, "archive_limit_bytes": estimate,
                  "recovery_floor_bytes": RECOVERY_FLOOR, "reserve_bytes": RESERVE_BYTES}, sort_keys=True).encode())
    return estimate


def allocate_reserve(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            try:
                if not hasattr(os, "posix_fallocate"):
                    raise OSError(errno.ENOSYS, "fallocate unavailable")
                os.posix_fallocate(stream.fileno(), 0, RESERVE_BYTES)
            except OSError as error:
                if error.errno not in {errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL}:
                    raise
                remaining = RESERVE_BYTES
                chunk = bytes(min(1024**2, remaining))
                while remaining:
                    written = stream.write(chunk[:remaining])
                    require(written > 0, "Recovery reserve allocation stalled")
                    remaining -= written
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink()
        raise


def new_backup(parent, release):
    parent.mkdir(mode=0o700, exist_ok=True)
    require(not parent.is_symlink() and parent.stat().st_uid == os.geteuid()
            and parent.stat().st_mode & 0o077 == 0, "Backup parent must be private and owned")
    path = parent / ("pre-" + release + "-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex)
    path.mkdir(mode=0o700)
    return path


def atomic_config(data):
    staged = ROOT / (".identity-compose-" + uuid.uuid4().hex)
    try:
        private_write(staged, data)
        os.replace(staged, COMPOSE)
        fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        staged.unlink(missing_ok=True)


def verify_archive(path):
    total = 0
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            name = member.name.removeprefix("./")
            require(name in {"", "."} or safe_path(name), "Unsafe backup member")
            require(member.isfile() or member.isdir(), "Unexpected backup member type")
            total += member.size
            require(total <= 20 * 1024**3, "Backup exceeds verification bound")
            if member.isfile():
                stream = archive.extractfile(member)
                while stream.read(1024 * 1024):
                    pass
    require(total > 0, "Empty backup")
    # Tar iteration can stop before gzip's trailer; consume it to verify CRC.
    import gzip
    with gzip.open(path, "rb") as stream:
        consumed = 0
        while chunk := stream.read(1024 * 1024):
            consumed += len(chunk)
            require(consumed <= 21 * 1024**3, "Oversized gzip stream")
    return sha(path)


def audit(release, container=None, image=None, expected=None, http=False):
    flags = ["--env", "TESTING=false", "--env", "SQLITE_MIGRATE_JOURNAL_WAL=false", "--env", "PRODUCTION=true"]
    if container:
        command = ["docker", "exec", "-i", *flags, container, "/opt/mealie/bin/python", "-B", "-"]
    else:
        name = "foodie-audit-" + uuid.uuid4().hex
        command = ["docker", "run", "--name", name, "--rm", "-i", "--pull=never", "--read-only", "--network=none", "--user=1000",
                   "--mount", "type=volume,source=" + VOLUME + ",target=/app/data,readonly",
                   *flags, "--env", "DB_ENGINE=sqlite", "--env", "ALLOW_SIGNUP=false",
                   "--entrypoint", "/opt/mealie/bin/python", image, "-B", "-"]
    if http:
        command += ["--http"]
        if expected is not None:
            command += [json.dumps(expected)]
    try:
        result = json.loads(run(command, data=(release / "audit.py").read_bytes(), audit_error=True))
    finally:
        if not container:
            run(["docker", "rm", "--force", name], absent_ok=True)
    require("error" not in result, "Container audit failed")
    return result


def expectations(manifest):
    return {"source": manifest["source_sha256"], "logo": manifest["files"]["branding/foodie-icon.svg"]["sha256"],
            "theme": {"".join([parts[0].lower(), parts[1].title()]): value
                      for key, value in ENV.items() if key.startswith("THEME_")
                      for parts in [key.removeprefix("THEME_").split("_")]},
            "icons": {"/" + name.removeprefix("frontend/"): item["sha256"]
                      for name, item in manifest["files"].items() if name.startswith("frontend/icons/") and "android-chrome" in name and name.endswith(".png")}}


def up():
    run(compose("up", "-d", "--no-deps", "--pull", "never", "--wait", "--wait-timeout", "300", "mealie"))


def privacy_check(report, message):
    require(report["public_recipes"] == 0 and report["unknown_privacy"] == 0
            and report["private_recipes"] == report["recipes"]
            and report["recipe_settings"] == report["recipes"]
            and report["private_recipe_defaults"] == report["households"]
            and report["admins"] > 0, message)


def cutover(release, manifest, model, container, backup):
    original = COMPOSE.read_bytes()
    old_image = container["Image"]
    private_write(backup / "compose.original", original)
    private_write(backup / "effective.json", json.dumps(model, sort_keys=True).encode())
    private_write(backup / "manifest.json", json.dumps(manifest, sort_keys=True).encode())
    private_write(backup / "old-image.json", json.dumps(inspect("image", old_image), sort_keys=True).encode())
    private_write(backup / "old-image-ref", old_image.encode())
    # Preserve a local reference even if Compose originally used a mutable tag.
    old_tag = "foodie:rollback-" + uuid.uuid4().hex
    run(["docker", "tag", old_image, old_tag])
    private_write(backup / "rollback-image-ref", old_tag.encode())
    desired = planned_model(model, manifest["image_tag"])
    # Compose interpolates even JSON strings. Escape dollar signs so the
    # effective model, including any existing private settings, stays identical.
    staged = backup / "compose.staged.json"
    staged_bytes = json.dumps(desired, sort_keys=True, indent=2).replace("$", "$$").encode()
    private_write(staged, staged_bytes)
    check_command = compose("config", "--format", "json")
    check_command[check_command.index(str(COMPOSE))] = str(staged)
    require(json.loads(run(check_command)) == desired, "Staged effective model differs")
    stopped = changed = verified = archive_owned = reserve_owned = False
    archive, reserve = backup / "data.tar.gz", backup / "recovery.reserve"
    snapshot_name = None
    def interrupted(signum, frame):
        raise InterruptedError("Rollout interrupted")
    handlers = {s: signal.signal(s, interrupted) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        archive_limit = backup_budget(backup)  # After the image build, before stopping Mealie.
        allocate_reserve(reserve)
        reserve_owned = True
        require(shutil.disk_usage(backup).free >= archive_limit + RECOVERY_FLOOR,
                "Disk space changed while allocating recovery reserve")
        stopped = True  # Set before command: stop may succeed despite client interruption.
        run(compose("stop", "mealie"))
        private_write(archive, b"")
        archive_owned = True
        snapshot_name = "foodie-snapshot-" + uuid.uuid4().hex
        run(["docker", "run", "--name", snapshot_name, "--rm", "--pull=never", "--network=none", "--user=0",
             "--ulimit", f"fsize={archive_limit}:{archive_limit}", "--entrypoint", "tar",
             "--mount", "type=volume,source=" + VOLUME + ",target=/app/data,readonly",
             "--mount", "type=bind,source=" + str(backup) + ",target=/backup", BASE_IMAGE,
             "-czf", "/backup/data.tar.gz", "-C", "/app/data", "."])
        run(["docker", "rm", "--force", snapshot_name], absent_ok=True)
        snapshot_name = None
        os.chmod(archive, 0o600)
        checksum = verify_archive(archive)
        verified = True
        private_write(backup / "data.sha256", (checksum + "\n").encode())
        before = audit(release, image=old_image)
        privacy_check(before, "Baseline privacy/admin guard failed")
        private_write(backup / "before.json", json.dumps(before, sort_keys=True).encode())
        print("Cold baseline: " + json.dumps(before, sort_keys=True))
        changed = True
        atomic_config(staged_bytes)
        up()
        current = run(compose("ps", "-q", "mealie")).decode().strip()
        require(current, "New app container missing")
        current_container = inspect("container", current)
        model_check(desired, current_container)
        require(current_container["Image"] == inspect("image", manifest["image_tag"])["Id"], "App did not start the built image")
        audit(release, container=current, expected=expectations(manifest), http=True)
        after = audit(release, container=current)
        require(after == before, "Post-cutover data/privacy audit differs")
        private_write(backup / "after.json", json.dumps(after, sort_keys=True).encode())
        receipt = {"release_id": manifest["release_id"], "image_id": inspect("image", manifest["image_tag"])["Id"],
                   "backup": str(backup), "audit": after}
        atomic_receipt = ROOT / (".identity-receipt-" + uuid.uuid4().hex)
        try:
            private_write(atomic_receipt, json.dumps(receipt, sort_keys=True).encode())
            os.replace(atomic_receipt, ROOT / "identity-receipt.json")
        finally:
            atomic_receipt.unlink(missing_ok=True)
        reserve.unlink()
        reserve_owned = False
        stopped = False
    except BaseException:
        # Once recovery starts, repeated catchable signals must not interrupt it.
        for sig in handlers:
            signal.signal(sig, signal.SIG_IGN)
        try:
            # Free real blocks before any rollback/config write or app restart.
            if reserve_owned:
                reserve.unlink()
                reserve_owned = False
            if snapshot_name is not None:
                run(["docker", "rm", "--force", snapshot_name], absent_ok=True)
                snapshot_name = None
            removed = archive_owned and not verified
            if removed:
                archive.unlink()
            try:
                private_write(backup / "failure.json", json.dumps({"archive_verified": verified,
                              "partial_archive_removed": removed, "reserve_released": not reserve_owned}, sort_keys=True).encode())
            except OSError:
                print("Could not write private failure metadata; preserve the reported backup directory.", file=sys.stderr)
            if changed:
                atomic_config(original)
                # Pin the old image ID to the exact original image reference.
                original_ref = model["services"]["mealie"]["image"]
                if "@sha256:" not in original_ref:
                    run(["docker", "tag", old_image, original_ref])
            if stopped:
                up()
                current = run(compose("ps", "-q", "mealie")).decode().strip()
                audit(release, container=current, http=True)
            status = "Old app restored" if stopped else "Old app unchanged"
            private_write(backup / "rollback-status", (status + "; data was NOT restored.\n").encode())
        except BaseException:
            try:
                private_write(backup / "rollback-status", b"FAILED: old app recovery failed; data NOT restored.\n")
            except OSError:
                pass
            print("ROLLBACK FAILED. Protected backup: " + str(backup) + "; data NOT restored.", file=sys.stderr)
            raise RuntimeError("Rollback failed; preserve backup and inspect app manually") from None
        print("Rollout failed; " + status.lower() + ". Protected backup: " + str(backup) + "; data NOT restored.", file=sys.stderr)
        raise
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check", action="store_true", help="Explicit read-only preflight (the default)")
    parser.add_argument("--confirm-off-vm-backup", action="store_true")
    args = parser.parse_args(argv)
    require(not (args.apply and args.check), "Choose apply or check")
    require(not args.apply or (args.confirm_off_vm_backup and os.geteuid() == 0), "Apply requires root and --confirm-off-vm-backup")
    release = args.release_dir.absolute()
    manifest, size = validate_release(release)
    metadata_check()
    lock = None
    if args.apply:
        lock = os.open(ROOT / ".identity-rollout.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if lock is not None:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw_model = run(compose("config", "--format", "json"))
        model = json.loads(raw_model)
        cid = run(compose("ps", "-q", "mealie")).decode().strip()
        require(cid and "\n" not in cid, "Expected one running app")
        container = inspect("container", cid)
        model_check(model, container)
        volume = inspect("volume", VOLUME)
        require(volume.get("Driver") == "local" and not volume.get("Options") and volume.get("Scope") == "local", "Unknown database volume driver/bind options")
        base = inspect("image", BASE_IMAGE)  # Never pull an absent base.
        old = inspect("image", container["Image"])
        image_check(old, base)
        require(inspect("image", model["services"]["mealie"]["image"])["Id"] == container["Image"], "Configured image no longer matches running app")
        if container["Image"] != base["Id"]:
            labels = old["Config"].get("Labels") or {}
            require(re.fullmatch(r"identity-[0-9a-f]{20}", labels.get("io.foodie.release", ""))
                    and labels.get("org.opencontainers.image.base.name") == BASE_IMAGE, "Unknown current identity provenance")
        audit(release, container=cid, http=True)
        receipt_path = ROOT / "identity-receipt.json"
        if receipt_path.exists():
            receipt = json.loads(receipt_path.read_text())
            if (receipt.get("release_id") == manifest["release_id"] and receipt.get("image_id") == container["Image"]
                    and model["services"]["mealie"]["image"] == manifest["image_tag"]
                    and all(model["services"]["mealie"]["environment"].get(k) == v for k, v in ENV.items())):
                audit(release, container=cid, expected=expectations(manifest), http=True)
                current = audit(release, container=cid)
                privacy_check(current, "Current data guard failed")
                print("Already this release: healthy identity and current data/privacy verified; no new backup.")
                return 0
        require(shutil.disk_usage(ROOT).free >= 1024**3 + size, "Need at least 1 GiB plus payload free")
        if not args.apply:
            print("Read-only preflight passed. No build, stop, backup, or configuration write performed.")
            print("Apply will normalize only public COPY payload directories/files to 0755/0644; the release root stays private.")
            return 0
        backup = new_backup(ROOT / "backups", manifest["release_id"])
        print("Protected rollout work/backup directory: " + str(backup))
        private_write(backup / "compose-effective.json", raw_model)
        print("Do not edit recipes or app settings during cutover. Caddy stays up; brief 502s are expected.")
        command = ["docker", "build", "--network=none", "--pull=false", "--platform", "linux/amd64",
                   "--tag", manifest["image_tag"]]
        for key, value in {"RELEASE_ID": manifest["release_id"], "SOURCE_SHA256": manifest["snapshot_sha256"], "BASE_COMMIT": BASE_COMMIT}.items():
            command += ["--build-arg", key + "=" + value]
        prepare_build_context(release)
        run(command + [str(release)])
        built = inspect("image", manifest["image_tag"])
        image_check(built, base)
        built_env = dict(v.split("=", 1) for v in built["Config"].get("Env", []) if "=" in v)
        require(all(built_env.get(k) == v for k, v in ENV.items()), "Built image branding differs")
        cutover(release, manifest, model, container, backup)
        print("Identity rollout verified. Protected cold backup: " + str(backup))
        return 0
    finally:
        if lock is not None:
            os.close(lock)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt) as error:
        detail = str(error) if isinstance(error, RolloutError) else "Operation failed or interrupted; private output suppressed"
        print("Rollout did not complete: " + detail + ". Preserve any reported backup directory.", file=sys.stderr)
        sys.exit(1)
