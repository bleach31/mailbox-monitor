# Critical review log

| Finding | Disposition |
|---|---|
| R06 monitoring started when staging server booted | Fixed: explicit persisted activation; enrollment tests |
| Grace boundary accepted at same instant monitor marked missed | Fixed: half-open interval |
| Out-of-order capture could replace latest state | Fixed: stale rejection |
| Expired image could remain readable until cleanup | Fixed: read-time expiry; logical deletion and secure_delete |
| RTC programming failure could permanently power off | Mitigated in code with ESP deep sleep + latch hold; physical gate |
| Valid RTC skipped actual NTP sync wait | Fixed: bounded sync wait |
| Basic authentication lacked explicit logout and expiry | Replaced by revocable opaque sessions |
| Browser sibling path mistaken for security boundary | Documented: dedicated origin or explicit shared-origin trust required |
| UI and notifier coupled to HTTP root | Extracted dedicated modules |
| Credential rotation left existing sessions usable | Fixed: credential-derived session token digest |
| Uncalibrated image detector | Intentionally UNKNOWN; real-image classification remains blocked |
| Battery percentage and low battery alert | Pending measured voltage curve |
| Device firmware still mixes hardware and orchestration | Further decomposition and host-side fault injection planned |
| Outbox external exactly-once impossible | At-least-once semantics; duplicates possible; further retry policy tests needed |
| Dependencies and image decoder security | Dependency vulnerability scan and patch review before production |
| Proxy rate limits and TLS deployment | Not verified; production HOLD |

## Round 3
- Firmware orchestration extracted into a portable cycle policy and ESP32 adapter; tests exercise failed RTC, unscheduled boot, missing configuration, Wi-Fi failure, clock write failure and deadline startup failure. Runtime watchdog and physical power behavior still need hardware validation.
- Notification retry uses persisted per-row exponential backoff (60 s to 1 h); a failed row does not block later eligible events. Notifications can therefore arrive out of order; event timestamps remain explicit. Acknowledgement is at least once, not exactly once.
- Python dependency vulnerability audit added to CI; ESP32 dependency review remains open.

- First strict pip-audit failed on Pillow 11.3.0 and Starlette 0.46.2. Update Pillow to 13.0.0 and FastAPI to 0.166.0 with explicit Starlette >=1.3.1,<2. Re-run the audit and all compatibility tests; no advisory suppressions. Dependency resolution/lockfile remains a follow-up.

## Round 4
- Added an opt-in reference detector, explicit calibration data and synthetic sequence tests. Default remains UNKNOWN. Actual accuracy and threshold approval are deferred until real images. Prior known frame and notification transition are evaluated in the same transaction; duplicate uploads do not invoke detection.

- Added independent ntfy deployment, deny-all access, publisher/reader ACL procedure, non-root loopback service, reverse-proxy example, rollback/backup and calibration mount. Real proxy/ACL checks remain pending; image tag is a candidate pinned version, not yet container-verified.

- Battery estimate now uses an optional explicit monotonic voltage curve; default remains raw voltage only. Low battery alert at <=20%, rearm at >=30%; hysteresis survives restart. Example curve is synthetic; approval requires actual battery measurements.

- Added offline labelled-sequence evaluation and an actual ntfy container ACL smoke test with synthetic CI credentials. No real mailbox images or host configuration required.

- Tightened image decoder to JPEG-only dispatch, rechecked slot deadline under the monitoring transaction lock (late decode cannot produce a spurious recovery), and used a relative redirect for /mailbox without relying on forwarded Host/scheme. Added boundary test.

- Previous firmware CI resolved Arduino 2.0.17 / ESP-IDF 4.4.7, an old branch. Migrate to official PlatformIO 8.0.0 with Arduino 3.3.12/IDF 5.5.5 as a lower-risk upgrade than a new Arduino major version. Build and physical compatibility must be verified; this does not establish absence of native advisories. Sources: https://github.com/platformio/platform-espressif32/releases/tag/v8.0.0 and https://docs.espressif.com/projects/esp-idf/en/latest/esp32/versions.html.

- Added a non-root read-only server container runtime smoke test (authorization, session persistence and logout after restart) and parametric Timer Camera F wall holder with STL export job. Physical fit, tape and latch strength remain hardware acceptance items.

## Round 5 — counterexamples on be37664
- R08: an OCCUPIED staging capture previously queued a notification and suppressed the first operational arrival. Gate all capture notifications on enrollment; reset operational comparison to UNKNOWN before first active capture. The staging image is still viewable.
- R06: after a server outage, capture ingestion before the monitor tick hid two missed slots. Evaluate preceding expired slots atomically before inserting the recovered capture, recording offline and recovery without duplicating an already-known outage.
- R12: indefinitely failed outbox rows escaped one-year retention. Apply retention to all notification records (including unsent); explicit tradeoff: an event older than one year is not delivered. Prior image comparison also respects 30-day age at read time.
- Regression tests: pre-enrollment, future enrollment, first arrival, recovery-before-monitor, one miss and expired unsent notification.

- R07/R08: switching reference/thresholds previously reused the prior occupied image and last-known state from the old calibration; switching back could reuse older evidence. Persist detector revision on every capture, reset state/compare baseline on each revision boundary, add tests including A→B→A. First calibrated UNKNOWN is now notified once; disabled commissioning remains quiet. A new baseline can deliberately produce a fresh arrival alert.

- R02/R05: malformed RTC BCD such as 0x1a (previously accepted as minute 20) could shift scheduling; validate raw fields before conversion. After writing UTC, read back the clock with a bounded +2 s tolerance; reject unsupported years rather than silently wrap. Host codec tests cover corrupt fields. Actual BM8563 reserved-bit behavior and clock readback are still hardware gates.
- CAD static review: latch tip must move at least 4.25 mm laterally to clear the nominal rail interior (12.45−8.2 mm), with ~27 mm free cantilever length. A first-order cantilever strain estimate is ~1.6%, not a verified PETG fatigue margin. The sharp hook/root transitions and print orientation make mechanical life uncertain. Retain Rev A as experimental, require repeated removal test before finalizing hook engagement. Lens clearance by bounding geometry is not an optical or mechanical validation; verify full field of view and withdrawal clearance. No mechanical change without a fit test.

## Round 6
- R02/R05: deadline stopped before Wi-Fi cleanup/RTC programming, and asynchronous deadline read mutable RTC alarm state. Keep watchdog through cleanup; deadline path uses a pre-armed monotonic sleep plan, holds power unconditionally, and arbitrates terminal sleep with one atomic owner. This is a conservative fallback, not proof that ESP32/RTC electrical behavior is correct. Hardware timing still required.
- R02/R04: an invalid RTC plus a plausible retained ESP system epoch could allow a capture and RTC write without a successful synchronization. Require either validated RTC or observed SNTP completion; stop SNTP before selecting slot/committing UTC. Host tests cover invalid RTC with failed sync or Wi-Fi. NTP is not authenticated; an incorrect network clock remains a documented trust/availability risk.

- R11/R12: SQLite executescript committed the initialization transaction before migrations, leaving partially migrated schemas on failure. Execute static DDL individually, use user_version and reject future schemas. Regression tests exercise legacy preservation and DDL rollback after deliberately invalid state schema.
- R09/R11: rotating credentials A→B→A previously revived old sessions. Persist a credential-generation fingerprint, purge sessions transactionally when credentials change, and reject sessions from a stale configuration. Existing pre-generation sessions are intentionally revoked once on upgrade. A rollback of the entire DB backup can still restore historical sessions; rotate credentials after restoration.
- R06/R08: a slow ntfy request delayed monitoring and retention. Run delivery independently and cap Uvicorn concurrency to 32; reverse proxy limits remain mandatory. Not a complete DoS defense.
