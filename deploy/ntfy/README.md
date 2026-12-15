# Private ntfy staging

References: https://docs.ntfy.sh/config/ and https://docs.ntfy.sh/install/. Pin image to a reviewed release; v2.38.4 is the initial candidate (verify ARM64 manifest and vulnerability scan before public deployment). Use a separate HTTPS origin for ntfy, not the mailbox subpath. If an existing private ntfy server is available, reuse it instead.

Create ./data with owner UID/GID 10001 and mode 0700, copy .env.example to .env and set the real external HTTPS origin. docker compose up -d. The instance binds only host loopback 18081. Configure the existing reverse proxy separately (no automatic modification). It must preserve WebSocket/streaming connections, set trusted proxy headers, enforce TLS and appropriate rate limits; never publish 18081 directly.

Create distinct non-admin users and ACLs with interactive commands:
```sh
docker compose exec ntfy ntfy user add mailbox-publisher
docker compose exec ntfy ntfy user add mailbox-reader
docker compose exec ntfy ntfy access mailbox-publisher mailbox-events wo
docker compose exec ntfy ntfy access mailbox-reader mailbox-events ro
docker compose exec ntfy ntfy token add mailbox-publisher
```
Check CLI help if a release changes syntax. Store publisher token only in the mailbox server's private environment. The reader logs in through the ntfy app and subscribes to mailbox-events. Do not grant reader publish or publisher subscribe access. Default deny is mandatory; no attachment cache enabled. Never send private images or addresses.

Acceptance: unauthenticated publish and subscribe rejected; reader publish rejected; publisher subscribe rejected; publisher can publish and reader can receive. Use only synthetic text for this smoke test. Check event timestamp, link, recovery notification and no duplicate on normal retry. Verify that proxy removes spoofed forwarded headers. Android background delivery may require battery optimization exemption; actual phone delivery is a separate operational check. No upstream push relay enabled. If iOS is added later, review its delivery/privacy requirements separately.

Backup auth/cache database securely; never store them in git. Stop this independent Compose project to roll back without changing mailbox or Minecraft services.
