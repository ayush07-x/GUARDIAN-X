/*
 GUARDIAN-X V35 · ESP-NOW GATEWAY + SIM800L + optional approved local voice.
 Reference/commissioning firmware ONLY; NOT certified fire-alarm equipment.
 Emergency path is LOCAL; internet is used for telemetry, app and PDF evidence only.
 SIM800L power: independent regulated ~4.0 V supply capable of >=2 A TX peaks.
 NEVER feed SIM800L VCC from ESP32 3V3 or direct USB 5 V.
 SIM800L UART RX needs ~2.8 V logic: level-shift ESP32 GPIO27 -> SIM800L RX.
 SIM800L TX -> ESP32 GPIO26. Common GND. Check SIM, antenna, 2G coverage.
 Contact and hardware PINs are installer-configured and validated on bench.
 Do NOT treat ATD OK as a call answered or AT+CMGS as delivered SMS.
*/
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <esp_now.h>
#include <HardwareSerial.h>
#include <LittleFS.h>
#include <ArduinoJson.h>
#include <time.h>

// Arduino generates function prototypes before the first function below.
struct Packet;

const char* WIFI_SSID = "REPLACE_ME";
const char* WIFI_PASSWORD = "REPLACE_ME";
const char* GUARDIAN_API = "http://192.168.1.50:8000/api/gateway/ingest"; // LAN only; use verified HTTPS off-LAN
const char* SERVER_ROOT_CA = ""; // PEM root CA required for HTTPS; never disable certificate verification.
const char* GATEWAY_ID = "GX-GW-01";
const char* GATEWAY_API_KEY = "REPLACE_ME";

// One token per provisioned node, installed only on that school's gateway.
// Never put another customer's node tokens on this gateway. Replace these examples.
struct NodeCredential { const char* device; const char* token; };
const NodeCredential NODE_CREDENTIALS[] = {{"GX-N01", "REPLACE_ME"}};
const char* tokenForNode(const String& id) {
  for (const auto& row : NODE_CREDENTIALS) if (id == row.device) return row.token;
  return "";
}

// SIM800L configuration (installer replaces the number; phone numbers never go to dashboard).
const bool GSM_ENABLED = true;
const char* GSM_ESCALATION_NUMBER = ""; // e.g. international +91XXXXXXXXXX; blank = no call or SMS
const bool GSM_SEND_SMS = true;
const bool GSM_DIAL_CALL = true;
const uint32_t EMERGENCY_COOLDOWN_MS = 300000; // one alert set per event / 5 min; commission for each site
const uint32_t GSM_CALL_DURATION_MS = 20000;
constexpr int GSM_UART_RX = 26; // ESP32 RX <- SIM800L TX
constexpr int GSM_UART_TX = 27; // ESP32 TX -> level shifter -> SIM800L RX

// Optional physically reviewed evacuation outputs. Disabled until site-certified wiring is tested.
const bool LOCAL_RELAY_ENABLED = false;
const int LOCAL_RELAY_PIN = 25; // low-voltage relay DRIVER INPUT, never drive a siren directly
const bool APPROVED_VOICE_ENABLED = false;
constexpr int VOICE_UART_RX = 16;
constexpr int VOICE_UART_TX = 17;

struct Packet {
  uint32_t magic; uint32_t seq; char device_id[16];
  float temperature; float humidity; uint16_t smoke_raw;
  uint8_t flame; uint8_t motion; uint8_t sos; uint8_t emergency; uint8_t dht_ok;
  char local_event_id[64];uint8_t camera_expected;
};

HardwareSerial GsmSerial(2);
HardwareSerial VoiceSerial(1);
struct Received {Packet packet;int rssi;};
QueueHandle_t incoming, outbound;
SemaphoreHandle_t storageMutex;
bool storageReady=false;uint32_t retryAt=0;uint32_t retryDelay=2000;
// Recent accepted IDs prevent rewriting flash for a still-latched event.
String completed[64];int completedIndex=0;
bool alarmLatched = false;
bool gsmSimReady = false;
bool gsmRegistered = false;
int gsmRssi = 99; // AT+CSQ 99 = unknown
String gsmState = "NOT_CONFIGURED";
String gsmLastAction = "NONE";
String gsmLastResult = "NONE";
String gsmLastError = "";
uint32_t gsmAttemptSeq = 0;
uint32_t lastGsmAlertMillis = 0;
bool hasGsmAlert = false;
bool gsmCallInProgress = false;
uint32_t gsmCallStartedAt = 0;
uint32_t wifiLastAttempt = 0;
uint32_t gsmLastCheck = 0;
String lastAlertedDevice = "";

void onReceive(const esp_now_recv_info_t* info,const uint8_t* data,int len){
  // V35 GXN3 has a stable local event ID. Flash/HTTP/GSM never run in Wi-Fi callback.
  if(len!=sizeof(Packet))return;
  Received row{};memcpy(&row.packet,data,len);
  if(row.packet.magic!=0x47584E33 || row.packet.device_id[15]!=0 || row.packet.local_event_id[63]!=0)return;
  row.rssi=info?info->rx_ctrl->rssi:0;
  xQueueSend(incoming,&row,0); // Node repeats active event; bounded burst queue.
}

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

String lastSmsReference;
void recordSms(const String& device,const String& event,const String& attempt,const String& stage,const String& reference="");
bool sendSms(const String& device) {
  lastSmsReference="";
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
  int at=response.indexOf("+CMGS:");
  if(at>=0){at+=6;while(at<(int)response.length()&&response[at]==' ')at++;while(at<(int)response.length()&&isDigit(response[at]))lastSmsReference+=response[at++];}
  return lastSmsReference.length()>0; // submission accepted, never delivery proof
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

void attemptGsmAlert(const String& device,const String& event) {
  if (!GSM_ENABLED || !validContact()) {
    gsmLastAction="NONE";gsmLastResult="NOT_CONFIGURED";
    gsmLastError="Set a valid GSM contact in firmware"; return;
  }
  if (hasGsmAlert && device == lastAlertedDevice && millis()-lastGsmAlertMillis<EMERGENCY_COOLDOWN_MS) return;
  hasGsmAlert=true;lastGsmAlertMillis=millis();lastAlertedDevice=device;
  gsmAttemptSeq++;
  const String attempt="SMS-"+String(esp_random(),HEX)+"-"+String(millis(),HEX);
  if(GSM_SEND_SMS)recordSms(device,event,attempt,"QUEUED");
  if (!gsmRegistered || !gsmSimReady) refreshGsm();
  if (!gsmRegistered || !gsmSimReady) {
    gsmLastAction="CALL_SMS";gsmLastResult="NOT_ATTEMPTED";
    gsmLastError="SIM not ready or GSM 2G network not registered";
    if(GSM_SEND_SMS)recordSms(device,event,attempt,"FAILED");return;
  }
  const bool smsOk=GSM_SEND_SMS?sendSms(device):false;
  if(GSM_SEND_SMS)recordSms(device,event,attempt,smsOk?"SUBMITTED":"UNKNOWN",lastSmsReference);
  const bool dialOk=GSM_DIAL_CALL?startCall():false;
  gsmLastAction=GSM_DIAL_CALL ? "CALL_SMS" : "SMS";
  gsmLastResult=dialOk?"DIAL_COMMAND_ACCEPTED":smsOk?"SMS_SUBMITTED":"SMS_OUTCOME_UNKNOWN";
  gsmLastError=(GSM_DIAL_CALL&&!dialOk)?"ATD command not accepted":((GSM_SEND_SMS&&!smsOk)?"No submission reference; SMS outcome unknown":"");
  Serial.println("GSM alert attempted. Command acceptance != delivery / call answered.");
}

void startWiFiIfNeeded() {
  if (WiFi.status()==WL_CONNECTED) return;
  if (String(WIFI_SSID)=="CHANGE_ME") return;
  if (millis()-wifiLastAttempt<10000 && wifiLastAttempt!=0) return;
  wifiLastAttempt=millis();
  WiFi.begin(WIFI_SSID,WIFI_PASSWORD); // non-blocking; GSM works while Wi-Fi is down
}

String packetBody(const Packet& p,int rssi) {
  // device_id must be a printable null-terminated 15-character identifier.
  char device[17];memcpy(device,p.device_id,16);device[16]=0;
  String safeId;
  for (int i=0;i<16 && device[i];i++)
    if (isalnum((unsigned char)device[i]) || device[i]=='-' || device[i]=='_') safeId+=(char)device[i];
  if (!safeId.length()) return "";
  String body="{\"gateway_id\":\""+String(GATEWAY_ID)+"\",\"seq\":"+String(p.seq)+",\"rssi\":"+String(rssi)+",\"sensor\":{";
  body+="\"device_id\":\""+safeId+"\",\"temperature\":"+String(p.temperature,2);
  body+=",\"humidity\":"+String(p.humidity,2)+",\"smoke_raw\":"+String(p.smoke_raw);
  body+=",\"flame\":"+String(p.flame?"true":"false")+",\"motion\":"+String(p.motion?"true":"false");
  body+=",\"emergency_button\":"+String(p.sos?"true":"false")+",\"local_emergency\":"+String(p.emergency?"true":"false")+",\"temperature_sensor_ok\":"+String(p.dht_ok?"true":"false")+"}";
  body+="}";
  JsonDocument doc;if(deserializeJson(doc,body))return "";
  doc["sensor"]["gateway_ok"]=true;doc["sensor"]["local_event_id"]=p.local_event_id;doc["sensor"]["camera_expected"]=bool(p.camera_expected);
  doc["event_received_at"]=time(nullptr)>1577836800?double(time(nullptr)):0;
  String result;serializeJson(doc,result);return result;
}

bool sendBody(const String& body,bool historical){
  if(WiFi.status()!=WL_CONNECTED)return false;
  JsonDocument doc;if(deserializeJson(doc,body))return false;
  const String dev=doc["sensor"]["device_id"].as<String>();
  const char* token=tokenForNode(dev);
  HTTPClient http;String url=GUARDIAN_API;if(historical)url.replace("/ingest","/events");
  WiFiClient plain;WiFiClientSecure tls;bool begun=false;
  if(url.startsWith("https://")){if(strlen(SERVER_ROOT_CA)){tls.setCACert(SERVER_ROOT_CA);begun=http.begin(tls,url);}}
  else if(url.startsWith("http://"))begun=http.begin(plain,url);
  if(!begun)return false;http.setConnectTimeout(2000);http.setTimeout(2500);
  http.addHeader("Content-Type","application/json");
  if(strlen(token))http.addHeader("X-Device-Token",token);
  else if(String(GATEWAY_API_KEY)!="CHANGE_ME_LONG_RANDOM_KEY")http.addHeader("X-Gateway-Key",GATEWAY_API_KEY);
  else{http.end();return false;}
  // Only this worker owns the modem strings; no concurrent String mutation.
  doc["gsm"]["sim_ready"]=gsmSimReady;doc["gsm"]["network_registered"]=gsmRegistered;
  doc["gsm"]["signal_rssi"]=gsmRssi;doc["gsm"]["state"]=gsmState;doc["gsm"]["last_action"]=gsmLastAction;
  doc["gsm"]["last_result"]=gsmLastResult;doc["gsm"]["attempt_seq"]=gsmAttemptSeq;
  String request;serializeJson(doc,request);
  int code=http.POST(request);http.end();return code==200;
}

bool validEventId(const String& id){if(!id.length()||id.length()>63)return false;for(char ch:id)if(!isalnum(ch)&&ch!='-'&&ch!='_')return false;return true;}
void storeEventLocked(const Packet& p,const String& body){
  String id=p.local_event_id;if(!validEventId(id))return;
  for(const String& done:completed)if(done==id)return;
  String path="/"+id+".json";if(!storageReady){Serial.println("EVENT OUTBOX UNAVAILABLE");return;}
  if(LittleFS.exists(path))return;
  if(LittleFS.totalBytes()-LittleFS.usedBytes()<body.length()+8192){Serial.println("EVENT OUTBOX FULL; local node alarm remains active");return;}
  File f=LittleFS.open(path+".tmp","w");bool ok=f&&f.print(body)==body.length();f.close();
  if(ok)LittleFS.rename(path+".tmp",path);else LittleFS.remove(path+".tmp");
}
void storeEvent(const Packet& p,const String& body){xSemaphoreTake(storageMutex,portMAX_DELAY);storeEventLocked(p,body);xSemaphoreGive(storageMutex);}
void retryEvent(){
  if(!storageReady||WiFi.status()!=WL_CONNECTED||millis()-retryAt<retryDelay)return;
  static String lastTried;
  retryAt=millis();xSemaphoreTake(storageMutex,portMAX_DELAY);File root=LittleFS.open("/");File file=root.openNextFile();
  String firstPath,nextPath;bool passedLast=lastTried.isEmpty();
  while(file){
    String current=file.path();
    if(current.endsWith(".json")){
      if(firstPath.isEmpty())firstPath=current;
      if(passedLast){nextPath=current;file.close();break;}
      if(current==lastTried)passedLast=true;
    }
    file.close();file=root.openNextFile();
  }
  if(nextPath.isEmpty())nextPath=firstPath;
  root.close();file=LittleFS.open(nextPath);
  if(!file){root.close();xSemaphoreGive(storageMutex);return;}
  String path=file.path(),body=file.readString();file.close();root.close();xSemaphoreGive(storageMutex);
  lastTried=path; // A failed node credential must not indefinitely block every other queued event.
  if(sendBody(body,true)){xSemaphoreTake(storageMutex,portMAX_DELAY);JsonDocument doc;deserializeJson(doc,body);completed[completedIndex++%64]=doc["sensor"]["local_event_id"].as<String>();LittleFS.remove(path);xSemaphoreGive(storageMutex);retryDelay=2000;}
  else retryDelay=min(uint32_t(60000),retryDelay*2);
}


// Durable SMS audit. No phone number or credentials in flash; no delivery claim.
void recordSms(const String& device,const String& event,const String& attempt,const String& stage,const String& reference){
  if(!validEventId(event)||!validEventId(device))return;
  JsonDocument doc;doc["device_id"]=device;doc["local_event_id"]=event;doc["attempt_id"]=attempt;doc["recipient_label"]="School duty contact";doc["stage"]=stage;doc["provider_ref"]=reference;
  String body;serializeJson(doc,body);const String path="/"+attempt+"-"+stage+".sms";
  xSemaphoreTake(storageMutex,portMAX_DELAY);
  if(!storageReady||LittleFS.totalBytes()-LittleFS.usedBytes()<body.length()+8192){Serial.println("SMS audit unavailable; local alarm remains independent");xSemaphoreGive(storageMutex);return;}
  File f=LittleFS.open(path+".tmp","w");bool ok=f&&f.print(body)==body.length();f.close();if(ok)LittleFS.rename(path+".tmp",path);else LittleFS.remove(path+".tmp");xSemaphoreGive(storageMutex);
}
void retrySmsAudit(){
  static uint32_t checked=0;static String lastTried;
  if(!storageReady||WiFi.status()!=WL_CONNECTED||millis()-checked<5000)return;checked=millis();
  xSemaphoreTake(storageMutex,portMAX_DELAY);File root=LittleFS.open("/"),f=root.openNextFile();String first,path,body;bool after=lastTried.isEmpty();
  while(f){String candidate=f.path();if(candidate.endsWith(".sms")){if(first.isEmpty())first=candidate;if(after){path=candidate;f.close();break;}if(candidate==lastTried)after=true;}f.close();f=root.openNextFile();}
  if(path.isEmpty())path=first;root.close();if(!path.isEmpty()){f=LittleFS.open(path);if(f)body=f.readString();f.close();}xSemaphoreGive(storageMutex);
  if(body.isEmpty())return;lastTried=path;JsonDocument doc;if(deserializeJson(doc,body))return;const char* token=tokenForNode(doc["device_id"].as<String>());if(!strlen(token))return;
  String url=GUARDIAN_API;int api=url.indexOf("/api/gateway/");if(api<0)return;url=url.substring(0,api)+"/api/hardware/sms/events";
  HTTPClient http;WiFiClient plain;WiFiClientSecure tls;bool begun=false;
  if(url.startsWith("https://")){if(strlen(SERVER_ROOT_CA)){tls.setCACert(SERVER_ROOT_CA);begun=http.begin(tls,url);}}else if(url.startsWith("http://"))begun=http.begin(plain,url);
  if(!begun)return;http.setConnectTimeout(2000);http.setTimeout(2500);http.addHeader("Content-Type","application/json");http.addHeader("X-Device-Token",token);int code=http.POST(body);http.end();
  if(code==200){xSemaphoreTake(storageMutex,portMAX_DELAY);LittleFS.remove(path);xSemaphoreGive(storageMutex);}
}

void networkWorker(void*){
  // Coalesce latest telemetry per node; never replay a backlog as fresh data.
  Received latest[32]{};bool dirty[32]={};int cursor=0;
  for(;;){
    Received row{};
    while(xQueueReceive(outbound,&row,0)==pdTRUE){
      int slot=-1;for(int n=0;n<32;n++)if(strcmp(latest[n].packet.device_id,row.packet.device_id)==0){slot=n;break;}
      if(slot<0)for(int n=0;n<32;n++)if(!latest[n].packet.device_id[0]){slot=n;break;}
      if(slot>=0){latest[slot]=row;dirty[slot]=true;}
    }
    retryEvent();retrySmsAudit();
    for(int n=0;n<32;n++){int slot=(cursor+n)%32;if(!dirty[slot])continue;dirty[slot]=false;cursor=(slot+1)%32;
      Packet& p=latest[slot].packet;
      sendBody(packetBody(p,latest[slot].rssi),false); // Publish before waiting on modem responses.
      if(p.sos||p.emergency||p.flame)attemptGsmAlert(String(p.device_id),String(p.local_event_id));
      break;
    }
    serviceCall();startWiFiIfNeeded();
    if(!gsmCallInProgress&&millis()-gsmLastCheck>30000)refreshGsm();
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LOCAL_RELAY_PIN,OUTPUT);digitalWrite(LOCAL_RELAY_PIN,LOW);
  if (APPROVED_VOICE_ENABLED) {
    VoiceSerial.begin(9600,SERIAL_8N1,VOICE_UART_RX,VOICE_UART_TX);
    delay(250);voiceCommand(0x06,20); // volume 20/30
  }
  GsmSerial.begin(9600,SERIAL_8N1,GSM_UART_RX,GSM_UART_TX);
  gsmAttemptSeq=0; // no attempted call/SMS until an actual emergency
  incoming=xQueueCreate(64,sizeof(Received));outbound=xQueueCreate(64,sizeof(Received));storageMutex=xSemaphoreCreateMutex();
  storageReady=LittleFS.begin(false); // Format once with the installer sketch; never erase evidence automatically.
  WiFi.mode(WIFI_STA);
  configTime(0,0,"pool.ntp.org");
  Serial.print("GATEWAY MAC: ");Serial.println(WiFi.macAddress());
  if (esp_now_init()!=ESP_OK) { Serial.println("ESP-NOW FAILED");return; }
  esp_now_register_recv_cb(onReceive);
  startWiFiIfNeeded();
  xTaskCreatePinnedToCore(networkWorker,"gx-network",12000,nullptr,1,nullptr,0);
}

void loop() {
  // Local emergency decisions occur before forwarding and never depend on HTTP.
  Received received{};
  if(xQueueReceive(incoming,&received,0)==pdTRUE){
    const Packet& p=received.packet;
    if(p.sos||p.emergency||p.flame)activateLocalAlarm();
    String body=packetBody(p,received.rssi);
    if(body.length()){
      if(p.local_event_id[0])storeEvent(p,body); // Durable first event; no flash write on normal telemetry.
      xQueueSend(outbound,&received,0); // Best-effort live telemetry; emergency outbox already saved.
    }
  }
  delay(5);
}
