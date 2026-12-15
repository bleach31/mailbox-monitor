# Threat model / deployment gate

Assets: private mailbox images, credentials, household patterns and existing server. Untrusted: Internet clients, JPEG content, device clock, notification service, proxy headers.
- Fail closed on missing/weak credentials, separate device, viewer and ntfy roles. TLS verification on device; no insecure fallback.
- No real endpoint, Wi-Fi SSID/password, tokens or image samples in public source or logs. Provision via local ignored config and runtime secrets. Rotate/revoke by replacing token and restarting initially.
- Authenticate before ingest, cap bytes and pixels, verify and fully decode JPEG, re-encode to remove metadata. Do not expose filenames or upload paths. Rate limiting at proxy required.
- UI: HTTPS viewer sessions, server-side hashed opaque token, absolute expiry, logout, strict Origin for login/logout, no CORS, no third-party scripts, no-cache and CSP. Proxy login throttling mandatory; settings writes need independent review.
- ntfy: private authenticated topic, default deny; no image attachments or secrets in URLs. Outbox is at-least-once, duplicate delivery possible on crash.
- Bind backend loopback; non-root container, persistent volume; proxy only /mailbox/, do not alter existing services automatically.
- Physical device theft exposes provisioned secrets unless flash encryption/secure boot configured; not production-ready. No OTA initially.
- Gate: verify TLS chain, proxy route/limits, auth bypass, actual dark scene, RTC power cycling, consumption, backup/restore, retention and ntfy ACL before deployment.

- Same-origin sibling service risk: JavaScript served from /minecraft/ can read /mailbox/ with the viewer's browser credentials; path-based routing is not an origin boundary. For independent security isolation, use a dedicated hostname (preferred), or explicitly audit and trust all content on the shared origin. Never claim cookie Path or CSP alone isolates siblings. Production deployment remains blocked until this is resolved.
- SQLite secure_delete and logical retention are best effort, not forensic erasure (backups, filesystem and disk snapshots need independent retention).
