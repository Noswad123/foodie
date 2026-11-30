"""Offline checks for identity release inputs and source distribution."""
from collections import Counter
import json
import os
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_identity_release as builder
import source_contract as contract
from generate_identity_assets import SIZES


class IdentityReleaseTests(unittest.TestCase):
    def setUp(self):
        cache = Path(os.environ["TMPDIR"])
        builder.disk_directory(cache)
        self.temp = tempfile.TemporaryDirectory(prefix="foodie-identity-test-", dir=cache)
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)

    def test_private_and_build_paths_excluded(self):
        for name in (".git/config", ".env", "frontend/.env.local", "data/users.json",
                     "frontend/node_modules/x.js", "frontend/.nuxt/x", "frontend/.output/x",
                     "backup.sqlite", "credentials/token", "key.pem", "../escape",
                      "/absolute", "frontend/public/foodie-source.tar.gz", "dev/data/users.json",
                      "server/dev/data/users.json", "server/tests/.temp/private.zip",
                      "server/tests/data/private.zip", "server/tests/data/private.txt",
                      "server/tests/data/backups/private.zip", "backups/private.zip"):
            self.assertFalse(builder.allowed_source(name), name)
        self.assertTrue(builder.allowed_source("frontend/pnpm-lock.yaml"))

    def test_application_data_paths_are_source_in_both_layouts(self):
        for prefix in ("client/app/", "frontend/app/"):
            for suffix in ("pages/group/data/index.vue", "pages/group/data/tools.vue",
                           "pages/backups/index.vue"):
                self.assertTrue(builder.allowed_source(prefix + suffix))
            for suffix in ("data/.env", "data/credentials/token", "data/.git/config"):
                self.assertFalse(builder.allowed_source(prefix + suffix))

    def test_fixture_allowance_is_explicit_and_has_no_implicit_checkout_dependency(self):
        name = "server/tests/data/backups/canonical.zip"
        self.assertFalse(builder.allowed_source(name))
        self.assertTrue(builder.allowed_source(name, {name: "fixture blob"}))
        self.assertFalse(builder.allowed_source("server/tests/data/private.zip", {name: "fixture blob"}))
        self.assertFalse(builder.allowed_source("dev/data/private.zip", {"dev/data/private.zip"}))

    def test_identity_deterministic_and_sensitive(self):
        a = {"a": b"x", "b": b"y"}
        self.assertEqual(builder.identity(a), builder.identity(dict(reversed(list(a.items())))))
        self.assertNotEqual(builder.identity(a), builder.identity({**a, "b": b"z"}))

    def test_source_archive_closure_and_determinism(self):
        files = builder.source_files()
        required = {".dockerignore", "upstream/mealie/LICENSE", "client/package.json",
                     "client/pnpm-lock.yaml", "server/uv.lock", "server/pyproject.toml",
                     "server/docker/Dockerfile", "deploy/identity/Dockerfile",
                      "upstream/mealie/backend-baseline.json", "upstream/mealie/provenance.json",
                      "upstream/mealie/test-fixtures.json", "server/tests/data/__init__.py",
                     "scripts/source_contract.py", "scripts/build_foodie.py",
                    "scripts/build_identity_release.py", "scripts/foodie_paths.py",
                    "scripts/generate_identity_assets.py", "identity-build-env.json",
                     "README-Foodie-source.md", "Foodie-identity.env", "source-metadata.json",
                     "client/app/components/global/BaseFoodieSource.vue",
                     "server/src/routes/spa/manifest.py"}
        self.assertTrue(required <= files.keys(), required - files.keys())
        fixtures = contract.fixture_inventory(builder.REPO_ROOT, files)
        self.assertTrue(all(builder.allowed_source(name, fixtures) for name in files))
        self.assertIn(b"docker build --platform linux/amd64 -f server/docker/Dockerfile --target production", files["README-Foodie-source.md"])
        self.assertFalse(any(name.startswith(("frontend/", "app/mealie/")) for name in files))
        self.assertIn(b"dst=/app/branding,readonly", files["README-Foodie-source.md"])
        env = dict(line.split("=", 1) for line in files["Foodie-identity.env"].decode().splitlines())
        self.assertEqual(env, builder.ENV)
        self.assertEqual(json.loads(files["identity-build-env.json"]), builder.ENV)
        a, b = self.run / "a.tar.gz", self.run / "b.tar.gz"
        builder.source_archive(files, a)
        builder.source_archive(files, b)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        with tarfile.open(a) as archive:
            self.assertEqual(set(archive.getnames()), set(files))
            for item in archive:
                self.assertTrue(item.isfile())
                self.assertEqual(archive.extractfile(item).read(), files[item.name])

    def test_source_archive_contains_complete_nuxt_pages_and_canonical_test_data(self):
        files = builder.source_files()
        pages = {p.relative_to(builder.REPO_ROOT).as_posix()
                 for p in (builder.REPO_ROOT / "client/app/pages").rglob("*.vue")}
        self.assertEqual({name for name in files if name.startswith("client/app/pages/")
                          and name.endswith(".vue")}, pages)
        data_pages = {name for name in pages if name.startswith("client/app/pages/group/data/")}
        self.assertEqual(len(data_pages), 9)
        self.assertTrue(data_pages <= files.keys())
        for name in data_pages:
            self.assertTrue(builder.allowed_source(name.replace("client/", "frontend/", 1)))
        fixtures = contract.fixture_inventory(builder.REPO_ROOT, files)
        self.assertEqual(len(fixtures), 47)
        self.assertEqual(sum(name.endswith(".zip") for name in fixtures), 18)
        self.assertIn("server/tests/data/__init__.py", fixtures)
        self.assertEqual({name: contract.blob_id(files[name]) for name in fixtures}, fixtures)
        archive_path = self.run / "complete-source.tar.gz"
        builder.source_archive(files, archive_path)
        with tarfile.open(archive_path) as archive:
            self.assertTrue(pages | fixtures.keys() <= set(archive.getnames()))
            for name, blob in fixtures.items():
                self.assertEqual(contract.blob_id(archive.extractfile(name).read()), blob)

    def test_dockerfile_allowlist(self):
        text = (builder.REPO_ROOT / "deploy/identity/Dockerfile").read_text()
        instructions = [line.split()[0] for line in text.splitlines() if line and not line.startswith(" ")]
        self.assertTrue(set(instructions) <= {"FROM", "ARG", "LABEL", "ENV", "COPY"})
        self.assertEqual(text.splitlines()[0], "FROM " + builder.BASE_IMAGE)
        self.assertEqual(instructions.count("COPY"), 3)
        self.assertIn("COPY backend/manifest.py /opt/mealie/lib/python3.14/site-packages/mealie/routes/spa/manifest.py", text)
        for key, value in builder.ENV.items():
            if key.startswith("THEME_"):
                self.assertRegex(value, r"^#[0-9A-F]{6}$")
                self.assertIn(key + '="' + value + '"', text)
            else:
                self.assertIn(key + "=" + value, text)
        self.assertEqual({k for k in builder.ENV if k.startswith("THEME_")}, {
            "THEME_LIGHT_PRIMARY", "THEME_LIGHT_ACCENT", "THEME_LIGHT_SECONDARY",
            "THEME_DARK_PRIMARY", "THEME_DARK_ACCENT", "THEME_DARK_SECONDARY"})

    def test_manifest_inventory(self):
        (self.run / "payload").write_bytes(b"payload")
        manifest = {"release_id": "identity-test"}
        builder.write_manifest(self.run, manifest)
        self.assertEqual(set(manifest["files"]), {"payload"})
        self.assertEqual(manifest["files"]["payload"]["bytes"], 7)
        self.assertEqual(json.loads((self.run / "manifest.json").read_text()), manifest)

    def test_typecheck_normalization_ignores_locations_not_messages(self):
        a = builder.diagnostic_key("/build/baseline/frontend/app/x.vue(12,4): error TS2322: Type 'null' is not assignable.")
        b = builder.diagnostic_key("\x1b[31m/build/source/client/app/x.vue(99,1): error TS2322: Type 'null' is not assignable.\x1b[0m")
        self.assertEqual(a, b)
        self.assertEqual(a, builder.diagnostic_key("client/app/x.vue(2,3): error TS2322: Type 'null' is not assignable."))
        self.assertIsNone(builder.diagnostic_key("  Type 'null' is not assignable."))
        self.assertNotEqual(a, builder.diagnostic_key("app/x.vue(12,4): error TS2322: Another message."))

    def test_typecheck_comparison_detects_new_and_increased_counts(self):
        a, b = ("app/a.vue", "TS2322", "same error"), ("app/b.vue", "TS1234", "new error")
        inherited = builder.compare_typechecks(Counter({a: 2}), Counter({a: 2}))
        self.assertEqual((inherited["baseline_errors"], inherited["modified_errors"], inherited["new_errors"]), (2, 2, 0))
        self.assertEqual(builder.compare_typechecks(Counter({a: 2}), Counter({a: 1}))["new_errors"], 0)
        self.assertEqual(builder.compare_typechecks(Counter({a: 2}), Counter({a: 3, b: 1}))["new_errors"], 2)
        self.assertEqual(builder.compare_typechecks(Counter(), Counter())["new_errors"], 0)

    def test_cleanup_failure_preserves_run(self):
        owned = self.run / "owned"
        owned.mkdir()
        failed = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"daemon unavailable")
        with patch.object(builder.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "preserved run"):
                builder.cleanup_run("unique-test-container", owned)
        self.assertTrue(owned.exists())
        missing = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"No such container")
        with patch.object(builder.subprocess, "run", return_value=missing):
            builder.cleanup_run("unique-test-container", owned)
        self.assertFalse(owned.exists())

    def test_generated_png_sizes_and_maskable_alpha(self):
        public = builder.REPO_ROOT / "client/public"
        sizes = {**SIZES, "branding/foodie-social.png": (1200, 630)}
        sizes.update({f"icons/android-chrome-maskable-{s}x{s}.png": s for s in (192, 512)})
        for name, size in sizes.items():
            data = (public / name).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width, height, depth, color = struct.unpack(">IIBB", data[16:26])
            self.assertEqual((width, height), size if isinstance(size, tuple) else (size, size), name)
            if "maskable" in name:
                # RGB output has no alpha channel; RGBA must encode every alpha as 255.
                self.assertIn(color, (2, 6))
                self.assertEqual(depth, 8)
                if color == 6:
                    chunks, offset = [], 8
                    while offset < len(data):
                        length = struct.unpack(">I", data[offset:offset + 4])[0]
                        if data[offset + 4:offset + 8] == b"IDAT":
                            chunks.append(data[offset + 8:offset + 8 + length])
                        offset += length + 12
                    raw = zlib.decompress(b"".join(chunks))
                    stride, prior = width * 4, bytearray(width * 4)
                    for row in range(height):
                        start = row * (stride + 1)
                        filt = raw[start]
                        decoded = bytearray(raw[start + 1:start + 1 + stride])
                        for x in range(stride):
                            left = decoded[x - 4] if x >= 4 else 0
                            up = prior[x]
                            ul = prior[x - 4] if x >= 4 else 0
                            p = left + up - ul
                            paeth = min((left, up, ul), key=lambda v: abs(p - v))
                            decoded[x] = (decoded[x] + (0, left, up, (left + up) // 2, paeth)[filt]) & 255
                        self.assertTrue(all(a == 255 for a in decoded[3::4]))
                        prior = decoded
        ico = (public / "favicon.ico").read_bytes()
        self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
        count = struct.unpack("<H", ico[4:6])[0]
        self.assertEqual({ico[6 + i * 16] for i in range(count)}, {16, 32, 48})


if __name__ == "__main__":
    unittest.main()
