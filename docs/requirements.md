# Requirements v0.1

| ID | Requirement | Acceptance |
|---|---|---|
| R01 | Timer Camera F, battery, no supplementary illumination | Real hardware test |
| R02 | 08,10,12,14,16,18,20,21 JST only | Schedule tests incl. overnight |
| R03 | Prefer low-light exposure and gain; VGA JPEG initial | Dark-scene test; never infer empty from darkness |
| R04 | HTTPS with certificate validation, independent device credential | Invalid credentials/cert rejected |
| R05 | 30s total network budget, up to 2 retries, then next slot | Fault injection on firmware |
| R06 | Server detects 2 consecutive missed slots; 5min grace | Tests incl. restart and night |
| R07 | EMPTY/OCCUPIED/UNKNOWN; additions and recovery; preserve last known state | Real labelled images and state tests |
| R08 | ntfy notification on arrivals/additions, unknown transition, offline, low battery; no collection notification | State and outbox tests |
| R09 | Authenticated dashboard and history, sibling /mailbox/ route | Subpath and auth tests |
| R10 | ARM64 Docker, isolated from existing services | Staging deployment test |
| R11 | Idempotent ingest, bounded validated images, no secrets in git | Security and replay tests |
| R12 | 30-day image retention, 1-year metadata target | Retention tests |
| R13 | Battery voltage and RSSI; 30-day battery target | Real power measurement |

First milestone: authenticated ingestion and read-only UI, scheduling and monitoring. Recognition must remain UNKNOWN until calibrated. No external image sharing. Notifications contain only a link, not an attachment until attachment ACLs are verified.
