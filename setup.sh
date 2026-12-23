#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
case "$*" in
  --detect) exec bash install.sh --detect ;;
  --flash|--hub|--node|--pair|'') ;;
  *) echo 'Usage: bash setup.sh [--detect|--flash|--hub|--node|--pair]'; exit 2 ;;
esac
(( EUID != 0 )) || { echo 'Start setup as your normal user. It asks for sudo when needed.'; exit 1; }
command -v sudo >/dev/null || { echo 'Install sudo first.'; exit 1; }
missing=()
need() { if ! command -v "$1" >/dev/null; then missing+=("$2"); fi; }
if command -v apt-get >/dev/null; then
  need python3 python3
  need useradd passwd
  manager=apt
elif command -v pacman >/dev/null; then
  need python3 python
  need useradd shadow
  manager=pacman
else
  manager=manual
fi
need ip iproute2
need iw iw
need openssl openssl
need runuser util-linux
need setfacl acl
need curl curl
need tar tar
if (( ${#missing[@]} )); then
  echo "Missing packages: ${missing[*]}"
  case "$manager" in
    apt) sudo apt-get update && sudo apt-get install -y --no-install-recommends "${missing[@]}" || exit 1 ;;
    pacman) sudo pacman -S --needed --noconfirm "${missing[@]}" ;;
    *) echo 'Install these dependencies and rerun setup.'; exit 1 ;;
  esac
fi
if [[ $* == --flash ]]; then exec /usr/bin/python3 -B flash.py; fi
bash install.sh --detect
sudo bash install.sh "$@"
echo 'You can start a USB session later with rfuck-flash.'
read -rp 'Set up ESP32 boards now? [y/N] ' choice || exit 0
case "$choice" in y|Y|yes|YES) exec /usr/local/bin/rfuck-flash ;; esac
