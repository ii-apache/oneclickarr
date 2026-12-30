#!/bin/sh
# Runs inside the small Linux on a Mac: takes the newest OneClickarr from its input, and keeps its settings (.env)
set -e
rm -rf /opt/oneclickarr-app.new
mkdir -p /opt/oneclickarr-app.new
tar xz -C /opt/oneclickarr-app.new --strip-components=1
if [ -f /opt/oneclickarr-app/.env ]; then cp -p /opt/oneclickarr-app/.env /opt/oneclickarr-app.new/.env; fi
rm -rf /opt/oneclickarr-app
mv /opt/oneclickarr-app.new /opt/oneclickarr-app
