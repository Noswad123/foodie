"""Offline cloud handoff and read-only Compose validation; no cloud calls."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import create_cloud_bundle as bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.configs = self.root / "deploy" / "gcloud"
        self.configs.mkdir(parents=True)
        for name in bundle.CONFIGS:
            (self.configs / name).write_text("configuration for " + name)
        (self.root / "secrets").mkdir()
        (self.root / "secrets" / "mealie-token").write_text("do-not-include-token-file")
        archive = self.root / "source.zip"
        archive.write_bytes(b"fake-backup-for-packaging-test")
        self.manifest = self.root / "source-manifest.json"
        self.manifest.write_text(json.dumps({"backupFile": str(archive),
            "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "recipeCountBefore": 145}))
        self.output = self.root / "handoff.tar.gz"

    def test_only_allowlisted_files_and_private_account_archive(self):
        manifest = bundle.package(self.manifest, self.output, self.configs)
        with tarfile.open(self.output, "r:gz") as archive:
            self.assertEqual(set(archive.getnames()), {
                "compose.yaml", "Caddyfile", "setup-vm.sh", "mealie-backup.zip",
                "manifest.json", "SHA256SUMS"})
            self.assertTrue(all(member.isfile() for member in archive.getmembers()))
            self.assertTrue(all(member.mode & 0o077 == 0 for member in archive.getmembers()))
            metadata = json.load(archive.extractfile("manifest.json"))
            self.assertEqual(metadata, manifest)
            self.assertEqual(metadata["hostname"], "foodie.jamal-dawson.com")
            self.assertEqual(metadata["recipe_count"], 145)
            self.assertFalse(metadata["restore_performed"])
            for line in archive.extractfile("SHA256SUMS").read().decode().splitlines():
                checksum, name = line.split("  ", 1)
                self.assertEqual(checksum, hashlib.sha256(archive.extractfile(name).read()).hexdigest())
            self.assertNotIn("do-not-include-token-file", archive.extractfile("manifest.json").read().decode())
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)

    def test_default_configs_come_from_checkout(self):
        bundle.package(self.manifest, self.output)
        with tarfile.open(self.output, "r:gz") as archive:
            for name in bundle.CONFIGS:
                self.assertEqual(archive.extractfile(name).read(),
                                 (ROOT / "deploy" / "gcloud" / name).read_bytes())

    def test_existing_bundle_never_overwritten(self):
        self.output.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            bundle.package(self.manifest, self.output, self.configs)
        self.assertEqual(self.output.read_bytes(), b"existing")

    def test_tampered_backup_fails_before_output(self):
        (self.root / "source.zip").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            bundle.package(self.manifest, self.output, self.configs)
        self.assertFalse(self.output.exists())

    def test_failed_archive_write_removes_only_owned_output(self):
        with patch.object(bundle.tarfile, "open", side_effect=OSError("fake failure")):
            with self.assertRaises(OSError):
                bundle.package(self.manifest, self.output, self.configs)
        self.assertFalse(self.output.exists())
        self.assertTrue((self.root / "source.zip").exists())


class DeploymentConfigTests(unittest.TestCase):
    def test_bootstrap_guards_and_syntax(self):
        script = ROOT / "deploy" / "gcloud" / "setup-vm.sh"
        subprocess.run(["bash", "-n", str(script)], check=True)
        source = script.read_text()
        for guard in ("project/project-id", "instance/name", "instance/zone", "sha256sum --check"):
            self.assertLess(source.index(guard), source.index("apt-get update"))
        self.assertNotIn("--profile public", source)
        self.assertIn("up -d --wait --wait-timeout 300 mealie", source)
        self.assertNotIn("usermod", source)

    def test_cloud_compose_private_default_and_explicit_proxy_gate(self):
        path = ROOT / "deploy" / "gcloud" / "compose.yaml"
        base = ["docker", "compose", "-f", str(path)]
        services = subprocess.check_output(base + ["config", "--services"], text=True).splitlines()
        self.assertEqual(services, ["mealie"])
        config = json.loads(subprocess.check_output(
            base + ["--profile", "public", "config", "--format", "json"], text=True))
        self.assertEqual(config["name"], "foodie-cloud")
        app = config["services"]["mealie"]
        self.assertEqual(app["ports"][0]["host_ip"], "127.0.0.1")
        self.assertEqual(app["environment"]["ALLOW_SIGNUP"], "false")
        self.assertEqual(app["environment"]["BASE_URL"], "https://foodie.jamal-dawson.com")
        self.assertEqual(app["environment"]["HOST_IP"], "172.30.50.3")
        self.assertEqual(int(app["mem_limit"]), 768 * 1024 * 1024)
        self.assertEqual(config["volumes"]["mealie-data"]["name"], "foodie-cloud_mealie-data")
        self.assertEqual(config["networks"]["web"]["ipam"]["config"][0]["subnet"], "172.30.50.0/24")
        proxy = config["services"]["caddy"]
        self.assertEqual(proxy["profiles"], ["public"])
        self.assertEqual(proxy["networks"]["web"]["ipv4_address"], "172.30.50.3")
        self.assertTrue(all("@sha256:" in service["image"] for service in config["services"].values()))

    def test_local_compose_requires_explicit_file_and_preserves_volume(self):
        path = ROOT / "deploy" / "local" / "compose.yaml"
        config = json.loads(subprocess.check_output(
            ["docker", "compose", "-f", str(path), "config", "--format", "json"], text=True))
        self.assertEqual(config["name"], "foodie")
        self.assertEqual(set(config["services"]), {"mealie"})
        self.assertEqual(config["volumes"]["mealie-data"]["name"], "foodie_mealie-data")
        app = config["services"]["mealie"]
        self.assertEqual(app["image"], "ghcr.io/mealie-recipes/mealie:v3.31.0")
        self.assertEqual(app["restart"], "no")
        self.assertEqual(app["ports"][0]["host_ip"], "127.0.0.1")
        self.assertEqual(int(app["ports"][0]["published"]), 9925)
        self.assertEqual(app["volumes"][0]["type"], "volume")
        self.assertEqual(app["volumes"][0]["source"], "mealie-data")


if __name__ == "__main__":
    unittest.main()
