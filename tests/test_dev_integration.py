"""Opt-in disposable Docker HMR smoke test; never invokes foodie-dev or production.

Run with FOODIE_DEV_SMOKE=1 python -B -m unittest discover -s tests
-p test_dev_integration.py -v. Only already-cached container/browser images are used.
"""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid


ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
CHROME = Path.home() / ".cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell"


def disk_backed(path):
    filesystem = subprocess.run(
        ["findmnt", "--target", str(path), "--noheadings", "--output", "FSTYPE"],
        check=True, capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    if not filesystem or filesystem in {"tmpfs", "ramfs", "devtmpfs"}:
        raise RuntimeError(f"Test storage is not verified disk-backed: {path} ({filesystem})")
    if shutil.disk_usage(path).free < 8 * 1024**3:
        raise RuntimeError(f"Test storage needs at least 8 GiB free: {path}")


@unittest.skipUnless(os.environ.get("FOODIE_DEV_SMOKE") == "1", "Set FOODIE_DEV_SMOKE=1 for disposable Docker smoke")
class DevIntegrationTests(unittest.TestCase):
    def test_disposable_hmr_stack(self):
        disk_backed(CACHE)
        self.assertTrue(CHROME.is_file(), "Actual HMR smoke requires the existing cached Chromium")
        self.assertIsNotNone(shutil.which("node"), "Actual HMR smoke requires host Node")
        docker_root = Path(subprocess.run(
            ["docker", "info", "--format", "{{.DockerRootDir}}"],
            check=True, capture_output=True, text=True, timeout=20,
        ).stdout.strip())
        disk_backed(docker_root)
        runs = CACHE / "agent-test-runs"
        runs.mkdir(exist_ok=True)
        disk_backed(runs)
        temporary = tempfile.TemporaryDirectory(prefix="foodie-dev-smoke-", dir=runs)
        run = Path(temporary.name)

        def cleanup_directory():
            temporary.cleanup()
            self.assertFalse(run.exists(), f"Run directory cleanup failed: {run}")
            print("Smoke run directory cleanup verified", flush=True)

        self.addCleanup(cleanup_directory)
        # Let unittest execute registered cleanups on a catchable termination too.
        def interrupted(signum, frame):
            raise KeyboardInterrupt(f"Smoke interrupted by signal {signum}")

        previous_handler = signal.signal(signal.SIGTERM, interrupted)
        self.addCleanup(signal.signal, signal.SIGTERM, previous_handler)
        tmp = run / "tmp"
        tmp.mkdir(mode=0o700)
        env = dict(os.environ, TMPDIR=str(tmp), FOODIE_DEV_UID=str(os.getuid()),
                   FOODIE_DEV_GID=str(os.getgid()), PYTHONDONTWRITEBYTECODE="1")
        project = "foodie-dev-smoke-" + uuid.uuid4().hex
        config = json.loads((ROOT / "deploy/dev/compose.json").read_text())
        config["name"] = project
        names = []
        for key in config["volumes"]:
            name = project + "_" + key
            names.append(name)
            config["volumes"][key] = {"name": name}
        services = config["services"]
        for service in services.values():
            service["pull_policy"] = "never"
            service["logging"] = {"driver": "json-file", "options": {"max-size": "1m", "max-file": "1"}}
            subprocess.run(["docker", "image", "inspect", service["image"]],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=env, timeout=20)
        frontend = services["frontend"]
        source_app = ROOT / "client/app"
        source_files = list(source_app.rglob("*"))
        self.assertFalse(any(path.is_symlink() for path in source_files), "Do not copy source symlinks outside app/")
        source_bytes = sum(path.stat().st_size for path in source_files if path.is_file())
        self.assertLess(source_bytes, 64 * 1024**2, "Unexpectedly large app/ source copy")
        disk_backed(run)
        copied_app = run / "app"
        shutil.copytree(source_app, copied_app)
        login = copied_app / "pages/login.vue"
        original_login = login.read_text()
        marker_v1 = '<span hidden data-foodie-hmr="v1">v1</span>'
        self.assertEqual(original_login.count("    <v-progress-circular"), 1)
        login.write_text(original_login.replace("    <v-progress-circular", f"    {marker_v1}\n    <v-progress-circular", 1))
        app_mount = next(mount for mount in frontend["volumes"]
                         if isinstance(mount, dict) and mount["target"] == "/client/app")
        self.assertTrue(app_mount["read_only"])
        app_mount["source"] = str(copied_app)
        print(f"Smoke copied only frontend app/: {source_bytes / 1024**2:.1f} MiB; container mount remains read-only", flush=True)
        frontend.update(mem_limit="4g", memswap_limit="6g", cpus=4)
        frontend["ports"] = [{"target": 3000, "published": "0", "host_ip": "127.0.0.1"}]
        backend = services["mealie"]
        backend.update(mem_limit="1g", memswap_limit="1g", cpus=1)
        backend.pop("ports", None)
        # Backend libraries' temporary files must also stay on a disposable disk volume.
        backend["environment"]["TMPDIR"] = "/app/data/smoke-tmp"
        services["init"]["entrypoint"] = [
            "sh", "-ec", "sh /dev-init.sh; mkdir -p /data/smoke-tmp; chown 911:911 /data/smoke-tmp",
        ]
        compose_file = run / "compose.json"
        compose_file.write_text(json.dumps(config))
        compose = ["docker", "compose", "--project-name", project,
                   "--project-directory", str(ROOT), "--env-file", os.devnull,
                   "--file", str(compose_file)]

        def command(arguments, timeout=30):
            result = subprocess.run(arguments, env=env, cwd=ROOT, capture_output=True,
                                    text=True, timeout=timeout)
            if result.returncode:
                # Do not print backend logs, environment dumps, or fixture credentials.
                raise AssertionError(f"{arguments[:2]} failed ({result.returncode}): "
                                     + (result.stdout + result.stderr)[-12000:])
            return result.stdout

        def cleanup():
            command(compose + ["down", "--volumes", "--timeout", "20"], timeout=90)
            containers = command(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=" + project])
            volumes = set(command(["docker", "volume", "ls", "--format", "{{.Name}}"]).splitlines())
            networks = command(["docker", "network", "ls", "-q", "--filter", "label=com.docker.compose.project=" + project])
            if containers.strip() or volumes.intersection(names) or networks.strip():
                raise AssertionError(f"Cleanup failed for disposable project {project}")
            print(f"Smoke cleanup verified: {project}, {len(names)} unique volumes and network", flush=True)

        # Registered before up, including partial startup failures. subprocess.run waits
        # for its children; Compose down stops container children before volume removal.
        self.addCleanup(cleanup)
        print(f"Starting disposable smoke project {project}", flush=True)
        started = time.monotonic()
        try:
            command(compose + ["up", "--detach", "--pull", "never", "--no-build"], timeout=180)
            container = command(compose + ["ps", "-q", "mealie"]).strip()
            self.assertEqual(command(["docker", "inspect", "--format", "{{.State.Health.Status}}", container]).strip(), "healthy")
            port = command(compose + ["port", "frontend", "3000"]).strip()
            self.assertTrue(port.startswith("127.0.0.1:"), port)
            origin = "http://" + port

            def get(path):
                with urllib.request.urlopen(origin + path, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    return response.read(2 * 1024 * 1024).decode()

            deadline = started + 300
            while True:
                status = command(compose + ["ps", "--all", "frontend", "--format", "{{.State}}"]).strip()
                self.assertNotEqual(status, "exited", "Frontend exited during startup")
                try:
                    page = get("/login")
                    break
                except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                    if isinstance(error, urllib.error.HTTPError):
                        error.close()
                    if time.monotonic() >= deadline:
                        self.fail("Frontend /login not ready within five minutes of startup")
                    time.sleep(2)
            self.assertIn("Foodie", page)
            self.assertIn("/_nuxt/@vite/client", page)
            self.assertNotIn("livecloud", page.lower())
            self.assertNotIn("https://foodie.", page.lower())
            for key in ("API_URL", "NUXT_API_URL"):
                self.assertEqual(frontend["environment"][key], "http://mealie:9000")
            self.assertEqual(json.loads(get("/api/app/about"))["brandingName"], "Foodie")
            self.assertIn("<svg", get("/branding/foodie-logo-dark.svg"))
            self.assertIn("WebSocket", get("/_nuxt/@vite/client"))
            print("Smoke HTTP passed: healthy backend, /login, proxied Foodie API, SVG, Vite dev client", flush=True)

            if CHROME.is_file() and shutil.which("node"):
                profile = run / "browser"
                browser = subprocess.Popen([
                    str(CHROME), "--headless", "--no-sandbox", "--disable-gpu",
                    "--disable-dev-shm-usage", "--disable-background-networking", "--disable-sync",
                    "--no-first-run", "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
                    "--remote-allow-origins=*", "--user-data-dir=" + str(profile), "about:blank",
                ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    endpoint = profile / "DevToolsActivePort"
                    for _ in range(100):
                        if endpoint.exists():
                            break
                        time.sleep(0.1)
                    browser_port = endpoint.read_text().splitlines()[0]

                    def container_states():
                        ids = command(compose + ["ps", "-q", "frontend", "mealie"]).split()
                        self.assertEqual(len(ids), 2)
                        return command(["docker", "inspect", "--format",
                                        "{{.Id}} {{.State.Pid}} {{.State.StartedAt}} {{.RestartCount}}", *sorted(ids)])

                    before = container_states()
                    ready = run / "hmr-ready.json"
                    probe = subprocess.Popen([
                        "node", str(ROOT / "tests/dev_hmr_probe.mjs"), browser_port, origin, str(ready),
                    ], env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    try:
                        deadline = time.monotonic() + 60
                        while not ready.exists():
                            if probe.poll() is not None:
                                stdout, stderr = probe.communicate(timeout=5)
                                self.fail("HMR probe exited before initial render: " + (stdout + stderr)[-4000:])
                            if time.monotonic() >= deadline:
                                self.fail("HMR probe did not render initial v1 marker within 60 seconds")
                            time.sleep(0.1)
                        initial = json.loads(ready.read_text())
                        self.assertEqual(initial["marker"], "v1")
                        self.assertEqual(login.read_text().count(marker_v1), 1)
                        login.write_text(login.read_text().replace(marker_v1, '<span hidden data-foodie-hmr="v2">v2</span>'))
                        stdout, stderr = probe.communicate(timeout=60)
                        self.assertEqual(probe.returncode, 0, (stdout + stderr)[-4000:])
                        hmr = json.loads(stdout)
                        self.assertEqual(hmr["marker"], "v2")
                        self.assertEqual(hmr["timeOrigin"], initial["timeOrigin"])
                        self.assertEqual(hmr["pageId"], initial["pageId"])
                        self.assertEqual(container_states(), before, "Backend/frontend PID, start time or restart count changed")
                        self.assertEqual((source_app / "pages/login.vue").read_text(), original_login)
                        print("Smoke actual HMR passed: copied login v1 -> v2 on same page, unchanged timeOrigin and container IDs/PIDs/start times/restart counts", flush=True)
                    finally:
                        if probe.poll() is None:
                            probe.terminate()
                            try:
                                probe.communicate(timeout=10)
                            except subprocess.TimeoutExpired:
                                probe.kill()
                                probe.communicate()
                        else:
                            probe.communicate()
                    info = json.loads(command([
                        "node", str(ROOT / "tests/identity_browser_probe.mjs"), browser_port, origin, "light",
                    ], timeout=150))
                    self.assertTrue(info["logoLoaded"], info)
                    self.assertIn("Foodie", info["title"])
                    self.assertTrue(info["sourceLink"], info)
                    self.assertEqual(info["fixtureLoginStatus"], 200)
                    self.assertTrue(info["desktopHeader"]["loaded"], info)
                    self.assertTrue(info["mobileHeader"]["loaded"], info)
                    print("Smoke Chromium passed: rendered login, fixture authentication, desktop/mobile wordmarks", flush=True)
                finally:
                    browser.terminate()
                    try:
                        browser.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        browser.kill()
                        browser.wait()
            else:
                self.fail("Cached Chromium or host Node disappeared before the required HMR check")

            result = command(compose + ["exec", "-T", "frontend", "/toolchain/node_modules/.bin/pnpm",
                                        "exec", "vitest", "run", "--maxWorkers=2"], timeout=180)
            summary = re.sub(r"\x1b\[[0-9;]*m", "", result)
            print("\n".join(line for line in summary.splitlines()
                            if re.match(r"\s*(Test Files|Tests|Duration)\s", line)), flush=True)
            self.assertIn("Test Files", result)
        except BaseException:
            # Deliberately omit backend logs: initial startup may log credentials.
            try:
                print("Smoke failure container states: " + command(compose + ["ps", "--all", "--format", "{{.Service}} {{.State}} {{.Health}}"]), flush=True)
                print("Smoke frontend diagnostics: " + command(compose + ["logs", "--no-color", "--tail", "40", "frontend"])[-8000:], flush=True)
            except Exception:
                print("Smoke diagnostics unavailable; proceeding with registered cleanup", flush=True)
            raise
        finally:
            # unittest normally runs these itself, but KeyboardInterrupt bypasses
            # its normal test completion path. Also stop containers in that case.
            self.doCleanups()


if __name__ == "__main__":
    unittest.main()
