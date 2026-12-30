#!/usr/bin/env bash
# Installs or updates OneClickarr. Run it from the OneClickarr folder:  sudo ./install.sh
# Options:  --port 8484     the port of the page
#           --folder /opt/oneclickarr     where OneClickarr and the apps keep their settings
#           --yes           installs Docker without asking, if it is missing
#           --check         only looks whether OneClickarr fits on this computer. Changes nothing
#           --anyway        installs although the look around found a problem
#           --remove        takes OneClickarr and the apps it installed away (your media and settings stay)
set -euo pipefail
# Never "| grep -q" here: it stops reading early, the program before it breaks off, and pipefail makes a "no" out of the "yes"
cd "$(dirname "$(readlink -f "$0")")"
. ./unharmed.sh
umask 022  # nobody but root may change what is put here

say() { printf '%s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }
how() { if [ -n "${ONECLICKARR_LINE:-}" ]; then printf '%s' "$ONECLICKARR_LINE${1:+ -s -- $1}"; else printf '%s' "sudo ./install.sh${1:+ $1}"; fi; }  # get.sh was a line of its own
from_env() { if [ -f .env ]; then sed -n "s/^$1=//p" .env | tail -1; else printf '%s\n' "$RUNNING" | sed -n "s/^$1=//p" | tail -1; fi; }

RUNNING="" PORT="" FOLDER="" REMOVE="" YES="" CHECK="" ANYWAY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:-}"; shift 2 ;;
    --folder) FOLDER="${2:-}"; shift 2 ;;
    --remove) REMOVE=1; shift ;;
    --yes) YES=1; shift ;;
    --check) CHECK=1; shift ;;
    --anyway) ANYWAY=1; shift ;;
    *) stop "Unknown option: $1" ;;
  esac
done

[ "$(uname -s)" = Linux ] || stop "OneClickarr runs on Linux."
[ "$(id -u)" = 0 ] || stop "Please run it with sudo:  $(how)"
for one in awk sed grep df; do command -v "$one" >/dev/null || stop "This Linux is a very small one that lacks the program $one. Install it with its package manager, and run this again."; done
if [ ! -f .env ] && docker inspect oneclickarr oneclickarr-helper >/dev/null 2>&1; then  # a new download in another folder: go on with what runs, or the apps would seem to be gone
  RUNNING=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' oneclickarr oneclickarr-helper | sed -n '/^ONECLICKARR_/p; /^OWNER_/p'
    docker inspect -f '{{range .HostConfig.PortBindings}}{{range .}}{{println (printf "ONECLICKARR_LISTEN=%s" .HostIp)}}{{println (printf "ONECLICKARR_PORT=%s" .HostPort)}}{{end}}{{end}}' oneclickarr)
fi

# A NAS has a system of its own. Its maker takes care of Docker, and only the big volume keeps what is written on it
NAS="" ROOM=""
if [ -d /ugreen ]; then NAS="UGOS" ROOM=/volume1/docker
elif [ -f /etc/synoinfo.conf ]; then NAS="Synology DSM" ROOM=/volume1/docker
elif [ -f /etc/config/uLinux.conf ]; then NAS="QNAP" ROOM=/share/Container
elif [ -f /etc/unraid-version ]; then NAS="Unraid" ROOM=/mnt/user/appdata
elif [ -x /usr/bin/midclt ]; then NAS="TrueNAS"
fi
FOLDER="${FOLDER:-$(from_env ONECLICKARR_FOLDER)}"
if [ -z "$FOLDER" ] && [ -n "$NAS" ] && [ -d "${ROOM:-/none}" ]; then FOLDER="$ROOM/oneclickarr"; fi

look_around() {  # Reads only. Nothing is installed, started or written.
  local bad=0 port="$PORT" folder="$FOLDER" memory all free text at room docker_at more version own tunnel
  good() { say "  [ok]       $*"; }
  look() { say "  [look]     $*"; }
  wrong() { say "  [problem]  $*"; bad=1; }
  used() { ss -Hltnp "sport = :$1" 2>/dev/null | sed -n 's/.*users:(("\([^"]*\)".*/\1/p' | sort -u | paste -sd' ' - ; }
  busy() { { cat /proc/net/tcp /proc/net/tcp6 2>/dev/null || true; } | awk -v port="$(printf '%04X' "$1")" '$4 == "0A" && $2 ~ ":" port "$" {found=1} END {exit !found}'; }
  port="${port:-$(from_env ONECLICKARR_PORT)}"; port="${port:-8484}"; folder="${folder:-/opt/oneclickarr}"
  say "Looking around. Nothing is changed."; say ""
  case "$(uname -m)" in x86_64|aarch64) good "Processor: $(uname -m)" ;; *) wrong "Processor: $(uname -m). Most apps are only made for x86_64 and aarch64." ;; esac
  memory=$(awk '/^MemTotal/ {all=$2} /^MemAvailable/ {free=$2} END {printf "%d %d", all/1048576*10, free/1048576*10}' /proc/meminfo); all=${memory% *} free=${memory#* }
  text="Memory: $((free / 10)).$((free % 10)) GB of $((all / 10)).$((all % 10)) GB is free."
  if [ "$free" -ge 20 ]; then good "$text"; else look "$text Start with few apps."; fi
  at="$folder"; while [ ! -d "$at" ]; do at=$(dirname "$at"); done
  room=$(df -Pk "$at" | awk 'NR==2 {print int($4/1000000)}')
  docker_at=""; if command -v docker >/dev/null; then docker_at=$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true); fi
  if [ -n "$docker_at" ] && [ -d "$docker_at" ]; then
    more=$(df -Pk "$docker_at" | awk 'NR==2 {print int($4/1000000)}')
    if [ "$more" -lt "$room" ]; then room=$more at=$docker_at; fi
  fi
  text="Room: $room GB is free in $at."
  if [ "$room" -ge 20 ]; then good "$text"; elif [ "$room" -ge 6 ]; then look "$text Each app needs 0.5 to 2 GB."; else wrong "$text That is too little."; fi
  if ! command -v docker >/dev/null; then look "Docker: not here yet. The installer adds it."
  elif ! docker info >/dev/null 2>&1; then wrong "Docker: installed, but it does not run. Try:  sudo systemctl enable --now docker"
  else
    version=$(docker version -f '{{.Server.Version}}' 2>/dev/null || true)
    if [ "${version%%.*}" -ge 24 ] 2>/dev/null; then good "Docker: version $version"; else look "Docker: version ${version:-not known}. This is an old one. Update it when you can."; fi
    if docker compose version >/dev/null 2>&1; then good "Docker Compose: $(docker compose version --short 2>/dev/null)"; else look "Docker Compose: missing. The installer adds it."; fi
    good "Containers here: $(docker ps -q | wc -l) running, $(docker ps -aq | wc -l) in all. OneClickarr leaves them alone. You can let it look after them later."
    if docker info 2>/dev/null | grep -i rootless >/dev/null; then wrong "Docker runs without root rights here. OneClickarr needs the normal kind."; fi
  fi
  if [ ! -r /proc/net/tcp ]; then look "Ports: not known, because this system does not list them."
  else
    if [ "$(docker ps -q --filter name='^oneclickarr$' 2>/dev/null)" != "" ]; then good "OneClickarr runs here already. Running install.sh again updates it."
    elif busy "$port"; then wrong "Port $port: used by $(used "$port" | grep . || echo another program). Pick another one:  $(how "--port 8585")"
    else good "Port $port is free for the page."; fi
    if busy 53; then look "Port 53: used by $(used 53 | grep . || echo another program). Only AdGuard Home and Unbound need it. Everything else works."; else good "Port 53 is free, for AdGuard Home."; fi
    if busy 80; then look "Port 80: used by $(used 80 | grep . || echo another program). Only easy addresses and Nginx Proxy Manager need it. Everything else works."; fi
  fi
  if [ -n "$(outdoors)" ]; then
    wrong "Internet: this computer stands on the internet itself ($(outdoors) is an address of its own), like a rented server does. No router protects it, and Docker opens the ports of your apps past a firewall such as ufw, so strangers could reach them. Set up the firewall of your provider first, so that only SSH gets in. Then go on with --anyway, and reach the page through Tailscale, or from your own computer with:  ssh -L $port:localhost:$port you@this-server"
  fi
  if command -v ufw >/dev/null && ufw status 2>/dev/null | grep '^Status: active' >/dev/null; then look "Firewall: ufw is on. OneClickarr does not change it. Docker opens the ports of containers past ufw."; fi
  if command -v firewall-cmd >/dev/null && firewall-cmd --state >/dev/null 2>&1; then look "Firewall: firewalld is on. OneClickarr does not change it."; fi
  if command -v nft >/dev/null; then
    own=$(nft list tables 2>/dev/null | awk '{print $3}' | grep -vxE 'filter|nat|mangle|raw|security|docker-bridges|firewalld' | sort -u | paste -sd' ' - || true)
    if [ -n "$own" ]; then look "Firewall: rules of your own (nftables: $own). OneClickarr does not change them. They may keep new apps from being reached, or from reaching the internet."; fi
  fi
  tunnel=$(ip -o link show 2>/dev/null | awk -F': ' '{print $2}' | grep -E '^(wg|tun|nordlynx|proton|mullvad)' | cut -d@ -f1 | paste -sd' ' - || true)
  if [ -n "$tunnel" ]; then look "VPN: this computer has one ($tunnel). OneClickarr does not change it. Whether new containers go through it depends on its own rules."; fi
  if command -v getenforce >/dev/null && [ "$(getenforce 2>/dev/null)" = Enforcing ]; then good "SELinux is on, and stays on."; fi
  if [ "$(timeout 15 bash -c 'exec 3<>/dev/tcp/registry-1.docker.io/443 && echo yes' 2>/dev/null)" = yes ]; then good "Internet: the place where apps are downloaded answers."; else look "Internet: the place where apps are downloaded was not reached directly. Behind a proxy that is normal."; fi
  say ""
  return "$bad"
}
if [ -n "$CHECK" ]; then
  if look_around; then say "OneClickarr fits on this computer. Install it with:  $(how)"; exit 0; fi
  say "Solve the lines with [problem] first. Nothing was changed."; exit 1
fi

# First time here: look around, and remember how everything is doing before anything is changed
FRESH="" SEEN=""
if [ -z "$REMOVE" ]; then
  if ! docker inspect oneclickarr oneclickarr-helper >/dev/null 2>&1; then
    FRESH=1
    if ! found=$(look_around); then
      say "$found"
      if [ -z "$ANYWAY" ]; then stop "OneClickarr was not installed, because of the lines with [problem]. Nothing was changed. To install it all the same:  $(how --anyway)"; fi
    fi
  fi
  SEEN=$(mktemp -d); trap 'rm -rf "${SEEN:?}"' EXIT
  say "Looking at what runs here already, to compare it afterwards."
  remember "$SEEN/before"
fi

# Docker runs the apps. Each kind of Linux has it in its own store of packages, or Docker's makers have it for them.
if command -v docker >/dev/null && docker --version 2>/dev/null | grep -i podman >/dev/null; then
  stop "The program called docker here is Podman, which looks like it but works in another way. OneClickarr needs Docker itself. Take the package podman-docker away and run this again. Nothing was changed."
fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  MANUAL="Docker is missing, or its compose part is. Install both with the steps at https://docs.docker.com/engine/install/ and run this again."
  [ -z "$REMOVE" ] || stop "$MANUAL"
  if [ -n "$NAS" ]; then stop "This is a NAS with $NAS. Install Docker from the app center of the NAS (it can be called Docker, Container Manager or Container Station), then run this again. Nothing was changed."; fi
  ID="" VERSION_CODENAME="" UBUNTU_CODENAME="" DEBIAN_CODENAME=""
  # shellcheck disable=SC1091
  . /etc/os-release 2>/dev/null || true
  WITH=""
  for one in apt-get dnf pacman zypper; do if command -v "$one" >/dev/null; then WITH=$one; break; fi; done
  if [ -z "$WITH" ] || [ -e /run/ostree-booted ]; then stop "$MANUAL"; fi
  say "OneClickarr needs Docker, the free program that runs the apps. It is not complete on this computer yet."
  if ! command -v docker >/dev/null && [ "$(cat /proc/sys/net/ipv4/ip_forward 2>/dev/null)" = 1 ] && ip -o link show type bridge 2>/dev/null | grep . >/dev/null; then
    say "This computer passes on network traffic for others, for example for virtual machines (KVM, LXD) or as a router. Docker can stop that. If you rely on it, read this first: https://docs.docker.com/engine/network/packet-filtering-firewalls/"
  fi
  if [ -z "$YES" ]; then
    answer=""
    if (exec </dev/tty) 2>/dev/null; then read -r -p "Install Docker now? [Y/n] " answer </dev/tty; else stop "To install Docker too, run this again:  $(how --yes)"; fi
    case "$answer" in ''|[Yy]*) ;; *) stop "Nothing was changed." ;; esac
  fi
  say "Installing Docker. This takes a few minutes."
  LOG="$SEEN/docker.log"
  quiet() { "$@" >>"$LOG" 2>&1; }
  failed() { tail -5 "$LOG" >&2; stop "Docker could not be installed. The lines above say why. $MANUAL"; }
  fetch() { if command -v curl >/dev/null; then curl -fsSL "$1" -o "$2"; else wget -qO "$2" "$1"; fi; }
  HAVE=""; if command -v docker >/dev/null; then HAVE=1; fi
  case "$WITH" in
    apt-get)
      export DEBIAN_FRONTEND=noninteractive
      quiet apt-get update || say "Some package lists could not be read. Trying anyway."
      has() { [ -n "$(apt-cache madison "$1" 2>/dev/null)" ]; }
      modern() { apt-cache policy "$1" 2>/dev/null | grep -E 'Candidate: ([0-9]+:)?([2-9]|[1-9][0-9])\.' >/dev/null; }  # docker-compose 1 is another program
      if [ -n "$HAVE" ] && has docker-compose-plugin; then PACKAGES="docker-compose-plugin docker-buildx-plugin"
      else
        PACKAGES=""
        if has docker-compose-v2; then PACKAGES="docker-compose-v2"
        elif has docker-compose && modern docker-compose; then PACKAGES="docker-compose"; fi
        if [ -n "$PACKAGES" ]; then
          if [ -z "$HAVE" ]; then
            PACKAGES="docker.io $PACKAGES"
            if has docker-cli; then PACKAGES="$PACKAGES docker-cli"; fi
          fi
          if has docker-buildx; then PACKAGES="$PACKAGES docker-buildx"; fi
        fi
      fi
      if [ -z "$PACKAGES" ] && [ -z "$HAVE" ]; then  # an older Debian: from Docker's makers
        base="" code=""
        if [ -n "$UBUNTU_CODENAME" ]; then base=ubuntu code=$UBUNTU_CODENAME
        elif [ "$ID" = debian ] || [ "$ID" = raspbian ]; then base=debian code=$VERSION_CODENAME
        elif [ -n "$DEBIAN_CODENAME" ]; then base=debian code=$DEBIAN_CODENAME; fi
        [ -n "$code" ] || stop "$MANUAL"
        quiet apt-get install -y -qq ca-certificates || true
        install -m 0755 -d /etc/apt/keyrings
        if ! command -v curl >/dev/null && ! command -v wget >/dev/null; then quiet apt-get install -y -qq curl || failed; fi
        fetch "https://download.docker.com/linux/$base/gpg" /etc/apt/keyrings/docker.asc 2>>"$LOG" || failed
        chmod a+r /etc/apt/keyrings/docker.asc
        echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$base $code stable" > /etc/apt/sources.list.d/docker.list
        quiet apt-get update || { rm -f /etc/apt/sources.list.d/docker.list /etc/apt/keyrings/docker.asc; failed; }
        PACKAGES="docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin"
      fi
      [ -n "$PACKAGES" ] || stop "$MANUAL"
      # shellcheck disable=SC2086
      quiet apt-get install -y -qq $PACKAGES || failed ;;
    dnf)
      if [ "$ID" = fedora ]; then
        if [ -n "$HAVE" ]; then quiet dnf install -y docker-compose docker-buildx || failed
        else quiet dnf install -y moby-engine docker-compose docker-buildx || failed; fi
      else  # Red Hat, Rocky, Alma: from Docker's makers
        case "$ID" in rhel) base=rhel ;; *) base=centos ;; esac
        fetch "https://download.docker.com/linux/$base/docker-ce.repo" /etc/yum.repos.d/docker-ce.repo 2>>"$LOG" || { rm -f /etc/yum.repos.d/docker-ce.repo; failed; }
        if [ -n "$HAVE" ]; then PACKAGES="docker-compose-plugin docker-buildx-plugin"; else PACKAGES="docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin"; fi
        # shellcheck disable=SC2086
        quiet dnf install -y $PACKAGES || { rm -f /etc/yum.repos.d/docker-ce.repo; failed; }
      fi ;;
    pacman)
      quiet pacman -S --noconfirm --needed docker docker-compose docker-buildx || { tail -3 "$LOG" >&2; stop "Docker could not be installed. On Arch that is often because the list of packages is old. Update the computer first with  sudo pacman -Syu  , restart it, and run this again."; } ;;
    zypper)
      quiet zypper --non-interactive install --no-recommends docker docker-compose docker-buildx || failed ;;
  esac
  if command -v systemctl >/dev/null; then quiet systemctl enable --now docker || true; fi
fi
for _ in 1 2 3 4 5 6 7 8 9 10; do docker info >/dev/null 2>&1 && break; sleep 1; done
if ! docker info >/dev/null 2>&1; then
  if [ ! -d "/lib/modules/$(uname -r)" ] && [ ! -d "/usr/lib/modules/$(uname -r)" ] && command -v pacman >/dev/null; then stop "Docker is installed, but this computer was updated and not restarted since. Restart it and run this again."; fi
  stop "Docker is installed but does not run. Try:  sudo systemctl enable --now docker"
fi
docker compose version >/dev/null 2>&1 || stop "Docker is missing its compose part. Follow https://docs.docker.com/compose/install/linux/ and run this again."

if [ -n "$REMOVE" ]; then
  AT=$(from_env ONECLICKARR_FOLDER)
  [ -n "$AT" ] || stop "OneClickarr is not installed on this computer, or not from this folder."
  if [ ! -f .env ]; then (umask 077; printf '%s\n' "$RUNNING" > .env); fi
  sh ./remove.sh
  say "OneClickarr is gone. Your media is untouched. The settings of your apps are still in $AT."
  exit 0
fi

if [ -z "$FOLDER" ] && [ -n "$NAS" ]; then stop "This is a NAS with $NAS. Say which folder on its big volume OneClickarr may use, for example:  $(how "--folder /mnt/pool/oneclickarr")"; fi
FOLDER="${FOLDER:-/opt/oneclickarr}"
PORT="${PORT:-$(from_env ONECLICKARR_PORT)}"; PORT="${PORT:-8484}"
CODE="$(from_env ONECLICKARR_CODE)"
OWNER_UID="$(from_env OWNER_UID)"; OWNER_UID="${OWNER_UID:-${SUDO_UID:-1000}}"
OWNER_GID="$(from_env OWNER_GID)"; OWNER_GID="${OWNER_GID:-${SUDO_GID:-1000}}"
if [ "$OWNER_UID" = 0 ]; then OWNER_UID=1000 OWNER_GID=1000; fi
case "$FOLDER" in /*) ;; *) stop "The folder must start with a slash." ;; esac
case "$FOLDER" in *[!A-Za-z0-9/._-]*) stop "The folder can only have letters, numbers, dots and dashes in its name." ;; esac
case "$PORT" in ''|*[!0-9]*) stop "The port must be a number." ;; esac
if [ -z "$CODE" ]; then
  raw=$(od -An -N16 -tu1 /dev/urandom); letters=ABCDEFGHJKMNPQRSTUVWXYZ23456789
  for n in $raw; do CODE="$CODE${letters:$((n % 31)):1}"; [ ${#CODE} = 4 ] && CODE="$CODE-"; [ ${#CODE} -ge 9 ] && break; done
fi

if [ "$(docker ps -q --filter name='^oneclickarr$')" = "" ]; then
  if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then stop "Port $PORT is already in use. Pick another one, for example:  $(how "--port 8585")"; fi
fi

NETS="$(from_env ONECLICKARR_NETS)"
if [ -n "$FRESH" ]; then NETS=$(own_nets); fi

mkdir -p "$FOLDER/page" "$FOLDER/config"
chown 10001:10001 "$FOLDER/page"; chmod 700 "$FOLDER/page"
# Drives that are connected later show up too, where the system allows it
MOUNT=ro
case "$(findmnt -no PROPAGATION / 2>/dev/null)" in *shared*|*slave*) MOUNT=ro,rslave ;; esac
umask 077
cat > .env <<END
ONECLICKARR_FOLDER=$FOLDER
ONECLICKARR_PORT=$PORT
ONECLICKARR_LISTEN=$(from_env ONECLICKARR_LISTEN | grep . || echo 0.0.0.0)
ONECLICKARR_CODE=$CODE
OWNER_UID=$OWNER_UID
OWNER_GID=$OWNER_GID
HOST_MOUNT=$MOUNT
ONECLICKARR_NETS=$NETS
END
if [ -n "$NETS" ]; then printf 'networks:\n  apps: {ipam: {config: [{subnet: %s}]}}\n  page: {ipam: {config: [{subnet: %s}]}}\n' "${NETS%,*}" "${NETS#*,}" > docker-compose.override.yml
else rm -f docker-compose.override.yml; fi

say "Building OneClickarr. This takes a minute the first time."
LOG=$(docker compose build --pull --quiet 2>&1) || { say "$LOG"; stop "OneClickarr could not be built. The lines above say why. Is this computer online?"; }
up() { docker compose up -d --force-recreate page helper >/dev/null 2>&1 || return 1; for _ in $(seq 90); do if docker exec oneclickarr wget -qO- http://127.0.0.1:8484/healthz >/dev/null 2>&1; then return 0; fi; sleep 1; done; return 1; }  # an older Docker looks at its health only after two minutes
up || { docker compose logs --tail 20; stop "OneClickarr did not start. The lines above say why."; }

# The page can answer while the helper, which does the work, ends again and again
steady() {  # one bad start is fine, as long as it then stays up for 6 seconds
  local before="" now="" same=0
  for _ in $(seq 20); do
    now=$(docker inspect -f '{{.State.Status}} {{.State.StartedAt}}' oneclickarr-helper 2>/dev/null || true)
    case "$now" in "running "*) if [ "$now" = "$before" ]; then same=$((same + 1)); else same=0; fi ;; *) same=0 ;; esac
    if [ "$same" -ge 3 ]; then return 0; fi
    before="$now"; sleep 2
  done
  return 1
}
steady || { docker logs --tail 20 oneclickarr-helper 2>&1; stop "One part of OneClickarr, the helper, does not keep running. The lines above say why."; }

# Is everything that was here before as well as it was?
settled="" trouble=""
sleep "${PAUSE:-15}"
if still_worse "$SEEN" 6; then
  if [ -n "$FRESH" ]; then
    say ""; say "Something that worked before does not work now:"; sed 's/^/  - /' "$SEEN/worse"
    say "OneClickarr goes away for a moment, to see whether that brings it back."
    docker compose down >/dev/null 2>&1 || true
    cp "$SEEN/worse" "$SEEN/first"
    if ! still_worse "$SEEN" 8; then
      docker compose down --volumes >/dev/null 2>&1 || true
      { date; cat "$SEEN/first"; } > "$FOLDER/what-went-wrong.txt"
      stop "That brought it back, so OneClickarr and this computer do not get along yet. OneClickarr stays away, and everything that was here before works again. Please report the lines above at https://github.com/ii-apache/oneclickarr/issues (they are also in $FOLDER/what-went-wrong.txt)."
    fi
    if grep -vE '^(Nothing listens on port|A service of this computer failed)' "$SEEN/worse" >/dev/null; then
      docker compose down --volumes >/dev/null 2>&1 || true
      { date; cat "$SEEN/worse"; } > "$FOLDER/what-went-wrong.txt"
      say ""; say "This is still so without OneClickarr:"; sed 's/^/  - /' "$SEEN/worse"
      stop "It may have another cause. To be safe, OneClickarr stays away. Look after the lines above first, then run this again:  $(how)"
    fi
    up || stop "OneClickarr did not start again."
  fi
  trouble=1
else settled="Compared with before: $(counted "$SEEN"), everything works as it did."; fi
again=$(renewed "$SEEN/before" "$SEEN/after" | paste -sd' ' -)

CARD=$(ip -4 route show default table main 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1 || true)  # not where the internet is reached, which can be a VPN
ADDRESS=$(ip -4 -o addr show dev "${CARD:-none}" scope global 2>/dev/null | sed -n 's/.* inet \([0-9.]*\).*/\1/p' | head -1 || true)
[ -n "$ADDRESS" ] || ADDRESS=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1 || true)
ADDRESS="${ADDRESS:-$(hostname -I 2>/dev/null | cut -d" " -f1 || true)}"
say ""
say "OneClickarr is running."
say ""
say "  Open:        http://${ADDRESS:-this-server}:$PORT"
if [ ! -f "$FOLDER/page/account.json" ]; then say "  Setup code:  $CODE"; fi
if [ -n "$settled" ]; then say ""; say "$settled"; fi
if [ -n "$trouble" ]; then say ""; say "This is different from before. It does not seem to come from OneClickarr, but have a look:"; sed 's/^/  - /' "$SEEN/worse"; fi
if [ -n "$again" ]; then say ""; say "These containers were started again in the meantime, not by OneClickarr: $again"; fi
say ""
