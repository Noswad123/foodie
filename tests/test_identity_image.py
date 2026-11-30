"""Opt-in integration tests: isolated app data, no live volumes or credentials."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import urllib.request
import uuid
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("FOODIE_IDENTITY_TEST_IMAGE")
RELEASE = os.environ.get("FOODIE_IDENTITY_TEST_RELEASE")
CHROME = Path.home() / ".cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell"


@unittest.skipUnless(IMAGE and RELEASE, "Opt-in custom-image integration test")
class IdentityImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="identity-image-", dir=os.environ["TMPDIR"])
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        for name in ("data", "tmp"):
            (cls.root / name).mkdir(mode=0o700)
        cls.container = "foodie-identity-test-" + uuid.uuid4().hex
        cls.addClassCleanup(lambda: subprocess.run(
            ["docker", "rm", "--force", cls.container], stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, check=True))
        cls.release = Path(RELEASE)
        cls.manifest = json.loads((cls.release / "manifest.json").read_text())
        cls.origin = "http://127.0.0.1:19925"
        subprocess.run([
            "docker", "run", "--detach", "--name", cls.container,
            "--label", "io.foodie.test=" + cls.container,
            "--memory", "768m", "--memory-swap", "1536m", "--cpus", "1",
            "--log-driver", "json-file", "--log-opt", "max-size=1m", "--log-opt", "max-file=1",
            "--publish", "127.0.0.1:19925:9000",
            "--mount", f"type=bind,src={cls.root / 'data'},dst=/app/data",
            "--mount", f"type=bind,src={cls.root / 'tmp'},dst=/tmp",
            "--env", "PUID=" + str(os.getuid()), "--env", "PGID=" + str(os.getgid()),
            "--env", "ALLOW_SIGNUP=false", "--env", "DB_ENGINE=sqlite",
            "--env", "BASE_URL=" + cls.origin, "--env", "HOST_IP=", "--env", "TMPDIR=/tmp",
            IMAGE,
        ], check=True, stdout=subprocess.DEVNULL)
        for _ in range(120):
            try:
                with urllib.request.urlopen(cls.origin + "/api/app/about", timeout=2) as response:
                    if response.status == 200:
                        return
            except Exception:
                pass
            time.sleep(1)
        raise RuntimeError("Disposable identity application did not become ready")

    def test_api_identity_manifest_and_assets(self):
        spec = importlib.util.spec_from_file_location("rollout_image_test", ROOT / "deploy/identity/rollout.py")
        rollout = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rollout)
        result = rollout.audit(ROOT / "deploy/identity", container=self.container,
                               expected=rollout.expectations(self.manifest), http=True)
        self.assertTrue(result["identity_verified"])

    def test_read_only_database_audit(self):
        result = subprocess.run([
            "docker", "exec", "-i", "--env", "TESTING=false",
            "--env", "SQLITE_MIGRATE_JOURNAL_WAL=false", self.container,
            "/opt/mealie/bin/python", "-B", "-",
        ], input=(ROOT / "deploy/identity/audit.py").read_bytes(), stdout=subprocess.PIPE, check=True)
        audit = json.loads(result.stdout)
        self.assertNotIn("error", audit)
        self.assertEqual(audit["recipes"], 0)
        self.assertEqual(audit["admins"], 1)

    def test_z_stopped_app_has_matching_read_only_cold_audit(self):
        spec = importlib.util.spec_from_file_location("rollout_cold_test", ROOT / "deploy/identity/rollout.py")
        rollout = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rollout)
        before = rollout.audit(ROOT / "deploy/identity", container=self.container)
        volume = "foodie-cold-test-" + uuid.uuid4().hex
        subprocess.run(["docker", "volume", "create", "--label", "io.foodie.test=" + self.container,
                        "--opt", "type=none", "--opt", "o=bind", "--opt",
                        "device=" + str(self.root / "data"), volume],
                       check=True, stdout=subprocess.DEVNULL)
        self.addClassCleanup(lambda: subprocess.run(
            ["docker", "volume", "rm", volume], check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        subprocess.run(["docker", "stop", self.container], check=True, stdout=subprocess.DEVNULL)
        with patch.object(rollout, "VOLUME", volume):
            cold = rollout.audit(ROOT / "deploy/identity", image=self.manifest["base_image"])
        self.assertEqual(cold, before)

    @unittest.skipUnless(CHROME.is_file(), "Uses an existing cached Chromium only")
    def test_browser_login_wordmarks_light_and_dark(self):
        # The login wordmark sits on a navy toolbar in either application theme.
        expected = {"light": ("foodie-logo-dark.svg", "rgb(255, 248, 234)"),
                    "dark": ("foodie-logo-dark.svg", "rgb(11, 29, 39)")}
        for mode, (filename, background) in expected.items():
            with self.subTest(mode=mode):
                profile = self.root / ("browser-" + mode)
                profile.mkdir(mode=0o700)
                process = subprocess.Popen([
                    str(CHROME), "--headless", "--no-sandbox", "--disable-gpu",
                    "--disable-background-networking", "--disable-sync", "--no-first-run",
                    "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
                    "--remote-allow-origins=*", "--user-data-dir=" + str(profile), "about:blank",
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env=dict(os.environ, TMPDIR=str(self.root / "tmp")))
                try:
                    endpoint = profile / "DevToolsActivePort"
                    for _ in range(100):
                        if endpoint.exists():
                            break
                        time.sleep(0.1)
                    port = endpoint.read_text().splitlines()[0]
                    result = subprocess.run([
                        "node", str(ROOT / "tests/identity_browser_probe.mjs"), port, self.origin, mode,
                    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=40, check=True)
                    info = json.loads(result.stdout)
                    self.assertTrue(info["logoLoaded"], info)
                    self.assertGreater(info["logoWidth"], 100, info)
                    self.assertIn(filename, info["logo"], info)
                    self.assertIn("Foodie", info["title"], info)
                    self.assertNotIn("Mealie", info["headings"], info)
                    self.assertTrue(info["sourceLink"], info)
                    self.assertEqual(info["background"], background, info)
                    self.assertEqual(info["logoSurface"], "rgb(20, 44, 56)", info)
                    self.assertEqual(info["fixtureLoginStatus"], 200, info)
                    self.assertTrue(info["desktopHeader"]["loaded"], info)
                    self.assertIn("foodie-logo-dark.svg", info["desktopHeader"]["src"], info)
                    self.assertTrue(info["mobileHeader"]["loaded"], info)
                    self.assertIn("foodie-icon.svg", info["mobileHeader"]["src"], info)
                finally:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    unittest.main()
