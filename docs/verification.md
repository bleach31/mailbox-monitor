# Verification status

Initial branch: not yet hardware validated. CI checks server domain and API, portable C++ scheduling and ARM64 container build.

Open gates:
- R01/R03/R13: hardware, low light (no lighting), battery and RSSI calibration.
- R02/R04/R05: real RTC alarm, power latch, TLS root, network deadlines and failure tests.
- R06: monitoring across restart and night; additional edge case tests required.
- R07/R08: real labelled captures, detector and battery alert; outbox crash/retry tests.
- R09: read-only dashboard implemented; session auth/settings pending.
- R10: confirm existing reverse proxy and staging isolation.
- R11/R12: replay/auth/retention tests; backup/restore and log review pending.
- ntfy ACL and device/reader permission isolation.
No production deployment, no physical device flash.

## Review round 1
- Fixed server grace interval to [slot, slot+5min), explicit persisted monitoring enrollment, stale capture protection, upload body deadline, image read-time retention, independent exception handling for monitor/retention/outbox.
- Added tests for night boundary, enrollment, retention, cross-role authentication and body limits.
- RTC fail-safe keeps power latched on programming failure; absolute alarm readback and actual NTP sync wait added. Hardware verification still mandatory.
- Security gate: same-origin sibling applications are not isolated; dedicated hostname preferred, otherwise audit every sibling. Basic auth remains a read-only staging choice.

## Review round 2
- Viewer session implementation replaces Basic auth. Authenticated image access, credential-role separation, logout, expiry, CSRF Origin check and cookie flags covered by tests. Password rotation/session revocation and proxy throttling remain deployment gates.

- Presentation and ntfy adapter separated from HTTP composition root; dashboard displays today's 8 slots, latest capture, reason, telemetry and paginated 30-day history. Credential rotation invalidates existing cookies.
