# Guardian X

**IoT safety monitoring and incident management**

Guardian X is a personal project I am building to make sensor monitoring and incident information easier to use. It combines ESP32-based devices with an Android app and web dashboard.

The project is designed for different types of facilities, including schools, offices, hospitals and homes.

## What it does

- Reads temperature, smoke and flame sensor data from connected devices.
- Shows device status, recent readings and reported incidents.
- Gives incidents a location, timeline and response status.
- Supports separate access for customers, team members and administrators.
- Provides a web dashboard and an Android app.

## Stack

ESP32 · Python / FastAPI · Android (Java) · HTML · CSS · JavaScript

## Project structure

- `android-app/` — Android application
- `firmware/` — ESP32 source
- `assets/`, `index.html` — web interface
- `main.py` and `guardian_*.py` — backend
- `tests/` — automated tests
- `docs/` — technical notes

## Running the project

Start with `START_HERE_V43.md` and the setup notes in the relevant folders. Configuration and hardware dependencies vary by deployment, so the complete system cannot be run by opening the app alone.

## Status

**V43 — development prototype.** This repository contains a sanitized source snapshot, not a certified safety product. The software, sensor calibration and alert delivery still need real-world validation.

The repository is private. Credentials, personal data, incident evidence and production configuration should not be committed.

© 2026 Ayush Kumar. All rights reserved.
