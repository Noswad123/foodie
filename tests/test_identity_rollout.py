"""Offline rollout contract tests. No Docker, network, credentials, or app DB."""
import copy
import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("identity_rollout", ROOT / "deploy/identity/rollout.py")
rollout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rollout)
audit_spec = importlib.util.spec_from_file_location("identity_audit", ROOT / "deploy/identity/audit.py")
audit = importlib.util.module_from_spec(audit_spec)
audit_spec.loader.exec_module(audit)


def model_fixture():
    return {"name": "foodie-cloud", "services": {
        "mealie": {"image": rollout.BASE_IMAGE, "environment": {
            "DB_ENGINE": "sqlite", "ALLOW_SIGNUP": "false", "BASE_URL": "https://foodie.jamal-dawson.com",
            "UNCHANGED": "value$with-dollar"}, "mem_limit": "805306368",
            "memswap_limit": "1610612736", "cpus": 1.0,
            "ports": [{"host_ip": "127.0.0.1", "published": "9925", "target": 9000}],
            "networks": {"web": {"ipv4_address": "172.30.50.2"}},
            "volumes": [{"type": "volume", "source": "data", "target": "/app/data"}]},
        "caddy": {"image": "caddy:unchanged", "profiles": ["public"], "volumes": ["/private/Caddyfile:/etc/caddy/Caddyfile:ro"]}},
        "volumes": {"data": {"name": rollout.VOLUME}}, "networks": {"web": {"name": "foodie-cloud_web"}}}


def container_fixture():
    return {"Image": "sha256:old", "Config": {
        "Labels": {"com.docker.compose.project": "foodie-cloud", "com.docker.compose.service": "mealie"},
        "Env": [key + "=" + value for key, value in model_fixture()["services"]["mealie"]["environment"].items()]},
        "State": {"Running": True, "Health": {"Status": "healthy"}},
        "HostConfig": {"Memory": 768 * 1024**2, "MemorySwap": 1536 * 1024**2, "NanoCpus": 10**9,
                       "PortBindings": {"9000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "9925"}]}},
        "NetworkSettings": {"Networks": {"web": {"IPAddress": "172.30.50.2"}}},
        "Mounts": [{"Type": "volume", "Name": rollout.VOLUME, "Destination": "/app/data", "RW": True}]}


def audit_fixture():
    return {"recipes": 145, "ingredients": 902, "subrecipe_refs": 3,
            "private_recipes": 145, "public_recipes": 0, "unknown_privacy": 0,
            "recipe_settings": 145, "households": 1, "private_recipe_defaults": 1,
            "admins": 1, "allow_signup": False, "recipe_sha256": "a" * 64}


class RolloutTests(unittest.TestCase):
    def setUp(self):
        # The runner must explicitly supply its owned, disk-backed run directory.
        self.temp = tempfile.TemporaryDirectory(prefix="identity-", dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.release = self.root / "release"
        self.release.mkdir(mode=0o700)
        self.model = model_fixture()
        self.container = container_fixture()
        self.commands = []
        reserve_patch = patch.object(rollout, "RESERVE_BYTES", 4096)
        reserve_patch.start()
        self.addCleanup(reserve_patch.stop)

    def bundle(self):
        payload = {"Dockerfile": (ROOT / "deploy/identity/Dockerfile").read_bytes(),
                   "backend/manifest.py": b"# manifest patch\n", "frontend/foodie-source.tar.gz": b"source",
                   "rollout.py": b"# rollout", "audit.py": b"# audit"}
        for name in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg"):
            payload["branding/" + name] = b"<svg/>"
        for name in ("android-chrome-192x192.png", "android-chrome-512x512.png",
                     "android-chrome-maskable-192x192.png", "android-chrome-maskable-512x512.png"):
            payload["frontend/icons/" + name] = b"\x89PNG\r\n\x1a\n"
        files = {}
        for name, data in payload.items():
            path = self.release / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o600)
            files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        manifest = {"release_id": "identity-" + "a" * 20, "image_tag": "foodie:identity-" + "a" * 20,
                    "base_image": rollout.BASE_IMAGE, "base_commit": rollout.BASE_COMMIT,
                    "source_sha256": files["frontend/foodie-source.tar.gz"]["sha256"], "snapshot_sha256": "b" * 64,
                    "backend_version": "v3.31.0", "platform": "linux/amd64", "frontend_build": True,
                    "frontend_tests": {"vitest": {"passed": True}, "typecheck": {"passed": True}}, "files": files}
        (self.release / "manifest.json").write_text(json.dumps(manifest))
        (self.release / "manifest.json").chmod(0o600)
        for path in self.release.rglob("*"):
            if path.is_dir():
                path.chmod(0o700)
        return manifest

    def test_prepare_build_context_normalizes_only_public_trees_after_private_extraction(self):
        manifest = self.bundle()
        log = self.release / "operator.log"
        rollout.private_write(log, b"fake operator log")
        manifest["files"]["operator.log"] = {"bytes": log.stat().st_size, "sha256": rollout.sha(log)}
        (self.release / "manifest.json").write_text(json.dumps(manifest))
        rollout.validate_release(self.release)
        contents = {p: (rollout.sha(p), p.stat().st_mtime_ns) for p in self.release.rglob("*") if p.is_file()}
        rollout.prepare_build_context(self.release)
        self.assertEqual(self.release.stat().st_mode & 0o777, 0o700)
        for path in self.release.rglob("*"):
            public = path.relative_to(self.release).parts[0] in {"frontend", "backend", "branding"}
            expected = (0o755 if path.is_dir() else 0o644) if public else 0o600
            self.assertEqual(path.stat().st_mode & 0o777, expected, str(path))
            if path.is_file():
                self.assertEqual((rollout.sha(path), path.stat().st_mtime_ns), contents[path])
        rollout.prepare_build_context(self.release)
        self.assertEqual(rollout.validate_release(self.release)[0], manifest)

    def test_prepare_build_context_rejects_links_and_traversal_before_chmod(self):
        self.bundle()
        outside = self.root / "outside-private"
        rollout.private_write(outside, b"fake private file")
        leaf = self.release / "frontend/unsafe"
        leaf.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "symlink|hardlink"):
            rollout.prepare_build_context(self.release)
        leaf.unlink()
        os.link(outside, leaf)
        with self.assertRaisesRegex(ValueError, "symlink|hardlink"):
            rollout.prepare_build_context(self.release)
        leaf.unlink()
        self.assertEqual(outside.stat().st_mode & 0o777, 0o600)
        tree = self.release / "frontend"
        moved = self.root / "moved-frontend"
        tree.rename(moved)
        tree.symlink_to(moved, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinked"):
            rollout.prepare_build_context(self.release)
        self.assertEqual(moved.stat().st_mode & 0o777, 0o700)
        tree.unlink()
        moved.rename(tree)
        ancestor = self.root / "alias"
        ancestor.symlink_to(self.root, target_is_directory=True)
        for path in (ancestor / "release", self.release / "frontend/.."):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "private without symlink ancestors"):
                rollout.prepare_build_context(path)
        for path in self.release.rglob("*"):
            self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600)

    def test_release_checksums_and_exact_inventory(self):
        manifest = self.bundle()
        self.assertEqual(rollout.validate_release(self.release)[0], manifest)
        (self.release / "backend/manifest.py").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            rollout.validate_release(self.release)
        (self.release / "unexpected").write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "Inventory"):
            rollout.validate_release(self.release)

    def test_traversal_absolute_and_symlinks_rejected(self):
        for path in ("../escape", "/absolute", "frontend/../../escape", "frontend//file", "a/./b", "a\\b"):
            self.assertFalse(rollout.safe_path(path), path)
        manifest = self.bundle()
        for name in ("../escape", "/absolute"):
            changed = copy.deepcopy(manifest)
            changed["files"][name] = {"bytes": 0, "sha256": "a" * 64}
            (self.release / "manifest.json").write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                rollout.validate_release(self.release)
        (self.release / "manifest.json").write_text(json.dumps(manifest))
        (self.release / "link").symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "symlink"):
            rollout.validate_release(self.release)

    def test_bundle_bound_and_frontend_evidence(self):
        manifest = self.bundle()
        with patch.object(rollout, "LIMIT", 1), self.assertRaisesRegex(ValueError, "bound"):
            rollout.validate_release(self.release)
        manifest["frontend_tests"]["typecheck"] = {"passed": False}
        (self.release / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "evidence"):
            rollout.validate_release(self.release)
        manifest["frontend_tests"]["typecheck"].update(baseline_inherited=True, documentation="Known upstream diagnostics",
                                                     baseline_errors=282, modified_errors=282, new_errors=0)
        (self.release / "manifest.json").write_text(json.dumps(manifest))
        rollout.validate_release(self.release)

    def test_inherited_typecheck_requires_documented_nonregressing_integer_counts(self):
        manifest = self.bundle()
        evidence = {"passed": False, "baseline_inherited": True, "documentation": "Known upstream diagnostics",
                    "baseline_errors": 282, "modified_errors": 282, "new_errors": 0}
        cases = [{"new_errors": 1}, {"new_errors": None}, {"new_errors": False}, {"new_errors": "0"},
                 {"baseline_errors": None}, {"baseline_errors": True}, {"baseline_errors": -1},
                 {"modified_errors": None}, {"modified_errors": 283}, {"modified_errors": 282.0},
                 {"documentation": " "}, {"documentation": True}, {"passed": True, "new_errors": 1}]
        for change in cases:
            with self.subTest(change=change):
                manifest["frontend_tests"]["typecheck"] = {**evidence, **change}
                (self.release / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "Inherited typecheck"):
                    rollout.validate_release(self.release)
        for accepted in (evidence, {**evidence, "modified_errors": 281}, {"passed": True}):
            manifest["frontend_tests"]["typecheck"] = accepted
            (self.release / "manifest.json").write_text(json.dumps(manifest))
            rollout.validate_release(self.release)

    def test_privacy_guard_accepts_private_recipes_and_rejects_public_or_unknown_defaults(self):
        baseline = audit_fixture()
        rollout.privacy_check(baseline, "privacy guard")
        added_recipe = {**baseline, "recipes": 146, "private_recipes": 146, "recipe_settings": 146}
        rollout.privacy_check(added_recipe, "privacy guard")
        for change in ({"public_recipes": 1, "private_recipes": 144},
                       {"unknown_privacy": 1, "private_recipes": 144},
                       {"unknown_privacy": None}, {"public_recipes": None},
                       {"private_recipes": 144}, {"recipe_settings": 144},
                       {"private_recipe_defaults": 0}, {"private_recipe_defaults": None}, {"admins": 0}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "privacy guard"):
                rollout.privacy_check({**baseline, **change}, "privacy guard")

    def test_copy_only_dockerfile(self):
        text = (ROOT / "deploy/identity/Dockerfile").read_text()
        rollout.dockerfile_check(text)
        for addition in ("RUN true", "ADD file /app/", "ENTRYPOINT []", "CMD []", "VOLUME /other",
                         "COPY --from=other / /", "FROM other", "ENV ALLOW_SIGNUP=true", "# syntax=remote/frontend"):
            with self.subTest(addition=addition), self.assertRaises(ValueError):
                rollout.dockerfile_check(text + "\n" + addition)

    def test_semantic_diff_is_image_and_branding_only(self):
        original = copy.deepcopy(self.model)
        changed = rollout.planned_model(self.model, "foodie:identity-new")
        self.assertEqual(self.model, original)
        service = changed["services"]["mealie"]
        self.assertEqual(service.pop("image"), "foodie:identity-new")
        for key, value in rollout.ENV.items():
            self.assertEqual(service["environment"].pop(key), value)
        original["services"]["mealie"].pop("image")
        self.assertEqual(changed, original)

    def test_volume_project_and_unknown_model_abort(self):
        rollout.model_check(self.model, self.container)
        mutations = [lambda m, c: m.update(name="wrong"),
                     lambda m, c: m["volumes"]["data"].update(name="wrong"),
                     lambda m, c: c["Config"]["Labels"].update({"com.docker.compose.project": "wrong"}),
                     lambda m, c: c["Mounts"].append({"Type": "bind", "Destination": "/extra"}),
                     lambda m, c: m["services"]["mealie"]["environment"].update(DB_ENGINE="postgres"),
                     lambda m, c: m["services"]["mealie"].pop("mem_limit")]
        for mutation in mutations:
            model, container = copy.deepcopy(self.model), copy.deepcopy(self.container)
            mutation(model, container)
            with self.assertRaises(ValueError):
                rollout.model_check(model, container)

    def test_image_backend_and_entrypoint_guard(self):
        base = {"Id": "base", "RootFS": {"Layers": ["a", "b"]},
                "Config": {"Entrypoint": ["/app/run.sh"], "Cmd": None, "Volumes": {"/app/data/": {}}},
                "Architecture": "amd64", "Os": "linux"}
        new = copy.deepcopy(base)
        new["RootFS"]["Layers"].append("branding")
        rollout.image_check(new, base)
        new["Config"]["Entrypoint"] = ["other"]
        with self.assertRaises(ValueError):
            rollout.image_check(new, base)

    def test_compose_memory_limits_accept_only_exact_integers_or_canonical_digit_strings(self):
        for key, expected in (("mem_limit", 805306368), ("memswap_limit", 1610612736)):
            for value in (expected, str(expected)):
                model = copy.deepcopy(self.model)
                model["services"]["mealie"][key] = value
                with self.subTest(key=key, accepted=value):
                    rollout.model_check(model, self.container)
            for value in (True, False, None, float(expected), str(expected) + ".0", " " + str(expected),
                          str(expected) + "\n", "+" + str(expected), "0" + str(expected),
                          "805_306_368", "768m", "\uff18\uff10\uff15\uff13\uff10\uff16\uff13\uff16\uff18",
                          -expected, expected + 1, str(expected + 1)):
                model = copy.deepcopy(self.model)
                model["services"]["mealie"][key] = value
                with self.subTest(key=key, rejected=value), self.assertRaisesRegex(ValueError, "resource model"):
                    rollout.model_check(model, self.container)

    def test_image_volume_normalization_preserves_exact_runtime_and_layer_checks(self):
        base = {"Id": "base", "RootFS": {"Layers": ["cached-base-a", "cached-base-b"]},
                "Config": {"Entrypoint": ["/app/run.sh"], "Cmd": None, "Volumes": {"/app/data/": {}}},
                "Architecture": "amd64", "Os": "linux"}
        for path in ("/app/data", "/app/data/"):
            declared = copy.deepcopy(base)
            declared["Config"]["Volumes"] = {path: {}}
            new = copy.deepcopy(declared)
            new["RootFS"]["Layers"].append("identity-copy-layer")
            with self.subTest(accepted=path):
                rollout.image_check(new, declared)
        for path in ("/unexpected/", "/app/database/", "/app/data/sub/", "app/data/", "/app/data/../data/"):
            declared = copy.deepcopy(base)
            declared["Config"]["Volumes"][path] = {}
            with self.subTest(rejected=path), self.assertRaisesRegex(ValueError, "anonymous base volumes"):
                rollout.image_check(copy.deepcopy(declared), declared)
        changed = copy.deepcopy(base)
        changed["Config"]["Volumes"] = {"/app/data": {}}
        with self.assertRaisesRegex(ValueError, "runtime contract"):
            rollout.image_check(changed, base)
        changed = copy.deepcopy(base)
        changed["RootFS"]["Layers"][0] = "different-backend"
        with self.assertRaisesRegex(ValueError, "pinned backend"):
            rollout.image_check(changed, base)

    def test_fresh_backup_and_exclusive_private_writes(self):
        parent = self.root / "backups"
        a = rollout.new_backup(parent, "identity-a")
        b = rollout.new_backup(parent, "identity-a")
        self.assertNotEqual(a, b)
        self.assertEqual(a.stat().st_mode & 0o777, 0o700)
        target = a / "protected"
        rollout.private_write(target, b"original")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            rollout.private_write(target, b"overwrite")
        self.assertEqual(target.read_bytes(), b"original")

    def test_archive_verification_no_extract(self):
        archive = self.root / "data.tar.gz"
        with tarfile.open(archive, "w:gz") as output:
            item = tarfile.TarInfo("./mealie.db")
            item.size = 4
            output.addfile(item, io.BytesIO(b"fake"))
        self.assertEqual(rollout.verify_archive(archive), rollout.sha(archive))
        archive.write_bytes(archive.read_bytes()[:-4])
        with self.assertRaises((EOFError, OSError, tarfile.TarError)):
            rollout.verify_archive(archive)

    def test_postbuild_budget_counts_apparent_bytes_and_keeps_recovery_space(self):
        usage = rollout.shutil.disk_usage(self.root)
        for apparent in (4096, 1024**3):
            backup = rollout.new_backup(self.root / "backups", "identity-size")
            expected = max(2 * apparent + 64 * 1024**2, 512 * 1024**2)
            needed = expected + rollout.RECOVERY_FLOOR + rollout.RESERVE_BYTES
            def fake_run(command, **kwargs):
                self.commands.append(command)
                return f"{apparent}\t/app/data\n".encode() if "du" in command else b""
            with patch.object(rollout, "run", side_effect=fake_run), \
                    patch.object(rollout.shutil, "disk_usage", return_value=usage._replace(free=needed)):
                self.assertEqual(rollout.backup_budget(backup), expected)
            self.assertEqual((backup / "storage-budget.json").stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads((backup / "storage-budget.json").read_text())["apparent_bytes"], apparent)
        for command in self.commands:
            if "du" in command:
                for flag in ("--pull=never", "--network=none", "--read-only", "--apparent-size", "--block-size=1"):
                    self.assertIn(flag, command)
                self.assertIn("type=volume,source=" + rollout.VOLUME + ",target=/app/data,readonly", command)

    def test_reserve_is_allocated_or_written_and_never_overwrites_existing_files(self):
        path = self.root / "recovery.reserve"
        rollout.allocate_reserve(path)
        self.assertEqual(path.stat().st_size, rollout.RESERVE_BYTES)
        self.assertGreaterEqual(path.stat().st_blocks * 512, rollout.RESERVE_BYTES)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            rollout.allocate_reserve(path)
        self.assertTrue(path.exists())
        path.unlink()
        with patch.object(rollout.os, "posix_fallocate", side_effect=OSError(errno.EOPNOTSUPP, "unsupported"), create=True):
            rollout.allocate_reserve(path)
        self.assertEqual(path.read_bytes(), bytes(rollout.RESERVE_BYTES))
        path.unlink()
        with patch.object(rollout.os, "posix_fallocate", side_effect=OSError(errno.ENOSPC, "fake full disk"), create=True):
            with self.assertRaises(OSError):
                rollout.allocate_reserve(path)
        self.assertFalse(path.exists())

    def test_postbuild_low_space_aborts_before_reserve_or_app_stop(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        compose.write_bytes(b"original")
        backup = self.root / "backup"
        backup.mkdir(mode=0o700)
        base = {"Id": "sha256:old", "RootFS": {"Layers": ["base"]}, "Architecture": "amd64", "Os": "linux",
                "Config": {"Entrypoint": ["/app/run.sh"], "Cmd": None, "Volumes": {"/app/data/": {}},
                           "Env": [k + "=" + v for k, v in rollout.ENV.items()]}}
        def fake_run(command, **kwargs):
            self.commands.append(command)
            if "build" in command:
                self.assertEqual((self.release / "frontend").stat().st_mode & 0o777, 0o755)
                self.assertEqual((self.release / "backend/manifest.py").stat().st_mode & 0o777, 0o644)
                self.assertEqual((self.release / "branding/foodie-icon.svg").stat().st_mode & 0o777, 0o644)
                self.assertEqual((self.release / "manifest.json").stat().st_mode & 0o777, 0o600)
                self.assertEqual(self.release.stat().st_mode & 0o777, 0o700)
            if "config" in command:
                staged = command[command.index("-f") + 1] != str(compose)
                return json.dumps(rollout.planned_model(self.model, manifest["image_tag"]) if staged else self.model).encode()
            if "du" in command:
                return b"4096\t/app/data\n"
            return b"old-container"
        def fake_inspect(kind, ref):
            if kind == "container":
                return self.container
            if kind == "volume":
                return {"Driver": "local", "Options": None, "Scope": "local"}
            return base
        usage = rollout.shutil.disk_usage(self.root)
        with patch.object(rollout, "ROOT", self.root), patch.object(rollout, "COMPOSE", compose), \
                patch.object(rollout.os, "geteuid", return_value=0), patch.object(rollout, "new_backup", return_value=backup), \
                patch.object(rollout, "metadata_check"), patch.object(rollout, "run", side_effect=fake_run), \
                patch.object(rollout, "inspect", side_effect=fake_inspect), patch.object(rollout, "audit", return_value=audit_fixture()), \
                patch.object(rollout.shutil, "disk_usage", side_effect=[usage._replace(free=2 * 1024**3), usage._replace(free=512 * 1024**2)]), \
                patch.object(rollout, "allocate_reserve") as reserve:
            with self.assertRaisesRegex(ValueError, "Post-build disk space"):
                rollout.main(["--release-dir", str(self.release), "--apply", "--confirm-off-vm-backup"])
            reserve.assert_not_called()
        self.assertTrue(any("build" in c for c in self.commands))
        self.assertFalse(any("stop" in c or "up" in c for c in self.commands))
        self.assertEqual(compose.read_bytes(), b"original")

    def test_enospc_releases_reserve_and_partial_archive_before_recovery(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        actual_atomic, actual_write = rollout.atomic_config, rollout.private_write
        for stage in ("snapshot", "verify", "checksum", "config"):
            compose.write_bytes(b"original")
            backup = rollout.new_backup(self.root / "backups", manifest["release_id"])
            archive, reserve = backup / "data.tar.gz", backup / "recovery.reserve"
            verified = stage in {"checksum", "config"}
            config_calls = []
            def fake_run(command, **kwargs):
                self.commands.append(command)
                if "du" in command:
                    return b"4096\t/app/data\n"
                if "config" in command:
                    return json.dumps(rollout.planned_model(self.model, manifest["image_tag"])).encode()
                if "stop" in command:
                    self.assertEqual(reserve.stat().st_size, rollout.RESERVE_BYTES)
                if "tar" in command:
                    self.assertIn("fsize=536870912:536870912", command)
                    archive.write_bytes(b"owned snapshot bytes")
                    if stage == "snapshot":
                        raise OSError(errno.ENOSPC, "fake disk full")
                if "up" in command:
                    self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
                    self.assertEqual(signal.getsignal(signal.SIGINT), signal.SIG_IGN)
                    self.assertFalse(reserve.exists())
                    self.assertEqual(archive.exists(), verified)
                    self.assertEqual(compose.read_bytes(), b"original")
                return b"old-container"
            def fake_verify(path):
                if stage == "verify":
                    raise OSError(errno.ENOSPC, "fake verification I/O failure")
                return "a" * 64
            def fake_write(path, data):
                if stage == "checksum" and path.name == "data.sha256":
                    raise OSError(errno.ENOSPC, "fake checksum write full")
                return actual_write(path, data)
            def fake_atomic(data):
                config_calls.append(data)
                if len(config_calls) == 1:
                    self.assertTrue(reserve.exists())
                    compose.write_bytes(b"replaced config before failed fsync")
                    raise OSError(errno.ENOSPC, "fake config write full")
                self.assertFalse(reserve.exists())
                self.assertTrue(archive.exists())
                actual_atomic(data)
            with self.subTest(stage=stage), patch.object(rollout, "ROOT", self.root), patch.object(rollout, "COMPOSE", compose), \
                    patch.object(rollout, "run", side_effect=fake_run), patch.object(rollout, "inspect", return_value={}), \
                    patch.object(rollout, "audit", return_value=audit_fixture()), patch.object(rollout, "verify_archive", side_effect=fake_verify), \
                    patch.object(rollout, "private_write", side_effect=fake_write), patch.object(rollout, "atomic_config", side_effect=fake_atomic):
                with self.assertRaises(OSError) as caught:
                    rollout.cutover(self.release, manifest, self.model, self.container, backup)
                self.assertEqual(caught.exception.errno, errno.ENOSPC)
            self.assertEqual(len(config_calls), 2 if stage == "config" else 0)
            self.assertFalse(reserve.exists())
            self.assertEqual(archive.exists(), verified)
            failure = json.loads((backup / "failure.json").read_text())
            self.assertEqual(failure, {"archive_verified": verified, "partial_archive_removed": not verified, "reserve_released": True})
            self.assertEqual((backup / "failure.json").stat().st_mode & 0o777, 0o600)
            self.assertIn("Old app restored", (backup / "rollback-status").read_text())

    def test_success_releases_reserve_only_after_receipt_and_keeps_verified_backup(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        compose.write_bytes(b"original")
        backup = rollout.new_backup(self.root / "backups", manifest["release_id"])
        reserve = backup / "recovery.reserve"
        original_unlink = Path.unlink
        def checked_unlink(path, *args, **kwargs):
            if path == reserve:
                self.assertTrue((self.root / "identity-receipt.json").exists())
            return original_unlink(path, *args, **kwargs)
        def fake_run(command, **kwargs):
            if "du" in command:
                return b"4096\t/app/data\n"
            if "config" in command:
                return json.dumps(rollout.planned_model(self.model, manifest["image_tag"])).encode()
            if "tar" in command:
                (backup / "data.tar.gz").write_bytes(b"verified snapshot")
            if "up" in command:
                self.assertTrue(reserve.exists())
            return b"new-container"
        def fake_inspect(kind, ref):
            return {**self.container, "Image": "sha256:new"} if kind == "container" else {"Id": "sha256:new"}
        with patch.object(rollout, "ROOT", self.root), patch.object(rollout, "COMPOSE", compose), \
                patch.object(rollout, "run", side_effect=fake_run), patch.object(rollout, "inspect", side_effect=fake_inspect), \
                patch.object(rollout, "audit", return_value=audit_fixture()), patch.object(rollout, "verify_archive", return_value="a" * 64), \
                patch.object(Path, "unlink", checked_unlink):
            rollout.cutover(self.release, manifest, self.model, self.container, backup)
        self.assertFalse(reserve.exists())
        self.assertTrue((backup / "data.tar.gz").exists())
        self.assertTrue((backup / "data.sha256").exists())

    def test_failed_health_rolls_back_without_restoring_data(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        compose.write_bytes(b"original config bytes")
        backup = rollout.new_backup(self.root / "backups", manifest["release_id"])
        baseline = audit_fixture()
        def fake_run(command, **kwargs):
            self.commands.append(command)
            if "du" in command:
                return b"4096\t/app/data\n"
            if "config" in command:
                return json.dumps(rollout.planned_model(self.model, manifest["image_tag"])).encode()
            if "tar" in command:
                (backup / "data.tar.gz").write_bytes(b"snapshot untouched")
            return b"new-container"
        def fake_audit(*args, **kwargs):
            if kwargs.get("expected"):
                raise ValueError("failed identity health")
            return baseline
        def fake_inspect(kind, ref):
            if kind == "container":
                return {**self.container, "Image": "sha256:new"}
            return {"Id": "sha256:new"}
        with patch.object(rollout, "ROOT", self.root), patch.object(rollout, "COMPOSE", compose), \
                patch.object(rollout, "run", side_effect=fake_run), patch.object(rollout, "inspect", side_effect=fake_inspect), \
                patch.object(rollout, "verify_archive", return_value="a" * 64), patch.object(rollout, "audit", side_effect=fake_audit):
            with self.assertRaisesRegex(ValueError, "failed identity"):
                rollout.cutover(self.release, manifest, self.model, self.container, backup)
        self.assertEqual(compose.read_bytes(), b"original config bytes")
        self.assertEqual((backup / "data.tar.gz").read_bytes(), b"snapshot untouched")
        commands = [" ".join(command) for command in self.commands]
        self.assertEqual(sum(" up " in c for c in commands), 2)
        self.assertTrue(all("caddy" not in c and " down" not in c and "--volumes" not in c and " -x" not in c for c in commands))
        self.assertTrue(any("--no-deps --pull never --wait" in c for c in commands))
        self.assertTrue(any("target=/app/data,readonly" in c for c in commands))
        self.assertTrue(all("-xzf" not in c and "restore" not in c for c in commands))
        self.assertIn("NOT restored", (backup / "rollback-status").read_text())

    def test_cutover_rejects_unsafe_baseline_before_changing_config(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        compose.write_bytes(b"original config bytes")
        for change in ({"public_recipes": 1, "private_recipes": 144},
                       {"unknown_privacy": 1, "private_recipes": 144},
                       {"private_recipe_defaults": 0}, {"private_recipe_defaults": None}):
            backup = rollout.new_backup(self.root / "backups", manifest["release_id"])
            def fake_run(command, **kwargs):
                if "du" in command:
                    return b"4096\t/app/data\n"
                if "config" in command:
                    return json.dumps(rollout.planned_model(self.model, manifest["image_tag"])).encode()
                if "tar" in command:
                    (backup / "data.tar.gz").write_bytes(b"snapshot untouched")
                return b"old-container"
            with self.subTest(change=change), patch.object(rollout, "ROOT", self.root), \
                    patch.object(rollout, "COMPOSE", compose), patch.object(rollout, "run", side_effect=fake_run), \
                    patch.object(rollout, "inspect", return_value={}), patch.object(rollout, "verify_archive", return_value="a" * 64), \
                    patch.object(rollout, "audit", return_value={**audit_fixture(), **change}), \
                    patch.object(rollout, "atomic_config") as replace_config:
                with self.assertRaisesRegex(ValueError, "Baseline privacy/admin guard"):
                    rollout.cutover(self.release, manifest, self.model, self.container, backup)
                replace_config.assert_not_called()
            self.assertEqual(compose.read_bytes(), b"original config bytes")
            self.assertEqual((backup / "data.tar.gz").read_bytes(), b"snapshot untouched")

    def test_confirmation_required_before_any_operations(self):
        with patch.object(rollout, "run") as command, patch.object(rollout, "metadata_check") as metadata:
            with self.assertRaisesRegex(ValueError, "confirm-off-vm"):
                rollout.main(["--release-dir", str(self.release), "--apply"])
            command.assert_not_called()
            metadata.assert_not_called()

    def test_cold_audit_is_readonly_offline_and_owns_container_cleanup(self):
        self.bundle()
        with patch.object(rollout, "run", return_value=json.dumps(audit_fixture()).encode()) as command:
            rollout.audit(self.release, image="sha256:old")
        create = command.call_args_list[0].args[0]
        cleanup = command.call_args_list[1].args[0]
        for flag in ("--read-only", "--network=none", "--pull=never", "--user=1000"):
            self.assertIn(flag, create)
        self.assertIn("type=volume,source=" + rollout.VOLUME + ",target=/app/data,readonly", create)
        self.assertIn("TESTING=false", create)
        self.assertIn("SQLITE_MIGRATE_JOURNAL_WAL=false", create)
        self.assertEqual(cleanup, ["docker", "rm", "--force", create[create.index("--name") + 1]])

    def test_dry_run_and_receipt_idempotence_do_not_build_or_write(self):
        manifest = self.bundle()
        modes = {p: p.stat().st_mode for p in [self.release, *self.release.rglob("*")]}
        base = {"Id": "sha256:old", "RootFS": {"Layers": ["base"]},
                "Config": {"Entrypoint": ["/app/run.sh"], "Cmd": None, "Volumes": {"/app/data/": {}}},
                "Architecture": "amd64", "Os": "linux"}
        def fake_run(command, **kwargs):
            self.commands.append(command)
            if "config" in command:
                return json.dumps(self.model).encode()
            return b"old-container"
        def fake_inspect(kind, ref):
            if kind == "volume":
                return {"Driver": "local", "Options": None, "Scope": "local"}
            return self.container if kind == "container" else base
        with patch.object(rollout, "ROOT", self.root), patch.object(rollout, "metadata_check"), \
                patch.object(rollout, "run", side_effect=fake_run), patch.object(rollout, "inspect", side_effect=fake_inspect), \
                patch.object(rollout, "audit", return_value=audit_fixture()) as audit_command:
            self.assertEqual(rollout.main(["--release-dir", str(self.release), "--check"]), 0)
            self.assertEqual({p: p.stat().st_mode for p in modes}, modes)
            self.assertFalse((self.root / "backups").exists())
            self.model = rollout.planned_model(self.model, manifest["image_tag"])
            (self.root / "identity-receipt.json").write_text(json.dumps({
                "release_id": manifest["release_id"], "image_id": "sha256:old"}))
            self.assertEqual(rollout.main(["--release-dir", str(self.release)]), 0)
            self.assertFalse((self.root / "backups").exists())
            for change in ({"public_recipes": 1, "private_recipes": 144},
                           {"unknown_privacy": 1, "private_recipes": 144},
                           {"private_recipe_defaults": 0}, {"private_recipe_defaults": None}):
                audit_command.return_value = {**audit_fixture(), **change}
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Current data guard"):
                    rollout.main(["--release-dir", str(self.release)])
        self.assertTrue(all("build" not in c and "stop" not in c and "up" not in c for c in self.commands))

    def test_snapshot_failure_signal_and_failed_recovery(self):
        manifest = self.bundle()
        compose = self.root / "compose.yaml"
        compose.write_bytes(b"unchanged")
        for failure in ("snapshot", "rollback", "signal"):
            rollback_fails = failure == "rollback"
            backup = rollout.new_backup(self.root / "backups", manifest["release_id"])
            def fake_run(command, **kwargs):
                self.commands.append(command)
                if "du" in command:
                    return b"4096\t/app/data\n"
                if "config" in command:
                    return json.dumps(rollout.planned_model(self.model, manifest["image_tag"])).encode()
                if "stop" in command and failure == "signal":
                    signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
                if "tar" in command:
                    raise ValueError("snapshot failure")
                if "up" in command and rollback_fails:
                    raise ValueError("recovery failure")
                return b"old-container"
            with patch.object(rollout, "ROOT", self.root), patch.object(rollout, "COMPOSE", compose), \
                    patch.object(rollout, "run", side_effect=fake_run), patch.object(rollout, "inspect", return_value={}), \
                    patch.object(rollout, "audit", return_value=audit_fixture()):
                error_type = RuntimeError if rollback_fails else InterruptedError if failure == "signal" else ValueError
                message = "Rollback failed" if rollback_fails else "interrupted" if failure == "signal" else "snapshot failure"
                with self.assertRaisesRegex(error_type, message):
                    rollout.cutover(self.release, manifest, self.model, self.container, backup)
            self.assertEqual(compose.read_bytes(), b"unchanged")
            status = (backup / "rollback-status").read_text()
            self.assertIn("FAILED" if rollback_fails else "restored", status)
            self.assertIn("NOT restored", status)

    def test_no_pk_fingerprint_ignores_row_and_column_order(self):
        rows = [{"household_id": "household-a", "ingredient_food_id": "food-b"},
                {"ingredient_food_id": "food-a", "household_id": "household-b"}]
        reordered = [dict(reversed(list(row.items()))) for row in reversed(rows)]
        self.assertEqual(audit.fingerprint_rows(rows), audit.fingerprint_rows(iter(reordered)))
        self.assertEqual(audit.fingerprint_rows([{"value": Path("fake/value")}]),
                         audit.fingerprint_rows([{"value": "fake/value"}]))

    def test_no_pk_fingerprint_preserves_duplicates_and_changed_values(self):
        row = {"household_id": "household-a", "ingredient_food_id": "food-a", "position": 1}
        original = audit.fingerprint_rows([row])
        self.assertNotEqual(original, audit.fingerprint_rows([row, row]))
        self.assertNotEqual(original, audit.fingerprint_rows([{**row, "ingredient_food_id": "food-b"}]))
        self.assertNotEqual(original, audit.fingerprint_rows([{**row, "position": 2}]))
        self.assertNotEqual(original, audit.fingerprint_rows([]))

    def test_fingerprint_row_and_byte_limits_fail_closed(self):
        row = {"value": "fake"}
        size = len((json.dumps(row, default=str, sort_keys=True) + "\n").encode())
        audit.fingerprint_rows([row], max_rows=1, max_bytes=size)
        with self.assertRaisesRegex(ValueError, "fingerprint limit"):
            audit.fingerprint_rows([row, row], max_rows=1)
        with self.assertRaisesRegex(ValueError, "fingerprint limit"):
            audit.fingerprint_rows([row], max_bytes=size - 1)

    def test_audit_main_uses_console_only_logging_without_testing_or_wal_writes(self):
        output = io.StringIO()
        def fake_database_audit():
            self.assertEqual(os.environ["TESTING"], "false")
            self.assertEqual(os.environ["SQLITE_MIGRATE_JOURNAL_WAL"], "false")
            self.assertEqual(os.environ["PRODUCTION"], "true")
            self.assertEqual(os.environ["LOG_CONFIG_OVERRIDE"],
                             audit.sysconfig.get_path("purelib") + "/mealie/core/logger/logconf.test.json")
            print("suppressed fake import log")
            return audit_fixture()
        with patch.dict(os.environ, TESTING="true", SQLITE_MIGRATE_JOURNAL_WAL="true", PRODUCTION="false"), \
                patch.object(audit.sys, "argv", ["-"]), patch.object(audit, "database_audit", side_effect=fake_database_audit), \
                contextlib.redirect_stdout(output):
            self.assertEqual(audit.main(), 0)
        self.assertEqual(json.loads(output.getvalue()), audit_fixture())
        self.assertNotIn("suppressed fake import log", output.getvalue())

    def test_audit_error_emits_only_exception_metadata_not_private_messages(self):
        output = io.StringIO()
        def fail():
            try:
                raise OSError(30, "sensitive message", "/fake/private/file")
            except OSError as cause:
                raise ValueError("sensitive SQL or credentials") from cause
        with patch.dict(os.environ), patch.object(audit.sys, "argv", ["-"]), \
                patch.object(audit, "database_audit", side_effect=fail), contextlib.redirect_stdout(output):
            self.assertEqual(audit.main(), 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["exception_type"], "ValueError")
        self.assertEqual(result["cause_type"], "OSError")
        self.assertEqual(result["errno"], 30)
        self.assertNotIn("sensitive", output.getvalue())
        self.assertNotIn("/fake/private", output.getvalue())

    def test_nonzero_audit_output_reports_sanitized_metadata_and_hides_stderr(self):
        command = ["docker", "run", "owned-fixture"]
        error = {"error": "audit failed", "exception_type": "ValueError", "cause_type": "OSError", "errno": 30,
                 "exception_site": "logging.config:612", "private_message": "must not print"}
        result = subprocess.CompletedProcess(command, 1, json.dumps(error).encode(), b"private stderr")
        with patch.object(rollout.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "ValueError at logging.config:612 caused by OSError errno=30") as caught:
                rollout.run(command, audit_error=True)
        self.assertNotIn("private", str(caught.exception))
        self.assertNotIn("must not print", str(caught.exception))
        for stdout in (b"not JSON private data", b"x" * 4097,
                       json.dumps({**error, "exception_type": "/fake/private/message"}).encode()):
            result = subprocess.CompletedProcess(command, 1, stdout, b"private stderr")
            with patch.object(rollout.subprocess, "run", return_value=result), \
                    self.assertRaisesRegex(ValueError, "^Operation failed: docker run owned-fixture$"):
                rollout.run(command, audit_error=True)

    def test_theme_colors_require_exactly_one_prefix_and_six_hex_digits(self):
        self.assertEqual(audit.hex_color("#142c38"), "#142C38")
        for value in ("142C38", "##142C38", "#142C3", "#142C380", "#142C3G", " #142C38", "#142C38\n", None, 142):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "theme color"):
                audit.hex_color(value)
        theme = rollout.expectations(self.bundle())["theme"]
        self.assertEqual(len(theme), 6)
        for value in theme.values():
            self.assertEqual(audit.hex_color(value), value)

    def test_http_verification_uses_local_only_and_expected_assets(self):
        manifest = self.bundle()
        expected = rollout.expectations(manifest)
        responses = {"/api/app/about": json.dumps({"version": "v3.31.0", "allowSignup": False,
                     "brandingName": "Foodie", "production": True}).encode(),
                     "/api/app/about/theme": json.dumps({k: v.lower() for k, v in expected["theme"].items()}).encode(),
                     "/manifest.webmanifest": json.dumps({"name": "Foodie", "short_name": "Foodie",
                         "background_color": "#FFF8EA", "description": "Foodie recipes",
                         "theme_color": expected["theme"]["lightPrimary"].lower()}).encode(),
                     "/api/app/about/branding-logo": b"<svg/>", "/foodie-source.tar.gz": b"source"}
        responses.update({p: b"\x89PNG\r\n\x1a\n" for p in expected["icons"]})
        class Response(io.BytesIO):
            status = 200
        class Opener:
            def open(inner, url, timeout):
                self.assertTrue(url.startswith("http://127.0.0.1:9000/"))
                return Response(responses[url.removeprefix("http://127.0.0.1:9000")])
        with patch.object(audit.urllib.request, "build_opener", return_value=Opener()):
            self.assertTrue(audit.http_audit(expected)["identity_verified"])
            for path, key in (("/api/app/about/theme", "lightPrimary"), ("/manifest.webmanifest", "theme_color")):
                original = responses[path]
                for color in ("#123456", "142C38", "##142C38", "#142C3G", None):
                    changed = json.loads(original)
                    changed[key] = color
                    responses[path] = json.dumps(changed).encode()
                    with self.subTest(path=path, color=color), self.assertRaisesRegex(ValueError, "theme|color"):
                        audit.http_audit(expected)
                responses[path] = original
            responses["/api/app/about/branding-logo"] = b"wrong"
            with self.assertRaisesRegex(ValueError, "SVG"):
                audit.http_audit(expected)


if __name__ == "__main__":
    unittest.main()
