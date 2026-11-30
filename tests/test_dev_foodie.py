"""Offline checks: no containers, downloads, credentials, or temporary files."""

import ast
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dev_foodie as dev


class DevWrapperTests(unittest.TestCase):
    def test_compose_commands_are_fixed_and_repo_relative(self):
        prefix = [
            "docker", "compose", "--project-name", "foodie-dev",
            "--project-directory", str(dev.REPO_ROOT), "--env-file", os.devnull,
            "--file", str(dev.COMPOSE_FILE),
        ]
        commands = {
            "up": ["up", "--detach"],
            "logs": ["logs", "--follow", "--tail", "100"],
            "down": ["down"],
            "check": ["config", "--quiet"],
            "test": ["run", "--rm", "--no-deps", "frontend", "test"],
            "lint": ["run", "--rm", "--no-deps", "frontend", "lint"],
        }
        for name, suffix in commands.items():
            with self.subTest(command=name), patch.object(dev.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0)
                self.assertEqual(dev.main([name]), 0)
                self.assertEqual(run.call_args.args[0], prefix + suffix)
                for call in run.call_args_list:
                    self.assertEqual(call.kwargs["cwd"], dev.REPO_ROOT)
                    self.assertEqual(call.kwargs["env"]["FOODIE_DEV_UID"], str(os.getuid()))
                    self.assertEqual(call.kwargs["env"]["FOODIE_DEV_GID"], str(os.getgid()))
                if name in {"test", "lint"}:
                    self.assertEqual(run.call_args_list[0].args[0], prefix + ["run", "--rm", "--no-deps", "init"])
                    self.assertEqual(run.call_count, 2)
                else:
                    self.assertEqual(run.call_count, 1)

    def test_down_never_deletes_volumes(self):
        with patch.object(dev.subprocess, "run") as run:
            run.return_value.returncode = 0
            dev.main(["down"])
            command = run.call_args.args[0]
            self.assertEqual(command[-1], "down")
            self.assertNotIn("-v", command)
            self.assertNotIn("--volumes", command)
            self.assertNotIn("prune", command)

    def test_exit_codes_and_failed_init_are_preserved(self):
        for name in ("up", "test", "lint"):
            with self.subTest(command=name), patch.object(dev.subprocess, "run") as run:
                run.return_value.returncode = 23
                self.assertEqual(dev.main([name]), 23)
                self.assertEqual(run.call_count, 1)
        with patch.object(dev.subprocess, "run") as run:
            run.side_effect = [subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 7)]
            self.assertEqual(dev.main(["test"]), 7)

    def test_no_arbitrary_commands_or_api_target(self):
        for args in (["exec"], ["up", "--api-url", "http://example.invalid"], ["down", "-v"]):
            with contextlib.redirect_stderr(io.StringIO()), patch.object(dev.subprocess, "run") as run:
                with self.assertRaises(SystemExit) as error:
                    dev.main(args)
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()

    def test_docker_missing_and_interrupt(self):
        with contextlib.redirect_stderr(io.StringIO()), patch.object(dev.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(SystemExit) as error:
                dev.main(["check"])
            self.assertEqual(error.exception.code, 1)
        with patch.object(dev.subprocess, "run", side_effect=KeyboardInterrupt):
            self.assertEqual(dev.main(["logs"]), 130)


class DevConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads(dev.COMPOSE_FILE.read_text())
        cls.services = cls.config["services"]
        cls.frontend = cls.services["frontend"]
        cls.backend = cls.services["mealie"]

    def test_pins_match_release_and_upstream(self):
        tree = ast.parse((dev.REPO_ROOT / "scripts/build_identity_release.py").read_text())
        constants = {
            node.targets[0].id: ast.literal_eval(node.value)
            for node in tree.body if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name) and node.targets[0].id in {"BASE_IMAGE", "ENV"}
        }
        self.assertEqual(self.backend["image"], constants["BASE_IMAGE"])
        for key, value in constants["ENV"].items():
            self.assertEqual(self.backend["environment"][key], value)
            if key.startswith("THEME_"):
                self.assertEqual(self.frontend["environment"][key], value)
        dockerfile = (dev.REPO_ROOT / "server/docker/Dockerfile").read_text()
        node = re.search(r"FROM (node:26@sha256:[0-9a-f]{64})", dockerfile).group(1)
        self.assertEqual(self.frontend["image"], node)
        self.assertEqual(self.services["init"]["image"], node)
        package = json.loads((dev.REPO_ROOT / "client/package.json").read_text())
        self.assertEqual(package["packageManager"], "pnpm@12.18.0")
        script = (dev.REPO_ROOT / "deploy/dev/frontend.sh").read_text()
        self.assertIn("npm install --prefix /toolchain --no-audit --no-fund pnpm@12.18.0", script)
        self.assertIn("pnpm install --frozen-lockfile --store-dir /dev-cache/pnpm", script)
        self.assertNotIn("--global", script)

    def test_project_ports_api_and_data_are_isolated(self):
        self.assertEqual(self.config["name"], "foodie-dev")
        self.assertEqual(set(self.services), {"init", "mealie", "frontend"})
        self.assertEqual(self.backend["ports"], ["127.0.0.1:9926:9000"])
        self.assertEqual(self.frontend["ports"], ["127.0.0.1:3000:3000"])
        self.assertEqual(self.backend["environment"]["ALLOW_SIGNUP"], "false")
        self.assertEqual(self.backend["environment"]["BASE_URL"], "http://127.0.0.1:3000")
        for key in ("API_URL", "NUXT_API_URL"):
            self.assertEqual(self.frontend["environment"][key], "http://mealie:9000")
        self.assertEqual(self.frontend["environment"]["HOST"], "0.0.0.0")
        for key, volume in self.config["volumes"].items():
            self.assertEqual(volume, {"name": "foodie-dev_" + key})
        self.assertIn("mealie-data:/app/data", self.backend["volumes"])

    def test_backend_mounts_and_health(self):
        binds = {v["target"]: v["source"] for v in self.backend["volumes"] if isinstance(v, dict)}
        self.assertEqual(binds, {
            "/app/branding": "./branding",
            "/opt/mealie/lib/python3.14/site-packages/mealie/routes/spa/manifest.py": "./server/src/routes/spa/manifest.py",
        })
        self.assertEqual(self.backend["healthcheck"]["test"], ["CMD", "/app/healthcheck.sh"])
        self.assertEqual(self.frontend["depends_on"]["mealie"]["condition"], "service_healthy")
        for service in (self.backend, self.frontend):
            self.assertEqual(service["depends_on"]["init"]["condition"], "service_completed_successfully")
        self.assertEqual(self.backend["user"], "911:911")

    def test_source_binds_are_read_only_and_cannot_create_host_paths(self):
        for service in self.services.values():
            for volume in service["volumes"]:
                if isinstance(volume, dict):
                    self.assertEqual(volume["type"], "bind")
                    self.assertTrue(volume["read_only"])
                    self.assertFalse(volume["bind"]["create_host_path"])
                    self.assertTrue((dev.REPO_ROOT / volume["source"]).exists())
                else:
                    self.assertIn(volume.split(":")[0], self.config["volumes"])
        # Mountpoints are created in a Docker volume, never under a source root bind.
        self.assertIn("workspace:/client", self.frontend["volumes"])
        self.assertIn("workspace:/client", self.services["init"]["volumes"])
        for service in self.services.values():
            targets = [v["target"] for v in service["volumes"] if isinstance(v, dict)]
            for parent in targets:
                self.assertFalse(any(child.startswith(parent + "/") for child in targets))
        init = (dev.REPO_ROOT / "deploy/dev/init.sh").read_text()
        self.assertIn("chown -R 911:911 /data", init)
        self.assertFalse(any(isinstance(v, dict) and v["source"].startswith("./app/")
                             for v in self.services["init"]["volumes"]))

    def test_frontend_source_and_locale_mounts_cover_runtime_inputs(self):
        binds = {v["target"]: v["source"] for v in self.frontend["volumes"] if isinstance(v, dict)}
        source = dev.REPO_ROOT / "client"
        excluded = {".gitignore", "template.env", "node_modules", ".nuxt", ".output", "dist", ".cache", ".data", "coverage"}
        for path in source.iterdir():
            if path.name in excluded or path.name == ".env" or path.name.startswith(".env."):
                continue
            self.assertEqual(binds["/client/" + path.name], "./client/" + path.name)
        target = "/server/src/repos/seed/resources/units/locales"
        self.assertEqual(binds[target], "." + target)
        self.assertEqual(self.frontend["working_dir"], "/client")

    def test_client_locale_imports_resolve_in_consolidated_layout(self):
        client = dev.REPO_ROOT / "client"
        locales = dev.REPO_ROOT / "server/src/repos/seed/resources/units/locales"
        wrappers = list((client / "app/lang/locales").glob("*.ts"))
        self.assertTrue(wrappers)
        for wrapper in wrappers:
            with self.subTest(locale=wrapper.stem):
                imports = re.findall(r'"([^"]+/repos/seed/resources/units/locales/[^"]+)"', wrapper.read_text())
                self.assertEqual(imports, [f"../../../../server/src/repos/seed/resources/units/locales/{wrapper.stem}.json"])
                self.assertTrue((wrapper.parent / imports[0]).is_file())
                self.assertEqual((wrapper.parent / imports[0]).resolve().parent, locales)
        for name in ("setup.ts", "utils.ts"):
            helper = client / "app/tests" / name
            self.assertIn('require("../../../server/src/repos/seed/resources/units/locales/en-US.json")', helper.read_text())
        self.assertIn('new URL("../server/src/repos/seed/resources/units/locales", import.meta.url)',
                      (client / "nuxt.config.ts").read_text())

    def test_artifacts_and_tool_temp_are_disk_volume_backed(self):
        for mount in ("node-modules:/client/node_modules", "nuxt:/client/.nuxt",
                      "output:/client/.output", "toolchain:/toolchain", "cache:/dev-cache"):
            self.assertIn(mount, self.frontend["volumes"])
            self.assertIn(mount, self.services["init"]["volumes"])
        for key in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "npm_config_cache"):
            self.assertTrue(self.frontend["environment"][key].startswith("/dev-cache/"))
        self.assertEqual(self.frontend["user"], "${FOODIE_DEV_UID:-1000}:${FOODIE_DEV_GID:-1000}")
        self.assertTrue(self.frontend["read_only"])
        for service in self.services.values():
            self.assertNotIn("tmpfs", service)
            self.assertNotIn("build", service)
            self.assertEqual(service["restart"], "no")
            self.assertEqual(service["logging"]["options"], {"max-size": "10m", "max-file": "3"})

    def test_entrypoint_uses_hmr_and_nonwatch_checks(self):
        script = (dev.REPO_ROOT / "deploy/dev/frontend.sh").read_text()
        self.assertIn('mkdir -p "$XDG_RUNTIME_DIR"', script)
        self.assertIn('chmod 700 "$XDG_RUNTIME_DIR"', script)
        self.assertIn("pnpm exec nuxt prepare", script)
        self.assertIn("exec pnpm exec nuxt dev --host 0.0.0.0 --port 3000", script)
        self.assertIn("exec pnpm exec vitest run", script)
        self.assertIn("exec pnpm run lint", script)
        self.assertNotIn("pnpm generate", script)
        self.assertNotIn("pnpm build", script)


if __name__ == "__main__":
    unittest.main()
