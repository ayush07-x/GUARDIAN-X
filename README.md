<p align="center"><img src="assets/guardian-x-shield-v14-transparent.png" alt="Guardian X red-blue shield" width="120"></p>
<h1 align="center">GUARDIAN X</h1>
<p align="center"><strong>Connected Safety Monitoring & Emergency Coordination</strong></p>
<p align="center"><em>Built by Ayush Kumar · Student Developer · IoT, Android & Web</em></p>

<p align="center"><strong>Prototype · Private Development · V43</strong></p>

---

## Overview

**Guardian X** is a multi-sector IoT safety-monitoring prototype exploring how schools, offices, hospitals, coaching centres, commercial buildings and homes can better understand device status, review incidents and coordinate authorized responses.

It combines ESP32-based sensor nodes, a Python service, an Android application and a web-based monitoring dashboard.

> ⚠️ **Safety notice:** Guardian X is a research/development prototype. It is not a certified fire-alarm, suppression or life-safety system. Use approved independent local alarms and professionally commissioned safety arrangements. Alert delivery, hardware reliability and risk prediction must be independently validated before real-world deployments.

## What is inside?

| Component | Location | Purpose |
| --- | --- | --- |
| Python backend | `main.py`, `guardian_*.py` | APIs, sensor reports, incident workflows |
| Android client | `android-app/` | Customer/admin mobile interface |
| Web dashboard | `index.html`, `assets/`, `script.js` | Monitoring, visualization and facility management |
| ESP32 firmware | `firmware/` | Sensor-node/gateway development |
| Tests | `tests/` | Automated source-level regression tests |
| Documentation | `docs/`, `START_HERE_V43.md` | Setup and architecture notes |

## Product focus

- **Clarity first:** monitoring, device faults and incident details that non-technical users can understand.
- **Multi-sector:** facility-aware labels and permission-scoped property information.
- **Response coordination:** incident locations, alert states, evidence and reports.
- **Practical engineering:** versioned builds, testing and documented limitations.

## Getting started

1. Read [V43 setup guidance](START_HERE_V43.md).
2. See [server instructions](SERVER_SETUP.md) and [Android build notes](android-app/BUILD_APK.md), if present.
3. Copy `.env.example` to a **local** environment file and set your own credentials; never commit real secrets.
4. Review [security guidance](SECURITY.md) and [YIIC Week 1 setup](YIIC_WEEK1_SETUP.md).

## Development & privacy

This is a **private** development repository. Production data, private customer records, incident imagery, credentials and Android signing secrets must never be committed. Contributions and access are restricted to authorized collaborators.

**© 2026 Ayush Kumar. All rights reserved.** No open-source license is granted by this repository.
