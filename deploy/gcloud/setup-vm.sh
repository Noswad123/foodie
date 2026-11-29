#!/usr/bin/env bash
# Run with sudo on the dedicated Foodie VM. No DNS or public proxy activation.
set -euo pipefail

fail() { printf '%s\n' "$1" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || fail 'Run this installer with sudo.'
command -v curl >/dev/null || fail 'curl is required on the base VM image.'
metadata() {
  curl --noproxy '*' --fail --silent --show-error --max-time 5 \
    -H 'Metadata-Flavor: Google' \
    "http://169.254.169.254/computeMetadata/v1/$1"
}
[[ "$(metadata project/project-id)" == jamallin ]] || fail 'Wrong Google Cloud project.'
[[ "$(metadata instance/name)" == foodie ]] || fail 'Wrong VM; refusing changes.'
[[ "$(metadata instance/zone)" == */zones/us-east1-b ]] || fail 'Unexpected VM zone.'

# System-owned, trusted OS metadata, not a user-supplied config file.
source /etc/os-release
[[ "$ID" == debian && "$VERSION_ID" == 12 ]] || fail 'This installer requires Debian 12.'
bundle="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
[[ -f "$bundle/SHA256SUMS" ]] || fail 'Missing bundle inventory.'
(cd "$bundle" && sha256sum --check --status SHA256SUMS) || fail 'Bundle integrity check failed.'
for file in compose.yaml Caddyfile mealie-backup.zip manifest.json; do
  [[ -f "$bundle/$file" && ! -L "$bundle/$file" ]] || fail 'Incomplete or symlinked bundle.'
done
[[ ! -e /opt/foodie/compose.yaml ]] || fail 'An installation already exists; refusing to overwrite it.'

install -d -m 0755 /var/cache
work="$(mktemp -d /var/cache/foodie-setup.XXXXXX)"
cleanup() {
  rc=$?
  trap - EXIT
  if ! rm -r -- "$work"; then
    printf 'Cleanup failed: %s\n' "$work" >&2
    [[ "$rc" -ne 0 ]] || rc=1
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
export TMPDIR="$work" DEBIAN_FRONTEND=noninteractive

# Disk-backed swap provides headroom during imports on the 1 GiB VM.
if [[ -z "$(swapon --show=NAME --noheadings)" ]]; then
  [[ ! -e /swapfile ]] || fail 'An inactive /swapfile exists; inspect it before continuing.'
  fallocate -l 1G /swapfile
  chmod 0600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  printf '/swapfile none swap sw 0 0\n' >> /etc/fstab
fi
printf 'vm.swappiness=10\n' > /etc/sysctl.d/60-foodie-swap.conf
sysctl -p /etc/sysctl.d/60-foodie-swap.conf

if ! docker compose version >/dev/null 2>&1; then
  apt-get update
  apt-get install -y ca-certificates curl
  install -d -m 0755 /etc/apt/keyrings
  curl --fail --silent --show-error https://download.docker.com/linux/debian/gpg -o "$work/docker.asc"
  install -m 0644 "$work/docker.asc" /etc/apt/keyrings/docker.asc
  printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian bookworm stable\n' \
    "$(dpkg --print-architecture)" > "$work/docker.list"
  install -m 0644 "$work/docker.list" /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
systemctl enable --now docker

install -d -m 0755 /opt/foodie
install -d -m 0700 /opt/foodie/backups
install -m 0644 "$bundle/compose.yaml" /opt/foodie/compose.yaml
install -m 0644 "$bundle/Caddyfile" /opt/foodie/Caddyfile
install -m 0600 "$bundle/mealie-backup.zip" /opt/foodie/backups/source-backup.zip
install -m 0600 "$bundle/manifest.json" /opt/foodie/backups/source-manifest.json

docker compose -f /opt/foodie/compose.yaml config --quiet
# Explicit service selection does not enable Caddy's public profile.
docker compose -f /opt/foodie/compose.yaml up -d --wait --wait-timeout 300 mealie
docker compose -f /opt/foodie/compose.yaml ps
printf '%s\n' 'Mealie is running on VM localhost:9925 only. Restore is still required.'
printf '%s\n' 'Caddy is disabled. DNS and the public website were not changed.'
