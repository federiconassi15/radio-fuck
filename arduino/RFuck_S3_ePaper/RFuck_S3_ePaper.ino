// RFuck / S3_ePaper — add settings.h, then upload.
#include <Arduino.h>
#if !CONFIG_IDF_TARGET_ESP32S3
#error Select the correct ESP32 board in Arduino IDE.
#endif
#define RF_PAPER 1
#include "station.h"
void setup(){stationInit();}
void loop(){stationLoop();}
