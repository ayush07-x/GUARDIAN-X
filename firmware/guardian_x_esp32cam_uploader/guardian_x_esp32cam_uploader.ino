/* GUARDIAN-X V35 local-trigger JPEG companion, AI Thinker ESP32-CAM.
 * Libraries: ArduinoJson 7; Arduino-ESP32 3.3.x (camera/LittleFS included).
 * Node TX17 -> CAM RX13, CAM TX14 -> node RX16, common GND, 3.3V UART.
 * Pins 13/14 are NOT available for microSD here. JPEG outbox uses internal LittleFS.
 * Select a partition with >=1MB filesystem. Format ONCE with installer sketch.
 * Never format on mount failure. No recording. Alarm runs independently on node.
 */
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <ArduinoJson.h>
#include <LittleFS.h>
#include <Preferences.h>
#include "esp_camera.h"
#include <time.h>
const char* WIFI_SSID="REPLACE_ME";const char* WIFI_PASSWORD="REPLACE_ME";
const char* SERVER="http://192.168.1.50:8000"; // Trusted LAN only for HTTP.
const char* SERVER_ROOT_CA=""; // PEM root CA required for HTTPS; never setInsecure().
const char* LINKED_DEVICE_ID="GX-N01";const char* DEVICE_TOKEN="REPLACE_ME";
const char* GUARDIAN_KEY="REPLACE_ME"; // Only unprovisioned local pilot nodes.
HardwareSerial node(2);Preferences prefs;
SemaphoreHandle_t fsLock;bool cameraReady=false,fsReady=false;
uint32_t reconnectAt=0;String input;
constexpr size_t MAX_JPEG_BYTES=220000; // Bounded flash/heap usage.
constexpr int MAX_PENDING=4;
String doneIds[64];int doneCursor=0;
bool validId(const String& id){if(!id.length()||id.length()>63)return false;for(char c:id)if(!isalnum(c)&&c!='-'&&c!='_')return false;return true;}
String pendingPath(const String& event){return "/"+event+".json";}
void reply(const char* state,const String& id){node.printf("%s %s\n",state,id.c_str());Serial.printf("%s %s\n",state,id.c_str());}
void capture(const String& event){
  xSemaphoreTake(fsLock,portMAX_DELAY);
  for(const String& id:doneIds)if(id==event){xSemaphoreGive(fsLock);reply("UPLOADED",event);return;}
  if(fsReady&&LittleFS.exists(pendingPath(event))){xSemaphoreGive(fsLock);reply("QUEUED",event);return;}
  int count=0;if(fsReady){File root=LittleFS.open("/");for(File f=root.openNextFile();f;f=root.openNextFile()){if(String(f.name()).endsWith(".json"))count++;f.close();}}
  bool room=fsReady&&count<MAX_PENDING&&LittleFS.totalBytes()-LittleFS.usedBytes()>MAX_JPEG_BYTES+8192;
  xSemaphoreGive(fsLock);
  if(!cameraReady||!room){reply(!cameraReady?"CAMERA_FAULT":"OUTBOX_FULL_OR_UNAVAILABLE",event);return;}
  // Discard a potentially old queued frame, then capture a fresh JPEG at the trigger.
  camera_fb_t* old=esp_camera_fb_get();if(old)esp_camera_fb_return(old);
  uint32_t capturedUptime=millis();time_t wall=time(nullptr);
  camera_fb_t* fb=esp_camera_fb_get();if(!fb){reply("CAPTURE_FAILED",event);return;}
  if(fb->format!=PIXFORMAT_JPEG||fb->len>MAX_JPEG_BYTES){esp_camera_fb_return(fb);reply("FRAME_TOO_LARGE",event);return;}
  JsonDocument meta;meta["local_event_id"]=event;meta["device_id"]=LINKED_DEVICE_ID;
  meta["capture_id"]=event+"-JPEG1";meta["captured_at"]=wall>1577836800?double(wall):0;
  meta["capture_uptime_ms"]=capturedUptime;meta["bytes"]=fb->len;
  String jpg="/"+event+".jpg",json=pendingPath(event);
  xSemaphoreTake(fsLock,portMAX_DELAY);
  File frame=LittleFS.open(jpg+".tmp","w");bool ok=frame&&frame.write(fb->buf,fb->len)==fb->len;frame.close();
  esp_camera_fb_return(fb);
  if(ok)ok=LittleFS.rename(jpg+".tmp",jpg);
  if(ok){File f=LittleFS.open(json+".tmp","w");ok=f&&serializeJson(meta,f)>0;f.close();if(ok)ok=LittleFS.rename(json+".tmp",json);}
  if(!ok){LittleFS.remove(jpg+".tmp");LittleFS.remove(json+".tmp");LittleFS.remove(jpg);}
  xSemaphoreGive(fsLock);reply(ok?"QUEUED":"STORE_FAILED",event);
}
// Build one multipart body in PSRAM (VGA boards) or bounded heap; original JPEG stays on flash.
int upload(const String& event,JsonDocument& meta,const uint8_t* jpeg,size_t size){
  const String boundary="GX35SnapshotBoundary";String head;
  const char* keys[]={"device_id","local_event_id","capture_id","captured_at","capture_uptime_ms"};
  for(const char* key:keys){head+="--"+boundary+"\r\nContent-Disposition: form-data; name=\""+key+"\"\r\n\r\n"+meta[key].as<String>()+"\r\n";}
  head+="--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"snapshot.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String tail="\r\n--"+boundary+"--\r\n";size_t total=head.length()+size+tail.length();
  uint8_t* body=(uint8_t*)(psramFound()?ps_malloc(total):malloc(total));if(!body)return -1;
  memcpy(body,head.c_str(),head.length());memcpy(body+head.length(),jpeg,size);memcpy(body+head.length()+size,tail.c_str(),tail.length());
  HTTPClient http;WiFiClient plain;WiFiClientSecure tls;bool begun=false;
  String url=String(SERVER)+"/api/camera/event";
  if(url.startsWith("https://")){if(strlen(SERVER_ROOT_CA)){tls.setCACert(SERVER_ROOT_CA);begun=http.begin(tls,url);}}
  else if(url.startsWith("http://"))begun=http.begin(plain,url);
  if(!begun){free(body);return -1;}
  http.setConnectTimeout(3000);http.setTimeout(6000);
  http.addHeader("Content-Type","multipart/form-data; boundary="+boundary);
  if(strlen(DEVICE_TOKEN))http.addHeader("X-Device-Token",DEVICE_TOKEN);else http.addHeader("X-Guardian-Key",GUARDIAN_KEY);
  int code=http.POST(body,total);free(body);
  if(code==200){JsonDocument result;if(deserializeJson(result,http.getString())||!result["ok"].as<bool>())code=-2;}
  http.end();return code;
}
void uploader(void*){
  uint32_t delayMs=2000;int cursor=0;
  for(;;){
    vTaskDelay(pdMS_TO_TICKS(delayMs));
    if(!fsReady||WiFi.status()!=WL_CONNECTED)continue;
    JsonDocument meta;String paths[MAX_PENDING];int count=0;
    xSemaphoreTake(fsLock,portMAX_DELAY);
    File root=LittleFS.open("/");
    for(File f=root.openNextFile();f;f=root.openNextFile()){if(String(f.name()).endsWith(".json")&&count<MAX_PENDING)paths[count++]=f.path();f.close();}root.close();
    if(!count){xSemaphoreGive(fsLock);continue;}
    String path=paths[cursor++%count];File info=LittleFS.open(path);bool ok=!deserializeJson(meta,info);info.close();
    String event=meta["local_event_id"].as<String>();File frame=LittleFS.open("/"+event+".jpg");size_t size=frame?frame.size():0;
    uint8_t* bytes=size&&size<=MAX_JPEG_BYTES?(uint8_t*)(psramFound()?ps_malloc(size):malloc(size)):nullptr;
    ok=ok&&bytes&&frame.read(bytes,size)==size;frame.close();xSemaphoreGive(fsLock);
    if(!ok){if(bytes)free(bytes);Serial.println("OUTBOX RECORD INVALID: retained for service");delayMs=10000;continue;}
    // Network work is on a separate task; UART capture never waits on HTTP.
    int code=upload(event,meta,bytes,size);free(bytes);
    if(code==200){
      xSemaphoreTake(fsLock,portMAX_DELAY);
      doneIds[doneCursor%64]=event;prefs.putString(("d"+String(doneCursor%64)).c_str(),event);doneCursor++;prefs.putUInt("cursor",doneCursor);
      LittleFS.remove(path);LittleFS.remove("/"+event+".jpg");xSemaphoreGive(fsLock);
      Serial.println("UPLOADED "+event);delayMs=2000;
    }else{Serial.printf("Upload HTTP %d: SAME JPEG retained for retry\n",code);delayMs=min(uint32_t(60000),delayMs*2);}
  }
}
void setup(){
  Serial.begin(115200);node.setRxBufferSize(2048);node.begin(115200,SERIAL_8N1,13,14);
  fsLock=xSemaphoreCreateMutex();fsReady=LittleFS.begin(false);prefs.begin("gx-camera",false);
  doneCursor=prefs.getUInt("cursor",0);for(int n=0;n<64;n++)doneIds[n]=prefs.getString(("d"+String(n)).c_str(),"");
  camera_config_t c={};c.ledc_channel=LEDC_CHANNEL_0;c.ledc_timer=LEDC_TIMER_0;
  c.pin_d0=5;c.pin_d1=18;c.pin_d2=19;c.pin_d3=21;c.pin_d4=36;c.pin_d5=39;c.pin_d6=34;c.pin_d7=35;
  c.pin_xclk=0;c.pin_pclk=22;c.pin_vsync=25;c.pin_href=23;c.pin_sccb_sda=26;c.pin_sccb_scl=27;c.pin_pwdn=32;c.pin_reset=-1;
  c.xclk_freq_hz=20000000;c.pixel_format=PIXFORMAT_JPEG;c.frame_size=psramFound()?FRAMESIZE_VGA:FRAMESIZE_CIF;
  c.fb_location=psramFound()?CAMERA_FB_IN_PSRAM:CAMERA_FB_IN_DRAM;c.grab_mode=CAMERA_GRAB_WHEN_EMPTY;
  c.jpeg_quality=14;c.fb_count=1;cameraReady=esp_camera_init(&c)==ESP_OK;
  WiFi.begin(WIFI_SSID,WIFI_PASSWORD);configTime(0,0,"pool.ntp.org");
  xTaskCreatePinnedToCore(uploader,"gx-upload",10000,nullptr,1,nullptr,0);
}
void loop(){
  while(node.available()){
    char ch=node.read();
    if(ch=='\n'){JsonDocument msg;if(!deserializeJson(msg,input)){
      String dev=msg["device_id"].as<String>(),event=msg["local_event_id"].as<String>();
      if(dev==LINKED_DEVICE_ID&&validId(event))capture(event);
    }input="";}else if(ch!='\r'){input+=ch;if(input.length()>240)input="";}
  }
  if(WiFi.status()!=WL_CONNECTED&&millis()-reconnectAt>15000){reconnectAt=millis();WiFi.reconnect();}
  delay(5);
}
