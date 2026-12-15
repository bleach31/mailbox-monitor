#!/usr/bin/env bash
set -euo pipefail
# Public, synthetic CI-only test credentials. Never reuse in deployment.
name="mailbox-ntfy-ci-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" --user 10001:10001 \
  --tmpfs /var/lib/ntfy:uid=10001,gid=10001,mode=0700 \
  -p 127.0.0.1:18091:8080 \
  -e NTFY_LISTEN_HTTP=:8080 \
  -e NTFY_AUTH_FILE=/var/lib/ntfy/user.db \
  -e NTFY_CACHE_FILE=/var/lib/ntfy/cache.db \
  -e NTFY_AUTH_DEFAULT_ACCESS=deny-all \
  -e 'NTFY_AUTH_USERS=ci-publisher:$2y$10$mumjExDb3Ih4D.xb53Yh4.EOri9WebZ1JxfcAZa07w7ztW00cWdpe:user,ci-reader:$2y$10$cDUrbK3qrxIWMdPsgekiBul9gix9x38sH0yYIcnbtGtYQlk3Bvg7O:user' \
  -e NTFY_AUTH_ACCESS=ci-publisher:mailbox-events:wo,ci-reader:mailbox-events:ro \
  binwiederhier/ntfy:v2.38.4 serve
url=http://127.0.0.1:18091
for i in {1..30}; do
  if curl -fsS --max-time 2 "$url/v1/health" >/dev/null; then break; fi
  sleep 1
done
curl -fsS --max-time 3 "$url/v1/health" >/dev/null
status(){ curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "$@"; }
deny(){ case "$(status "$@")" in 401|403) ;; *) echo "Expected denied request"; exit 1;; esac; }
deny -d test "$url/mailbox-events"
deny "$url/mailbox-events/json?poll=1"
deny -u ci-reader:ci-reader-only -d test "$url/mailbox-events"
deny -u ci-publisher:ci-publisher-only "$url/mailbox-events/json?poll=1"
deny -u ci-publisher:ci-publisher-only -d test "$url/other-topic"
curl -fsS --max-time 5 -u ci-publisher:ci-publisher-only -d mailbox-ci-synthetic "$url/mailbox-events" >/dev/null
curl -fsS --max-time 5 -u ci-reader:ci-reader-only "$url/mailbox-events/json?poll=1&since=all" | grep -q mailbox-ci-synthetic
echo "Private ntfy role isolation verified"
