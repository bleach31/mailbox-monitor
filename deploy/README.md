# Staging only

Copy .env.example to .env, set independent random credentials (at least 24 characters; e.g. openssl rand -hex 32). Run docker compose up --build from deploy/. The app listens on host loopback 18080. Existing proxy must preserve /mailbox/ path, enforce HTTPS, body <=512 KiB, request timeouts and rate limits. Do not expose 18080 or modify existing routes. Verify authorization, path routing, non-root volume permissions, TLS, backup, and ARM64 build first. Configure private ntfy ACL and token separately; no images attached. This is not a production deployment recipe until verification is completed.

For staging, leave MONITOR_START_SLOT unset. To enable monitoring, choose the first intended schedule slot in canonical JST format and restart. Activation is persisted; changing the environment alone does not change an existing activation. Shared-host sibling paths are not separate browser security origins; use a distinct hostname or explicitly audit all siblings before exposing private images. Backup retention must be configured separately.

Set PUBLIC_ORIGIN to the exact external HTTPS origin (without /mailbox/). UI uses opaque server-side sessions, 12h expiry, logout, Secure/HttpOnly/SameSite=Strict cookies and strict Origin checks. Proxy login rate limiting remains mandatory. To revoke every session after a suspected compromise, stop the app and delete rows in viewer_session before restarting with rotated credentials. Password or username changes invalidate existing session cookies; expired session rows are pruned automatically.

## Staged rollout and rollback

1. Inspect the existing reverse proxy and available host ports. Choose separate project names and a dedicated origin where possible. Back up current configuration; do not replace it. Check free disk and ARM64 image availability.
2. Start the mailbox with `docker compose -p mailbox-monitor up -d --build`. Verify loopback binding and authenticated UI before adding proxy routes. Example Nginx fragments are in reverse-proxy/; adapt only after inspecting actual proxy. Never expose private images until origin isolation/trust is resolved.
3. Set up or reuse private ntfy; see ntfy/README.md. Test ACL and delivery with non-private synthetic text. Configure mailbox NTFY_URL/TOKEN and DASHBOARD_URL, restart mailbox only.
4. Back up the SQLite database consistently with the Python backup API (see backup.py). Restrict access, encrypt off-host backups and enforce independent retention. Test restore on a separate staging volume. Back up before upgrading any schema.
5. Enable monitoring with explicit MONITOR_START_SLOT only when the device is ready. Recognition stays UNKNOWN by default. To mount approved calibration data use `docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml up -d`. Keep calibration/ private and read-only to the container.
6. Rollback: stop mailbox only; restore previous reviewed image and its compatible database backup. Never run an older binary against an unverified newer schema. Restore prior dedicated proxy fragments, validate config and reload. Do not use compose down -v on a data-bearing instance. Existing Minecraft service must remain reachable before and after changes.

No server access or deployment has been performed by this repository. Exact hostnames, TLS certificates, proxy implementation, and secrets are operator configuration.

Schema initialization is transactional; unsupported newer schema versions fail closed. The first upgrade to credential-generation tracking revokes prior sessions. Credential changes revoke sessions durably, even when returning to a previous password. After restoring a historical database, rotate viewer credentials to ensure backed-up sessions cannot be reused. Server concurrency is capped at 32; proxy request/rate/connection limits remain necessary.
