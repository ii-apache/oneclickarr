"""A UPS: a battery that keeps the server on when the power goes out.

The free program NUT talks to it. It comes from Ubuntu's own packages and runs in a container of its own that sees
nothing but the USB devices. A UPS that hangs on a NAS or another computer with NUT works too.
"""
import contextlib
import glob
import logging
import os
import re
import socket
import sys
import threading
import time

from . import engine
from .drives import No

log = logging.getLogger("helper")
IMAGE = "oneclickarr-ups:local"
BASE = "ubuntu:26.04"
WORKER = "oneclickarr-ups"
DOOR = "/files/ups.sock"
# Cheaper ones speak an older language over USB, and don't say themselves that they are a UPS
OLDER = {"0665:5161", "06da:0003", "06da:0002", "05b8:0000", "0001:0000", "ffff:0000", "0f03:0001", "14f0:00c9", "0483:0035"}
START = """mkdir -p /run/nut /etc/nut
printf 'maxretry = 3\\nretrydelay = 5\\npollinterval = 5\\n[ups]\\n  driver = %s\\n  port = %s\\n  user = root\\n' "$DRIVER" "$PORT" > /etc/nut/ups.conf
echo 'LISTEN 0.0.0.0 3493' > /etc/nut/upsd.conf; echo > /etc/nut/upsd.users; echo 'MODE=netserver' > /etc/nut/nut.conf
upsd -F -u root &
while true; do /usr/libexec/nut/"$DRIVER" -a ups -F -u root; sleep 10; done"""


def talk(link, *questions):
    """Asks a NUT server and gives back its lines. LIST answers end with END."""
    out = []
    with link:
        link.settimeout(6)
        lines = link.makefile("rw", encoding="utf-8", errors="replace", newline="\n")
        for q in questions:
            lines.write(q + "\n")
            lines.flush()
            got = []
            while True:
                line = lines.readline()
                if not line:
                    raise OSError("closed")
                line = line.rstrip("\r\n")
                if line.startswith("ERR"):
                    raise ValueError(line[4:])
                if line.startswith("BEGIN "):
                    continue
                if line.startswith("END ") or not q.startswith("LIST"):
                    break
                got.append(line)
            out.append(got)
    return out


def connect(ups):
    if ups["kind"] == "net":
        return socket.create_connection((ups["host"], ups.get("port", 3493)), 5)
    if ups["kind"] == "usb":
        return socket.create_connection((WORKER, 3493), 5)
    link = socket.socket(socket.AF_UNIX)
    link.settimeout(5)
    link.connect(DOOR)
    return link


def apc(link):
    """What apcupsd says, in the words of NUT."""
    raw = {}
    with link:
        link.settimeout(6)
        link.sendall(b"\0\x06status")
        with link.makefile("rb") as lines:
            while size := int.from_bytes(lines.read(2), "big"):
                key, _, value = lines.read(size).decode(errors="replace").partition(":")
                raw[key.strip()] = value.strip()
    if not raw.get("STATUS"):
        raise OSError("closed")
    words = {"ONLINE": "OL", "ONBATT": "OB", "LOWBATT": "LB", "REPLACEBATT": "RB", "OVERLOAD": "OVER"}
    out = {"ups.status": "" if "COMMLOST" in raw["STATUS"] else " ".join(words[w] for w in raw["STATUS"].split() if w in words), "ups.model": raw.get("MODEL", "")}
    for ours, theirs, times in (("battery.charge", "BCHARGE", 1), ("battery.runtime", "TIMELEFT", 60), ("ups.load", "LOADPCT", 1), ("input.voltage", "LINEV", 1), ("ups.realpower.nominal", "NOMPOWER", 1)):
        with contextlib.suppress(KeyError, ValueError, IndexError):
            out[ours] = str(float(raw[theirs].split()[0]) * times)
    return out


def read(ups):
    """What the UPS says now, in the words of the page."""
    if ups.get("by") == "apcupsd":
        return picture(apc(connect(ups)))
    name = ups.get("ups")
    if not name:
        found = talk(connect(ups), "LIST UPS")[0]
        if not found:
            raise ValueError("DRIVER-NOT-CONNECTED")
        name = found[0].split()[1]
    raw = {}
    for line in talk(connect(ups), f"LIST VAR {name}")[0]:
        got = re.fullmatch(r'VAR \S+ (\S+) "(.*)"', line)
        if got:
            raw[got[1]] = got[2].replace('\\"', '"').strip()
    return picture(raw)


def number(raw, key):
    with contextlib.suppress(KeyError, ValueError):
        return float(raw[key])
    return None


def picture(raw):
    word = raw.get("ups.status", "").split()
    if not word:
        raise ValueError("DATA-STALE")
    out = {"battery": "OB" in word, "low": "LB" in word, "last": "FSD" in word, "replace": "RB" in word or "replace" in raw.get("ups.alarm", "").lower(), "charging": "CHRG" in word, "overload": "OVER" in word}
    charge, left, load, volts, power, most = (number(raw, k) for k in ("battery.charge", "battery.runtime", "ups.load", "input.voltage", "ups.realpower", "ups.realpower.nominal"))
    if charge is not None:
        out["charge"] = max(0, min(100, round(charge)))
    if left is not None and left > 0:
        out["left"] = int(left)
    if load is not None:
        out["load"] = round(load)
        power = power if power is not None else most and most * load / 100
    if power:
        out["watts"] = round(power)
    if volts:
        out["volts"] = round(volts)
    maker, model = raw.get("ups.mfr") or raw.get("device.mfr") or "", raw.get("ups.model") or raw.get("device.model") or ""
    model = re.sub(r"\s*FW:.*", "", model)
    out["model"] = (model if maker.split(" ")[0].lower() in model.lower() else f"{maker} {model}").strip()[:60] or "UPS"
    return out


def plugged_in():
    """UPSes on a USB port of this computer."""
    out = []
    for at in sorted(glob.glob("/sys/bus/hid/devices/*")):
        with contextlib.suppress(OSError, ValueError, IndexError):
            with open(f"{at}/report_descriptor", "rb") as f:
                power = b"\x05\x84\x09\x04" in f.read(4096)  # "power device: UPS", by the rules for USB devices
            with open(f"{at}/uevent", encoding="utf-8", errors="replace") as f:
                about = dict(x.strip().split("=", 1) for x in f if "=" in x)
            _, vendor, product = about["HID_ID"].split(":")
            number_ = f"{vendor[-4:]}:{product[-4:]}".lower()
            if power or number_ in OLDER:
                name = " ".join(re.sub(r"\s*FW:.*", "", about.get("HID_NAME", "")).split())[:60]
                out.append({"id": number_, "name": name or "UPS", "driver": "usbhid-ups" if power else "nutdrv_qx"})
    return out


class Power:
    """The part of the helper that looks after the UPS."""

    def begin_power(self):
        self.ups_fresh, self.ups, self.ups_seen, self.ups_misses, self.out_since, self.told_out, self.turning_off = False, {}, [], 0, None, False, None

    def ups_view(self):
        """For the page: the UPS in use, and one that is plugged in but not used yet."""
        mine = self.state.get("ups")
        return {"mine": mine and {**{k: mine.get(k) for k in ("kind", "host", "percent", "minutes", "after", "off", "theirs", "by")}, **self.ups, "since": self.out_since, "turning_off": self.turning_off}, "watched": None if mine else self.ups_theirs and self.ups_theirs["by"], "seen": [] if mine or self.state.get("no_ups") or self.ups_theirs else [{"id": u["id"], "name": u["name"]} for u in self.ups_seen]}

    def op_ups(self, ask_):
        what = ask_.get("what")
        if what == "find":
            self.ups_seen = plugged_in()
            self.ups_theirs = self.ups_watcher()
            return {"usb": [] if self.ups_theirs else self.ups_seen, "here": bool(self.their_ups()) or 3493 in self.ports_taken(), "by": self.ups_theirs and self.ups_theirs["by"]}
        if what == "hide":
            with self.lock:
                self.state["no_ups"] = True
                self.save()
            return {}
        if what == "add":
            return self.add_ups(ask_)
        mine = self.state.get("ups")
        if not mine:
            raise No("There is no UPS connected.")
        if what == "forget":
            self.forget_ups(True)
            return {}
        if what == "change":
            new = {}
            for key, most in (("percent", 90), ("minutes", 60), ("after", 600)):
                value = ask_.get(key)
                if not isinstance(value, int) or not 0 <= value <= most:
                    raise No(f"Pick a number from 0 to {most}.")
                new[key] = value
            with self.lock:
                mine.update(new, off=ask_.get("off") is not False and not mine.get("theirs"))
                self.save()
            return {}
        raise No("Unknown request.")

    def add_ups(self, ask_):
        kind, base = ask_.get("kind"), {"percent": 30, "minutes": 5, "after": 0, "off": True}
        if kind == "net":
            host = str(ask_.get("host") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", host):
                raise No("The address can only have letters, numbers, dots and dashes.")
            ups = {"kind": "net", "host": host, **base}
        elif kind == "here" and self.their_ups():
            with self.lock:
                self.state.pop("no_ups", None)
                self.state.setdefault("care", {})["own_ups"] = {"on": True}
            self.use_their_ups()
            if not self.state.get("ups"):
                raise No("The program that watches the UPS on this computer does not answer. Does it work there?")
            return {"model": self.ups["model"]}
        elif kind == "here":
            ups = {"kind": "here", **base}
        elif kind == "usb":
            one = next((u for u in plugged_in() if u["id"] == ask_.get("id")), None)
            if not one:
                raise No("This UPS is not plugged in any more. Check its USB cable.")
            ups = {"kind": "usb", "id": one["id"], "name": one["name"], "driver": one["driver"], **base}
        else:
            raise No("Unknown kind of UPS.")
        there = self.ups_watcher()
        if there and kind == "usb":
            raise No(f"{there['by']} watches this UPS already. Two programs on one cable would cut both off, so nothing was changed.")
        if there and there["ends"]:  # it shuts this computer down by its own rules
            ups.update(off=False, by=there["by"])
        if kind == "net":
            self.first_words(ups, 1)
            self.use(ups)
            return {"model": self.ups["model"]}

        def work(job):
            self.step(job, "Getting the program that talks to the UPS")
            self.raise_ups(ups)
            self.step(job, "Waiting for the UPS to answer")
            try:
                self.first_words(ups, 12)
            except No:
                engine.command(["rm", "-f", WORKER], timeout=60)
                raise
            self.use(ups)
        return {"job": self.queue("Connecting your UPS", work)}

    def use(self, ups):
        with self.lock:
            self.state["ups"] = ups
            self.state.pop("no_ups", None)
            self.save()

    def first_words(self, ups, tries):
        for n in range(tries):
            try:
                self.ups = read(ups)
                return
            except ValueError as e:
                why = "It lets nobody in from this address. In its UPS settings, allow the address of this computer." if "ACCESS" in str(e) else "It answers, but it has no UPS of its own, or the UPS does not say anything."
            except OSError:
                why = "Nothing answers there. Check the address, and whether the network UPS server is switched on in its settings." if ups["kind"] == "net" else "The UPS does not answer. Unplug its USB cable, plug it in again, and try once more. Use the cable that came with it."
            if n + 1 < tries:
                time.sleep(5)
        raise No(why)

    def forget_ups(self, for_good):
        engine.command(["rm", "-f", WORKER], timeout=60)
        with self.lock:
            self.state.pop("ups", None)
            if for_good:  # the person's own wish, so it is not found again by itself
                self.state["no_ups"] = True
            self.save()
        self.begin_power()

    def raise_ups(self, ups):
        """The container that talks to the UPS."""
        engine.command(["rm", "-f", WORKER], timeout=60)
        same = ["run", "-d", "--name", WORKER, "--restart", "unless-stopped", "--label", "oneclickarr.app=ups/ups", "--label", "com.centurylinklabs.watchtower.enable=false", "--memory", "128m"]
        if ups["kind"] == "here":  # NUT runs on this computer already, and only listens to the computer itself
            worked, text = engine.command([*same, "--network", "host", "-e", f"UPS_PORT={ups.get('port', 3493)}", "-v", "oneclickarr-files:/files", "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.ups"])
        else:
            if not engine.image_id(IMAGE):
                engine.pull(BASE, lambda _: None)
                engine.command(["rm", "-f", f"{WORKER}-new"])
                worked, text = engine.command(["run", "--name", f"{WORKER}-new", BASE, "sh", "-c", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq --no-install-recommends nut-server && rm -rf /var/lib/apt/lists/*"], timeout=900)
                if worked:
                    worked, text = engine.command(["commit", f"{WORKER}-new", IMAGE], timeout=300)
                engine.command(["rm", "-f", f"{WORKER}-new"])
                if not worked:
                    raise No(f"The program for the UPS could not be downloaded: {text[-200:]}")
            worked, text = engine.command([*same, "--network", "oneclickarr-apps", "--device-cgroup-rule", "c 189:* rmw", "-v", "/dev/bus/usb:/dev/bus/usb", "-e", f"DRIVER={ups['driver']}", "-e", f"PORT={ups.get('port', 'auto')}", IMAGE, "bash", "-c", START])
        if not worked:
            raise No(f"The program for the UPS did not start: {text[-200:]}")

    def watch_power(self):
        while True:
            try:
                if self.state.get("ups"):
                    self.look_at_ups(time.time())
                elif time.time() - self.watched < 30:
                    self.ups_seen = plugged_in()
                    time.sleep(10)
            except Exception:
                log.exception("Looking at the UPS failed")
            time.sleep(3 if self.out_since else 6)

    def renew_ups(self):
        """After an update of OneClickarr, the container that asks this computer's own NUT still runs from the image before it."""
        about = engine.inspect(WORKER)
        if about["Image"] != engine.image_id(os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")):
            self.raise_ups(self.state["ups"])

    def look_at_ups(self, now):
        mine = self.state["ups"]
        if mine["kind"] == "here" and not self.ups_fresh:
            self.ups_fresh = True
            with contextlib.suppress(engine.EngineError, KeyError, No):
                self.renew_ups()
        try:
            self.ups, self.ups_misses = {**read(mine), "when": int(now)}, 0
        except (OSError, ValueError):
            self.ups_misses += 1
            if self.ups_misses > 4:
                self.ups = {**self.ups, "away": True}
            if not mine["off"] and now - self.ups.get("when", now) > 600:  # nobody knows any more whether the power is out, so the other checks go on
                self.ups, self.told_out = {**self.ups, "battery": False}, False
            if self.ups_misses == 10 and mine["kind"] != "net" and WORKER not in {c["Names"][0].strip("/") for c in engine.containers() if c["State"] == "running"}:
                self.raise_ups(mine)
        ups = self.ups
        if not ups.get("battery"):
            if self.out_since:
                if self.told_out:
                    self.say_power("The power is back", f"It was out for {max(1, round((now - self.out_since) / 60))} minutes. Your server stayed on.")
                self.out_since, self.told_out, self.turning_off = None, False, None
            return
        self.out_since = self.out_since or now
        out = now - self.out_since
        why = None
        if ups.get("last") or ups.get("low"):
            why = "the battery is almost empty"
        elif mine["percent"] and ups.get("charge") is not None and ups["charge"] <= mine["percent"]:
            why = f"the battery is at {ups['charge']}%"
        elif mine["minutes"] and ups.get("left") and ups["left"] <= 60 * mine["minutes"]:
            why = f"the battery lasts only {max(1, ups['left'] // 60)} more minutes"
        elif mine["after"] and out >= 60 * mine["after"]:
            why = f"the power has been out for {mine['after']} minutes"
        elif self.ups_misses * 3 > 45:
            why = "the UPS does not answer any more"
        if out > 20 and not self.told_out:
            self.told_out = True
            self.say_power("The power is out", "Your server runs on its battery" + (f", which is at {ups['charge']}%" if "charge" in ups else "") + (f" and lasts about {max(1, ups['left'] // 60)} minutes" if "left" in ups else "") + "." + (" It shuts down by itself before the battery is empty." if mine["off"] else f" {mine['by']} on this computer shuts it down when it is time." if mine.get("theirs") else ""))
        if not why or not mine["off"]:
            self.turning_off = None
        elif not self.turning_off:  # looks twice: some report a low battery for a second right after the power goes
            self.turning_off = {"when": int(now) + 10, "why": why}
        elif now >= self.turning_off["when"]:
            self.turn_off(self.turning_off["why"])

    def say_power(self, title, text):
        log.info("%s. %s", title, text)
        threading.Thread(target=self.tell_owner, args=(title, text, "power"), daemon=True).start()  # the internet may be gone with the power

    def turn_off(self, why):
        """Shuts the whole computer down the normal way. Docker stops the apps, and starts them again after the next start."""
        log.warning("Shutting down: %s", why)
        self.turning_off["when"] = int(time.time()) + 120  # tries again if it is still on by then
        self.say_power("Shutting down", f"The power is out and {why}, so the server shuts down now. It is safe.")
        time.sleep(4)
        image, orders = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "systemctl poweroff || shutdown -h now || poweroff"
        for way in (["--entrypoint", "nsenter", image, "-t", "1", "-m", "--"], ["-v", "/:/computer", "--entrypoint", "chroot", image, "/computer"]):  # as if typed on the computer itself
            worked, text = engine.command(["run", "--rm", "--privileged", "--pid", "host", "--network", "none", *way, "sh", "-c", orders], timeout=60)
            if worked:
                break
        if not worked:
            log.error("The computer did not shut down: %s", text[-300:])


def relay():
    """Carries questions from OneClickarr's private socket to the NUT of this computer."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(DOOR)
    door = socket.socket(socket.AF_UNIX)
    door.bind(DOOR)
    os.chmod(DOOR, 0o600)
    door.listen(8)

    def carry(a, b):
        with contextlib.suppress(OSError):
            while part := a.recv(65536):
                b.sendall(part)
        with contextlib.suppress(OSError):
            b.shutdown(socket.SHUT_WR)

    def serve(a):
        with a, contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", int(os.environ.get("UPS_PORT", 3493))), 5) as b:
            back = threading.Thread(target=carry, args=(b, a), daemon=True)
            back.start()
            carry(a, b)
            back.join(10)
    while True:
        threading.Thread(target=serve, args=(door.accept()[0],), daemon=True).start()


if __name__ == "__main__":
    sys.exit(relay())
