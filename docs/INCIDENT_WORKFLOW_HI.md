# Guardian-X V35 — आपका incident-photo workflow

**Event gateway/server पर जाएगा। GitHub सिर्फ source code रखने के लिए है।**

1. Node के trigger पर local buzzer और voice शुरू होते हैं। यह internet या photo upload का इंतजार नहीं करता।
2. Node एक stable event ID बनाकर gateway और अपने paired ESP32-CAM को भेजता है। Camera trigger short UART wire से मिलता है।
3. उसी room का camera एक JPEG लेकर internal flash में रखता है। Video recording नहीं होती।
4. Gateway server पर उसी event के लिए incident बनवाता है: school/customer, room, node ID, gateway और timestamps सहित।
5. Upload fail हो या incident अभी server तक न पहुँचा हो तो **वही JPEG** retry होती है। उसे किसी दूसरे incident में नहीं जोड़ा जाता।
6. Android notification पर tap करने से incident details और photo खुलती है। Photo pending हो तो status दिखता है; screen खुली रहने पर photo आने के बाद अपने आप refresh होती है।
7. PDF में original red/blue shield, **Verified Detect Guide**, incident details, photo, sensor assessment और response history हैं। Photo से पहले डाउनलोड हुई PDF बाद में खुद नहीं बदलती—photo आने पर दोबारा download करें।

## Offline और access

Internet बंद होने पर local alarm चलता है। Remote phone पर नई notification/photo के लिए connection चाहिए। Gateway/camera उपलब्ध storage में event/JPEG रखते हैं और connection लौटने पर retry करते हैं। Camera की सीमा 4 pending JPEG है। Camera उस समय बंद था तो पुरानी घटना की photo बाद में वापस नहीं बना सकता।

Customer अपने assigned devices/incidents देखता है। Team को fleet monitoring मिलती है; response/export permissions अलग नियंत्रित हैं। Admin customer deployments manage करता है। Photo और PDF दोनों login/access check से गुजरते हैं।

## इसे चालू करना

`../START_HERE_V42.md` में wiring, node tokens, Firebase और server setup है। `RELEASE_NOTES_V42.md` में software checks और बाकी hardware/phone tests हैं। यह source update है—आपके boards या server पर अपने आप install नहीं हुआ है। Sample PDF की image simulation है; camera से आई वास्तविक JPEG उसी layout में आएगी।
