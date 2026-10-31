# V41 firmware

Use `../START_HERE_V42.md` and `../docs/INCIDENT_WORKFLOW_HI.md` for the GXN3 node/gateway/UART-camera workflow.

## Current gateway changes

`guardian_x_gateway_espnow` stores per-event SMS audit in a separate LittleFS `.sms` outbox, uploaded when Wi-Fi/backend are available. Keep the device token configured. `+CMGS` means Submitted; no SMS delivery-receipt parser is included. Timeout without a reference is Unknown. Server-observed times are labelled accordingly. No phone number or token is stored in audit files. Storage/network failure does not disable local alarm activation.

Gateway self-report adds `gateway_ok`. Power/battery remain unknown unless separately instrumented. Local node and gateway alarms must be commissioned independently of cloud/billing. Generic voice pack track 0001 is the emergency announcement; review and replace old SD-card route/all-clear packs before use.

## Server compatibility

Direct provisioned ESP32 devices continue using `/api/hardware/ingest` with `X-Device-Token`. For the current gateway, provision each physical node and set its `X-Device-Token` in `tokenForNode`; per-event SMS audit requires that credential. The shared `X-Gateway-Key` fallback is for a local pilot only. Legacy `/api/sensor` now always requires `SENSOR_INGEST_KEY` / `X-Guardian-Key`, including local pilot mode. Physical ingest timestamps use server receipt time. Keep separate IDs for separate customers.

# Guardian X — Current reference firmware

These Arduino sketches are prototypes for installer validation, **not certified fire-alarm firmware**. The V41 ESP-NOW gateway was compiled with ESP32 core 3.3.0 and ArduinoJson 7.4.2. No boards were flashed or physically commissioned; other unchanged variants were not recompiled for V41.

## Alternative legacy topology: single main ESP32 + ESP32-CAM

- `guardian_x_all_in_one_esp32_gsm/` — DHT22, MQ analog sensor, flame, PIR motion, SOS, SIM800L, optional DFPlayer; device-specific token; authenticated telemetry/GSM reports.
- `guardian_x_esp32cam_uploader/` — separate ESP32-CAM captures incident photo using the authenticated camera path.

Set Wi-Fi SSID, password, laptop LAN/server URL, device ID and per-device token before flashing; use valid HTTPS certificates for a public deployment. For local LAN testing the address is the laptop's LAN IP **not 127.0.0.1**.

## Multi-node alternative

- `guardian_x_node_espnow/` — sensor ESP32 nodes (GPIO assignments in source).
- `guardian_x_gateway_espnow/` — one gateway ESP32 handling site telemetry, SIM800L and optional local response. Use matching GXN2 packet firmware on both sides. ESP-NOW authentication/retry/offline buffering requires further engineering before real installations.

## SIM800L caution

SIM800L TX → ESP32 RX GPIO26; ESP32 TX GPIO27 → SIM800L RX via a **suitable level shifter**; common ground. Use **separate regulated ~4 V power**, sized for up to ~2 A transmission peaks, with capacitors and antenna. Never connect SIM800L power directly to 5 V or ESP32 3.3 V. SIM must support **2G circuit-switched calling/SMS** and have valid subscription, coverage, antenna and outgoing permissions. Annual M2M plan with data-only service will not provide voice calls.

SIM800L dialing/SMS submission proves neither pickup nor human receipt. Conduct supervised scheduled test calls. The dashboard displays reports from configured firmware; no remote call is initiated by the dashboard itself.

## Alarm and evacuation

Motion alone never triggers fire. Manual SOS and serious flame/sensor combinations need a locally commissioned alarm that does **not** wait for the server, AI, phone app or camera. Relays and DFPlayer/voice outputs are disabled by default; installers must follow approved building plans and fire-safety requirements before enabling physical devices. Treat MQ analog values as uncalibrated until validated.

## Deployment verification required

Verify sensor pin polarities and scaling, actual power consumption, firmware compile and flash, GPIO collisions, failover when Wi-Fi/phone is off, SIM network registration, real call/SMS delivery, speaker route playback, site-specific false alarms, and professional fire-safety commissioning.
