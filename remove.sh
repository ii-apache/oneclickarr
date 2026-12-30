#!/bin/sh
# Takes OneClickarr and the apps it installed away: containers, networks and downloads. Media and settings stay.
# install.sh --remove starts it, and oneclickarr/begin.py on a NAS (then IN_BOX is set). It runs in the folder with docker-compose.yml.
set -eu
docker compose stop  # first, or the helper would start an app again while it is being taken away
if [ -z "${IN_BOX:-}" ] && [ -e /etc/systemd/resolved.conf.d/oneclickarr.conf ]; then  # this computer asked AdGuard Home for names, which goes away now
  rm -f /etc/systemd/resolved.conf.d/oneclickarr.conf
  systemctl restart systemd-resolved || true
fi
if [ -z "${IN_BOX:-}" ] && [ ! -L /etc/hosts ] && grep -q '^# OneClickarr: end of the easy addresses$' /etc/hosts 2>/dev/null; then  # the easy addresses in this computer's own list of names
  cp -a /etc/hosts /etc/hosts.oneclickarr-new
  sed '/^# OneClickarr: easy addresses\. /,/^# OneClickarr: end of the easy addresses$/d' /etc/hosts > /etc/hosts.oneclickarr-new
  mv /etc/hosts.oneclickarr-new /etc/hosts || rm -f /etc/hosts.oneclickarr-new
fi
# The firewall list of CrowdSec lives in the system, not in the container. Nobody may stay blocked by it
if guard=$(docker inspect -f '{{.Config.Image}}' oneclickarr-crowdsec-guard 2>/dev/null); then
  docker stop -t 15 oneclickarr-crowdsec-guard >/dev/null 2>&1 || true
  docker run --rm --network host --cap-add NET_ADMIN --entrypoint sh "$guard" -c 'for f in ip ip6; do nft delete table $f oneclickarr 2>/dev/null; done; true' >/dev/null 2>&1 || true
fi
for one in $(docker ps -aq --filter label=oneclickarr.brief); do docker rm -fv "$one" >/dev/null 2>&1 || true; done  # left over from a task that was cut off
ids=$(docker ps -aq --filter label=oneclickarr.app)
images="oneclickarr:local oneclickarr-ups:local oneclickarr-disks:1 restic/restic $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^oneclickarr-kept/' || true)"
if [ -n "$ids" ]; then
  images="$images $(docker inspect -f '{{.Config.Image}}' $ids | sort -u)"
  docker rm -fv $ids >/dev/null
fi
docker compose down --volumes
for guest in $(docker network inspect -f '{{range .Containers}}{{.Name}} {{end}}' oneclickarr-apps 2>/dev/null || true); do
  docker network disconnect oneclickarr-apps "$guest" >/dev/null 2>&1 || true  # an app from before, which goes on running in its own networks
done
docker network rm oneclickarr-apps oneclickarr-family >/dev/null 2>&1 || true
for net in $(docker network ls --format '{{.Name}}' | grep '^oneclickarr-own-' || true); do docker network rm "$net" >/dev/null 2>&1 || true; done  # of apps the person added
for image in $images; do docker rmi "$image" >/dev/null 2>&1 || true; done  # the downloads. What another container uses stays
docker volume rm oneclickarr-tunnel >/dev/null 2>&1 || true
drives=$(docker volume ls -q --filter label=oneclickarr.drive)
if [ -n "$drives" ]; then docker volume rm $drives >/dev/null || true; fi  # only the connection: what is on the drives stays
