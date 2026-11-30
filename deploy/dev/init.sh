#!/bin/sh
set -eu

# Only named volumes are mounted here; never chown the source checkout.
chown -R 911:911 /data
for directory in /client /client/node_modules /client/.nuxt /client/.output /toolchain /dev-cache; do
    if [ "$(stat -c '%u:%g' "$directory")" != "$DEV_UID:$DEV_GID" ]; then
        chown -R "$DEV_UID:$DEV_GID" "$directory"
    fi
done
