#!/bin/bash
# Runs on the Mac while you are signed in. It keeps OneClickarr running, and tells it what only the Mac knows: its address, its drives
# and how they are doing. It is started by ~/Library/LaunchAgents/oneclickarr.keeper.plist, see OneClickarr.command.
BASE="${HOME:?}/.oneclickarr" ROOM="${HOME:?}/.oneclickarr/room"
export LIMA_HOME="$BASE/vm" PATH="$BASE/lima/bin:/usr/bin:/bin:/usr/sbin:/sbin"
tell() { if [ "$(cat "$ROOM/$1" 2>/dev/null)" != "$2" ]; then printf '%s\n' "$2" > "$ROOM/$1.new" && mv "$ROOM/$1.new" "$ROOM/$1"; fi; }  # only what is new
address() {  # the address at home: of the card that leads to the router, and not of a VPN (utun)
  local card
  for card in $(route -n get default 2>/dev/null | awk '/interface:/ {print $2}') $(networksetup -listallhardwareports 2>/dev/null | awk '/^Device:/ {print $2}'); do
    case "$card" in utun*|ppp*|bridge*|lo*) continue ;; esac
    ipconfig getifaddr "$card" 2>/dev/null && return
  done
}
drives() {  # "free size name", in kilobytes, of what is plugged in or was made with Disk Utility
  df -kP 2>/dev/null | awk 'NR > 1 && match($0, / [0-9]+ +[0-9]+ +-?[0-9]+ +[0-9]+% +\/Volumes\//) {split(substr($0, RSTART), n, " "); at = substr($0, RSTART + RLENGTH); if (at !~ /\//) print n[3], n[1], at}' | sort -k3
}
health() {  # RAID of Disk Utility. "Status: Online", "Degraded" or "Offline"
  diskutil appleRAID list 2>/dev/null | awk '
    function out() {if (name != "") {gsub(/["\\]/, "", name); printf "%s{\"name\": \"%s\", \"kind\": \"%s\", \"words\": \"%s from Disk Utility\", \"health\": \"%s\", \"how\": \"%s\"}", sep, name, kind, kind, (state ~ /Online/ ? "Healthy" : "Unhealthy"), (busy ? "Rebuild" : state); sep = ", "}; name = ""; busy = 0}
    BEGIN {printf "["}
    /^Name:/ {out(); sub(/^Name: */, ""); name = $0}
    /^Type:/ {kind = $2}
    /^Status:/ {state = $2}
    /%.*Rebuild|Rebuild.*%/ {busy = 1}
    END {out(); print "]"}'
}
mkdir -p "$ROOM"; n=0
if [ "$1" != once ]; then caffeinate -s -w $$ & fi  # a Mac that sleeps shows no films. Only while it is plugged in
while :; do
  if [ "$1" != once ] && [ "$(limactl list --format '{{.Status}}' oneclickarr 2>/dev/null)" != Running ]; then limactl start --tty=false oneclickarr >> "$BASE/keeper.log" 2>&1; fi
  at=$(address); [ -z "$at" ] || tell address "$at"
  tell drives "$(echo "# free size name"; drives)"  # never empty, so that the last drive that goes is noticed too
  tell own "$(df -kP "$HOME" 2>/dev/null | awk 'NR == 2 {print $4, $2}')"
  if [ $((n % 60)) = 0 ]; then tell health.json "$(health)"; fi
  [ "$1" != once ] || break
  n=$((n + 1)); sleep 10
done
