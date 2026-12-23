// RFuck / WROOM — add settings.h, then upload.
#include <Arduino.h>
#if !CONFIG_IDF_TARGET_ESP32
#error Select the correct ESP32 board in Arduino IDE.
#endif
#include "station.h"
void setup(){stationInit();}
void loop(){stationLoop();}
