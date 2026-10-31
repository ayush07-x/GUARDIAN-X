/*
 GUARDIAN-X V26 · Single ESP32 (sensors + local GSM fallback + direct server ingest).
 ESP32-CAM is a separate board for incident photos. THIS IS REFERENCE PILOT CODE,
 NOT A CERTIFIED OR LIFE-SAFETY CONTROLLER. Commission all wiring/calibration.
 - GSM TX -> ESP32 GPIO26, ESP32 GPIO27 -> level shifter -> GSM RX.
 - Supply GSM with independent REGULATED 4.0V source for >=2A bursts, shared GND.
 - Flame sensor GPIO32 (GPIO27 belongs to GSM on this single-ESP32 layout).
 - DHT22 GPIO4, analog MQ GPIO34, PIR GPIO14, SOS GPIO15 (active low).
 - Wi-Fi/cloud cannot be required for the independent approved on-site alarm.
 - HTTP LAN is for temporary private-LAN tests only; production uses CA-verified HTTPS.
*/
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <HardwareSerial.h>
#include <DHT.h>
#include <ctype.h>

const char* WIFI_SSID = "REPLACE_ME";
const char* WIFI_PASSWORD = "REPLACE_ME";
const char* DEVICE_ID = "GX-N01";
const char* DEVICE_TOKEN = "REPLACE_ME";
const char* TELEMETRY_URL = "http://192.168.1.50:8000/api/hardware/ingest";
const char* GSM_REPORT_URL = "http://192.168.1.50:8000/api/hardware/gsm/status";
// Paste the trusted root CA of the real HTTPS server when deploying to the internet.
const char* SERVER_ROOT_CA = R"GXCA(
-----BEGIN CERTIFICATE-----
REPLACE_WITH_VERIFIED_CA
-----END CERTIFICATE-----
)GXCA";

const bool GSM_ENABLED = true;
const char* GSM_ESCALATION_NUMBER = "";  // replace with verified +91... contact before commissioning
const bool GSM_SEND_SMS = true;
const bool GSM_DIAL_CALL = true;
const uint32_t EMERGENCY_COOLDOWN_MS = 300000;
const uint32_t GSM_CALL_DURATION_MS = 20000;
constexpr int GSM_UART_RX = 26;
constexpr int GSM_UART_TX = 27;
const bool LOCAL_RELAY_ENABLED = false; // enable ONLY with qualified alarm/relay installation
const bool APPROVED_VOICE_ENABLED = false; // needs DFPlayer + manually approved /mp3/0001.mp3
const int LOCAL_RELAY_PIN = 25;
constexpr int VOICE_UART_RX = 16;
constexpr int VOICE_UART_TX = 17;

constexpr int DHT_PIN = 4;
constexpr int MQ_ANALOG_PIN = 34;
constexpr int FLAME_DIGITAL_PIN = 32;
constexpr int PIR_PIN = 14;
constexpr int SOS_BUTTON_PIN = 15;
constexpr float HEAT_ALARM_THRESHOLD_C = 55.0f;
constexpr int SMOKE_ALARM_THRESHOLD_RAW = 0; // OFF until sensor is site-calibrated
DHT dht(DHT_PIN,DHT22);
HardwareSerial GsmSerial(2);
HardwareSerial VoiceSerial(1);
bool alarmLatched=false;
bool gsmSimReady=false;
bool gsmRegistered=false;
int gsmRssi=99;
String gsmState="NOT_CONFIGURED";
String gsmLastAction="NONE";
String gsmLastResult="NONE";
String gsmLastError="";
uint32_t gsmAttemptSeq=0,lastGsmAlertMillis=0,gsmCallStartedAt=0,gsmLastCheck=0;
bool hasGsmAlert=false,gsmCallInProgress=false;
String lastAlertedDevice="";
uint32_t lastTick=0,lastWifiAttempt=0;
// Bounded UART wait. Use only from loop(), NEVER from interrupt/ESP-NOW callback.
String gsmWait(uint32_t timeoutMs) {
  String result;
  const uint32_t start = millis();
  while (millis() - start < timeoutMs) {
    while (GsmSerial.available()) {
      char ch = (char)GsmSerial.read();
      if (result.length() < 600) result += ch;
    }
    if (result.indexOf("\r\nOK\r\n") >= 0 || result.indexOf("\r\nERROR\r\n") >= 0 || result.indexOf("> ") >= 0) break;
    delay(10);
  }
  return result;
}
String gsmCommand(const char* command, uint32_t timeoutMs=1500) {
  while (GsmSerial.available()) GsmSerial.read();
  GsmSerial.println(command);
  return gsmWait(timeoutMs);
}

bool validContact() {
  String number(GSM_ESCALATION_NUMBER);
  if (number.length() < 8 || number.length() > 16) return false;
  for (size_t i=0;i<number.length();i++)
    if (!isDigit(number[i]) && !(i==0 && number[i]=='+')) return false;
  return true;
}

void refreshGsm() {
  gsmLastCheck = millis();
  if (!GSM_ENABLED) { gsmState="DISABLED"; return; }
  const String at = gsmCommand("AT", 1100);
  if (at.indexOf("OK") < 0) { gsmState="MODEM_UNRESPONSIVE";gsmSimReady=false;gsmRegistered=false;gsmRssi=99;return; }
  const String sim = gsmCommand("AT+CPIN?", 1300);
  gsmSimReady = sim.indexOf("+CPIN: READY") >= 0;
  const String reg = gsmCommand("AT+CREG?", 1400);
  gsmRegistered = reg.indexOf(",1") >= 0 || reg.indexOf(",5") >= 0;
  const String csq = gsmCommand("AT+CSQ", 1200);
  const int pos = csq.indexOf("+CSQ:");
  gsmRssi = pos>=0 ? csq.substring(pos+5).toInt() : 99;
  gsmState = !validContact()?"NEEDS_CONTACT":!gsmSimReady?"SIM_NOT_READY":!gsmRegistered?"NO_2G_NETWORK":"REGISTERED";
}

// DFPlayer serial protocol; /mp3/0001.mp3 must contain a REVIEWED generic local
// emergency message. Never announce dynamically selected, unverified floor routes.
void voiceCommand(uint8_t command, uint16_t argument) {
  const uint8_t hi=(argument>>8)&0xff,lo=argument&0xff;
  const uint16_t sum=(uint16_t)(0-(0xff+0x06+command+hi+lo));
  uint8_t cmd[10]={0x7e,0xff,0x06,command,0x00,hi,lo,(uint8_t)(sum>>8),(uint8_t)sum,0xef};
  VoiceSerial.write(cmd,10);
}
void activateLocalAlarm() {
  if (alarmLatched) return;
  alarmLatched=true; // never auto-clear on a recovered Wi-Fi request
  if (LOCAL_RELAY_ENABLED) digitalWrite(LOCAL_RELAY_PIN,HIGH);
  if (APPROVED_VOICE_ENABLED) voiceCommand(0x12,1); // play /mp3/0001.mp3 by filename index
  Serial.println("LOCAL EMERGENCY LATCHED - verify approved alarm relay/voice wiring");
}

bool sendSms(const String& device) {
  if (gsmCommand("AT+CMGF=1").indexOf("OK") < 0) return false;
  while (GsmSerial.available()) GsmSerial.read();
  GsmSerial.print("AT+CMGS=\"");GsmSerial.print(GSM_ESCALATION_NUMBER);GsmSerial.println("\"");
  const String prompt = gsmWait(2400);
  if (prompt.indexOf('>') < 0) return false;
  GsmSerial.print("GUARDIAN-X EMERGENCY: Device ");
  GsmSerial.print(device);
  GsmSerial.print(" signaled a local alert. Verify site and follow approved emergency procedure.");
  GsmSerial.write((uint8_t)26); // Ctrl-Z submits SMS
  const String response = gsmWait(9500);
  return response.indexOf("+CMGS:")>=0; // network accepted, NOT delivery proof
}
bool startCall() {
  while (GsmSerial.available()) GsmSerial.read();
  GsmSerial.print("ATD");GsmSerial.print(GSM_ESCALATION_NUMBER);GsmSerial.println(";");
  const String r=gsmWait(2600);
  if (r.indexOf("OK") < 0) return false;
  gsmCallInProgress=true;
  gsmCallStartedAt=millis();
  return true; // dial command accepted; call answering is not verified
}
void serviceCall() {
  if (gsmCallInProgress && millis()-gsmCallStartedAt>=GSM_CALL_DURATION_MS) {
    gsmCommand("ATH",1500);
    gsmCallInProgress=false;
    gsmState=gsmRegistered?"REGISTERED":"NO_2G_NETWORK";
  }
}

void attemptGsmAlert(const String& device) {
  if (!GSM_ENABLED || !validContact()) {
    gsmLastAction="NONE";gsmLastResult="NOT_CONFIGURED";
    gsmLastError="Set a valid GSM contact in firmware"; return;
  }
  if (hasGsmAlert && device == lastAlertedDevice && millis()-lastGsmAlertMillis<EMERGENCY_COOLDOWN_MS) return;
  hasGsmAlert=true;lastGsmAlertMillis=millis();lastAlertedDevice=device;
  gsmAttemptSeq++;
  if (!gsmRegistered || !gsmSimReady) refreshGsm();
  if (!gsmRegistered || !gsmSimReady) {
    gsmLastAction="CALL_SMS";gsmLastResult="NOT_ATTEMPTED";
    gsmLastError="SIM not ready or GSM 2G network not registered";return;
  }
  const bool smsOk=GSM_SEND_SMS?sendSms(device):false;
  const bool dialOk=GSM_DIAL_CALL?startCall():false;
  gsmLastAction=GSM_DIAL_CALL ? "CALL_SMS" : "SMS";
  gsmLastResult=dialOk?"DIAL_COMMAND_ACCEPTED":smsOk?"SMS_ACCEPTED":"MODEM_REJECTED";
  gsmLastError=(GSM_DIAL_CALL&&!dialOk)?"ATD command not accepted":((GSM_SEND_SMS&&!smsOk)?"SMS not accepted":"");
  Serial.println("GSM alert attempted. Command acceptance != delivery / call answered.");
}


void connectWifi() {
  if (WiFi.status()==WL_CONNECTED || String(WIFI_SSID)=="YOUR_WIFI") return;
  if (lastWifiAttempt && millis()-lastWifiAttempt<12000) return;
  lastWifiAttempt=millis();
  WiFi.begin(WIFI_SSID,WIFI_PASSWORD);  // Nonblocking; local alarm/GSM independent of Wi-Fi
}

// Only permit plaintext bearer-token HTTP on RFC1918 local Wi-Fi addresses for prototype LAN.
bool permittedUrl(const String& url) {
  if (url.startsWith("https://")) return String(SERVER_ROOT_CA).indexOf("REPLACE_WITH_VERIFIED_CA")<0;
  return url.startsWith("http://192.168.") || url.startsWith("http://10.") ||
         url.startsWith("http://172.16.") || url.startsWith("http://172.17.") ||
         url.startsWith("http://172.18.") || url.startsWith("http://172.19.") ||
         url.startsWith("http://127.0.0.1:");
}
int postJson(const char* target, const String& payload) {
  if (WiFi.status()!=WL_CONNECTED || String(DEVICE_TOKEN)=="ONE_TIME_ADMIN_PROVISIONED_DEVICE_TOKEN")return -1;
  const String url(target);
  if (!permittedUrl(url)) {Serial.println("Blocked unsafe/untrusted API URL");return -1;}
  WiFiClient plain;
  WiFiClientSecure tls;
  HTTPClient http;
  bool ok=false;
  if (url.startsWith("https://")) {
    tls.setCACert(SERVER_ROOT_CA);
    ok=http.begin(tls,url);
  } else ok=http.begin(plain,url);
  if (!ok)return -1;
  http.setTimeout(1700);
  http.addHeader("Content-Type","application/json");
  http.addHeader("X-Device-Token",DEVICE_TOKEN);
  const int code=http.POST(payload);
  http.end();
  return code;
}

void sendGsmReport() {
  String body="{\"device_id\":\""+String(DEVICE_ID)+"\",\"sim_ready\":"+String(gsmSimReady?"true":"false");
  body+=",\"network_registered\":"+String(gsmRegistered?"true":"false")+",\"signal_rssi\":"+String(gsmRssi);
  body+=",\"state\":\""+gsmState+"\",\"last_action\":\""+gsmLastAction;
  body+="\",\"last_result\":\""+gsmLastResult+"\",\"attempt_seq\":"+String(gsmAttemptSeq)+"}";
  Serial.printf("GSM status HTTP %d\n",postJson(GSM_REPORT_URL,body));
}

void reportSensor(float temp,float hum,int smokeRaw,bool dhtOk,bool flame,bool pir,bool sos) {
  String body="{\"device_id\":\""+String(DEVICE_ID)+"\",\"temperature\":"+String(temp,1);
  body+=",\"humidity\":"+String(hum,1)+",\"smoke_raw\":"+String(smokeRaw);
  body+=",\"motion\":"+String(pir?"true":"false")+",\"flame\":"+String(flame?"true":"false");
  body+=",\"emergency_button\":"+String(sos?"true":"false")+",\"temperature_sensor_ok\":"+String(dhtOk?"true":"false")+"}";
  Serial.printf("Sensor POST HTTP %d\n",postJson(TELEMETRY_URL,body));
}

void setup() {
  Serial.begin(115200);
  pinMode(FLAME_DIGITAL_PIN,INPUT_PULLUP);
  pinMode(PIR_PIN,INPUT);
  pinMode(SOS_BUTTON_PIN,INPUT_PULLUP);
  pinMode(LOCAL_RELAY_PIN,OUTPUT);digitalWrite(LOCAL_RELAY_PIN,LOW);
  dht.begin();
  if (APPROVED_VOICE_ENABLED) {
    VoiceSerial.begin(9600,SERIAL_8N1,VOICE_UART_RX,VOICE_UART_TX);
    delay(250);voiceCommand(0x06,20);
  }
  GsmSerial.begin(9600,SERIAL_8N1,GSM_UART_RX,GSM_UART_TX);
  WiFi.mode(WIFI_STA);connectWifi();
  refreshGsm();
  Serial.println("GUARDIAN-X single ESP32 V26 pilot online; approved safety panel remains independent");
}
void loop() {
  serviceCall();
  connectWifi();
  if (!gsmCallInProgress && millis()-gsmLastCheck>30000)refreshGsm();
  if (millis()-lastTick<2400)return;
  lastTick=millis();
  const float readingTemp=dht.readTemperature(),readingHum=dht.readHumidity();
  const bool dhtOk=!isnan(readingTemp)&&!isnan(readingHum);
  const float temp=dhtOk?readingTemp:0.0f,hum=dhtOk?readingHum:0.0f;
  const int smokeRaw=analogRead(MQ_ANALOG_PIN);
  const bool flame=(digitalRead(FLAME_DIGITAL_PIN)==LOW);
  const bool motion=(digitalRead(PIR_PIN)==HIGH);
  const bool sos=(digitalRead(SOS_BUTTON_PIN)==LOW);
  const bool calibratedSmoke=SMOKE_ALARM_THRESHOLD_RAW>0 && smokeRaw>=SMOKE_ALARM_THRESHOLD_RAW;
  const bool emergency=sos||flame||(dhtOk&&calibratedSmoke&&temp>=HEAT_ALARM_THRESHOLD_C);
  // Important: local alarm and GSM attempted even when Wi-Fi has failed.
  if (emergency) {activateLocalAlarm();attemptGsmAlert(String(DEVICE_ID));}
  // If DHT fails, flag sensor fault instead of silently pretending 0 Celsius is real.
  reportSensor(temp,hum,smokeRaw,dhtOk,flame,motion,sos);
  sendGsmReport();
}
