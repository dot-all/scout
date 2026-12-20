#!/bin/sh
# Restores the seeded demo data and recreates the public read-only viewer.
# Run from cron as root, for example: 0 4 * * * /opt/scout/deploy/demo-reset.sh
# Needs SEED_DIR (a backup made with backup.sh), DATA_DIR and VIEWER_PASSWORD (min 10 characters)
# in the environment, plus OWNER_USER and OWNER_PASSWORD of the seed's owner.
set -eu

: "${SEED_DIR:?}" "${DATA_DIR:?}" "${VIEWER_PASSWORD:?}" "${OWNER_USER:?}" "${OWNER_PASSWORD:?}"
base_url=${BASE_URL:-http://127.0.0.1:8000}
service=${SERVICE:-scout}
jar=$(mktemp)
trap 'rm -f "$jar"' EXIT

systemctl stop "$service"
rm -rf "${DATA_DIR:?}"/*
cp -pR "$SEED_DIR"/. "$DATA_DIR"/
chown -R scout:scout "$DATA_DIR"
systemctl start "$service"

until curl -fsS "$base_url/health" >/dev/null 2>&1; do sleep 1; done

post() {
    curl -fsS -b "$jar" -c "$jar" -X POST "$base_url$1" \
        -H 'content-type: application/json' -H 'x-scout-request: 1' -d "$2" >/dev/null
}

post /auth/login "{\"username\":\"$OWNER_USER\",\"password\":\"$OWNER_PASSWORD\"}"
post /users "{\"username\":\"viewer\",\"password\":\"$VIEWER_PASSWORD\",\"role\":\"viewer\"}" || true
post /auth/logout '{}' || true
