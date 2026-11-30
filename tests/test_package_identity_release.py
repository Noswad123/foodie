"""The handoff must retain the exact already-built application payload."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tarfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import package_identity_release as packaging


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.payload = self.root / "frontend.js"
        self.payload.write_bytes(b"built-application")
        self.manifest = {"files": {"frontend.js": {
            "bytes": self.payload.stat().st_size,
            "sha256": hashlib.sha256(self.payload.read_bytes()).hexdigest(),
        }}}
        (self.root / "manifest.json").write_text(json.dumps(self.manifest))
        (self.root / "SHA256SUMS").write_text("manifest inventory")

    def test_unchanged_payload_accepted(self):
        packaging.verify_existing_inventory(self.root, self.manifest)

    def test_changed_built_payload_not_silently_rehashed(self):
        self.payload.write_bytes(b"unexpected-edit")
        with self.assertRaises(ValueError):
            packaging.verify_existing_inventory(self.root, self.manifest)

    def test_unreviewed_file_not_added_to_package(self):
        (self.root / "unexpected.json").write_text("unreviewed")
        with self.assertRaises(ValueError):
            packaging.verify_existing_inventory(self.root, self.manifest)

    def test_build_mtime_survives_for_http_cache_validators(self):
        archive_path = self.root / "test.tar"
        with tarfile.open(archive_path, "w") as archive:
            entry = packaging.archive_entry(self.payload, self.root, archive)
        self.assertEqual(entry.mtime, int(self.payload.stat().st_mtime))
        self.assertNotEqual(entry.mtime, 0)
        self.assertEqual(entry.mode, 0o600)

    def test_copied_application_payload_is_runtime_readable(self):
        with tarfile.open(self.root / "modes.tar", "w") as archive:
            for name in ("frontend", "backend", "branding"):
                directory = self.root / name
                directory.mkdir(mode=0o700)
                payload = directory / "asset"
                payload.write_bytes(b"public-code-or-artwork")
                payload.chmod(0o600)
                self.assertEqual(packaging.archive_entry(directory, self.root, archive).mode, 0o755)
                self.assertEqual(packaging.archive_entry(payload, self.root, archive).mode, 0o644)

    def test_normal_interpreter_cli_packages_without_polluting_release(self):
        # Run the real CLI and validator with bytecode enabled. Copy helper
        # sources so all normal Python import caches remain disposable too.
        checkout = self.root / "checkout"
        scripts = checkout / "scripts"
        scripts.mkdir(parents=True)
        tools = checkout / "deploy/identity"
        tools.mkdir(parents=True)
        for name in ("release_foodie.py", "package_identity_release.py", "build_identity_release.py", "foodie_paths.py", "source_contract.py"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        for name in ("rollout.py", "audit.py", "Dockerfile"):
            shutil.copyfile(ROOT / "deploy/identity" / name, tools / name)
        release = self.root / "release"
        release.mkdir(mode=0o700)
        payload = {"Dockerfile": (tools / "Dockerfile").read_bytes(),
                   "backend/manifest.py": b"# fixture", "frontend/foodie-source.tar.gz": b"source"}
        for name in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg"):
            payload["branding/" + name] = b"<svg/>"
        for name in ("android-chrome-192x192.png", "android-chrome-512x512.png",
                     "android-chrome-maskable-192x192.png", "android-chrome-maskable-512x512.png"):
            payload["frontend/icons/" + name] = b"fixture"
        for name, data in payload.items():
            path = release / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        import build_identity_release as builder
        manifest = {"release_id": "identity-" + "a" * 20, "image_tag": "foodie:identity-" + "a" * 20,
                    "base_image": builder.BASE_IMAGE, "base_commit": builder.BASE_COMMIT,
                    "source_sha256": builder.digest(b"source"), "snapshot_sha256": "b" * 64,
                    "backend_version": "v3.31.0", "platform": "linux/amd64", "frontend_build": True,
                    "frontend_tests": {"vitest": {"passed": True}, "typecheck": {"passed": True}}}
        builder.write_manifest(release, manifest)
        env = dict(os.environ)
        for key in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX", "PYTHONPATH"):
            env.pop(key, None)
        env["FOODIE_STATE_DIR"] = str(self.root / "state")
        result = subprocess.run([sys.executable, str(scripts / "release_foodie.py"), "package", str(release)],
                                env=env, check=True, capture_output=True, text=True, timeout=30)
        packaged = json.loads(result.stdout)
        self.assertTrue(Path(packaged["archive"]).is_file())
        self.assertFalse((release / "__pycache__").exists())
        # Prove this was not masked by the test runner's own -B/environment.
        self.assertTrue((scripts / "__pycache__").is_dir())
        packaging.verify_existing_inventory(release, json.loads((release / "manifest.json").read_text()))


if __name__ == "__main__":
    unittest.main()
