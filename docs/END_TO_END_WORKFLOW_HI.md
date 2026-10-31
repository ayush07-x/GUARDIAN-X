> Current setup and login: `../START_HERE_V42.md` and `../android-app/BUILD_APK.md`. The hardware/phone checks below remain reference material.

# GUARDIAN-X V26 — Hardware से Fire Detection, GSM, App, PDF और Evacuation तक

**स्थिति:** Software integration / pilot reference. यह certified fire-alarm या evacuation system नहीं है। Real detector, local alarm, electricity/power supplies, cellular network, Android alerts और escape routes को qualified professionals से commission और independently verify कराना आवश्यक है।

## 1. शुरुआत में कौन-कौन सी चीजें configure करनी हैं?

1. **Backup**: अपना पुराना `guardian_x.db`, `.env.local`, deployment maps, incident images और logs संभालकर V26 को नए folder में extract करें। `.env.local` में local demo password है तो उसे public server पर न रखें।
2. **Server**: `INSTALL_DEPENDENCIES.bat`, फिर `START_WEBSITE.bat`। `http://127.0.0.1:8000/` website खोलें। अगर पुराना server port 8000 पर चल रहा है तो CTRL+C से बंद करें।
3. **Building**: Admin से building बनाएं, प्रत्येक floor का map upload करें, rooms/stairs/exits review करें। Map AI केवल survey/draft recommendations देती है; sensor mounting और exit routes certified review से तय करें।
4. **Customer**: Admin customer/team accounts, assigned site/device और active plan configure करे; customer सिर्फ अपने assigned devices, incidents और GSM status देखता है।
5. **Hardware token**: Admin → Sites & Devices → Generate Device Pairing Token, और device ID व secret केवल installer को दें। Token को source-code repository या public dashboard में publish न करें।
6. **Gemini**: Optional dashboard explanation/analysis के लिए; local fire alert, GSM और SOS इससे independent हैं।
7. **ESP32-CAM**: अलग camera board पर V25/V26 photo uploader sketch configure कर सकते हैं; यह incident trigger होने पर image upload करता है।

## 2. Recommended hardware architecture (एक main ESP32)

`ESP32 sensor inputs + SIM800L -> Guardian X server (Wi-Fi) -> customer Web/App history + incident photos + PDF`

Wi-Fi खराब होने पर local ESP32 को eligible emergency में **GSM call/SMS attempt** और physically installed local alarm/voice करना चाहिए। GSM module **internet के बिना भी** 2G cellular coverage पर काम कर सकता है। Cloud/Android/PDF के लिए server/network चाहिए।

**One-board sketch:** `firmware/guardian_x_all_in_one_esp32_gsm/guardian_x_all_in_one_esp32_gsm.ino`. **ESP32-CAM अलग board है।**

| Component | Main ESP32 GPIO | काम |
|---|---|---|
| DHT22 | 4 | Temperature / humidity |
| MQ analog (calibration needed) | 34 | Raw smoke/gas proxy, certified smoke detector नहीं |
| Flame input | 32 | Flame sensor alert; polarity bench verify |
| PIR motion | 14 | Motion/occupancy context; fire trigger नहीं |
| SOS push button | 15 (to GND, pull-up) | Manual emergency |
| SIM800L TX | ESP32 26 (RX) | Modem -> controller UART |
| SIM800L RX | ESP32 27 (TX) through **2.8V-safe level shifter** | Controller -> modem AT commands |
| Optional reviewed relay driver | 25 | Approved local alarm driver; default **disabled** |
| Optional DFPlayer RX/TX | 17 / 16 | Approved voice pack; default **disabled** |

SIM800L के लिए **अलग regulated ~4.0 V supply capable of >=2A peaks**, nearby low-ESR decoupling, correct antenna और common ground जरूरी हैं। न ESP32 3V3, न direct USB 5V, न unregulated diode drop से power दें। SIM800L **2G-only** है; site पर compatible voice/SMS-enabled SIM और coverage confirm करें। Carrier का public coverage map indoor coverage की गारंटी नहीं है।

**Important:** Node+Gateway वाले दूसरे architecture में flame का pin 27 node पर है और GSM pins 26/27 *दूसरे gateway ESP32* पर होते हैं। एक main ESP32 वाले version में flame को GPIO32 पर रखना जरूरी है, ताकि pins collide न करें।

## 3. Physical motion से emergency तक: 12 stages

**Stage 1 — Monitoring:** ESP32 PIR, DHT22, flame, SOS और calibrated smoke/gas sensor inputs पढ़ता है। Raw MQ reading actual smoke concentration/approved alarm नहीं है।

**Stage 2 — PIR motion:** कोई व्यक्ति पास से निकले तो `motion=true`। यह movement dashboard पर दिखता है, लेकिन **motion alone कभी FIRE नहीं बनता**।

**Stage 3 — Risk trend:** Smoke proxy, temperature, flame और other inputs के आधार पर local score और time-window trend निकलते हैं। यह experimental **heuristic** है, प्रमाणित probability या calibrated commercial fire-detection metric नहीं।

**Stage 4 — Warning:** Temperature/smoke बढ़ रहे हों तो server `WARNING` और inspection action दिखाता है। DHT sensor fail होने पर `TEMPERATURE SENSOR FAULT` warning मिलती है; इसे valid zero-degree temperature नहीं माना जाता।

**Stage 5 — Critical emergency:** Manual SOS, flame input, या smoke + heat का confirmed pattern critical होता है। SOS या flame alarm को सिर्फ AI या camera uncertainty से suppress नहीं करते।

**Stage 6 — On-device action:** **Local relay और DFPlayer अभी default off** हैं। Installer-approved hardware/wiring और voice audio verify होने के बाद ही उन्हें enable करना है। Reference firmware में alarm latch है; cloud से auto-reset नहीं होता।

**Stage 7 — SIM800L fallback:** Local device UART द्वारा `AT`, `AT+CPIN?`, `AT+CREG?`, `AT+CSQ` जाँचता है। Eligible emergency में configured number को SMS submit (`AT+CMGS`) और voice call dial (`ATD...;`) करने की कोशिश करता है; cooldown repeated alert storms रोकता है। Web server unavailable होने पर भी attempt path मौजूद है। **Dial command accepted ≠ call answered; SMS accepted ≠ delivered.** Contact खाली छोड़ने पर कोई GSM call/SMS नहीं जाएगा।

**Stage 8 — Server event:** Wi-Fi available हो तो sensor payload authenticated `POST /api/hardware/ingest` के जरिए FastAPI पहुँचता है। Server critical incident ID, device ID, UTC timestamp, risk result और readings DB में record करता है। Gmail/Telegram की जरूरत नहीं।

**Stage 9 — Camera:** Separate ESP32-CAM pending critical incident की फोटो upload कर सकता है। Photo **evidence** है, अपने आप independent verified fire classifier नहीं है। Camera failure के कारण SOS/fire alert delay या suppress नहीं होना चाहिए।

**Stage 10 — Customer dashboard:** Incidents & Reports → unique incident, status, sensor readings, acknowledgement, photo evidence दिखते हैं। Customer assigned site के records ही देख सकता है।

**Stage 11 — Premium PDF:** User PDF download करे तो timestamp, event, node और available camera photo सहित incident report बनती है। `reportlab` Python dependency installed होनी चाहिए। Demo flow software में verified है।

**Stage 12 — Android Guardian X:** App foreground/background incident monitor के supported conditions में notification दिखाता है; tapping opens incident details/photo, user acknowledges. Mobile phone/app बंद हो तो notification guarantee **नहीं** है। Future reliable production push setup अलग commissioning चाहता है।

## 4. Evacuation आवाज़ कैसे चलेगी?

1. Building → map analyze → exit/stair labels verify → **draft voice script preview**.
2. English/Hindi approved scripts generate; Windows Offline SAPI option is available if a compatible system voice is installed, or configured Gemini TTS can be used.
3. MP3 output को manually listen और approve करो; गलत script/site route deploy मत करना।
4. DFPlayer-compatible generic, approved emergency announcement को `microSD/mp3/0001.mp3` पर copy करो। Board से DFPlayer UART RX/TX जोड़ना होगा। Firmware में `APPROVED_VOICE_ENABLED` सिर्फ physical verification के बाद `true` करो।
5. यह केवल **pre-approved generic local message** चलाता है; website पर दिखने वाला dynamic exit recommendation automatically speaker पर नहीं भेजता। Approved escape routes के बिना dynamic evacuation direction देना unsafe है।

## 5. GSM Module dashboard के साथ कैसे जुड़ेगा?

**One main ESP32:** Device Token के साथ `/api/hardware/ingest` sensor readings, `/api/hardware/gsm/status` modem/attempt status post करता है।

**Multi-node option:** Node → ESP-NOW → Gateway with SIM800L → `POST /api/gateway/ingest`, body में `gsm` report; server पर `GATEWAY_INGEST_KEY` जरूर set हो।

**Dashboard:** App Center → **GSM / SIM800L Status**: SIM ready, 2G network registered, AT+CSQ signal, last modem action, last result, last attempt time, stale/offline state। Customer को सिर्फ assigned devices के results; Admin को सभी की list accessible। कोई dashboard button किसी stranger को सीधे emergency call नहीं कर सकता।

GSM number **अभी firmware config से बदला जाता है**, web dashboard से नहीं। यह real-time local backup को cloud पर निर्भर न रखने का deliberate choice है; no-code fleet provisioning future phase होगा।

## 6. अगर सिर्फ localhost पर server चल रहा है

- Laptop पर `127.0.0.1:8000` only laptop itself है। ESP32 के firmware में **laptop का 192.168.x.x LAN IP** डालना है, जैसे `http://192.168.1.50:8000`। Example address कॉपी-पेस्ट मत करना; actual `ipconfig` से पता देखें।
- Windows FastAPI launcher `--host 127.0.0.1` पर चलता है। किसी ESP32 को local LAN से connect करवाने के लिए server LAN interface पर authorized binding (`--host 0.0.0.0`) और strictly scoped Windows firewall rule चाहिए। **इससे server local network पर accessible हो जाता है—default credentials, open registration या exposed sensor token न रखें।**
- Plain HTTP over trusted LAN is temporary pilot only; production में HTTPS certificate verification required है। Public internet पर plaintext device bearer tokens कभी मत भेजें।
- SIM800L calling को laptop/server की जरूरत नहीं, लेकिन power और supported 2G network दोनों चाहिए।

## 7. अभी बाकी वास्तविक validations

- Node and single-board sketch **Arduino compile / flash on exact ESP32 version**: not verified in this environment.
- Hardware wiring, SIM800L power bursts, antenna, 2G SIM, dial/SMS, false alarms, relay/voice/PA amplifier: **not tested**.
- Real Android push/notification delivery in doze, permission denied, offline and closed app: **not guaranteed**.
- Complete browser UI click-through on localhost was blocked by browser policy; isolated static App Center preview rendered correctly.
- Emergency classification thresholds require calibration and qualified external review; not certified.
- Gateway-node ESP-NOW encryption, packet buffering, redundancy, watchdog/power backup are not complete production protections.

**Local software check**: 23 targeted API/permission/integrity checks, 32 legacy feature regressions and an actual localhost Uvicorn demo-photo-PDF smoke path passed. They are not a substitute for hardware and user acceptance tests.

## 8. Optional safe-start local LAN launcher

V26 में `START_LAN_PILOT.bat` दिया गया है। यह launcher कमजोर demo password या missing persistent signing secret होने पर LAN server शुरू करने से मना करता है। पहले `.env.local` में strong admin password (12+ chars) और 32+ character random `GUARDIAN_AUTH_SECRET` डालें; फिर private trusted Wi-Fi/LAN पर pilot के लिए इस launcher को चलाएँ। यह Windows Firewall खोलता नहीं है—उन rules को site-specific तरीके से configure करना होगा। Public deployment के लिए इसे direct use न करें; reverse proxy, HTTPS और security hardening चाहिए।
