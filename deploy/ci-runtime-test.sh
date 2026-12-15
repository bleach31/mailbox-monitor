#!/usr/bin/env bash
set -euo pipefail
name="mailbox-runtime-ci-$$"
volume="${name}-data"
tmp="$(mktemp -d)"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; docker volume rm "$volume" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
docker volume create "$volume" >/dev/null
device="$(openssl rand -hex 32)"
viewer="$(openssl rand -hex 32)"
start(){
  docker run -d --name "$name" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    -p 127.0.0.1:18092:8000 -v "$volume:/data" \
    -e DEVICE_TOKEN="$device" -e VIEWER_PASSWORD="$viewer" -e PUBLIC_ORIGIN=https://mailbox.example.invalid \
    mailbox-monitor:ci >/dev/null
  for i in {1..30}; do
    if curl -fsS --max-time 2 "$url/mailbox/login" >/dev/null; then break; fi
    sleep 1
  done
  curl -fsS --max-time 3 "$url/mailbox/login" >/dev/null
}
url=http://127.0.0.1:18092
status(){ curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "$@"; }
start
test "$(docker exec "$name" id -u)" = 10001
test "$(status "$url/mailbox/")" = 303
test "$(status "$url/mailbox/images/unknown")" = 401
test "$(status -X POST "$url/mailbox/api/v1/captures")" = 401
test "$(status -H 'Origin: https://evil.invalid' -d "user=viewer&password=$viewer" "$url/mailbox/login")" = 403
curl -sS -D "$tmp/headers" -o /dev/null --max-time 5 -H 'Origin: https://mailbox.example.invalid' \
  -d "user=viewer&password=$viewer" "$url/mailbox/login"
grep -qi '^HTTP/.* 303' "$tmp/headers"
grep -qi '^set-cookie: .*httponly.*secure\|^set-cookie: .*secure.*httponly' "$tmp/headers"
cookie="$(sed -nE 's/^[Ss]et-[Cc]ookie: ([^;]+).*/\1/p' "$tmp/headers" | head -1)"
test -n "$cookie"
curl -fsS --max-time 5 -H "Cookie: $cookie" "$url/mailbox/" > "$tmp/dashboard"
grep -q 'Mailbox Monitor' "$tmp/dashboard"
docker rm -f "$name" >/dev/null
start
test "$(status -H "Cookie: $cookie" "$url/mailbox/")" = 200
test "$(status -H "Cookie: $cookie" -H 'Origin: https://mailbox.example.invalid' -X POST "$url/mailbox/logout")" = 303
test "$(status -H "Cookie: $cookie" "$url/mailbox/")" = 303
echo "Non-root read-only runtime, authorization, persistent sessions and revocation verified"
