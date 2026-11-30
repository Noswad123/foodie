# Local Foodie UI Development

Requires Python 3.11+ (stdlib only), Docker Engine and Docker Compose v2. No host
Node, pnpm, mise, builds, or release deployment are needed. Run from any directory:

```sh
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py check
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py up
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py logs
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py down
```

Open http://127.0.0.1:3000 for UI HMR. Backend API and its bundled upstream UI
are at http://127.0.0.1:9926; that UI is **not** the Foodie HMR preview. First start
downloads pinned images, installs pnpm 12.18.0 and frozen-lockfile dependencies.
The frontend waits for backend health. `up` returns in the background; watch
`logs` for Nuxt readiness. Edit `client/app/` on the host for HMR. Backend code
is not live-reloaded; the `server/src/routes/spa/manifest.py` overlay takes effect
after restarting, at the base image's unchanged installed `mealie` package path.

## Fresh Local Admin

Signup stays disabled. On a **fresh** `foodie-dev_mealie-data` volume, sign in
using the existing upstream default account `changeme@example.com` with password
`MyPassword`. Immediately change both email and password in account settings.
Use only disposable local credentials and data. These defaults do not reset an
existing dev account. Create additional users from the admin UI, not signup.
Never import production data or credentials into this stack.

## Isolation and Storage

The project is always `foodie-dev`, with only loopback ports 3000 and 9926. Both
Nuxt API variables target `http://mealie:9000`, never a configurable remote API.
No cloud/production commands or existing fallback volume are used.

Read-only `client/`, `server/src/repos/seed/resources/units/locales`, root
`branding/`, and manifest bind mounts prevent container writes to source. Client
directories and runtime config files are mounted under `/client`
individually into a named workspace: Docker creates nested mountpoints there,
not in the checkout. Add a matching bind if introducing a new top-level frontend
runtime config/directory. The init service only adjusts named-volume ownership. Frontend
processes run with the invoking host UID/GID; the backend runs as UID/GID 911.
Seed locales mount at `/server/src/repos/seed/resources/units/locales`, matching
the client's relative imports. Generated public branding belongs in `client/public/`.
JSON Compose format allows offline validation with Python's standard library.

These persistent volumes belong to the developer, not disposable test runs:

- `foodie-dev_mealie-data`: local SQLite database, recipes, uploads and backups.
- `foodie-dev_workspace`: mountpoint skeleton and miscellaneous generated files.
- `foodie-dev_node-modules`: frozen frontend dependencies and module caches.
- `foodie-dev_nuxt`: Nuxt-generated files.
- `foodie-dev_output`: frontend output.
- `foodie-dev_toolchain`: pinned npm-installed pnpm.
- `foodie-dev_cache`: pnpm/npm caches, tool home, and temporary files.

Verify Docker's data root is disk-backed and has sufficient free space before
starting containers (`docker info --format '{{.DockerRootDir}}'`, then `findmnt -T`
and `df -h` on that directory, on the daemon host). Docker volumes use that root;
no dependency/build/temp trees are placed in host source, `/tmp` or `/dev/shm`.
Allow several GiB for images/dependencies. Logs rotate at 3 x 10 MiB per service.
There is no auto-restart. `down` removes containers/network, **never volumes**.
Caches and data intentionally persist and can grow; monitor `docker system df`.
Any volume deletion must be an explicit developer decision after stopping this
stack; never prune shared Docker resources or remove volumes by wildcard.

## One-Shot Checks

```sh
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py test
python3 /home/jdawson/Projects/foodie/scripts/dev_foodie.py lint
```

These run frontend Vitest (non-watch) or lint, with automatic one-shot container
removal, without starting backend/dev services. Run `down` first: they share dev
dependency/generated/cache volumes and should not race a running Nuxt install.
They can download dependencies on first use; they do not perform production builds.

## Preview Limitations

Nuxt's existing dev routes forward `/api` but not `/manifest.webmanifest`.
The backend manifest is Foodie-branded at
http://127.0.0.1:9926/manifest.webmanifest; the HMR origin is not a PWA/installability
test (upstream disables the dev service worker). Use release tooling for PWA
parity checks. The corresponding-source download is a release-generated archive
and is not generated for HMR, so its link may be unavailable locally. Do not
interpret a working dev UI as validation of a production release.
