# Firmware status

Portable schedule first. Actual camera/RTC/HTTPS hardware adapter is pending; do not flash as-is. Reference: https://docs.m5stack.com/en/unit/TimerCamera-F and https://github.com/m5stack/TimerCam-arduino. Need validate power latch on battery, BM8563 long alarm (11h), invalid RTC fallback, camera night mode, TLS root CA and total network deadline. Capture at scheduled slots only. No continuous video or illumination. Never call setInsecure. Local credentials must not enter repository.
