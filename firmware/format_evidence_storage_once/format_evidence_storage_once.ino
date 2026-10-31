// INSTALLER ONLY: erases all pending evidence on this board. Use only on a new,
// empty board, then immediately replace with gateway/camera production sketch.
#include <LittleFS.h>
void setup(){Serial.begin(115200);delay(1000);Serial.println("Type FORMAT to erase this board's evidence filesystem.");}
void loop(){if(Serial.available()&&Serial.readStringUntil('\n')=="FORMAT"){Serial.println(LittleFS.format()?"Formatted. Flash operating firmware now.":"Format failed: check partition layout.");}delay(50);}
