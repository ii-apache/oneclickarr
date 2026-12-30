"""OneClickarr on Windows and on a Mac. It lives in a small Linux of its own there, which sees neither the network at home nor the disks.
A script on the other side writes down what only Windows or the Mac knows, see windows/keeper.ps1 and mac/keeper.sh: the address
of the computer, which drives there are, and how they are doing. This is the part that reads it.

An app must never write into the folder of a drive that is gone, so its apps wait for it, as they do for a USB disk, see boxes.py.
"""
import glob
import json
import logging
import os
import re
import time
import types

from . import engine
from .drives import HOST, _read

log = logging.getLogger("helper")
ROOMS = {"windows": f"{HOST}/run/oneclickarr-windows", "mac": f"{HOST}/opt/oneclickarr-mac"}
NAMES = {"windows": "Windows", "mac": "The Mac"}
WHERE = {"windows": re.compile(r"/mnt/([a-z])(?:/|$)"), "mac": re.compile(r"/Volumes/([^/]+)(?:/|$)")}
KINDS = {"9p", "drvfs", "virtiofs", "fuse.sshfs"}


def kind():
    """"windows", "mac" or None"""
    if os.path.isdir(ROOMS["mac"]):
        return "mac"
    return "windows" if "microsoft" in _read(f"{HOST}/proc/sys/kernel/osrelease").lower() and (os.path.isdir(ROOMS["windows"]) or os.path.exists(f"{HOST}/opt/oneclickarr-app/windows/anchor.sh")) else None


def told(file, of=None):
    of = of or kind()
    return _read(f"{ROOMS[of]}/{file}").replace("\r", "") if of else ""


def home_address():
    """The address of the computer at home. Linux itself only sees a network between it and the computer around it."""
    at = told("address")
    return at if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", at) else None


def statvfs(path):
    """How much room there is. The disk of the small Linux grows with what is in it, and says it has room when the computer around it has none left."""
    at, of = os.statvfs(path), kind()
    if of:
        try:
            if of == "mac":
                free, size = (int(x) * 1024 for x in told("own", of).split()[:2])
            else:
                around = os.statvfs(f"{HOST}/mnt/c")
                free, size = around.f_bavail * around.f_frsize, around.f_blocks * around.f_frsize
            inner = os.stat(path).st_dev == os.stat(HOST + "/etc").st_dev
            if inner and size > 20e9 and free < at.f_bavail * at.f_frsize:
                return types.SimpleNamespace(f_bavail=free // 4096, f_blocks=size // 4096, f_frsize=4096)
        except (OSError, ValueError):
            pass
    return at


def places(of=None):
    """The drives that are there: {"d": {"name", "free", "size"}}. A line is "D 3 Movies" on Windows, and "free size name" in kilobytes on a Mac."""
    of = of or kind()
    if of == "windows":
        return {m[1].lower(): {"path": f"/mnt/{m[1].lower()}", "name": f"Drive {m[1].upper()}" + (f", {m[2].strip()}" if m[2].strip() else "")} for m in re.finditer(r"^([A-Za-z]) \d ?(.*)$", told("drives", of), re.M)}
    return {m[3]: {"path": f"/Volumes/{m[3]}", "name": m[3], "free": int(m[1]) * 1024, "size": int(m[2]) * 1024} for m in re.finditer(r"^(\d+) (\d+) ([^/\n]+)$", told("drives", of), re.M)}


def there(of=None):
    """Which of them Linux has open"""
    of = of or kind()
    if of == "windows":
        return {m[1] for m in re.finditer(r"^\S+ /mnt/([a-z]) (\S+) ", _read(f"{HOST}/proc/1/mounts"), re.M) if m[2] in KINDS}
    return {x for x in places(of) if os.path.isdir(f"{HOST}/Volumes/{x}")}


def health(text):
    """What Windows or the Mac says about its disks, in the words of drives.raid(). Only what is kept twice, and disks that fail."""
    try:
        rows = [r for r in json.loads(text) if isinstance(r, dict)]
    except (ValueError, TypeError):
        return []
    out = []
    for r in rows:
        name, sort, state, how = (str(r.get(k) or "") for k in ("name", "kind", "health", "how"))
        bad = state in ("Warning", "Unhealthy")
        busy = "Rebuilding" if re.search(r"InService|Regenerating|Rebuild", how) else None
        base = {"disks": 0, "working": 0, "bad": bad, "busy": None, "percent": None}
        if sort == "disk" and bad:
            out.append({**base, "name": name or "A disk", "kind": "Disk"})
        elif sort == "volume" and state == "Unhealthy":
            out.append({**base, "name": f"Drive {name}", "kind": "Drive"})
        elif sort not in ("disk", "volume"):
            out.append({**base, "name": name or "Storage space", "kind": str(r.get("words") or f"Storage Spaces, {sort.lower() or 'one big place'}"), "bad": bad and not busy, "safe": sort not in ("Simple", "Stripe", "Concat"), "busy": busy})
    return out


def disks():
    return health(told("health.json")) if kind() else []


class Outside:
    def begin_outside(self):
        self.outside, self.place_gone = kind(), {}
        if self.lacks_letters():
            self.aside("letters", self.add_letters)

    def lacks_letters(self):
        """The small Linux on a Mac comes without the letters (UTF-8) that a folder of a NAS needs. They belong to its kernel, so they are needed again after that was updated."""
        return self.outside == "mac" and ("letters" in self.asking or not glob.glob(f"{HOST}/lib/modules/{os.uname().release}/kernel/fs/nls/nls_utf8.ko*"))

    def add_letters(self):
        worked, text = self.on_host("export DEBIAN_FRONTEND=noninteractive; wait='-o DPkg::Lock::Timeout=300'; apt-get -q $wait update; apt-get install -y -q $wait --no-install-recommends linux-modules-extra-$(uname -r) && depmod && modprobe nls_utf8", 900)
        log.info("The letters for folders of a NAS: %s", "added" if worked else text[-200:])
        return worked

    def place_in(self, path):
        got = WHERE[self.outside].match(str(path)) if self.outside else None
        return got and got[1]

    def watch_places(self):
        """A drive of Windows or the Mac can be unplugged. Every few seconds, and only there."""
        if not self.outside or not self.state["settings"] or self.state.get("look_only") or not told("drives") or self.active():
            return
        here, away, s = there(self.outside), self.state.setdefault("away", {}), self.state["settings"]
        of = {a: {x for p in self.paths_of(a) if (x := self.place_in(p))} for a in self.state["apps"] if not self.brought(a)}
        used = {x for p in (s["data"], *s.get("places", {}).values()) if (x := self.place_in(p))}.union(*of.values())
        for x in used - here - set(away):
            if time.time() - self.place_gone.setdefault(x, time.time()) >= 8:
                apps = [a for a, xs in of.items() if x in xs and not self.state["apps"][a].get("off")]
                log.warning("The drive %s is gone. Waiting: %s", x, ", ".join(apps) or "no app uses it")
                with self.lock:
                    away[x] = apps
                    for a in apps:
                        self.state["apps"][a]["off"] = True
                    self.save()
                cids = [c["Id"] for (a, _), c in engine.mine().items() if a in apps and c["State"] in ("running", "restarting")]
                if cids:
                    engine.command(["stop", *cids], timeout=240)
                self.changed()
        for x in here:
            self.place_gone.pop(x, None)
            if x in away:
                with self.lock:
                    waits = [a for a in away.pop(x) if a in self.state["apps"]]
                    for a in waits:
                        self.state["apps"][a].pop("off", None)
                    self.save()
                self.start_files()
                self.queue(f"{self.place_name(x)} is back", lambda job, waits=waits: (self.step(job, "Starting the apps that waited for it"), self.up(waits)) if waits else None, waits, quiet=not waits)
                self.changed()

    def place_name(self, x):
        return f"Drive {x.upper()}" if self.outside == "windows" else x

    def place_trouble(self):
        out = {}
        for x, waits in self.state.get("away", {}).items():
            names = [self.apps[a]["name"] for a in waits if a in self.apps]
            out[("place", x)] = (True, "drive", f"{self.place_name(x)} is not connected", ("These apps wait for it: " + ", ".join(names[:6]) + ". " if names else "") + "Check its cable and its power. Everything goes on by itself when it is back.", f"{self.place_name(x)} is back")
        return out
