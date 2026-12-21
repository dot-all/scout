#!/bin/sh
# Restores the seeded demo data and recreates the public read-only viewer.
# Run from cron as root, for example: 0 4 * * * /opt/scout/deploy/demo-reset.sh
# Needs SEED_DIR (a backup made with backup.sh), DATA_DIR and VIEWER_PASSWORD (min 10 characters,
# not a common password) in the environment, plus OWNER_USER and OWNER_PASSWORD of the demo owner.
# Sign-in is always on: if the seed has no accounts yet, the demo owner is created from those two
# right after the restart, so the setup page is never left open.
set -eu

: "${SEED_DIR:?}" "${DATA_DIR:?}" "${VIEWER_PASSWORD:?}" "${OWNER_USER:?}" "${OWNER_PASSWORD:?}"
base_url=${BASE_URL:-http://127.0.0.1:8000}
service=${SERVICE:-scout}
jar=$(mktemp)
viewer_jar=$(mktemp)
trap 'rm -f "$jar" "$viewer_jar"' EXIT

systemctl stop "$service"
rm -rf "${DATA_DIR:?}"/*
cp -pR "$SEED_DIR"/. "$DATA_DIR"/
chown -R scout:scout "$DATA_DIR"
systemctl start "$service"

until curl -fsS "$base_url/health" >/dev/null 2>&1; do sleep 1; done

send() {
    curl -fsS -b "$1" -c "$1" -X "$2" "$base_url$3" \
        -H 'content-type: application/json' -H 'x-scout-request: 1' -d "$4"
}

owner="{\"username\":\"$OWNER_USER\",\"password\":\"$OWNER_PASSWORD\"}"
if curl -fsS "$base_url/auth/state" | grep -q '"needs_setup":true'; then
    send "$jar" POST /auth/setup "$owner" >/dev/null
else
    send "$jar" POST /auth/login "$owner" >/dev/null
fi
created=$(send "$jar" POST /users '{"username":"viewer","role":"viewer"}' || true)
send "$jar" POST /auth/logout '{}' >/dev/null || true
temporary=$(printf '%s' "$created" | sed -n 's/.*"temporary_password":"\([^"]*\)".*/\1/p')
if [ -n "$temporary" ]; then
    send "$viewer_jar" POST /auth/login "{\"username\":\"viewer\",\"password\":\"$temporary\"}" >/dev/null
    send "$viewer_jar" PUT /auth/password "{\"password\":\"$VIEWER_PASSWORD\"}" >/dev/null
    send "$viewer_jar" POST /auth/logout '{}' >/dev/null || true
fi
