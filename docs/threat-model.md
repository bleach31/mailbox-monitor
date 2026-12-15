# Threat model / deployment gate

Assets: private mailbox images, credentials, household patterns and existing server. Untrusted: Internet clients, JPEG content, device clock, notification service, proxy headers.
- Fail closed on missing/weak credentials, separate device, viewer and ntfy roles. TLS verification on device; no insecure fallback.
- No real endpoint, Wi-Fi SSID/password, tokens or image samples in public source or logs. Provision via local ignored config and runtime secrets. Rotate/revoke by replacing token and restarting initially.
- Authenticate before ingest, cap bytes and pixels, verify and fully decode JPEG, re-encode to remove metadata. Do not expose filenames or upload paths. Rate limiting at proxy required.
- UI: read-only Basic authentication over HTTPS in first milestone; no mutating browser endpoints, no CORS, no third-party scripts; no-cache and CSP. Future session auth, CSRF and login throttling before settings writes.
- ntfy: private authenticated topic, default deny; no image attachments or secrets in URLs. Outbox is at-least-once, duplicate delivery possible on crash.
- Bind backend loopback; non-root container, persistent volume; proxy only /mailbox/, do not alter existing services automatically.
- Physical device theft exposes provisioned secrets unless flash encryption/secure boot configured; not production-ready. No OTA initially.
- Gate: verify TLS chain, proxy route/limits, auth bypass, actual dark scene, RTC power cycling, consumption, backup/restore, retention and ntfy ACL before deployment.
