#!/bin/bash
# Called by systemd. Only connected managed Wi-Fi interfaces, no regulatory changes.
set -u
export LC_ALL=C
command -v iw >/dev/null || exit 0
for path in /sys/class/net/*/phy80211; do
  [[ -e "$path" ]] || continue
  dev=$(basename "$(dirname "$path")")
  if [[ "${1:-}" == restore ]]; then
    [[ -e "/run/rf-power/$dev" ]] || continue
    iw dev "$dev" set txpower auto || true
    if grep -qx on "/run/rf-power/$dev";then iw dev "$dev" set power_save on || true;fi
    continue
  fi
  info=$(iw dev "$dev" info 2>/dev/null) || continue
  grep -q 'type managed' <<<"$info" || continue
  link=$(iw dev "$dev" link) || continue
  grep -q '^Connected' <<<"$link" || continue
  phy=$(basename "$(readlink -f "$path")")
  freq=$(awk '/freq:/ {print int($2);exit}' <<<"$link")
  [[ "$freq" =~ ^[0-9]+$ ]] || continue
  if [[ ! -e "/run/rf-power/$dev" ]];then
    iw dev "$dev" get power_save | awk '{print $NF}' >"/run/rf-power/$dev"
  fi
  iw dev "$dev" set power_save off 2>/dev/null || true
  # The channel list already accounts for the kernel regulatory domain.
  limit=$(iw phy "$phy" info | awk -v f="$freq" '$1=="*" && $2==f && $3=="MHz" && $6=="dBm)" {gsub(/[()]/,"",$5); if($5+0>0)print int($5*100);exit}')
  if [[ "$limit" =~ ^[0-9]+$ ]] && iw dev "$dev" set txpower fixed "$limit" 2>/dev/null; then
    echo "$dev requested channel ceiling $limit mBm"
  else
    iw dev "$dev" set txpower auto 2>/dev/null || true
  fi
done
exit 0
