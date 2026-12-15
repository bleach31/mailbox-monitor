# Mailbox Monitor

Battery-powered M5Stack Timer Camera F and an ARM64 server for periodic private mailbox monitoring. Notifications via ntfy.

Experimental implementation. Not ready for public deployment. No production credentials, images or hostnames belong in this public repository.

- [Requirements](docs/requirements.md)
- [Architecture](docs/architecture.md)
- [Threat model](docs/threat-model.md)
- [Staging deployment](deploy/README.md)
- [Firmware status](firmware/README.md)

Server tests: `cd server && python -m pip install -r requirements-dev.txt && python -m pytest`.
Firmware schedule tests: `g++ -std=c++17 firmware/tests/schedule.cpp -o /tmp/mailbox-schedule && /tmp/mailbox-schedule`.
