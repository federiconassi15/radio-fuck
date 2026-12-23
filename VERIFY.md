# RFuck 0.2.0 verification

## Software
- The Omabook returned node mode. A mock Raspberry Pi 5 device tree selected Pi hardware. A Linux station read the connected adapter and received an authenticated acknowledgement from a temporary loopback hub.
- Python unittest checks passed for activation, wrong credentials, authenticated state, certificate verification, replay rejection, key revocation, tampered signatures, zone ambiguity, room bounds, history and logout.
- Both shell scripts passed Bash syntax checks. The two systemd units passed systemd-analyze verify with the installed radio executable path substituted by its source location.
- Arduino CLI 1.6.1 and Arduino ESP32 core 4.0.0 compiled all four sketches with dummy Wi-Fi and pairing settings to exercise the network code. Firmware flash use with those settings was C5 1,089,507 bytes, C6 1,052,609, original ESP32 962,397 and S3 1,008,332. S3 used GxEPD2 1.6.9, Adafruit GFX 2.0.1 and BusIO 1.17.4.

## USB installer

- Nine Python tests cover the hub and installer, including a real temporary HTTPS hub for device registration, certificate pinning, rollback and manual placement. Simulated USB tests cover all four build targets, chip selection, an unsupported chip, a changed board, multiple serial ports and duplicate suppression.
- The firmware builds above used Arduino CLI directly. The wizard has been tested with simulated build and upload commands. A separate clean toolchain install in the development sandbox stopped at Arduino's DNS lookup. Physical USB testing is still needed.

## Interface review

Browser checks covered sign-in, example mode, floor editing, layer toggle, selection, replay, Linux pairing, inventory, calibration screen and logout at 1440, 768, 390 and 320 px before the USB installer was added.

## Unverified
No installation as root, Pi boot, ESP flashing, measurement against external RF instruments, physical e-paper refresh or multi-room accuracy test. The e-paper target is an assumption. Check the hardware section before flashing. Actual TX power depends on the radio. There is no validated person-tracking feature.
