# Arduino IDE setup

Install **esp32 by Espressif Systems 4.0.0** in Boards Manager. If necessary add https://espressif.github.io/arduino-esp32/package_esp32_index.json in Preferences. Use the complete extracted sketch folder, including its headers.

| Folder | Arduino board | Extras |
| --- | --- | --- |
| RFuck_C5 | ESP32C5 Dev Module | None |
| RFuck_C6 | ESP32C6 Dev Module | Headless. Leaves your C6 touchscreen alone. |
| RFuck_S3_ePaper | ESP32S3 Dev Module | GxEPD2 1.6.9, Adafruit GFX Library 2.0.1, Adafruit BusIO 1.17.4 |
| RFuck_WROOM | ESP32 Dev Module | Original ESP32-WROOM-32 |

1. From the hub select **Add node**, matching the type. Enter the Pi's LAN IPv4 and your measured position. Save **settings.h** inside that sketch folder, replacing settings.h if present. The blank settings.h.example files show the format. Each board needs its own file.
2. Set WIFI_NAME and WIFI_PASSWORD in settings.h locally. Escape double quotes and backslashes as C++ strings. Do not share that folder after adding credentials.
3. Open the .ino, choose the board and USB port, then Upload. Flashing replaces the board's current application. Preserve your old firmware first if you need it. Start with a shared 2.4 GHz network. Serial Monitor at 115200 baud reports link status and signed acknowledgements. On native USB boards you may need USB CDC On Boot enabled.
4. Once paired, select the numbered node in the dashboard. RSSI is measured in dBm. The CSI figure is a relative change metric from a small subset of normalized channel amplitudes. Reception depends on packets from the associated access point. Insufficient frames produce RSSI-only readings. No raw packets or CSI frames are saved.

## Waveshare ESP32-S3-ePaper-1.54

Designed around the Waveshare 200 × 200 monochrome panel, SSD1681-compatible GxEPD2_154_D67 driver. Confirm the exact model and PCB revision before flashing. GPIO 6 enables display power low, 8 BUSY, 9 reset, 10 DC, 11 CS, 12 SCLK, 13 MOSI. Board settings should match the PCB. V1 is 4 MB flash with 2 MB PSRAM. V2 is marked V2 and uses 8 MB flash with 8 MB PSRAM. The sketch does not require PSRAM, so leave it disabled. Use USB power for initial tests. Battery power latching, touch and audio are outside this build.

The screen shows hub ACK status, RSSI, channel, recent samples and a shortened ID. A normal refresh happens about every 15 seconds. The first and every tenth subsequent refresh are full updates. Connection state changes can trigger earlier updates. A full update may briefly delay readings. Set PAPER_ROTATION from 0 to 3 to orient the display. CHECK CONFIG means the pairing fields or signing setup need attention. NO HUB ACK means Wi-Fi is connected but no recent signed reply was received.

Manufacturer references
- https://docs.waveshare.com/ESP32-S3-ePaper-1.54
- https://github.com/waveshareteam/ESP32-S3-ePaper-1.54
- https://github.com/espressif/esp-csi
- https://docs.espressif.com/projects/esp-idf/en/stable/esp32c5/api-reference/network/esp_wifi.html
- https://wireless.docs.kernel.org/en/latest/en/users/documentation/iw.html

Third-party board cores and display libraries are installed separately via Arduino IDE. No firmware binaries or credentials are bundled.
