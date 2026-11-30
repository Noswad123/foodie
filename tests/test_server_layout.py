"""Offline layout checks; never collect server/tests or import backend fixtures.

Packaging checks require setuptools 84.2.1 on PYTHONPATH and an explicitly
configured disk-backed TMPDIR. No application dependencies are installed.
"""
import ast
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "server"


class ServerLayoutTests(unittest.TestCase):
    def test_package_mapping_and_entrypoint(self):
        project = tomllib.loads((SERVER / "pyproject.toml").read_text())
        settings = project["tool"]["setuptools"]
        self.assertEqual(settings["package-dir"], {"mealie": "src"})
        self.assertNotIn("packages", settings)
        self.assertEqual(project["build-system"]["requires"], ["setuptools==84.2.1"])
        self.assertEqual(project["project"]["scripts"]["mealie"], "mealie.main:main")

    def test_backend_integrity(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            from source_contract import validate_source
            validate_source(ROOT)
        finally:
            sys.path.pop(0)

    def test_docker_root_context_inputs(self):
        dockerfile = (SERVER / "docker/Dockerfile").read_text()
        for line in dockerfile.splitlines():
            if line.startswith("COPY ") and not line.startswith("COPY --from="):
                for source in line.split()[1:-1]:
                    self.assertTrue((ROOT / source).exists(), source)
        for expected in (
            "COPY client .",
            "COPY server/src/repos/seed/resources/units/locales /server/src/repos/seed/resources/units/locales",
            "WORKDIR /backend",
            "COPY server/src ./src",
            "COPY --from=frontend-builder /frontend/.output/public ./src/frontend",
            "COPY --from=backend-builder /backend/dist /",
        ):
            self.assertIn(expected, dockerfile)
        self.assertNotIn("/frontend/dist", dockerfile)
        self.assertIn("exec mealie", (SERVER / "docker/entry.sh").read_text())
        self.assertIn('/opt/mealie/bin/activate', (SERVER / "docker/entry.sh").read_text())

    def test_backend_test_resource_paths(self):
        targets = {
            "unit_tests/test_recipe_step_duration.py": "src/alembic/versions/2026-10-21-00.00.00_afdc42353aa4_add_duration_to_recipe_steps.py",
            "integration_tests/user_recipe_tests/test_recipe_step_duration_migration.py": "src/alembic/alembic.ini",
            "unit_tests/services_tests/event_bus_service/test_event_types.py": "src/lang/messages/en-US.json",
        }
        for name, resource in targets.items():
            text = (SERVER / "tests" / name).read_text()
            self.assertIn(resource, text)
            self.assertTrue((SERVER / resource).is_file())
            self.assertNotIn(resource.replace("src/", "mealie/", 1), text)

    def test_fixture_zips_are_not_ignored(self):
        fixtures = sorted((SERVER / "tests/data").rglob("*.zip"))
        self.assertEqual(len(fixtures), 18)
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", *map(str, fixtures)],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for name in ("server/dev/data/private.zip", "server/tests/data/backups/private.zip",
                     "server/.venv/file", "server/dist/file", "server/test.temp/file"):
            result = subprocess.run(["git", "check-ignore", "--no-index", name], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, name)

    def test_developer_paths_and_syntax(self):
        for path in (SERVER / "dev").rglob("*.py"):
            text = path.read_text()
            ast.parse(text, filename=str(path))
            self.assertNotIn('PROJECT_DIR / "frontend"', text)
            self.assertNotIn('PROJECT_DIR / "mealie"', text)
        types = (SERVER / "dev/code-generation/gen_ts_types.py").read_text()
        self.assertIn('("mealie", *path.relative_to(PROJECT_DIR / "src").parts)', types)


class ServerPackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version = importlib.metadata.version("setuptools")
        except importlib.metadata.PackageNotFoundError:
            raise unittest.SkipTest("setuptools 84.2.1 must be supplied from the cached toolchain")
        if version != "84.2.1" or not os.environ.get("TMPDIR"):
            raise unittest.SkipTest("requires setuptools 84.2.1 and disk-backed TMPDIR")
        cls.work = Path(cls.enterClassContext(tempfile.TemporaryDirectory(
            prefix="server-packaging-", dir=os.environ["TMPDIR"])))
        cls.project = cls.work / "server"
        cls.project.mkdir()
        shutil.copy2(SERVER / "pyproject.toml", cls.project)
        shutil.copy2(ROOT / "upstream/mealie/LICENSE", cls.project)
        shutil.copytree(SERVER / "src", cls.project / "src",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        # Model the Docker static-output copy without building the frontend.
        (cls.project / "src/frontend").mkdir(exist_ok=True)
        (cls.project / "src/frontend/layout-probe.html").write_text("static packaging probe")
        cls.wheels = {}
        for mode in ("wheel", "editable"):
            out = cls.work / mode
            out.mkdir()
            with (cls.work / f"{mode}.log").open("w") as log:
                result = subprocess.run(
                    [sys.executable, "-c", "from setuptools import build_meta; "
                     f"print(build_meta.build_{mode}({str(out)!r}))"],
                    cwd=cls.project, stdout=log, stderr=subprocess.STDOUT,
                    env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=120,
                )
            if result.returncode:
                raise AssertionError((cls.work / f"{mode}.log").read_text()[-6000:])
            cls.wheels[mode] = next(out.glob("*.whl"))

    def test_wheel_contains_mealie_not_src(self):
        with zipfile.ZipFile(self.wheels["wheel"]) as wheel:
            names = set(wheel.namelist())
            self.assertFalse(any(name.startswith("src/") for name in names))
            for source in (self.project / "src").rglob("*"):
                if source.is_file():
                    name = "mealie/" + source.relative_to(self.project / "src").as_posix()
                    self.assertIn(name, names)
                    self.assertEqual(wheel.read(name), source.read_bytes())

    def test_wheel_console_entrypoint(self):
        with zipfile.ZipFile(self.wheels["wheel"]) as wheel:
            entry = next(name for name in wheel.namelist() if name.endswith("/entry_points.txt"))
            self.assertIn("mealie = mealie.main:main", wheel.read(entry).decode())

    def test_editable_discovery_resolves_physical_source(self):
        site = self.work / "site-packages"
        with zipfile.ZipFile(self.wheels["editable"]) as wheel:
            wheel.extractall(site)
        # Process .pth files as installation would. The package initializer has
        # no dependencies; resolve main without executing the application.
        result = subprocess.run(
            [sys.executable, "-c", "import importlib.util, json, site; "
             f"site.addsitedir({str(site)!r}); "
             "import mealie; "
             "s = importlib.util.find_spec('mealie'); "
             "print(json.dumps([mealie.__file__, list(s.submodule_search_locations), "
             "importlib.util.find_spec('mealie.main').origin]))"],
            cwd=self.work, capture_output=True, text=True, check=True,
        )
        origin, locations, main = json.loads(result.stdout)
        self.assertEqual(Path(origin), self.project / "src/__init__.py")
        self.assertEqual(locations, [str(self.project / "src")])
        self.assertEqual(Path(main), self.project / "src/main.py")


if __name__ == "__main__":
    unittest.main()
