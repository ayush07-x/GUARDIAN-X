/* GUARDIAN-X V35 node. Arduino-ESP32 3.3.x; DHT sensor library.
 * Local buzzer/voice and wired camera trigger do not wait for Wi-Fi/HTTP.
 * Pilot reference, not a certified detector. Commission thresholds/polarity/audio.
 * UART: node TX17 -> CAM RX13, CAM TX14 -> node RX16, common GND, 3.3V logic.
 * DFPlayer RX <- node TX33 (series resistor per module guide); TX -> node RX32.
 * Physical reset: GPIO13 -> GND for 3s, only after trigger conditions clear.
 */
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <DHT.h>
#include <Preferences.h>
#include <esp_arduino_version.h>
constexpr char DEVICE_ID[]="GX-N01";
constexpr bool CAMERA_ENABLED=true, VOICE_ENABLED=true;
constexpr int DHT_PIN=4, MQ_PIN=34, FLAME_PIN=27, PIR_PIN=14, SOS_PIN=15;
constexpr int BUZZER_PIN=26, RESET_PIN=13, ESPNOW_CHANNEL=1;
constexpr int SMOKE_ALARM_THRESHOLD_RAW=0; // Disabled until calibrated; MQ is supplementary.
constexpr float HEAT_ALARM_THRESHOLD_C=55;
uint8_t GATEWAY_MAC[]={0x24,0x6F,0x28,0,0,0}; // Replace, fixed AP channel must match.
DHT dht(DHT_PIN,DHT22);HardwareSerial voice(1),camera(2);Preferences prefs;
struct Packet {
  uint32_t magic=0x47584E33,seq=0;char device_id[16]="";
  float temperature=0,humidity=0;uint16_t smoke_raw=0;
  uint8_t flame=0,motion=0,sos=0,emergency=0,dht_ok=0;
  char local_event_id[64]="";uint8_t camera_expected=0;
};
static_assert(sizeof(Packet)<=250,"Packet exceeds ESP-NOW v1 limit");
Packet packet;bool latched=false,radioReady=false;uint32_t eventSequence=0;
uint32_t sensorAt=0,radioAt=0,voiceAt=0,cameraAt=0,resetAt=0;String bootId;
void voiceCommand(uint8_t command,uint16_t arg){
  uint8_t hi=arg>>8,lo=arg;uint16_t sum=uint16_t(0-(0xff+6+command+hi+lo));
  uint8_t data[]={0x7e,0xff,6,command,0,hi,lo,uint8_t(sum>>8),uint8_t(sum),0xef};voice.write(data,10);
}
void startEvent(){
  // Hardware outputs FIRST; no camera/storage/network operation precedes them.
  latched=true;digitalWrite(BUZZER_PIN,HIGH);
  if(VOICE_ENABLED)voiceCommand(0x12,1); // Reviewed /mp3/0001.mp3
  voiceAt=millis();
  String id=String(DEVICE_ID)+"-"+bootId+"-"+String(++eventSequence);
  id.toCharArray(packet.local_event_id,sizeof(packet.local_event_id));prefs.putString("event",id);
  cameraAt=0;radioAt=0;Serial.println("LOCAL ALARM LATCHED "+id);
}
void sendCameraTrigger(){
  // Same ID on every retry: camera retains/retries the original JPEG, not a new photo.
  camera.printf("{\"device_id\":\"%s\",\"local_event_id\":\"%s\"}\n",DEVICE_ID,packet.local_event_id);
}
void setup(){
  Serial.begin(115200);pinMode(BUZZER_PIN,OUTPUT);digitalWrite(BUZZER_PIN,LOW);
  pinMode(FLAME_PIN,INPUT_PULLUP);pinMode(PIR_PIN,INPUT);pinMode(SOS_PIN,INPUT_PULLUP);pinMode(RESET_PIN,INPUT_PULLUP);
  voice.begin(9600,SERIAL_8N1,32,33);camera.begin(115200,SERIAL_8N1,16,17);dht.begin();
  prefs.begin("gx-node",false);String old=prefs.getString("event","");
  if(old.length()){latched=true;old.toCharArray(packet.local_event_id,64);digitalWrite(BUZZER_PIN,HIGH);}
  char boot[17];snprintf(boot,sizeof(boot),"%08lx%08lx",(unsigned long)esp_random(),(unsigned long)esp_random());bootId=boot;
  strlcpy(packet.device_id,DEVICE_ID,sizeof(packet.device_id));packet.camera_expected=CAMERA_ENABLED;
  WiFi.mode(WIFI_STA);esp_wifi_set_channel(ESPNOW_CHANNEL,WIFI_SECOND_CHAN_NONE);
  if(esp_now_init()==ESP_OK){esp_now_peer_info_t peer{};memcpy(peer.peer_addr,GATEWAY_MAC,6);peer.channel=ESPNOW_CHANNEL;
    peer.encrypt=false; // Pair/encrypt peers before production; LAN pilot only.
    radioReady=esp_now_add_peer(&peer)==ESP_OK;}
  if(VOICE_ENABLED){delay(250);voiceCommand(0x06,22);if(latched)voiceCommand(0x12,1);}
}
void loop(){
  uint32_t now=millis();
  packet.flame=digitalRead(FLAME_PIN)==LOW;packet.motion=digitalRead(PIR_PIN)==HIGH;packet.sos=digitalRead(SOS_PIN)==LOW;
  packet.smoke_raw=analogRead(MQ_PIN);
  bool fastTrigger=packet.flame||packet.sos||(SMOKE_ALARM_THRESHOLD_RAW>0&&packet.smoke_raw>=SMOKE_ALARM_THRESHOLD_RAW);
  if(fastTrigger&&!latched)startEvent();
  if(!sensorAt||now-sensorAt>=2300){sensorAt=now;float t=dht.readTemperature(),h=dht.readHumidity();packet.dht_ok=!isnan(t)&&!isnan(h);
    packet.temperature=packet.dht_ok?t:0;packet.humidity=packet.dht_ok?h:0;}
  bool trigger=fastTrigger||(packet.dht_ok&&packet.temperature>=HEAT_ALARM_THRESHOLD_C);
  if(trigger&&!latched)startEvent();
  packet.emergency=latched;
  if(latched){
    if(VOICE_ENABLED&&now-voiceAt>=15000){voiceAt=now;voiceCommand(0x12,1);}
    if(CAMERA_ENABLED&&(!cameraAt||now-cameraAt>=1500)){cameraAt=now;sendCameraTrigger();}
    if(!trigger&&packet.dht_ok&&digitalRead(RESET_PIN)==LOW){
      if(!resetAt)resetAt=now;
      if(now-resetAt>=3000){latched=false;packet.emergency=0;packet.local_event_id[0]=0;prefs.remove("event");digitalWrite(BUZZER_PIN,LOW);if(VOICE_ENABLED)voiceCommand(0x16,0);resetAt=0;}
    }else resetAt=0;
  }
  if(!radioAt||now-radioAt>=(latched?500:2300)){radioAt=now;packet.seq++;if(radioReady)esp_now_send(GATEWAY_MAC,(uint8_t*)&packet,sizeof(packet));}
  while(camera.available())Serial.write(camera.read()); // ACK/queue-full/capture faults visible on serial.
  delay(10);
}
