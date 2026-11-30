"""Opt in with FOODIE_MONOREPO_RELEASE=1 to build and test a real local release."""

import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_identity_release as builder
import package_identity_release as packaging


@unittest.skipUnless(os.environ.get("FOODIE_MONOREPO_RELEASE") == "1",
                     "Opt-in real monorepo frontend release validation")
class MonorepoReleaseTests(unittest.TestCase):
    def test_build_package_and_handoff(self):
        cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
        runs, packages = cache / "agent-test-runs", cache / "foodie-build-cache"
        for directory in (runs, packages):
            builder.disk_directory(directory)
        docker_root = Path(subprocess.check_output(
            ["docker", "info", "--format", "{{.DockerRootDir}}"], text=True).strip())
        filesystem = subprocess.check_output(
            ["findmnt", "-n", "-o", "FSTYPE", "-T", str(docker_root)], text=True).strip()
        self.assertNotIn(filesystem, {"tmpfs", "ramfs"})
        self.assertGreaterEqual(shutil.disk_usage(docker_root).free, 8 * 1024**3)
        chrome = Path.home() / ".cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell"
        self.assertTrue(chrome.is_file(), "All four integrations require cached Chromium")

        def interrupted(signum, frame):
            raise KeyboardInterrupt("Release validation interrupted")

        previous = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
        self.addCleanup(lambda: [signal.signal(sig, handler) for sig, handler in previous.items()])
        with tempfile.TemporaryDirectory(prefix="foodie-monorepo-release-", dir=runs) as directory:
            run = Path(directory)
            temporary = run / "tmp"
            temporary.mkdir(mode=0o700)
            with patch.dict(os.environ, {"TMPDIR": str(temporary)}), patch.object(builder, "STATE_ROOT", run / "state"):
                files = builder.source_files(ROOT)
                pages = {path.relative_to(ROOT).as_posix()
                         for path in (ROOT / "client/app/pages").rglob("*.vue")}
                self.assertTrue(pages <= files.keys(), sorted(pages - files.keys()))
                data_pages = {"client/app/pages/group/data/" + name + ".vue"
                              for name in ("index", "foods", "units", "tags", "categories",
                                           "tools", "recipes", "recipe-actions", "labels")}
                self.assertEqual({name for name in pages if name.startswith("client/app/pages/group/data/")}, data_pages)
                fixtures = builder.fixture_inventory(ROOT, files=files)
                self.assertEqual(len(fixtures), 47)
                self.assertEqual(sum(name.endswith(".zip") for name in fixtures), 18)
                self.assertIn(".dockerignore", files)
                for name in ("server/tests/data/private-injection.zip", "server/tests/data/backups/private.zip",
                             "client/public/data/private.json", "server/data/users.json", "client/.env"):
                    self.assertFalse(builder.allowed_source(name, fixtures), name)
                release_id = builder.identity(files)
                tag = "foodie:" + release_id
                inspected = subprocess.run(["docker", "image", "inspect", tag], capture_output=True)
                if inspected.returncode == 0:
                    self.fail("Refusing to overwrite a pre-existing image tag: " + tag)
                self.assertIn(b"No such image", inspected.stderr, inspected.stderr.decode(errors="replace"))
                release = run / "state/releases" / release_id
                owned_image_id = None
                try:
                    # Try the production public-cache helper before the authorized offline fallback.
                    try:
                        baseline = builder.baseline_archive(packages, temporary)
                    except subprocess.CalledProcessError as error:
                        if "fetch" not in error.cmd:
                            raise
                        print("Public baseline fetch unavailable; seeding exact pinned commit from preserved historical Git. Cold network fetch NOT validated.", flush=True)
                        repository = packages / ("mealie-baseline-" + builder.BASE_COMMIT + ".git")
                        subprocess.run(["git", "--git-dir=" + str(repository), "fetch", "--depth=1", "--no-tags",
                                        str(ROOT / ".git/modules/mealie"), builder.BASE_COMMIT], check=True)
                        baseline = builder.baseline_archive(packages, temporary)

                    with tarfile.open(fileobj=io.BytesIO(baseline)) as archive:
                        baseline_pages = {member.name for member in archive
                                          if member.isfile() and member.name.startswith("frontend/app/pages/")
                                          and member.name.endswith(".vue")}
                    self.assertTrue(baseline_pages)
                    self.assertTrue(all(builder.allowed_source(name) for name in baseline_pages))
                    self.assertTrue({name.replace("client/", "frontend/", 1) for name in data_pages} <= baseline_pages)

                    self.assertEqual(builder.build(ROOT), release)
                    manifest = json.loads((release / "manifest.json").read_text())
                    owned_image_id = manifest["built_image_id"]
                    self.assertEqual(manifest["release_id"], release_id)
                    self.assertEqual(manifest["image_tag"], tag)
                    self.assertTrue(manifest["frontend_build"])
                    self.assertTrue(manifest["frontend_tests"]["vitest"]["passed"])
                    self.assertEqual(manifest["frontend_tests"]["typecheck"]["new_errors"], 0)
                    hashes = builder.source_hashes(files)
                    self.assertEqual(json.loads((release / "source-files.json").read_text()), hashes)
                    self.assertEqual(manifest["snapshot_sha256"], builder.digest(json.dumps(hashes, sort_keys=True).encode()))
                    source = release / "frontend/foodie-source.tar.gz"
                    self.assertEqual(builder.digest(source.read_bytes()), manifest["source_sha256"])
                    with tarfile.open(source, "r:gz") as archive:
                        names = set(archive.getnames())
                        self.assertIn("client/package.json", names)
                        self.assertIn("server/src/routes/spa/manifest.py", names)
                        self.assertTrue(pages <= names)
                        self.assertTrue(data_pages <= names)
                        self.assertEqual({name for name in names if name.startswith("server/tests/data/")}, set(fixtures))
                        self.assertFalse(any(name.startswith(("app/mealie/", "frontend/", "mealie/")) for name in names))
                        self.assertEqual(names, set(files))
                        for member in archive:
                            with archive.extractfile(member) as stream:
                                content = stream.read()
                                self.assertEqual(builder.digest(content), hashes[member.name], member.name)
                                if member.name in fixtures:
                                    self.assertEqual(builder.blob_id(content), fixtures[member.name], member.name)
                    routes = {"/group/data" + ("/" + Path(name).stem if Path(name).stem != "index" else "")
                              for name in data_pages}
                    compiled = {}
                    for bundle in (release / "frontend/_nuxt").rglob("*.js"):
                        text = bundle.read_text()
                        parent = re.search(r'\bpath:\s*[`"\x27]/group/data[`"\x27]', text)
                        if parent is None:
                            continue
                        # Nuxt emits a parent layout with relative child paths and template literals.
                        children = re.split(r'\bpath:\s*[`"\x27]/', text[parent.end():], maxsplit=1)[0]
                        self.assertIn("children:[", children)
                        for route in routes:
                            relative = route.removeprefix("/group/data").lstrip("/")
                            route_name = "group-data" + ("-" + relative if relative else "")
                            registration = re.search(r'\bname:\s*[`"\x27]' + re.escape(route_name)
                                                     + r'[`"\x27],path:\s*[`"\x27]' + re.escape(relative)
                                                     + r'[`"\x27]', children)
                            self.assertIsNotNone(registration, "Missing nested route registration: " + route)
                            definition = children[registration.end():].split("path:", 1)[0][:2000]
                            chunk = re.search(r'import\([`"\x27](\./[^`"\x27]+\.js)[`"\x27]\)', definition)
                            self.assertIsNotNone(chunk, "Missing lazy route component: " + route)
                            self.assertTrue((bundle.parent / chunk[1]).is_file(), route)
                            compiled[route] = (bundle.name, chunk[1])
                    if set(compiled) != routes:
                        snippets = []
                        for bundle in (release / "frontend").rglob("*.js"):
                            text = bundle.read_text()
                            for match in list(re.finditer(r'/group/data|group-data-foods|path["\x27]?:["\x27]foods', text))[:3]:
                                snippets.append(bundle.relative_to(release).as_posix() + ": " + text[max(0, match.start() - 120):match.end() + 350])
                        print("Route scan diagnostics:\n" + "\n".join(snippets)[-12000:], flush=True)
                    self.assertEqual(set(compiled), routes, "Missing generated data routes: " + str(sorted(routes - compiled.keys())))
                    print(f"Source completeness: {len(pages)} modified / {len(baseline_pages)} baseline Vue pages; "
                          "all 9 data pages retained in both; 47 canonical fixtures (18 ZIPs) archive/blob-verified.", flush=True)
                    print("Generated route registrations and existing component chunks: " + json.dumps(compiled, sort_keys=True), flush=True)
                    result = packaging.package(release)
                    handoff = Path(result["archive"])
                    self.assertEqual(builder.digest(handoff.read_bytes()), result["sha256"])
                    print("Frontend test evidence:\n" + (release / "vitest.log").read_text()[-2500:], flush=True)
                    print("Typecheck: " + json.dumps(manifest["frontend_tests"]["typecheck"]), flush=True)
                    environment = dict(os.environ, FOODIE_IDENTITY_HANDOFF=str(handoff),
                                       PYTHONDONTWRITEBYTECODE="1")
                    process = subprocess.Popen(
                        [sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover",
                         "-s", "tests", "-p", "test_identity_handoff.py", "-v"],
                        cwd=ROOT, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        start_new_session=True)
                    tail = bytearray()
                    try:
                        for line in process.stdout:
                            tail.extend(line)
                            del tail[:-12000]
                        status = process.wait()
                    finally:
                        if process.poll() is None:
                            os.killpg(process.pid, signal.SIGINT)
                            try:
                                process.wait(timeout=60)
                            except subprocess.TimeoutExpired:
                                os.killpg(process.pid, signal.SIGKILL)
                                process.wait()
                        process.stdout.close()
                    evidence = tail.decode(errors="replace")
                    print(evidence, flush=True)
                    self.assertEqual(status, 0, evidence)
                    self.assertIn("Ran 4 tests", evidence)
                    self.assertNotIn("skipped=", evidence)
                    print("Validated build, package, four runtime integrations, and handoff round-trip.", flush=True)
                except BaseException:
                    evidence = bytearray()
                    if release.exists():
                        for log in sorted(release.glob("*.log")):
                            evidence.extend(("\n" + log.name + "\n").encode())
                            evidence.extend(log.read_bytes()[-12000:])
                            del evidence[:-12000]
                    print(evidence.decode(errors="replace"), file=sys.stderr, flush=True)
                    raise
                finally:
                    # This exact tag was absent before the build; never remove an image by ID.
                    image = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", tag],
                                           capture_output=True, text=True)
                    if image.returncode == 0:
                        self.assertTrue(owned_image_id is None or image.stdout.strip() == owned_image_id,
                                        "Image tag changed externally; refusing cleanup")
                        subprocess.run(["docker", "image", "rm", tag], check=True)
                    else:
                        self.assertIn("No such image", image.stderr)
            print("Owned release state, handoff, and temporary files removed on context exit: " + str(run), flush=True)
        self.assertFalse(run.exists())


if __name__ == "__main__":
    unittest.main()
