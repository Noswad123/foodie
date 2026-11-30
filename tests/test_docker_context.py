"""Test Docker's effective root-context boundary without building the app."""

import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import uuid


ROOT = Path(__file__).resolve().parents[1]
IGNORE = ROOT / ".dockerignore"


class DockerContextPolicyTests(unittest.TestCase):
    def test_effective_ignore_exists_and_preserves_corresponding_source(self):
        rules = {line.strip() for line in IGNORE.read_text().splitlines()
                 if line.strip() and not line.startswith("#")}
        for rule in ("**", "!client/**", "!server/src/**", "!server/uv.lock",
                     "!upstream/mealie/LICENSE", "**/.git", "**/.env", "**/.env.*",
                     "**/node_modules", "**/.nuxt", "**/.output", "**/secrets"):
            self.assertIn(rule, rules)
        self.assertNotIn("**/*.tar.gz", rules)


@unittest.skipUnless(os.environ.get("FOODIE_DOCKER_CONTEXT") == "1", "Opt-in Docker context boundary test")
class DockerContextIntegrationTests(unittest.TestCase):
    def test_real_docker_filters_harmless_ignored_sentinels(self):
        with tempfile.TemporaryDirectory(prefix="foodie-context-", dir=os.environ["TMPDIR"]) as temporary:
            run = Path(temporary)
            context = run / "context"
            recipe = context / "server/docker/Dockerfile"
            recipe.parent.mkdir(parents=True)
            recipe.write_text("FROM scratch\nCOPY . /context/\n")
            shutil.copyfile(IGNORE, context / ".dockerignore")
            allowed = {"client/package.json", "client/app/pages/group/data/foods.vue",
                       "client/public/foodie-source.tar.gz", "server/pyproject.toml",
                       "server/uv.lock", "server/src/__init__.py", "server/docker/entry.sh",
                       "upstream/mealie/LICENSE"}
            denied = {".git/config", "client/.env", "client/.env.local", "server/.env",
                      "client/node_modules/a.js", "client/.nuxt/a.js", "client/.output/a.js",
                      "client/secrets/token", "client/app/credentials/token", "server/src/__pycache__/x.pyc",
                      "server/dev/data/secret.db", "server/tests/data/private.zip",
                      "frontend/legacy.js", "unrelated/legacy.txt", "upstream/mealie/README.md"}
            token = uuid.uuid4().hex
            for name in allowed | denied:
                target = context / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(("harmless context sentinel " + token).encode())
            image = "foodie:context-test-" + token
            container = "foodie-context-test-" + token

            def remove_owned(kind, reference):
                inspected = subprocess.run(["docker", kind, "inspect", reference], capture_output=True)
                if inspected.returncode == 0:
                    subprocess.run(["docker", kind, "rm", reference], check=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                elif b"No such" not in inspected.stderr:
                    raise RuntimeError("Could not verify cleanup for " + reference)

            # These references are unique to this test; never prune shared caches.
            try:
                result = subprocess.run(["docker", "build", "--network=none", "--pull=false",
                                         "--file", str(recipe), "--tag", image, str(context)],
                                        capture_output=True, text=True, timeout=90,
                                        env={**os.environ, "TMPDIR": str(run)})
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-8000:])
                subprocess.run(["docker", "create", "--name", container, image, "/not-executed"],
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                exported = run / "context.tar"
                subprocess.run(["docker", "export", "--output", str(exported), container], check=True)
                with tarfile.open(exported) as archive:
                    actual = {member.name.removeprefix("context/") for member in archive
                              if member.isfile() and member.name.startswith("context/")}
                self.assertEqual(actual, allowed)
            finally:
                remove_owned("container", container)
                remove_owned("image", image)


if __name__ == "__main__":
    unittest.main()
