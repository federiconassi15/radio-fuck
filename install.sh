#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY=/usr/bin/python3
[[ -x $PY ]] || { echo 'Install Python 3.10+ first.'; exit 1; }
$PY -c 'import sys; assert sys.version_info>=(3,10)' || { echo "Python 3.10+ required"; exit 1; }
model=$($PY -IB -c "import sys; sys.path.insert(0,'.'); import node; print(node.machine())")
case "$model" in
  *"Raspberry Pi"*) default=hub ;;
  *) default=node ;;
esac
role=$default
case "$*" in
  --detect) echo "$model -> $default"; exit ;;
  --hub) role=hub ;;
  --node|--pair) role=node ;;
  '') ;;
  *) echo "Use --detect, --hub, --node or --pair"; exit 1 ;;
esac
echo "Detected $model. Installing RFuck $role."
if (( EUID!=0 ));then echo 'Use sudo bash install.sh';exit 1;fi
for c in systemctl runuser useradd openssl; do command -v "$c" >/dev/null || { echo "Missing $c"; exit 1; };done
[[ -d /run/systemd/system ]] || { echo 'Requires Linux with systemd. See README for manual run.';exit 1; }
base=/opt/rfuck
home=/var/lib/rfuck
if ! id rfuck >/dev/null 2>&1;then
 useradd --system --no-create-home --user-group --home-dir "$home" --shell /usr/sbin/nologin rfuck
elif [[ $(getent passwd rfuck | cut -d: -f6) != "$home" ]];then
 echo "Existing unrelated rfuck account. Aborting.";exit 1
fi
install -d -m 755 "$base" "$base/web"
install -d -m 700 -o rfuck -g rfuck "$home"
install -m 644 hub.py node.py "$base/"
install -m 644 web/* "$base/web/"
install -m 755 radio.sh flash.py "$base/"
install -d -m 755 /usr/local/bin
for folder in arduino/RFuck_*; do
 install -d -m 755 "$base/$folder"
 install -m 644 "$folder"/*.ino "$folder"/station.h "$base/$folder/"
 if [[ -f $folder/panel.h ]];then install -m 644 "$folder/panel.h" "$base/$folder/";fi
done
ln -sfn "$base/flash.py" /usr/local/bin/rfuck-flash
as_user(){ runuser -u rfuck -- env RF_HOME="$home" /usr/bin/python3 -B "$base/$@"; }
if [[ "$role" == hub ]];then
 as_user hub.py --init
else
 if [[ ! -s $home/node.json || "$*" == --pair ]]; then as_user node.py --pair;fi
fi
cat > /etc/systemd/system/rfuck.service <<UNIT
[Unit]
Description=RFuck $role
Wants=network-online.target rfuck-radio.service
After=network-online.target

[Service]
Type=simple
User=rfuck
Group=rfuck
WorkingDirectory=$base
Environment=RF_HOME=$home
ExecStart=/usr/bin/python3 -Bu $base/$role.py
Restart=on-failure
RestartSec=4
UMask=0077
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
NoNewPrivileges=true
ReadWritePaths=$home
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK

[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/systemd/system/rfuck-radio.service <<'RADIO'
[Unit]
Description=RFuck connected Wi-Fi power policy
After=network-online.target
PartOf=rfuck.service
[Service]
Type=simple
RuntimeDirectory=rf-power
RuntimeDirectoryMode=0700
ExecStart=/bin/bash -c 'while true; do /opt/rfuck/radio.sh; sleep 60; done'
ExecStopPost=/opt/rfuck/radio.sh restore
NoNewPrivileges=true
CapabilityBoundingSet=CAP_NET_ADMIN
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
RADIO
systemctl daemon-reload
systemctl enable rfuck.service
systemctl restart rfuck.service
sleep 1
if ! systemctl is-active --quiet rfuck.service; then journalctl -u rfuck -n 12 --no-pager; exit 1;fi
echo "RFuck $role is running. Logs: sudo journalctl -u rfuck -f"
if ! command -v iw >/dev/null; then echo 'Optional: install iw for Wi-Fi power controls.';fi
