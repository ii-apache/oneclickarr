#!/usr/bin/env bash
# Installs OneClickarr on Linux with one line, or updates it. Everything after "bash -s --" goes to install.sh:
#   curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash
#   curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash -s -- --check      only looks, changes nothing
# It gets the newest version, puts it in the folder "program" of OneClickarr, and starts install.sh there.
set -euo pipefail
REPO="ii-apache/oneclickarr"

main() {  # all of it is read before anything happens, so a download that breaks off does nothing
  umask 022  # nobody but root may change the program, whatever this computer usually does
  LINE="curl -fsSL https://raw.githubusercontent.com/$REPO/main/get.sh | sudo bash"
  stop() { printf '\n%s\n' "$*" >&2; exit 1; }
  [ "$(uname -s)" = Linux ] || stop "This line is for Linux. The one for your computer is at https://github.com/$REPO#install"
  [ "$(id -u)" = 0 ] || stop "Please run it with sudo:  $LINE"
  for one in tar gzip mktemp; do command -v "$one" >/dev/null || stop "This Linux lacks the program $one. Install it with its package manager, and run this again."; done

  folder="" looks="" before=""
  for one in "$@"; do
    case "$one" in --check|--remove) looks=1 ;; esac
    if [ "$before" = --folder ]; then folder="$one"; fi
    before="$one"
  done
  if [ -z "$looks" ]; then
    for one in /ugreen /etc/synoinfo.conf /etc/config/uLinux.conf /etc/unraid-version /usr/bin/midclt; do
      if [ -e "$one" ]; then stop "This is a NAS. It has a way of its own, which takes a few clicks: https://github.com/$REPO#nas"; fi
    done
  fi
  # Where the one that runs keeps its things
  if [ -z "$folder" ] && command -v docker >/dev/null; then folder=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' oneclickarr-helper 2>/dev/null | sed -n 's/^ONECLICKARR_FOLDER=//p' || true); fi
  folder="${folder:-/opt/oneclickarr}"
  case "$folder" in /*) ;; *) stop "The folder must start with a slash." ;; esac
  case "$folder" in *[!A-Za-z0-9/._-]*|*..*) stop "The folder can only have letters, numbers, dots and dashes in its name." ;; esac

  tmp=$(mktemp -d); trap 'rm -rf "${tmp:?}"' EXIT
  fetch() { if command -v curl >/dev/null; then curl -fsSL --retry 3 "$1" -o "$tmp/new.tar.gz" 2>/dev/null; else wget -qO "$tmp/new.tar.gz" "$1"; fi; }
  echo "Downloading OneClickarr."
  # The file of the newest release. In the minutes before GitHub has added it, the same thing straight from the project
  fetch "https://github.com/$REPO/releases/latest/download/oneclickarr.tar.gz" || fetch "https://github.com/$REPO/archive/refs/heads/main.tar.gz" || stop "The download did not work. Is this computer online? Nothing was changed."
  mkdir "$tmp/new"
  tar xzf "$tmp/new.tar.gz" -C "$tmp/new" --strip-components=1 --no-same-owner 2>/dev/null && [ -f "$tmp/new/install.sh" ] && [ -f "$tmp/new/docker-compose.yml" ] || stop "The download is not complete. Run it again. Nothing was changed."
  export ONECLICKARR_LINE="$LINE"
  if [ -n "$looks" ]; then bash "$tmp/new/install.sh" "$@" </dev/null; return; fi

  # The new one takes the place of the old one, which comes back when install.sh does not get through
  place="$folder/program"
  mkdir -p "$folder"
  rm -rf "${place:?}.new"
  cp -r "$tmp/new" "$place.new"
  if [ -f "$place/.env" ]; then cp -p "$place/.env" "$place.new/.env"; fi
  rm -rf "${place:?}.old"
  if [ -d "$place" ]; then mv "$place" "$place.old"; fi
  mv "$place.new" "$place"
  if bash "$place/install.sh" "$@" </dev/null; then rm -rf "${place:?}.old"; return; fi
  if [ -d "$place.old" ]; then rm -rf "${place:?}"; mv "$place.old" "$place"
  elif ! docker inspect oneclickarr >/dev/null 2>&1 && ! docker inspect oneclickarr-helper >/dev/null 2>&1; then  # nothing of it runs, so nothing stays behind
    rm -rf "${place:?}"; rmdir "$folder" 2>/dev/null || true
  fi
  exit 1
}

main "$@"
