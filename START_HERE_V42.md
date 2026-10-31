# Guardian X V42 — यहाँ से शुरू करें

यह complete replacement source package है: Python backend, web dashboard, Android source और नया debug APK, ESP32 firmware, और regression tests। इसे पहले अलग test folder में चलाएँ।

## V42 में नया

- Customer Home में device चुनते ही **Temperature, Flame और Smoke** सामने दिखते हैं। **More sensors** से बाकी channels खोलें। Missing/old/faulty readings को normal या zero नहीं दिखाया जाता। Smoke value sensor की raw reading है, certified air-quality value नहीं।
- किसी sensor card पर tap करके उसका graph देखें। **15 minutes / 1 hour / 6 hours / 24 hours** चुनें। Graph हर interval का peak दिखाता है; missing intervals में gap रहता है। Flame का graph detected/not detected की steps दिखाता है। Web पर exact readings table भी उपलब्ध है।
- Web और Android में matching blue-red metallic 3D-style icons, साफ cards और छोटी transitions हैं। Emergency और reduced-motion mode में decorative animation बंद रहती है।
- Admin **Workspace** में search और चार internal groups से tools मिलते हैं: Facilities & deployment, Safety & response, Accounts & service, Advanced tools। Facility setup shortcuts account, plan, device registration और location review तक ले जाते हैं। Customer की पाँच main navigation categories वही हैं।
- Native Android में map देख सकते हैं; physical verification/editing के लिए web installer workflow इस्तेमाल करें।

## रोज़ का उपयोग

1. अपनी ID/password से login करें। Facility customer को सिर्फ अपनी assigned facilities और devices मिलेंगी।
2. Home पर सबसे पहले open incidents, device faults और बाकी checks देखें। Danger red, fault/overdue amber है। Missing reading का अर्थ healthy नहीं है।
3. **Incidents** में affected floor/room, photo, सरल explanation और delivery history खोलें। **Acknowledge** दबाने पर staff response दर्ज होगा; hardware alarm reset नहीं होगा।
4. **Facility map** में installer-confirmed device positions देखें। Incident की location घटना के समय के map से जुड़ी रहती है। नई map upload पर positions फिर verify करनी होंगी।
5. **Inspections & tests** में वास्तव में हुए checks दर्ज करें। Drill schedule और maintenance के existing workflows बने हैं।
6. मुख्य navigation: **Home · Incidents · Support · Billing · Settings**।

## Alert status का सही अर्थ

| Status | मतलब |
| --- | --- |
| Queued | भेजने के लिए दर्ज / तय समय का इंतज़ार |
| Submitted | Provider या modem ने submission स्वीकार किया |
| Delivered | इस Android app की authenticated receipt मिली; व्यक्ति ने पढ़ा, यह साबित नहीं होता |
| Acknowledged | Authorised user ने स्पष्ट acknowledgement किया |
| Unknown / retry queued | Sending outcome स्पष्ट नहीं; duplicate delivery संभव है |

Included SIM800L firmware SMS के लिए `+CMGS` reference पर **Submitted** दिखाता है। SMS और browser push delivery receipts इस version में उपलब्ध नहीं हैं; उन्हें Delivered नहीं बताया जाता। Calling command accepted होने का अर्थ call answered नहीं है।

## Server चलाना / पुराने installation को update करना

- पहले database, configuration, deployments/maps, incident media, device tokens और Android signing key का backup लें।
- ZIP को नए folder में extract करें। Existing configuration और data की staging copy पर upgrade जाँचें। Database migration additive है; पुराने push submission timestamps को actual delivery मानने की गलती ठीक होती है।
- Windows: `INSTALL_DEPENDENCIES.bat`, फिर `START_WEBSITE.bat`। केवल नई installation पर `FIRST_RUN_SETUP.bat` से अपना admin account बनाएँ।
- Current UI नहीं दिखे तो reload करें; V42 का नया service-worker cache है। Authenticated API, maps, photos और PDFs offline shell cache में नहीं रखे जाते।
- Existing customer/site assignments और reviewed files बनाए रखें। AI map suggestions अपने आप physical verification नहीं बनतीं।

## Installer: physical location verify करना

1. Device को सही customer और facility/site assign करें; Deployment Studio में map upload करें।
2. Home → **Facility map**, या installation tools → **Review physical device locations** खोलें।
3. सही device और map page चुनें। Actual device point पर click करें या percentages भरें; floor और room लिखें।
4. Exact map page review और on-site physical confirmation दोनों check करें; save करें। केवल installer administrator यह approval कर सकता है।
5. Incident में उसी snapshot की floor/room और device pin खुलेगी। Map unavailable/changed हो तो warning दिखेगी; guessed pin नहीं बनेगी। कोई automatic evacuation route या all-clear announcement नहीं बनता।

## Android

नया APK: `android-app/APK/Guardian-X-V42-debug.apk`। यह testing/pilot build है। Normal login पर address field नहीं है। बिना preconfigured service के **Connection help → Installer setup** से trusted local server एक बार configure करें।

Customer release के लिए अपनी वास्तविक deployed HTTPS origin को `GUARDIAN_SERVER_URL` में set करके अपनी signing key से build करें। कोई fake/default public server नहीं डाला गया है। Release बिना HTTPS address के build नहीं होगी। पूरी instructions: `android-app/BUILD_APK.md`।

Native push के लिए आपका Firebase configuration चाहिए। Backend `GUARDIAN_FCM_ENABLED` और `GOOGLE_APPLICATION_CREDENTIALS`, Android matching `google-services.json`, active login/registration और phone notification permission verify करें। Configuration न होने पर job queued रहती है; successful notification का दावा नहीं होता।

## Billing और emergency policy

Renewal notices app/web में 30, 14, 7, 3, 1 दिन पहले, expiry पर, और grace के दौरान दिखाई जाती हैं। Commercial grace **7 दिन** है। इसके बाद commercial monitoring/history access कम हो सकता है; authorised incident access, photos/PDF, acknowledgement, verified locations और diagnostics उपलब्ध रहते हैं। Local alarms पर subscription check नहीं लगाया गया है।

Billing → **Emergency service policy** से handover review request करें। Responsible person और independent local alarm operation की human review के बाद admin handover दर्ज कर सकता है। यह record अपने आप alarms या emergency access बंद नहीं करता।

## सत्यापन और commissioning

Automated results और सीमाएँ `docs/RELEASE_NOTES_V42.md` में हैं। Compilation से physical alarm, real SMS/FCM delivery, battery backup या on-site installation verify नहीं होती। Existing approved local alarm installation का physical commissioning अलग से करें; Guardian X software कोई certification नहीं देता।
