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
