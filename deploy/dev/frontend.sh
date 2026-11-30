#!/bin/sh
set -eu

mkdir -p "$HOME" "$TMPDIR" "$XDG_CACHE_HOME"
# pnpm 12's cross-process locks use XDG_RUNTIME_DIR, not TMPDIR.
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
export PATH="/toolchain/node_modules/.bin:$PATH"
if [ ! -x /toolchain/node_modules/.bin/pnpm ] || [ "$(pnpm --version)" != "12.18.0" ]; then
    npm install --prefix /toolchain --no-audit --no-fund pnpm@12.18.0
fi
pnpm install --frozen-lockfile --store-dir /dev-cache/pnpm
pnpm exec nuxt prepare

case "${1:-dev}" in
    dev) exec pnpm exec nuxt dev --host 0.0.0.0 --port 3000 ;;
    test) exec pnpm exec vitest run ;;
    lint) exec pnpm run lint ;;
    *) exit 2 ;;
esac
