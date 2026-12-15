# Firmware (experimental)

PlatformIO target m5stack-timer-cam, Arduino ESP32 2.x, OV3660. Copy include/local_config.example.h to include/local_config.h and configure Wi-Fi, HTTPS endpoint, per-device token and the correct CA certificate locally. Do not commit credentials. Unconfigured build is safe to compile; does not send images.

UTC RTC, JST schedule. BM8563 absolute hour/minute alarm handles 21:00 to 08:00; relative countdown is only for invalid RTC recovery, not normal capture. ESP deep-sleep timer fallback is for USB testing. 30s capture/network watchdog; maximum 3 HTTP attempts including initial; no redirects, TLS verification required. Same buffer reused on retry. VGA, auto exposure/gain, AEC2 night mode, discard 3 warm-up frames. No lighting.

Reference: https://docs.m5stack.com/en/unit/TimerCamera-F and https://github.com/m5stack/TimerCam-arduino (pinout and RTC alarm behavior), https://github.com/espressif/esp32-camera (sensor control).

Hardware gates: verify power latch/RTC interrupt, UTC write and readback, USB fallback and watchdog behavior, no boot-loop on brownout, NTP synchronization (valid RTC currently permits upload without waiting for NTP), actual low-light exposure stabilization, voltage calibration, TLS chain and HTTP fault injection. Do not deploy unattended before real-device tests.

RTC fail-safe: verify alarm registers and interrupt enable, keep the power latch asserted through ESP deep sleep if external RTC programming fails. This fallback consumes more energy than normal power-off and must be physically verified; check GPIO hold behavior, I2C disconnect, USB sleep and alarm recovery. The code briefly waits for actual SNTP completion even when a valid RTC exists. RTC date validation rejects dates normalized by mktime.

Toolchain migration: pinned official PlatformIO Espressif 32 platform 8.0.0, Arduino-ESP32 3.3.12 / ESP-IDF 5.5.5 (https://github.com/platformio/platform-espressif32/releases/tag/v8.0.0). Revalidate the ESP32 adapter build and hardware behavior, particularly RTC, camera and TLS. Do not flash unverified builds. CI prints resolved packages; the Python pip-audit gate does not cover native firmware dependencies.

Deadline arbitration: watchdog remains active through disconnect and RTC programming. A forced deadline never trusts mutable RTC registers; it keeps the latch asserted and sleeps using a monotonic fallback computed before blocking work. Normal and forced sleep have a single atomic owner. The forced path can use more standby current and can wake at a stale slot after NTP correction; next boot revalidates RTC/schedule. Invalid RTC must be repaired by successful SNTP before capture or clock write. Actual timing, latch behavior and SDK callback interaction remain physical acceptance items.
