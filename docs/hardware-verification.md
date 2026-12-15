# Timer Camera F hardware validation (HOLD until tested)

No physical verification has been performed. Use the existing device, no external illumination, controlled test images with no addresses or personal information.

| ID | Scenario | Observable evidence / pass condition |
|---|---|---|
| HW01 | USB flash and cold boot | Correct board; power hold asserted; no credential logging |
| HW02 | RTC invalid after storage | SNTP obtains time, writes UTC, next JST alarm correct |
| HW03 | Normal schedule | Images accepted only for 08,10,12,14,16,18,20,21 JST; no night captures |
| HW04 | 21:00 to next 08:00 | Battery-only 11h absolute alarm; verify actual current and wake |
| HW05 | Wi-Fi absent / wrong CA / unreachable endpoint | No insecure fallback; bounded active time, max 3 attempts, returns to sleep |
| HW06 | RTC I2C failure | Power latch stays asserted for ESP deep sleep fallback; later recovery after reconnect; measure consumption |
| HW07 | JPEG capture and retry | Same image reused; validated dimensions; telemetry plausible |
| HW08 | Closed mailbox, daylight and night | Measure RSSI, JPEG visibility and brightness, include a postcard and thin envelope |
| HW09 | Complete darkness | UNKNOWN, never EMPTY; no illumination added in v1 |
| HW10 | Battery operation | Measure sleep current, per-cycle mAh and actual usable battery capacity; extrapolate 8 captures/day, then confirm endurance |
| HW11 | Repeated reset or brownout | No boot loop or permanent off; no repeated captures outside slot |
| HW12 | End-to-end | Authenticated dashboard, private ntfy, 2 missed slots alert and recovery |

Record firmware commit, build configuration (redacted), RTC state, server receipt time, test evidence and pass/fail. Do not commit real images, network credentials or private endpoints to the public repository. Test with a staging server and a separate database, not the existing service.

## Initial smoke test

Build with PlatformIO from firmware/. Copy include/local_config.example.h to include/local_config.h locally and set verified CA, endpoint and token. Confirm USB serial device; use pio run -d firmware -t upload. The production schedule cannot be overridden by manual API requests. For a timed end-to-end run, choose an upcoming real capture slot; if RTC is already valid, a boot outside a slot schedules the next wake without sending. Verify server and device use consistent UTC/JST interpretation. Do not leave USB attached when measuring battery power.

## Acceptance gate

Hardware evidence is required for RTC power management, low-light quality, TLS and power budget. If the dark-scene results fail, revisit the optics/ambient light requirements with the owner before adding lighting. No claim of 30-day endurance without measurement.
