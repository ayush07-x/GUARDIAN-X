# Guardian X V43 — Review updates

यह V42.1 multi-sector project का updated complete source है। School, hospital, office, coaching, commercial property, home और other facility वाला काम इसमें बना हुआ है।

## क्या बदला है

| Review recommendation | V43 में बदलाव |
|---|---|
| Home पर तुरंत ज़रूरी जानकारी | Incidents, device health और physical sensor readings ऊपर; छोटे screens पर कम hero space |
| Readings समझना आसान हो | Measurement, sensor condition, last received time और उसका मतलब अलग; calibration record नहीं होने पर **Not calibrated** |
| Smoke का सही अर्थ | **Signal index (0–100)**; असली raw input मिला हो तभी अलग दिखता है। इसे smoke concentration या safety % नहीं कहते |
| Offline स्थिति साफ हो | **Data unavailable**, आखिरी समय और **Inspect connection**; 15 seconds से पुरानी readings live नहीं रहतीं |
| Recent trends | 1 hour / 24 hours सहित periods; missing readings graph में gap रहती हैं |
| Floor और room ढूँढना | Verified floor filter, room labels, device selection और incident location खोलने का action |
| Incident पर अगले steps | **View affected location**, **Acknowledge**, **Contact Safety Officer**; contact उपलब्ध हो तो phone dialer खुलता है |
| आसान support | चुने device और current availability के साथ prefilled issue form; existing ticket status/timeline; contact shortcut |
| Customer billing | अपना plan, expiry और renewal request; invoice request support में खुलती है |
| सरल Android navigation | 14sp labels, icons, selected Home, 76dp touch height; बड़े font पर scrollable nav; header में duplicate Settings हटाया |
| भाषा और accessibility | हिन्दी/English preference, customer labels और reading explanations, contrast preference और reduced motion |

## Website / backend

Project root से existing `FIRST_RUN_SETUP.bat`, `RUN_LOCAL_SERVER.bat` और `START_WEBSITE.bat` workflows इस्तेमाल करें। Existing deployment की configuration और customer database अपने server पर रखें। Source archive में live customer database या service credentials नहीं हैं।

नई backend build ID: `GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE`। Backend को भी update करें—पुराने backend में नया reading metadata और contact endpoint नहीं होगा। Startup migration में nullable `sensor_history.smoke_raw` field जुड़ती है। पुराने samples के लिए raw values या calibration evidence नहीं बनाए जाते। Detection thresholds और firmware alarm logic इस update में नहीं बदले हैं।

## Android APK

नया compiled APK: `android-app/APK/GUARDIAN_X_V43_DEBUG.apk` — version **43.0 (430)**।

यह **test/pilot debug APK** है। Real server origin अभी build में configured नहीं है। Login पर **Connection help → Installer setup** से अपने trusted server से connect करें। Production customer release के लिए अपना HTTPS origin और signing key configure करें; steps `android-app/BUILD_APK.md` में हैं। पुराने pilot का signing key अलग होने पर Android सीधे upgrade स्वीकार नहीं करेगा; reinstall करने से local app settings हटती हैं।

## Setup में क्या भरना है

- Responsible person का नाम और phone: existing **Site readiness → Emergency contacts & reviewed instructions** में authorised account से भरें। Contact button इसे पढ़ता है; number missing हो तो साफ message आता है।
- Actual floor, room और device position: installer administrator **Verify device locations** में map review और physical confirmation करे। Unverified positions को verified नहीं दिखाया जाता।
- Invoice issuance / online payments इस system में connected नहीं हैं। **Request invoice** और **Request renewal** केवल requests हैं।
- हिन्दी customer labels और sensor guidance के लिए है; technical installer/admin screens और कुछ detailed records English में हैं। User-entered names, contact details और backend event records जस के तस रहते हैं।

Validation: **111 backend tests, 319 web DOM interaction checks; Android debug build and APK signature/package checks passed**। Final browser visual refresh approval usage limit के कारण नहीं हो सका। Physical phone, installed sensors, push/SMS/call delivery और site commissioning इस run में test नहीं हुए। Details: `docs/V43_VALIDATION.md`।
