#!/bin/sh
# Runs inside Linux on Windows (WSL) for as long as Windows is on. Windows writes into /run/oneclickarr-windows what it knows, see keeper.ps1.
# This connects the drives it names, lets go of the ones that are gone, and says which numbers (ports) are open.
S=/run/oneclickarr-windows
mkdir -p "$S"; chmod 755 "$S"
drives() {
  [ -f "$S/drives" ] || return 0
  tr -d '\r' < "$S/drives" | while read -r letter _; do
    case "$letter" in [A-Za-z]) ;; *) continue ;; esac
    low=$(printf %s "$letter" | tr 'A-Z' 'a-z')
    mountpoint -q "/mnt/$low" && continue
    mkdir -p "/mnt/$low"; chattr +i "/mnt/$low" 2>/dev/null  # so that nothing fills it while the drive is gone
    mount -t drvfs "$letter:" "/mnt/$low" -o metadata,uid=1000,gid=1000,umask=002 2>/dev/null
  done
  for at in /mnt/?; do
    mountpoint -q "$at" || continue
    up=$(basename "$at" | tr 'a-z' 'A-Z')
    grep -q "^$up " "$S/drives" || umount -l "$at"
  done
}
while :; do
  drives
  card=$(ip -4 route show default 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1)
  { echo "$(ip -4 -o addr show dev "${card:-eth0}" scope global 2>/dev/null | sed -n 's/.* inet \([0-9.]*\).*/\1/p' | head -1)"
    ss -Hltn 2>/dev/null | awk '{print $4}' | grep -E '^(0\.0\.0\.0|\*|\[::\]):' | sed 's/.*://' | sort -un | grep -vx 22; } > "$S/ports.new"
  if cmp -s "$S/ports.new" "$S/ports"; then rm -f "$S/ports.new"; else mv "$S/ports.new" "$S/ports"; fi
  [ -z "$1" ] || break
  sleep 5
done
