# RFuck 0.2.0

A local Wi-Fi measurement lab. Use it in your own space with everyone's agreement. The numbered dots are paired, manually positioned radios. Rings show recent changes in received signal. Calibration can highlight one room whose signal pattern resembles a sample you recorded. This experimental result cannot identify a person, count occupants, locate a phone, measure a pulse, or guarantee detection through a wall.

## Install

Run this as your normal user on the Pi first. The same command works on Omabook.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/federiconassi15/radio-fuck/main/get.sh)
```

This downloads the current public main branch and runs [setup.sh](setup.sh). Review the files first if you prefer. You need Bash or Zsh, curl, tar, sudo, systemd and a terminal. Setup checks for missing packages on Raspberry Pi OS Bookworm or newer and Arch/Omarchy. Python 3.10+ is required. The installer uses sudo to install dependencies and the two systemd services. It also installs `rfuck-flash`. It enables a high-power Wi-Fi policy on associated interfaces. See Power and connectivity below.

- **Pi 5** runs the hub. An attached display is optional.
- **Omabook** or other Linux hosts run a node. Get a Linux pairing string from the Pi dashboard first.
- **USB flasher only** works on either system. Append ` --flash` to the command to skip the RFuck service install.
- **Offline source** from an extracted GitHub ZIP works with `bash setup.sh`. Internet access is needed for missing packages and first-time Arduino tool installation.

## Start with the Pi

1. Run the command above. You can append `--detect` to preview role detection. A Raspberry Pi model in the device tree selects the hub. An Omabook hostname, HP EliteBook 640 G11 model, or any other Linux host selects node mode. Use `--hub` or `--node` to override. For a second Pi or CM5 acting as a sensor, select `--node`.

2. Open the LAN URL printed on the Pi, such as `https://192.168.1.20:7443`. If no IP appears, run `ip -4 addr` on the Pi. Pick your home network address and reserve it in the router. Verify the self-signed certificate's SHA-256 fingerprint against the terminal before accepting the browser warning. The certificate lasts two years. Keep the hub on a trusted private network. Do not forward ports. If a firewall is enabled, allow only your own LAN to reach TCP 7443 and UDP 7433 on the Pi.
3. If you already activated the hub in the USB installer, sign in with username **1234** and your new password. Otherwise enter username **1234**, password **1234**, the first-run code from the Pi terminal and a new password of 12 or more characters. The setup code and starter password expire after activation. Rerunning the hub installer before activation prints the same code. Sessions expire after eight hours.
4. Choose **Edit floor**. Set real dimensions and enter rectangular rooms as `name, left, top, width, depth` in metres. Try **Load example** for editable room geometry. **View example** shows generated readings in a separate mode. Return to live before adding nodes.

## Pair an Omabook or other Linux node

On the Pi dashboard select **Add node → Linux**, enter the hub LAN IPv4 address, name and coordinates. Copy the private pairing string. Run the same command on the laptop, then paste the string when prompted. Input is hidden. To pair again run `sudo bash install.sh --pair` from the extracted directory. Revoke the old key in Node settings.

The Linux agent reads the first associated adapter with valid RSSI in /proc/net/wireless, falling back to iw. No signal is reported over Ethernet alone. To select a specific interface, use `sudo systemctl edit rfuck` and add

```ini
[Service]
Environment=RF_INTERFACE=wlan0
```

Replace wlan0 with your interface and restart RFuck. The hub itself does not count as a measurement node.

## Flash ESP32 nodes

Answer **y** at the end of setup, or run `rfuck-flash` any time. The flasher runs as your normal user on 64-bit ARM or x86 Linux. Leave roughly 12 GB free for first use. Arduino CLI 1.6.1 is checksum-verified. The ESP32 core 4.0.0, esptool and GxEPD2 are installed separately from your IDE in `~/.cache/rfuck`. The first run downloads several large packages. If interrupted, rerun the command.

1. Enter the Pi's local IPv4, compare the certificate fingerprint against the Pi terminal and sign in. On first use, the wizard supplies the starter credentials and asks for the setup code and a new password. Enter your 2.4 GHz Wi-Fi details once per session.
2. Unplug other serial adapters. Connect **one** board with a USB data cable. Probing resets it. Linux may ask for sudo to grant your user access to this device until unplugged. Supported USB IDs include common Espressif, CH340/343, CP210x and FTDI bridges. A bridge alone cannot identify the chip.
3. Check the detected model. Only confirm if it matches. **Flashing replaces the firmware.** Back it up first if needed. ESP32-C5 and C6 use generic dev module targets. C6 runs headless. For original ESP32 confirm WROOM-32. For S3 confirm **Waveshare ESP32-S3-ePaper-1.54**. USB cannot verify the display wiring. [Board notes and Arduino IDE steps](arduino/README.md).
4. The wizard creates a unique pairing, compiles in a private temporary directory, rechecks the chip and MAC, uploads and waits up to 25 seconds for a signed reading. Keep the same board plugged in throughout. Wait for the unplug prompt, then connect the next board. Press Ctrl+C while waiting to finish. If no reading arrives, tap RESET and check Wi-Fi, firewall and client isolation. If probing fails, close Serial Monitor, reconnect while holding BOOT and tap RESET.
5. On the dashboard choose each unplaced node, open Node settings and enter its real position. Finish all pairings before calibration. Adding, removing or moving a node clears calibration. A failed build triggers pairing removal but does not restore calibration. Remove any stale pairing before reflashing a board in another session.

Wi-Fi credentials and pairing keys are compiled into the board firmware. Treat boards, binary files and any leftover build directories after a power loss as private. Temporary builds are deleted on normal exit. The GitHub examples are blank. Keep generated settings.h files private.

## Calibration and replay

1. Place fixed nodes and wait for at least 8 seconds of stable Wi-Fi data. Use at least two links and two distinct rooms for zone estimates. Use more for coverage if available. Moving a node or changing the floor resets calibration.
2. Select Calibration and record a quiet baseline with everyone still. Allow three seconds to settle followed by twenty seconds for the sample. Then record each room while walking in that room. Keep other rooms quiet. A new baseline clears room profiles.
3. Test the result with separate walks, empty-room trials and different times of day. A zone match is a heuristic based on variation across links. Interference, doors, changing traffic and roaming can resemble movement. Watch for incorrect highlights. Avoid safety or security decisions based on the estimates.
4. Select a node to inspect its 60-second RSSI plot or export CSV. Move the slider to look back up to ten minutes. History lives in RAM and resets when the process restarts. Replay uses current floor coordinates and calibration. Inventory accepts names pasted from your router. Those entries have no location or presence measurement.

## Power and connectivity

The Linux helper requests Wi-Fi power saving off and the channel ceiling reported by iw once per minute for connected managed interfaces. Drivers can refuse fixed power and fall back to automatic mode. ESP32 firmware disables Wi-Fi sleep and requests the configured country/PHY ceiling after association. Neither path bypasses radio limits. Hardware, firmware, data rate and local rules determine actual power. Continuous transmissions are unnecessary. This profile increases energy use, especially on the e-paper board.

To stop RFuck's Linux power policy independently, run `sudo systemctl stop rfuck-radio`. This asks for automatic TX power and restores previously enabled Wi-Fi power saving. Any earlier custom TX setting must be reapplied manually. A hub or node restart starts the helper again. To disable it persistently, remove rfuck-radio.service from the Wants line in /etc/systemd/system/rfuck.service, reload systemd and stop the helper. An installer rerun rewrites both units.

The web UI uses HTTPS. Telemetry uses an individual HMAC-SHA256 key, a one-use challenge and a signed acknowledgement. Node ID, radio statistics and channel are visible to observers on the LAN. Telemetry is authenticated but unencrypted. No application password or Wi-Fi password is sent in node messages. Use on a trusted LAN with client isolation disabled for the paired devices.

## Service management

The installer creates the rfuck system account, installs app files in /opt/rfuck and stores private data in /var/lib/rfuck. Run `sudo systemctl status rfuck`, `sudo journalctl -u rfuck -f` or `sudo systemctl restart rfuck`. Inspect the power helper with `sudo journalctl -u rfuck-radio -n 20`. Rerunning the installer retains existing data and credentials.

For a manual, unprivileged test run `python3 hub.py --init` and then `python3 hub.py`. Use `python3 node.py --pair` and `python3 node.py` for a manual node. This uses ~/.local/state/rfuck by default. To run the included tests use `python3 -B -m unittest discover -s tests -v`.

To uninstall, disable and stop the services before removing the two unit files and installed code. Private data is retained for recovery.

```sh
sudo systemctl disable --now rfuck.service
sudo systemctl stop rfuck-radio.service
sudo rm -f /etc/systemd/system/rfuck.service /etc/systemd/system/rfuck-radio.service
sudo systemctl daemon-reload
sudo rm -f /usr/local/bin/rfuck-flash
sudo rm -rf /opt/rfuck
```

See VERIFY.md for build evidence and untested hardware assumptions.
