"""Offline parent Git histories exercise the portable identity source boundary."""
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_identity_release as builder
import package_identity_release as packaging
import source_contract as contract


class SourceFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="foodie-history-", dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "--quiet")
        self.write("client/app/page.vue", "baseline UI")
        self.write("client/public/existing.svg", "baseline asset")
        self.write("client/package.json", "{}")
        self.write("client/pnpm-lock.yaml", "fixture lock")
        self.write("server/src/routes/spa/manifest.py", "baseline manifest")
        self.write("server/src/backend.py", "baseline backend")
        self.write("server/src/assets/font.ttf", "binary asset")
        self.write("server/uv.lock", "original dependency lock")
        self.write("server/pyproject.toml", '[project]\nname="mealie"\nversion="3.31.0"\n'
                   '[dependency-groups]\ndev=[]\n[tool.setuptools]\npackage-dir={mealie="src"}\n')
        self.write("server/docker/Dockerfile", "FROM node:26@sha256:" + "a" * 64)
        self.write("upstream/mealie/LICENSE", "AGPL fixture")
        self.write("upstream/mealie/provenance.json", json.dumps({
            "baseline_commit": builder.BASE_COMMIT, "baseline_tag": "v3.31.0",
            "upstream_url": contract.BASE_URL, "source_layout": "single-repository",
            "source_path": "server/src", "client_path": "client",
            "license_path": "upstream/mealie/LICENSE", "fork_url": "https://example.invalid/historical.git"}))
        self.write("upstream/mealie/backend-baseline.json", json.dumps({
            "base_commit": builder.BASE_COMMIT,
            "files": {p.relative_to(self.root / "server/src").as_posix(): contract.blob_id(p.read_bytes())
                      for p in (self.root / "server/src").rglob("*") if p.is_file()},
            "uv_lock_blob": contract.blob_id(b"original dependency lock"),
            "project": {"name": "mealie", "version": "3.31.0"}, "dependency-groups": {"dev": []}}))
        baseline_pin = patch.object(contract, "BASELINE_SHA256", hashlib.sha256(
            (self.root / "upstream/mealie/backend-baseline.json").read_bytes()).hexdigest())
        baseline_pin.start()
        self.addCleanup(baseline_pin.stop)
        self.pin_test_fixtures({})
        for test in builder.TESTS:
            self.write("client/" + test, "required test")
        for name in (".dockerignore", "scripts/build_identity_release.py", "scripts/generate_identity_assets.py",
                     "scripts/foodie_paths.py", "scripts/source_contract.py", "scripts/build_foodie.py",
                     "deploy/identity/Dockerfile", "tests/test_identity_release.py",
                     "branding/foodie-icon.svg", "branding/foodie-icon-mono.svg",
                     "branding/foodie-logo.svg", "branding/foodie-logo-dark.svg"):
            self.write(name, "fixture input")
        self.commit()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=/dev/null", *args], text=True)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "fixture")

    def pin_test_fixtures(self, contents):
        for name, data in contents.items():
            self.write("server/" + name, data)
        self.write("upstream/mealie/test-fixtures.json", json.dumps({
            "base_commit": builder.BASE_COMMIT,
            "files": {name: contract.blob_id(data.encode()) for name, data in contents.items()}}))
        pin = patch.object(contract, "TEST_FIXTURES_SHA256", hashlib.sha256(
            (self.root / "upstream/mealie/test-fixtures.json").read_bytes()).hexdigest())
        pin.start()
        self.addCleanup(pin.stop)
        self.write("upstream/mealie/sanitized-fixtures.json", json.dumps({
            "base_commit": builder.BASE_COMMIT, "files": {}}))
        for attribute, value in (
                ("SANITIZED_FIXTURES_SHA256", hashlib.sha256(
                    (self.root / "upstream/mealie/sanitized-fixtures.json").read_bytes()).hexdigest()),
                ("APPROVED_SANITIZATIONS", set())):
            override_pin = patch.object(contract, attribute, value)
            override_pin.start()
            self.addCleanup(override_pin.stop)


class SourceHistoryTests(SourceFixture):
    def test_parent_head_and_truthful_dirty_metadata_without_nested_git(self):
        self.assertFalse((self.root / ".git/modules").exists())
        self.write("client/app/new.vue", "new committed UI")
        self.commit()
        head = self.git("rev-parse", "HEAD").strip()
        self.assertNotEqual(head, builder.BASE_COMMIT)
        for dirty in (False, True):
            with self.subTest(dirty=dirty):
                if dirty:
                    self.write("client/app/page.vue", "local UI iteration")
                files = builder.source_files(self.root)
                metadata = json.loads(files["source-metadata.json"])
                self.assertEqual(metadata["source_commit"], head)
                self.assertEqual(metadata["base_commit"], builder.BASE_COMMIT)
                self.assertIs(metadata["uncommitted"], dirty)
                self.assertEqual(metadata["modification_date"], datetime.now(timezone.utc).date().isoformat())
                readme = files["README-Foodie-source.md"].decode()
                self.assertIn("Uncommitted changes: " + str(dirty).lower(), readme)
                self.assertIn("COMMIT=" + head + ("+workingtree" if dirty else " "), readme)
                archive = self.root / "source.tar.gz"
                builder.source_archive(files, archive)
                with tarfile.open(archive) as source:
                    self.assertEqual(json.load(source.extractfile("source-metadata.json")), metadata)
                archive.unlink()

    def test_backend_changes_rejected_untracked_staged_and_committed(self):
        for state in ("working", "staged", "committed"):
            with self.subTest(state=state):
                self.write("server/src/backend.py", "forbidden " + state)
                if state in ("staged", "committed"):
                    self.git("add", "server/src/backend.py")
                if state == "committed":
                    self.commit()
                with self.assertRaisesRegex(ValueError, "Backend integrity"):
                    builder.source_files(self.root)

    def test_backend_rename_into_client_rejected(self):
        self.git("mv", "server/src/backend.py", "client/backend.py")
        with self.assertRaisesRegex(ValueError, "missing"):
            builder.source_files(self.root)

    def test_untracked_frontend_intentionally_included_without_staging(self):
        self.write("client/app/new.vue", "new UI")
        files = builder.source_files(self.root)
        self.assertIn("client/app/new.vue", files)
        self.assertTrue(json.loads(files["source-metadata.json"])["uncommitted"])
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_private_legacy_and_cache_source_excluded(self):
        for name in ("frontend/private.txt", "app/mealie/private.txt", "client/.env.local",
                     "client/node_modules/module.js", "server/data/user.json", "client/.git/config"):
            self.write(name, "not corresponding source")
        files = builder.source_files(self.root)
        self.assertFalse(any("private.txt" in name or not builder.allowed_source(name) for name in files))

    def test_canonical_fixtures_included_even_when_ignored_but_private_injections_excluded(self):
        canonical = {"tests/data/__init__.py": "fixture paths",
                     "tests/data/backups/original.zip": "canonical backup",
                     "tests/data/migrations/original.zip": "canonical migration"}
        self.pin_test_fixtures(canonical)
        self.write(".gitignore", "server/tests/data/\n")
        private = ("server/tests/data/private.zip", "server/tests/data/private.txt",
                   "server/tests/data/backups/private.zip", "server/tests/.temp/private.txt",
                   "server/dev/data/private.zip", "server/backups/private.zip", "client/data/private.txt")
        for name in private:
            self.write(name, "private data")
        names = self.git("ls-files", "--others", "--exclude-standard").splitlines()
        self.assertNotIn("server/tests/data/backups/original.zip", names)
        files = builder.source_files(self.root)
        for name, data in canonical.items():
            self.assertEqual(files["server/" + name], data.encode())
        self.assertFalse(set(private) & files.keys())
        self.assertEqual(contract.fixture_inventory(self.root, files), {
            "server/" + name: contract.blob_id(data.encode()) for name, data in canonical.items()})

    def test_modified_or_missing_canonical_fixture_rejected(self):
        self.pin_test_fixtures({"tests/data/backups/original.zip": "canonical"})
        self.write("server/tests/data/backups/original.zip", "personal backup replacing fixture")
        with self.assertRaisesRegex(ValueError, "fixture integrity"):
            builder.source_files(self.root)
        (self.root / "server/tests/data/backups/original.zip").unlink()
        with self.assertRaisesRegex(ValueError, "fixture integrity"):
            builder.source_files(self.root)

    def test_fixture_symlink_rejected_even_to_identical_canonical_fixture(self):
        self.pin_test_fixtures({"tests/data/a.txt": "canonical", "tests/data/b.txt": "canonical"})
        path = self.root / "server/tests/data/a.txt"
        path.unlink()
        path.symlink_to("b.txt")
        with self.assertRaisesRegex(ValueError, "fixture symlink"):
            builder.source_files(self.root)

    def test_source_symlink_escape_rejected(self):
        (self.root / "client/escape").symlink_to(self.root.parent)
        with self.assertRaisesRegex(ValueError, "symlink"):
            builder.source_files(self.root)

    def test_internal_notice_symlink_archived_as_regular_contents(self):
        (self.root / "upstream/mealie/NOTICE").symlink_to("LICENSE")
        files = builder.source_files(self.root)
        self.assertEqual(files["upstream/mealie/NOTICE"], files["upstream/mealie/LICENSE"])

    def test_symlink_to_private_in_repo_target_rejected(self):
        self.write("server/data/private.json", "private")
        (self.root / "client/leak.json").symlink_to("../server/data/private.json")
        with self.assertRaisesRegex(ValueError, "symlink"):
            builder.source_files(self.root)

    def test_manifest_patch_allowed(self):
        self.write("server/src/routes/spa/manifest.py", "approved manifest patch")
        self.commit()
        self.assertIn("server/src/routes/spa/manifest.py", builder.source_files(self.root))

    def test_build_returns_path_records_provenance_and_runs_all_tests(self):
        self.write("client/public/existing.svg", "dirty asset")
        self.write("client/app/pages/group/data/index.vue", "data page")
        files = builder.source_files(self.root)
        baseline_stream = io.BytesIO()
        with tarfile.open(fileobj=baseline_stream, mode="w") as archive:
            member = tarfile.TarInfo("frontend/app/page.vue")
            member.size = 8
            archive.addfile(member, io.BytesIO(b"baseline"))
            member = tarfile.TarInfo("frontend/app/pages/group/data/index.vue")
            member.size = 9
            archive.addfile(member, io.BytesIO(b"data page"))

        def baseline_archive(packages, temporary):
            self.snapshot_run = temporary.parent
            return baseline_stream.getvalue()

        def process(*args, **kwargs):
            self.assertEqual((self.snapshot_run / "source/client/app/pages/group/data/index.vue").read_bytes(), b"data page")
            self.assertEqual((self.snapshot_run / "baseline/frontend/app/pages/group/data/index.vue").read_bytes(), b"data page")
            typecheck = "vue-tsc --noEmit" in args[0][-1]
            diagnostic = b"app/page.vue(1,1): error TS2322: Inherited fixture error.\n" if typecheck else b""
            status = 2 if typecheck else 0
            return Mock(stdout=io.BytesIO(diagnostic), wait=Mock(return_value=status), poll=Mock(return_value=status))

        with (patch.object(builder, "STATE_ROOT", self.root / "state"),
              patch.object(builder, "source_files", return_value=files),
              patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.root / "cache")}),
              patch.object(builder, "disk_directory", side_effect=lambda p: p.mkdir(parents=True, exist_ok=True)),
              patch.object(builder, "baseline_archive", side_effect=baseline_archive),
              patch.object(builder.subprocess, "check_output", return_value="sha256:fixture\n"),
              patch.object(builder.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)),
              patch.object(builder.subprocess, "Popen", side_effect=process) as popen,
              patch.object(builder.shutil, "copytree"), contextlib.redirect_stdout(io.StringIO())):
            release = builder.build(self.root)
        self.assertIsInstance(release, Path)
        manifest = json.loads((release / "manifest.json").read_text())
        self.assertEqual(manifest["source_commit"], self.git("rev-parse", "HEAD").strip())
        self.assertTrue(manifest["uncommitted"])
        self.assertEqual(manifest["base_commit"], builder.BASE_COMMIT)
        self.assertEqual(manifest["frontend_tests"]["vitest"]["scope"], "all")
        typecheck = manifest["frontend_tests"]["typecheck"]
        self.assertFalse(typecheck["passed"])
        self.assertTrue(typecheck["baseline_inherited"])
        self.assertEqual(typecheck["new_errors"], 0)
        commands = [call.args[0][-1] for call in popen.call_args_list]
        self.assertTrue(any(command.endswith("pnpm exec vitest run") for command in commands))
        self.assertFalse(any("vitest run app/" in command for command in commands))
        directories = [call.args[0][3] for call in popen.call_args_list]
        self.assertIn("/build/source/client", directories)
        self.assertIn("/build/baseline/frontend", directories)
        self.assertEqual(list((self.root / "cache/agent-test-runs").iterdir()), [])

    def test_package_returns_printed_result_without_external_calls(self):
        release = self.root / "release"
        release.mkdir()
        manifest = {"release_id": "identity-fixture", "image_tag": "foodie:identity-fixture",
                    "frontend_build": True}
        builder.write_manifest(release, manifest)
        for name in ("rollout.py", "audit.py"):
            self.write("deploy/identity/" + name, "# fixture")
        rollout = Mock()
        rollout.validate_release.return_value = (manifest, None)
        output = io.StringIO()
        with (patch.object(packaging, "REPO_ROOT", self.root),
              patch.object(packaging.importlib.util, "module_from_spec", return_value=rollout),
              patch.object(packaging.importlib.util, "spec_from_file_location") as spec,
              contextlib.redirect_stdout(output)):
            result = packaging.package(release)
        self.assertEqual(result, json.loads(output.getvalue()))
        self.assertTrue(Path(result["archive"]).is_file())
        self.assertEqual(result["release_id"], manifest["release_id"])
        spec.return_value.loader.exec_module.assert_called_once_with(rollout)


if __name__ == "__main__":
    unittest.main()
