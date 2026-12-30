#!/bin/bash
# Installs OneClickarr on a Mac. Double-click it, or type:  bash OneClickarr.command
#   --check    only looks whether it fits on this Mac, and changes nothing
#   --remove   takes everything away again
# It works with the old bash that every Mac has (3.2).
REPO="ii-apache/oneclickarr"  # the project on GitHub. Without it, the file oneclickarr.tar.gz has to be next to this one
LIMA=2.3.2     # the free program that runs the small Linux: https://lima-vm.io
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="${HOME:?}/.oneclickarr" AGENT="${HOME:?}/Library/LaunchAgents/oneclickarr.keeper.plist"
export LIMA_HOME="$BASE/vm" PATH="$BASE/lima/bin:$PATH"
say() { printf '%s\n' "$*"; }
step() { printf '\n  \033[36m%s\033[0m\n' "$*"; }
leave() { printf '\n  %s\n\n' "$1"; exit "${2:-1}"; }
inside() { limactl shell --workdir / oneclickarr "$@"; }

[ "$(uname -s)" = Darwin ] || leave "This file is for a Mac."
[ "$(id -u)" != 0 ] || leave "Please run it without sudo. It never needs your password."

if [ "$1" = --remove ]; then
  say ""; say "  This takes OneClickarr away from this Mac: its apps and their settings."
  say "  Your movies and other files stay, in the folder OneClickarr of your home and on your drives."
  printf '  Type REMOVE to go on: '; read -r word
  [ "$word" = REMOVE ] || leave "Nothing was changed."
  step "Stopping it"
  launchctl bootout "gui/$(id -u)" "$AGENT" 2>/dev/null
  rm -f "${AGENT:?}"
  if command -v limactl >/dev/null; then limactl stop oneclickarr >/dev/null 2>&1; limactl delete -f oneclickarr >/dev/null 2>&1; fi
  if [ -d "$LIMA_HOME/oneclickarr" ]; then leave "Its Linux could not be taken away. Restart the Mac and try again."; fi
  rm -rf "${HOME:?}/.oneclickarr"
  rm -f "${HOME:?}/Desktop/OneClickarr.webloc"
  leave "OneClickarr is gone." 0
fi

# ---- Does it fit? Nothing is changed before all of this is fine ----
say ""; say "  OneClickarr for the Mac"; say "  Looking around first. Nothing is changed yet."
bad=0
wrong() { printf '\n  \033[33m[problem]  %s\033[0m\n' "$*"; bad=1; }
system=$(sw_vers -productVersion 2>/dev/null)
[ "${system%%.*}" -ge 13 ] 2>/dev/null || wrong "This Mac runs macOS $system. OneClickarr needs macOS 13 (Ventura) or newer. Look in System Settings, General, Software Update."
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then chip=arm64; else chip=x86_64; fi
[ "$(sysctl -n kern.hv_support 2>/dev/null)" = 1 ] || wrong "This Mac can't run a second system inside it, which OneClickarr needs."
ram=$(($(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824))
[ "$ram" -ge 8 ] || wrong "This Mac has $ram GB of memory. OneClickarr needs a Mac with at least 8 GB."
room=$(df -kP "$HOME" | awk 'NR == 2 {print int($4 / 1000000)}')
[ "$room" -ge 20 ] || wrong "Only $room GB is free on this Mac. OneClickarr and its apps need at least 20 GB."
if [ ! -d "$LIMA_HOME/oneclickarr" ] && nc -z 127.0.0.1 8484 >/dev/null 2>&1; then wrong "Another program uses the number 8484, which the page of OneClickarr needs. Close that program first."; fi
source=""
if [ -f "$HERE/oneclickarr.tar.gz" ] && [ "$HERE" != "$BASE" ]; then source="$HERE/oneclickarr.tar.gz"
elif [ -z "$REPO" ] && [ -f "$BASE/room/oneclickarr.tar.gz" ]; then source="$BASE/room/oneclickarr.tar.gz"; fi
if [ -z "$source" ] && [ -z "$REPO" ]; then wrong "The file oneclickarr.tar.gz is missing. Unpack the whole download into one folder, and open OneClickarr.command there."; fi
[ "$bad" = 0 ] || leave "OneClickarr can not be installed yet. Nothing was changed."
say "  [ok]       macOS $system, $ram GB of memory, $room GB free"
[ "$1" != --check ] || leave "OneClickarr fits on this Mac. Open OneClickarr.command to install it." 0

# ---- Its files ----
mkdir -p "$BASE/room" "$BASE/lima" "$LIMA_HOME" "$HOME/OneClickarr" "$HOME/Library/LaunchAgents"
get() { curl -fL --retry 3 --progress-bar -o "$2.part" "$1" && mv "$2.part" "$2"; }
if [ -z "$source" ]; then step "Downloading OneClickarr"; get "https://github.com/$REPO/releases/latest/download/oneclickarr.tar.gz" "$BASE/room/oneclickarr.tar.gz" || [ -f "$BASE/room/oneclickarr.tar.gz" ] || leave "The download did not work. Is this Mac online?"  # without a connection it goes on with the one from before
elif [ "$source" != "$BASE/room/oneclickarr.tar.gz" ]; then cp "$source" "$BASE/room/oneclickarr.tar.gz"; fi

if [ "$(limactl --version 2>/dev/null | awk '{print $NF}')" != "$LIMA" ]; then
  step "Downloading Lima, the free program that runs a small Linux on your Mac"
  from="https://github.com/lima-vm/lima/releases/download/v$LIMA" file="lima-$LIMA-Darwin-$chip.tar.gz"
  get "$from/$file" "$BASE/lima.tar.gz" && get "$from/SHA256SUMS" "$BASE/lima.sums" || leave "The download did not work. Is this Mac online?"
  want=$(awk -v f="$file" '$2 == f || $2 == "*" f {print $1}' "$BASE/lima.sums") got=$(shasum -a 256 "$BASE/lima.tar.gz" | awk '{print $1}')
  if [ -z "$want" ] || [ "$want" != "$got" ]; then leave "What was downloaded is not complete. Open this file again to try once more."; fi
  if [ -x "$BASE/lima/bin/limactl" ]; then limactl stop oneclickarr >/dev/null 2>&1; fi
  rm -rf "${HOME:?}/.oneclickarr/lima"; mkdir -p "$BASE/lima"
  tar xzf "$BASE/lima.tar.gz" -C "$BASE/lima" || leave "Lima could not be unpacked."
  rm -f "${HOME:?}/.oneclickarr/lima.tar.gz" "${HOME:?}/.oneclickarr/lima.sums"
fi

# ---- A small Linux ----
{ tar xzOf "$BASE/room/oneclickarr.tar.gz" oneclickarr/mac/keeper.sh > "$BASE/keeper.sh" && tar xzOf "$BASE/room/oneclickarr.tar.gz" oneclickarr/mac/unpack.sh > "$BASE/unpack.sh" && chmod +x "$BASE/keeper.sh"; } || leave "The file oneclickarr.tar.gz is not complete."
if [ "$HERE" != "$BASE" ]; then cp "$0" "$BASE/OneClickarr.command" 2>/dev/null; fi
"$BASE/keeper.sh" once
if [ ! -d "$LIMA_HOME/oneclickarr" ]; then
  step "Getting a small Linux for OneClickarr. This takes a few minutes"
  cores=$(sysctl -n hw.ncpu); [ "$cores" -le 8 ] || cores=8
  memory=$((ram / 2)); [ "$memory" -le 16 ] || memory=16
  size=$((room - 10)); [ "$size" -le 200 ] || size=200
  tar xzOf "$BASE/room/oneclickarr.tar.gz" oneclickarr/mac/oneclickarr.yaml | sed -e "s|@TYPE@|vz|; s|@MOUNTS@|virtiofs|; s|@CORES@|$cores|; s|@MEMORY@|$memory|; s|@ROOM@|$size|; s|@VOLUMES@|/Volumes|; s|@BASE@|$BASE|; s|@HOME@|$HOME|" > "$BASE/oneclickarr.yaml"
  limactl create --tty=false --name=oneclickarr "$BASE/oneclickarr.yaml" >> "$BASE/install.log" 2>&1 || { tail -5 "$BASE/install.log"; leave "The small Linux could not be made. The lines above say why."; }
fi
step "Starting it"
if [ "$(limactl list --format '{{.Status}}' oneclickarr 2>/dev/null)" != Running ]; then
  limactl start --tty=false oneclickarr >> "$BASE/install.log" 2>&1 || { tail -5 "$BASE/install.log"; leave "The small Linux did not start. The lines above say why."; }
fi

# ---- OneClickarr ----
step "Installing OneClickarr. This takes 5 to 10 minutes the first time"
# Handed over directly: a folder that is shared with the Mac can show the file of before for a while
{ inside sudo sh -c 'cat > /opt/oneclickarr-unpack.sh' < "$BASE/unpack.sh" && inside sudo sh /opt/oneclickarr-unpack.sh < "$BASE/room/oneclickarr.tar.gz"; } || leave "Its files could not be unpacked."
inside sudo sh -c 'cd /opt/oneclickarr-app && ./install.sh --yes 2>&1; echo "ended $?"' | awk '/is running/ {quiet = 1} /^ended / {code = $2; next} !quiet && NF {print "    " $0; fflush()} END {exit code}'
[ "${PIPESTATUS[1]}" = 0 ] || leave "OneClickarr could not be installed. The lines above say why. Open this file again to go on from here."
code=$(inside sudo sh -c 'test -f /opt/oneclickarr/page/account.json || sed -n "s/^ONECLICKARR_CODE=//p" /opt/oneclickarr-app/.env' | tr -d '\r\n')

step "Making sure that it always runs"
cat > "$AGENT" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>oneclickarr.keeper</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$BASE/keeper.sh</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>AbandonProcessGroup</key><true/>
</dict></plist>
END
launchctl bootout "gui/$(id -u)" "$AGENT" 2>/dev/null; sleep 1
launchctl bootstrap "gui/$(id -u)" "$AGENT" || say "  The Mac did not take it in. Sign out and in again, then it starts."
if [ -d "$HOME/Desktop" ]; then printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>URL</key><string>http://localhost:8484/</string></dict></plist>\n' > "$HOME/Desktop/OneClickarr.webloc"; fi
say ""; printf '  \033[32mOneClickarr is running.\033[0m\n'; say ""
say "  On this Mac:        http://localhost:8484"
[ ! -s "$BASE/room/address" ] || say "  On other devices:   http://$(cat "$BASE/room/address"):8484"
[ -z "$code" ] || say "  Setup code:         $code"
say ""
say "  It runs while you are signed in, and starts by itself when you sign in. The Mac stays awake for it while it is plugged in."
say "  If the Mac asks whether limactl may use a drive or take connections, choose Allow."
say "  To take it away:  bash ~/.oneclickarr/OneClickarr.command --remove"
say ""
open http://localhost:8484/ 2>/dev/null
exit 0
