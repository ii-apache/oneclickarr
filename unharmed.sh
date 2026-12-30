# shellcheck shell=bash
# Part of install.sh. Remembers how this computer is doing before OneClickarr is installed, and finds what is worse afterwards.
# Everything here only reads. Nothing of it leaves the computer.
OURS='^oneclickarr([-_| ]|$)'

outdoors() {  # an address that the whole internet can reach, when this computer has one itself instead of its router
  ip -4 -o addr show scope global 2>/dev/null | awk '$2 !~ /^(docker|br-|veth|virbr|wg|tun|tap|tailscale|zt|nordlynx|proton|mullvad)/ {sub("/.*", "", $4); print $4}' |
    grep -vE '^(0|10|127|22[4-9]|2[3-5][0-9])\.|^172\.(1[6-9]|2[0-9]|3[01])\.|^192\.168\.|^169\.254\.|^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.|^198\.1[89]\.|^192\.0\.0\.' | head -1 || true
}

page() {  # what an address on this computer answers: a number such as 200, or 000 for nothing
  local at="$1" got=""
  if command -v curl >/dev/null; then
    got=$(curl -sk --noproxy "${at%:*}" -m 6 -o /dev/null -w '%{http_code}' "http://$at" 2>/dev/null || true)
    case "$got" in ''|000|400) got=$(curl -sk --noproxy "${at%:*}" -m 6 -o /dev/null -w '%{http_code}' "https://$at" 2>/dev/null || true) ;; esac
  else  # only whether somebody opens the door
    if timeout 6 bash -c "exec 3<>/dev/tcp/${at%:*}/${at##*:}" 2>/dev/null; then got=open; fi
  fi
  printf '%s\n' "${got:-000}"
}

remember() {  # writes one small list for each kind of thing into the folder $1
  local to="$1" at name; mkdir -p "$to"
  : > "$to/containers"; : > "$to/pages"
  if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    docker ps -a --format '{{.Names}}|{{.State}}|{{.Status}}' | grep -vE "$OURS" | sort > "$to/ps" || true
    while IFS='|' read -r name at rest; do
      if [ "$(docker inspect -f '{{.HostConfig.AutoRemove}}' "$name" 2>/dev/null || echo true)" = true ]; then continue; fi  # made for one task, it goes away by itself when that is done
      case "$rest" in *"(unhealthy)"*) at=unhealthy ;; esac
      printf '%s|%s|%s\n' "$name" "$at" "$(docker inspect -f '{{.State.StartedAt}}' "$name" 2>/dev/null || true)"
    done < "$to/ps" > "$to/containers"
    docker ps --format '{{.Names}} {{.Ports}}' | grep -vE "$OURS" | grep -oE '([0-9]+\.){3}[0-9]+:[0-9]+->[0-9]+/tcp' | sed 's/->.*//; s/^0\.0\.0\.0:/127.0.0.1:/' | sort -u | head -150 > "$to/doors" || true
    mkdir -p "$to/said"; at=0
    while read -r name; do
      (page "$name" > "$to/said/$name") &
      at=$((at + 1)); if [ $((at % 15)) = 0 ]; then wait; fi
    done < "$to/doors"
    wait
    while read -r name; do printf '%s|%s\n' "$name" "$(cat "$to/said/$name" 2>/dev/null)"; done < "$to/doors" > "$to/pages"
    rm -rf "${to:?}/said"
  fi
  { cat /proc/net/tcp /proc/net/tcp6 2>/dev/null || true; } | awk '$4 == "0A" {n = split($2, a, ":"); print a[n]}' | sort -u | while read -r at; do printf '%d\n' "0x$at"; done | awk '$1 < 32768' | sort > "$to/ports"
  { ip rule 2>/dev/null; ip -6 rule 2>/dev/null; } | sed 's/^/rule /' | sort -u > "$to/routes" || true
  ip -4 route show table all 2>/dev/null | grep -vE ' dev (br-|veth|docker)|^broadcast|^local| expires ' | sed 's/ *$//' | sort -u >> "$to/routes" || true
  nft list tables 2>/dev/null | sort > "$to/firewall" || true
  { findmnt -rno TARGET,FSTYPE 2>/dev/null || awk '{print $2, $3}' /proc/mounts; } | grep -vE ' (overlay|nsfs|tmpfs|ramfs|autofs|fuse\.portal|squashfs|proc|sysfs|cgroup2?|devtmpfs|debugfs|tracefs|fusectl)$|^/(run|sys|proc|dev)/|^/var/lib/docker/' | sort > "$to/drives" || true
  systemctl list-units --type=service --failed --plain --no-legend 2>/dev/null | awk '{print $1}' | sort > "$to/failed" || true
  for name in github.com www.debian.org; do
    (if timeout 8 getent hosts "$name" >/dev/null 2>&1; then echo names > "$to/net.names.$name"; fi) &
    (if reaches "https://$name"; then echo internet > "$to/net.internet.$name"; fi) &
  done
  wait
  { cat "$to"/net.* 2>/dev/null || true; } | sort -u > "$to/internet"; rm -f "$to"/net.*
}

reaches() {  # is there an answer from this address on the internet?
  if command -v curl >/dev/null; then curl -s -m 10 -o /dev/null "$1" 2>/dev/null; else wget -q -T 10 -t 1 -O /dev/null "$1" 2>/dev/null; fi
}

gone() { grep -vxFf "$2" "$1" 2>/dev/null || true; }  # the lines of $1 that $2 lacks

worse() {  # what worked in $1 and does not in $2, one sentence for each
  local a="$1" b="$2" name was at now
  while IFS='|' read -r name was at; do
    [ "$was" = running ] || continue
    now=$(awk -F'|' -v name="$name" '$1 == name {print $2}' "$b/containers")
    case "$now" in running) ;; '') echo "The container $name was running and is not there any more." ;; *) echo "The container $name was running and is now: $now." ;; esac
  done < "$a/containers"
  while IFS='|' read -r name was; do
    case "$was" in 000|5??) continue ;; esac
    now=$(awk -F'|' -v name="$name" '$1 == name {print $2}' "$b/pages")
    case "$now" in ''|000) echo "The page at $name answered and does not any more." ;; 5??) echo "The page at $name worked and now reports a fault ($now)." ;; esac
  done < "$a/pages"
  gone "$a/ports" "$b/ports" | sed 's/.*/Nothing listens on port & any more./'
  gone "$a/routes" "$b/routes" | sed 's/.*/A route of the network is gone: &/'
  gone "$a/firewall" "$b/firewall" | sed 's/.*/A part of the firewall is gone: &/'
  gone "$a/drives" "$b/drives" | awk '{print "A drive is not connected any more: " $1}'
  gone "$b/failed" "$a/failed" | sed 's/.*/A service of this computer failed: &/'
  if gone "$a/internet" "$b/internet" | grep -x names >/dev/null; then echo "This computer cannot look up names on the internet any more."; fi
  if gone "$a/internet" "$b/internet" | grep -x internet >/dev/null; then echo "This computer does not reach the internet any more."; fi
}

renewed() {  # containers that run as before, but were started again in between
  awk -F'|' 'NR == FNR {if ($2 == "running") was[$1] = $3; next} ($1 in was) && $2 == "running" && $3 != was[$1] {print $1}' "$1/containers" "$2/containers"
}

still_worse() {  # looks again and again, because an app can be slow for a moment. Leaves what stays worse in $1/worse
  local seen="$1" tries="$2" n
  for n in $(seq "$tries"); do
    rm -rf "${seen:?}/after"; remember "$seen/after"; worse "$seen/before" "$seen/after" > "$seen/worse"
    if [ ! -s "$seen/worse" ]; then return 1; fi
    if [ "$n" -lt "$tries" ]; then sleep "${PAUSE:-15}"; fi
  done
  return 0
}

counted() {  # in words, what was compared
  local c p; c=$(grep -c '|running|' "$1/before/containers" || true); p=$(grep -cvE '\|(000|5..)$' "$1/before/pages" || true)
  if [ "$c" -gt 0 ]; then printf '%s' "$c container$([ "$c" = 1 ] || echo s) and $p page$([ "$p" = 1 ] || echo s) of yours, "; fi
  printf 'the network, the drives and the services of this computer'
}

# ---- Addresses for OneClickarr's own networks ----

number() { local a b c d; IFS=. read -r a b c d <<< "$1"; echo $(((a << 24) + (b << 16) + (c << 8) + d)); }
meet() {  # do two networks such as 172.19.0.0/16 share addresses?
  local short="${1#*/}"; if [ "${2#*/}" -lt "$short" ]; then short="${2#*/}"; fi
  [ $(($(number "${1%/*}") >> (32 - short))) = $(($(number "${2%/*}") >> (32 - short))) ]
}
nets_in() { grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}' | awk -F'[./]' '$1 < 256 && $2 < 256 && $3 < 256 && $4 < 256 && $5 >= 8 && $5 <= 32' | sort -u || true; }

own_nets() {  # Docker only knows which networks are up just now. Rules of the person can name others, for example those of apps that are stopped
  local named="" used="" net other one free="" n=0 clash=""
  named=$({ ip -4 rule show; nft list ruleset; iptables-save; } 2>/dev/null | nets_in | awk -F/ '$2 >= 16 && $2 <= 30' || true)
  used=$({ ip -4 route show table all | grep -v '^default'; docker network ls -q | xargs -r docker network inspect -f '{{range .IPAM.Config}}{{println .Subnet}}{{end}}'; } 2>/dev/null | nets_in || true)
  for net in $named; do  # is there one that Docker could give away?
    case "$net" in 172.1[6-9].*|172.2?.*|172.3[01].*|192.168.*) ;; *) continue ;; esac
    one=""; for other in $used; do if meet "$net" "$other"; then one=1; break; fi; done
    if [ -z "$one" ]; then clash=1; fi
  done
  if [ -z "$clash" ]; then return 0; fi
  for one in $(seq 31 -1 18); do
    net="172.$one.0.0/16"
    for other in $used $named; do if meet "$net" "$other"; then net=""; break; fi; done
    if [ -n "$net" ]; then free="$free${free:+,}$net"; n=$((n + 1)); fi
    if [ "$n" = 2 ]; then echo "$free"; return 0; fi
  done
}
