"""What really works on this computer. Nothing here goes by the name of the system: each ability is tried for a moment, in a container
that is thrown away and has no network. Three answers: it works, it does not (with the reason), or it could not be found out.
A "no" is only said after two tries that agree."""
import contextlib
import ctypes
import errno
import fcntl
import glob
import hashlib
import json
import logging
import os
import re
import socket
import struct
import sys
import threading
import time

from . import engine, outside
from .drives import HOST, No
from .patches import belongs

log = logging.getLogger("helper")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
NEEDS = {"scrutiny": "drives", "tailscale": "tunnel", "vpn": "tunnel", "adguard": "names", "unbound": "names"}  # apps that are of no use without it
WORDS = {
    "drives": ("Health of the drives", "Reads what each drive says about itself."),
    "chip": ("Graphics chip", "Converts one second of video on it."),
    "tunnel": ("VPN and Tailscale", "Makes a private line and takes it away again."),
    "nfs": ("Folders of a NAS, by NFS", "Asks Linux to open one."),
    "smb": ("Folders of a NAS or PC, by SMB", "Asks Linux to open one."),
    "home": ("Apps that look around in your home", "Such as Home Assistant finding your lights."),
    "names": ("Blocking ads in the whole home", "Looks whether other devices can ask this computer for names."),
    "power": ("Restarting and shutting down", "Looks whether this page may do that."),
}


# ---- The tries themselves. These run in the container that is thrown away ----
def _sg(fd, command, size):
    """One question to a SATA or SAS drive. Only questions that read."""
    data, sense, cmd = ctypes.create_string_buffer(size), ctypes.create_string_buffer(64), ctypes.create_string_buffer(bytes(command), len(command))
    ask = bytearray(struct.pack("@iiBBHIPPPIIiPBBBBHHiII", ord("S"), -3, len(command), 64, 0, size, ctypes.addressof(data), ctypes.addressof(cmd), ctypes.addressof(sense), 8000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    fcntl.ioctl(fd, 0x2285, ask)
    status, _, _, _, host, driver = struct.unpack("@BBBBHH", ask[64:72])
    return data.raw if status == 0 and host == 0 and driver & 0x0F == 0 else None


def sata(fd):
    """(works, why not)"""
    ata = lambda command, feature=0, mid=0, high=0: _sg(fd, [0x85, 4 << 1, 0x0E, 0, feature, 0, 1, 0, 0, 0, mid, 0, high, 0, command, 0], 512)  # noqa: E731
    about = ata(0xEC)
    if about and any(about):
        can, on = struct.unpack_from("<H", about, 164)[0] & 1, struct.unpack_from("<H", about, 170)[0] & 1
        if not can:
            return False, "This drive keeps no notes about its health."
        if not on:
            return False, "The health notes of this drive are switched off."
        got = ata(0xB0, 0xD0, 0x4F, 0xC2)
        return (True, "") if got and any(got) and sum(got) % 256 == 0 else (None, "The drive did not answer.")
    page = _sg(fd, [0x4D, 0, 0x40 | 0x2F, 0, 0, 0, 0, 0, 252, 0], 252)  # the way of server drives
    if page and page[0] & 0x3F == 0x2F:
        return True, ""
    return False, "This drive, or the box it is in, does not pass on its health."


def nvme(fd):
    page = ctypes.create_string_buffer(512)
    fcntl.ioctl(fd, 0xC0484E41, bytearray(struct.pack("<BBHIIIQQIIIIIIIIII", 2, 0, 0, 0xFFFFFFFF, 0, 0, 0, ctypes.addressof(page), 0, 512, 127 << 16 | 2, 0, 0, 0, 0, 0, 8000, 0)))
    warm = struct.unpack_from("<H", page.raw, 1)[0]
    return (True, "") if 200 < warm < 400 or any(page.raw) else (None, "The drive did not answer.")


def try_drives():
    each = []
    for name in sorted(n for n in os.listdir("/sys/block") if re.fullmatch(r"sd[a-z]+|nvme\d+n\d+", n)):
        with contextlib.suppress(OSError):
            with open(f"/sys/block/{name}/size", encoding="ascii") as f:
                if int(f.read()) == 0:  # a card reader without a card
                    continue
        with contextlib.suppress(OSError):
            with open(f"/sys/block/{name}/device/type", encoding="ascii") as f:
                if f.read().strip() != "0":
                    continue
        try:
            fd = os.open(f"/dev/{name}", os.O_RDONLY | os.O_NONBLOCK)
            try:
                works, why = nvme(fd) if name.startswith("nvme") else sata(fd)
            finally:
                os.close(fd)
        except OSError as e:
            works, why = (False, "This drive does not pass on its health.") if e.errno in (errno.ENOTTY, errno.EOPNOTSUPP, errno.EINVAL) else (None, f"The drive could not be asked ({e.strerror}).")
        each.append([name, works, why])
    if not each:
        return {"ok": False, "why": "There is no drive here that tells about its health. That is normal on a virtual computer, and when the drives belong to a RAID card."}
    good, open_ = [n for n, w, _ in each if w], [n for n, w, _ in each if w is None]
    if good:
        return {"ok": True, "why": "", "each": each}
    return {"ok": None if open_ else False, "why": next(w for n, k, w in each if k is None) if open_ else each[0][2], "each": each}


def try_tunnel():
    try:
        fd = os.open("/dev/net/tun", os.O_RDWR)
    except OSError as e:
        return {"ok": None if e.errno in (errno.EPERM, errno.EACCES) else False, "why": "This system lets no container make a private line." if e.errno not in (errno.EPERM, errno.EACCES) else "The try was not allowed."}
    try:
        fcntl.ioctl(fd, 0x400454CA, struct.pack("16sH22x", b"ocrtry", 0x1001))
        return {"ok": True, "why": ""}
    except OSError as e:
        return {"ok": None if e.errno in (errno.EPERM, errno.EBUSY) else False, "why": f"Making a private line did not work ({e.strerror})."}
    finally:
        os.close(fd)


def try_mount(kind):
    """Nobody answers at this address. So "no answer" means that Linux knows the way, and only "unknown" means that it does not."""
    libc, at = ctypes.CDLL(None, use_errno=True), f"/tmp/try-{kind}"
    os.makedirs(at, exist_ok=True)
    source, more = (b"127.0.0.1:/x", b"vers=4.2,addr=127.0.0.1,clientaddr=127.0.0.1,proto=tcp,port=1,soft,timeo=10,retrans=1,retry=0") if kind == "nfs" else (b"//127.0.0.1/x", b"ip=127.0.0.1,port=1,username=x,password=x,vers=3.0")
    if libc.mount(source, at.encode(), b"nfs4" if kind == "nfs" else b"cifs", ctypes.c_ulong(1), more) == 0:
        libc.umount2(at.encode(), 2)
        return {"ok": True, "why": ""}
    e = ctypes.get_errno()
    if e == errno.ENODEV:
        return {"ok": False, "why": f"This Linux came without the part for {'NFS' if kind == 'nfs' else 'SMB'}."}
    if e in (errno.EPERM, errno.EACCES):
        return {"ok": None, "why": "The try was not allowed."}
    return {"ok": True, "why": ""}


TRIES = {"drives": try_drives, "tunnel": try_tunnel, "nfs": lambda: try_mount("nfs"), "smb": lambda: try_mount("cifs")}


def main(names):
    for name in names:
        try:
            got = TRIES[name]()
        except Exception as e:  # whatever goes wrong here says nothing about the computer
            got = {"ok": None, "why": f"The try itself went wrong ({type(e).__name__})."}
        print(json.dumps({name: got}), flush=True)


# ---- The part of the helper ----
class Able:
    def begin_able(self):
        self.able_busy, self.able_at = threading.Lock(), time.time() + 20

    def able_mark(self):
        """Changes when there is a reason to try again: another kernel, Docker or OneClickarr, a drive, a graphics chip or a USB device"""
        seen = [os.uname().release, engine.known_id(IMAGE) or ""]
        with contextlib.suppress(engine.EngineError):
            seen.append(engine.call("GET", "/version")["Version"])
        for at in ("/sys/block/sd*", "/sys/block/nvme*", "/dev/dri/*", "/etc/os-release"):
            seen += sorted(glob.glob(HOST + at))
        seen.append(self.state["settings"].get("host", ""))
        return hashlib.sha256("\n".join(seen).encode()).hexdigest()[:16]

    def try_round(self, names):
        """One round. What did not answer in time is not known."""
        worked, text = engine.command(["run", "--rm", "--privileged", "--network", "none", "--label", "com.centurylinklabs.watchtower.enable=false", IMAGE, "python3", "-m", "oneclickarr.able", *names], timeout=60)
        out = {}
        for x in re.findall(r"^\{.*\}$", text, re.M):
            with contextlib.suppress(ValueError):
                out.update(json.loads(x))
        if not worked:
            log.info("Looking what works here: %s", text[-200:])
        return {n: out.get(n) or {"ok": None, "why": "The try did not finish."} for n in names}

    def find_abilities(self):
        out = self.try_round(list(TRIES))
        out["home"], out["power"], out["names"], chip = self.try_home(), self.try_power(), self.try_names(), self.try_chip()
        no = [n for n, x in out.items() if x["ok"] is False]
        if no:
            time.sleep(4)
            again = self.try_round([n for n in no if n in TRIES]) if any(n in TRIES for n in no) else {}
            if "home" in no:
                again["home"] = self.try_home()
            if "power" in no:
                again["power"] = self.try_power()
            if "names" in no:
                again["names"] = self.try_names()
            for n in no:
                if again[n]["ok"] is not False:
                    out[n] = again[n] if again[n]["ok"] else {"ok": None, "why": "Two tries gave two answers."}
        return {**out, "chip": chip}

    def try_home(self):
        """Is the network of Docker the one of this computer? In a virtual machine, as on Windows and a Mac, it is another one."""
        host = self.state["settings"].get("host", "")
        try:
            mine = {r[4][0] for r in socket.getaddrinfo(host, None, socket.AF_INET)}
        except OSError:
            return {"ok": None, "why": "The address of this server is not known. Look at it in Settings, General."}
        worked, text = engine.command(["run", "--rm", "--network", "host", IMAGE, "python3", "-c", "import socket,fcntl,struct\ns=socket.socket()\nfor _,n in socket.if_nameindex():\n try: print(socket.inet_ntoa(fcntl.ioctl(s,0x8915,struct.pack('256s',n.encode()[:15]))[20:24]))\n except OSError: pass"], timeout=30)
        here = set(re.findall(r"^\d+\.\d+\.\d+\.\d+$", text, re.M)) - {"127.0.0.1"} if worked else set()
        if not here:
            return {"ok": None, "why": "The try did not finish."}
        if mine & here:
            return {"ok": True, "why": ""}
        return {"ok": False, "why": "Docker has a network of its own here, as in Docker Desktop. Apps open as usual, but they can't find devices in your home by themselves."} if "desktop" in self.docker_name() else {"ok": None, "why": f"{host} is not an address of this computer itself. Behind another router that is normal."}

    def try_names(self):
        """Windows hands on what a web page needs (TCP), and not the short questions for names (UDP). It does when both have the same address."""
        if outside.kind() != "windows":
            return {"ok": True, "why": ""}
        at = outside.home_address()
        if not at:
            return {"ok": None, "why": "Windows did not say its address yet."}
        return {"ok": True, "why": ""} if at in self.own_addresses() else {"ok": False, "why": "Windows does not let other devices ask OneClickarr for names. For this, put OneClickarr on a computer with Linux or on a Raspberry Pi."}

    @staticmethod
    def docker_name():
        with contextlib.suppress(engine.EngineError):
            return (engine.call("GET", "/info").get("OperatingSystem") or "").lower()
        return ""

    def try_power(self):
        if outside.kind():
            return {"ok": False, "why": f"Restart {'Windows' if outside.kind() == 'windows' else 'the Mac'} itself. OneClickarr starts again when you sign in."}
        worked, text = self.on_host("[ -d /run/systemd/system ] && command -v systemctl >/dev/null && echo can || echo not", 30)
        if belongs():
            return {"ok": False, "why": f"This is a NAS. Restart it and shut it down on the page of {belongs()}, so that its drives are looked after."}
        if worked and "can" in text.split():
            return {"ok": True, "why": ""}
        if "desktop" in self.docker_name():
            return {"ok": False, "why": "Docker runs in a virtual machine here, so this page can't restart the computer itself."}
        return {"ok": False, "why": "This system is started in another way than most, so do it on the computer itself."} if worked and "not" in text.split() else {"ok": None, "why": "The try did not finish."}

    def try_chip(self):
        """With the video converter of a player that is here. So it is known from the first player on."""
        if not self.graphics():
            return {"ok": False, "why": "There is no Intel or AMD graphics chip that apps can use. Converting video is done by the processor, which works too."}
        way = next(((i, p) for a, p in (("jellyfin", "/usr/lib/jellyfin-ffmpeg/ffmpeg"), ("tdarr", "ffmpeg")) for i in self.images(a).values() if a in self.state["apps"] and engine.image_id(i)), None)
        if not way:
            return {"ok": None, "why": "This is tried as soon as Jellyfin is installed."}
        ports = sorted(os.path.basename(p) for p in glob.glob(f"{HOST}/dev/dri/renderD*"))
        why = ""
        for at in ports[:3]:
            worked, why = engine.command(["run", "--rm", "--network", "none", "--device", f"/dev/dri/{at}", "--entrypoint", way[1], way[0], "-hide_banner", "-loglevel", "error", "-vaapi_device", f"/dev/dri/{at}", "-f", "lavfi", "-i", "testsrc2=duration=1:size=1280x720:rate=30", "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-f", "null", "-"], timeout=60)
            if worked:
                return {"ok": True, "why": "", "at": f"/dev/dri/{at}"}
        log.info("Graphics chip: %s", why[-300:])
        if not why.strip() or "timed out" in why:
            return {"ok": None, "why": "The try did not finish."}
        return {"ok": False, "why": "The chip is there, but it could not convert a second of video. Converting is done by the processor, which works too."}

    def look_what_works(self):
        """From time to time: is there a reason to try again?"""
        now = time.time()
        if now < self.able_at or not self.state["settings"]:
            return
        self.able_at = now + 600
        have, mark = self.state.get("able", {}), self.able_mark()
        open_ = any(x["ok"] is None for x in have.get("got", {}).values())
        if have.get("mark") != mark or now - have.get("at", 0) > (86400 if open_ else 30 * 86400):
            with self.able_busy:
                self.keep_abilities(mark)

    def keep_abilities(self, mark=None):
        got = self.find_abilities()
        with self.lock:
            self.state["able"] = {"mark": mark or self.able_mark(), "at": int(time.time()), "got": got}
            self.save()
        log.info("What works here: %s", ", ".join(f"{n} {'yes' if x['ok'] else 'not known' if x['ok'] is None else 'no'}" for n, x in got.items()))

    def able(self, what):
        """True, False or None. Only a clear False may keep something from the person."""
        return (self.state.get("able", {}).get("got", {}).get(what) or {}).get("ok")

    def able_view(self):
        have = self.state.get("able", {})
        return {"at": have.get("at"), "needs": NEEDS, "list": [{"id": n, "name": name, "what": what, "ok": x["ok"], "why": x["why"], "each": x.get("each")} for n, (name, what) in WORDS.items() if (x := have.get("got", {}).get(n))]}

    def op_able(self, ask_):
        """Check again, asked for on the page"""
        if self.able_busy.locked():
            raise No("It is looking already.")
        with self.able_busy:
            self.keep_abilities()
        return {}


if __name__ == "__main__":
    main([n for n in sys.argv[1:] if n in TRIES])
