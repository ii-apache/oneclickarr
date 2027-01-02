"""The helper: the only part that may talk to Docker.

The web page has no access to Docker. It sends one of the requests in OPS over a private socket, and the helper
only ever builds containers from the catalog. A name, port, folder or option that does not fit is refused.
"""
import contextlib
import glob
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import shlex
import socketserver
import tarfile
import threading
import time
import traceback

from . import boxes, brings, catalog, connect, drives, engine, feeds, mail, others, outside, plugins, pulse, safe, vpn, widgets
from .backup import Backup
from .bell import Bell
from .bosses import Bosses
from .boxes import Boxes
from .dns import Dns
from .outside import Outside
from .wipe import Wipe
from .bring import LOGIN, Bring, can
from .aftercare import Aftercare
from .already import Already
from .anime import Anime
from .calm import Calm
from .care import Care
from .drives import No
from .family import Family
from .far import Far
from .fast import Fast
from .keep import Keep
from .live import Live
from .able import Able
from .line import Again, Line
from .look import Look
from .seal import Seal
from .enter import Enter
from .same import Same
from .shelves import Shelves
from .single import Single
from .mend import Mend, Remains
from .mine import Mine
from .pick import Pick
from .repair import Repair
from .spare import Spare
from .monitor import Monitor
from .more import OFF, More, allowed
from .net import Refused, ask, ask_socket
from .hardware import Hardware
from .imports import Imports
from .intact import Intact
from .come import Come
from .fresh import Fresh
from .outsiders import Outsiders
from .ownlist import OwnList
from .patches import Patches, belongs
from .people import People
from .photos import WAITS, Missing, Photos
from .space import Space
from .storage import Storage, program
from .ups import BASE, Power

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
COMPOSE = f"{HOME}/apps/compose.yaml"
HOST = os.environ.get("HOST_ROOT", "/host")
DOOR = os.environ.get("ONECLICKARR_DOOR", "/door/helper.sock")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
USER = re.compile(r"[a-z][a-z0-9_-]{2,19}")
PASSWORD = re.compile(r"[\x21-\x7e]{12,64}")
EMAIL = re.compile(r"[^\s@]{1,60}@[^\s@]{1,80}\.[^\s@]{2,20}")
ADDRESS = re.compile(r"[A-Za-z0-9.-]{1,253}")
CLOSED = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/dev", "/proc", "/sys", "/run", "/root", "/var/lib", "/var/run", "/var/log", "/snap", "/tmp", "/lost+found")
SKIP_BACKUP = {"cache", "Cache", "metadata", "MediaCover", "logs", "log", "transcode", "transcodes", "cache-long", "Crash Reports", "models"}


def own_key(own):
    return own.get("secrets", {}).get("immich")


def tidy(path):
    path = os.path.normpath("/" + str(path).strip().lstrip("/"))
    if ":" in path or "\n" in path or len(path) > 400:
        raise No("Choose a folder without a colon in its name.")
    return path


def real(path):
    """Where a path on this computer really leads, following its links as the computer itself would."""
    done, left, hops = "/", [p for p in path.split("/") if p], 0
    while left:
        piece = left.pop(0)
        if piece == "..":
            done = os.path.dirname(done)
            continue
        step = os.path.join(done, piece)
        try:
            target = os.readlink(HOST + step)
        except OSError:
            done = step
            continue
        hops += 1
        if hops > 40:
            raise No("This folder leads in a circle.")
        if target.startswith("/"):
            done = "/"
        left = [p for p in target.split("/") if p and p != "."] + left
    return done


DISKS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs", "bcachefs", "jfs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "hfsplus", "apfs", "iso9660", "udf", "fuse.mergerfs", "fuse.shfs", "overlay", "9p", "virtiofs"}
PATIENCE = 4  # seconds for a drive to say how full it is
NETWORK = {"nfs", "nfs4", "cifs", "smb3", "fuse.sshfs", "fuse.rclone"}


def usable(path):
    """Refuses folders that belong to the system."""
    d, sub = drives.split(str(path).strip().rstrip("/"))
    if d:  # on a network drive or an extra disk
        if ".." in sub.split("/") or re.search(r'[,:"\r\n]', sub) or len(sub) > 300:
            raise No("Choose a folder without a colon, comma or quote in its name.")
        return "@" + "/".join([d, *filter(None, sub.split("/"))])
    path = tidy(path)
    for p in (path, real(path)):
        if p == "/" or any(p == c or p.startswith(c + "/") for c in CLOSED) or p in ("/home", "/var", "/opt", "/mnt", "/media", "/srv"):
            raise No(f"{path} belongs to the system. Choose or make a folder of its own, for example /srv/media.")
    if path == HOME or path.startswith(HOME + "/") or HOME.startswith(path + "/"):
        raise No("This is OneClickarr's own folder. Choose another one for your media.")
    return path


def connected():
    """Every drive, stick and network folder that this computer shows somewhere: [{path, kind, name, free, size}]"""
    found, seen = [], set()
    with open(f"{HOST}/proc/1/mounts", encoding="utf-8", errors="replace") as f:
        for line in f:
            device, path, kind = (re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), x) for x in line.split()[:3])
            if kind not in DISKS | NETWORK or device in seen and path != "/" or path.startswith(("/boot", "/var/lib/", "/snap", "/proc", "/etc", "/usr", "/mnt/wsl", HOME)) or path.startswith("/run/") and not path.startswith("/run/media/"):
                continue
            seen.add(device)
            usb = device.startswith("/dev/") and boxes.usb_of(f"{HOST}/sys/class/block/{os.path.basename(device)}")[0]
            found.append({"path": path, "kind": "network" if kind in NETWORK else "usb" if usb else "disk", "name": device if kind in NETWORK else os.path.basename(path)})

    def room(one):
        with contextlib.suppress(OSError):
            got = os.statvfs(HOST + one["path"])
            one.update(free=got.f_bavail * got.f_frsize, size=got.f_blocks * got.f_frsize)
    asked = [threading.Thread(target=room, args=(one,), daemon=True) for one in found]
    for t in asked:
        t.start()
    until = time.time() + PATIENCE  # a NAS that is off would keep everybody waiting
    for t in asked:
        t.join(max(0, until - time.time()))
    return sorted((dict(one) for one in found), key=lambda d: (d["path"] != "/", d["path"]))


class Box:
    """What the setup steps may know: addresses, logins and the folders of the apps."""

    def __init__(self, desk):
        self.desk = desk
        login = desk.state["login"]
        self.user, self.password = login["user"], login["password"]
        self.has_email = bool(login.get("email"))
        self.email = login.get("email") or f"{self.user}@example.com"
        self.host = desk.state["settings"]["host"]

    def own(self, app):
        return self.desk.state["apps"][app]

    @property
    def channel(self):
        """The topic in ntfy, see care.py. None when there is none to use."""
        return self.desk.channel()

    def mail(self, app):
        """The address an app was set up with. The one in the settings may be newer."""
        return self.own(app).get("email") or self.email

    def name(self, app):
        return self.desk.apps[app]["name"]

    def config(self, app):
        return f"{HOME}/config/{app}"

    def there(self, app):
        """What is known about an app that was here before OneClickarr, or None when OneClickarr made it."""
        return self.own(app).get("there")

    def file(self, app, path=""):
        """A file of an app, by the place it has in the config folder of one that OneClickarr made."""
        return self.desk.file_of(app, path) if self.there(app) else os.path.join(self.config(app), path)

    def login(self, app):
        """Name and password to sign in with. An app from before has the login its owner gave it."""
        if not self.there(app):
            if self.own(app).get("login"):  # changed in the app, and typed here afterwards
                return self.own(app)["login"]["user"], self.own(app)["login"]["password"]
            return self.own(app).get("user") or self.desk.apps[app].get("user") or (self.mail(app) if app in ("komga", "immich", "proxy", "speedtest") else self.user), self.password
        login = self.own(app).get("login")
        if not login:
            raise connect.Snag("OneClickarr needs its login. Type it in the settings of this app.")
        if self.own(app).get("refused"):  # not again and again: many apps close their door after a few wrong ones, or lock the account
            raise connect.Stranger(f"{self.desk.apps[app]['name']} does not accept the login that was typed here.")
        return login["user"], login["password"]

    def address(self, app, by=None):
        """Where an app answers. by: the app that is told about it. One from before is not in OneClickarr's network, so it goes through the port on this computer."""
        there, seen = self.there(app), self.there(by) if by else None
        if there and there["way"] == "none":
            raise connect.Snag(f"{self.desk.apps[app]['name']} has no page.")
        if there:
            return (app, there["inside"]) if there["way"] == "join" else (there["at"] or self.desk.gateway(), there["port"])
        if seen and seen["way"] == "door" and self.own(app).get("port"):
            return self.desk.gateway(), self.own(app)["port"]
        if self.desk.apps[app]["services"].get(app, {}).get("host_network") and self.own(app).get("port"):
            return self.desk.gateway(), self.own(app)["port"]
        return ("vpn" if self.desk.behind_vpn(app) else app), catalog.inside_port(self.desk.apps[app], self.own(app))

    def base(self, app):
        return (self.there(app) or {}).get("base", "")

    def url(self, app, by=None):
        return "{}://{}:{}{}".format("https" if (self.there(app) or {}).get("safe") or self.desk.apps[app].get("https") and not self.there(app) else "http", *self.address(app, by), self.base(app))

    def log(self, app, times=False):
        return engine.logs(engine.mine()[(app, app)]["Id"], 2000, times)

    def run(self, app, flags, program, env, timeout=60):
        """Runs a program inside an app's container."""
        return engine.command(["exec", *flags, self.desk.container(app), *program], timeout=timeout, env=env)

    def give(self, app, about, values):
        """Tells an app something about another one, through its environment, and starts it again if that is news."""
        if self.there(app):
            raise connect.Apart(f"{self.name(app)} was here before, so OneClickarr does not change how it starts.")
        known = self.own(app).setdefault("env", {})
        if known.get(about, {}) != values:
            known[about] = values
            self.desk.save()
            self.restart(app)

    def hand_over(self, path):
        """Gives a folder and everything in it to the person the apps run as."""
        uid, gid = self.desk.owner()
        for at, folders, files in os.walk(path):
            for name in [at, *(os.path.join(at, n) for n in folders + files)]:
                os.lchown(name, uid, gid)

    def again(self, app):
        """Stops an app and starts it, because it only reads its settings then."""
        engine.command(["restart", self.desk.container(app)], timeout=120)

    def restart(self, app):
        """Starts an app again after one of its secrets changed."""
        self.desk.write_compose()
        self.desk.up([app])

    def put(self, app, path, here):
        """Puts a file or folder into the container of an app that was here before, owned by whoever owns the folder it goes into."""
        into = self.desk.file_of(app, "")
        about = os.stat(into) if os.path.isdir(into) else None
        for at, folders, names in os.walk(here):
            for one in [at, *(os.path.join(at, n) for n in folders + names)]:
                if about:
                    os.chown(one, about.st_uid, about.st_gid)
        worked, text = engine.command(["cp", "-a", here, f"{self.desk.container(app)}:{path}"], timeout=120)
        if not worked:
            raise connect.Snag(f"Docker did not copy it: {text[-200:]}")

    def write(self, path, text):
        uid, gid = self.desk.owner()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        os.chown(os.path.dirname(path), uid, gid)
        os.chown(path, uid, gid)


class Desk(Aftercare, Calm, Already, Storage, Backup, Power, People, Bring, Care, Keep, Mend, Repair, Spare, More, Family, Far, Space, Live, Bell, Monitor, Patches, Hardware, Look, Outsiders, Fresh, Come, Line, Able, Seal, Single, Enter, Mine, Pick, Boxes, Wipe, Dns, OwnList, Bosses, Outside, Imports, Shelves, Fast, Anime, Same, Photos, Intact):
    def __init__(self):
        self.order, self.apps = catalog.load()
        self.lock, self.waking, self.files_lock = threading.RLock(), threading.Lock(), threading.Lock()
        self.hardware = None
        self.files_for, self.scanning, self.scans = None, threading.Lock(), set()  # see storage.py
        self.file = f"{HOME}/helper/state.json"
        os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
        for part in ("apps", "config", "backups"):
            os.makedirs(f"{HOME}/{part}", exist_ok=True)
        os.chmod(f"{HOME}/backups", 0o700)
        os.chmod(f"{HOME}/apps", 0o700)
        try:
            self.state = safe.read(self.file)
        except FileNotFoundError:
            self.state = {"settings": None, "login": None, "apps": {}}
        self.close_config()
        self.know_mine()
        self.jobs, self.wake = [], threading.Condition(self.lock)
        self.numbers, self.health, self.usage, self.samples, self.machine, self.vpn_ip = {}, {}, {}, {}, {}, None
        self.asked_open = set()
        self.tailnet, self.asked_in, self.switching, self.tries, self.others, self.rooms, self.nas, self.raid = None, 0, False, {}, {}, {}, {}, []
        self.far = None  # do the easy addresses work through Tailscale? See far.py
        self.halves, self.tried_halves = set(), set()  # containers that were being renewed when the power went, see mend.py
        self.tail_seen, self.far_seen, self.outer = 0, 0, {}  # outer: folders of apps from before
        self.begin_live()
        self.know()
        self.begin_backups()
        self.begin_power()
        self.begin_care()
        self.begin_already()
        self.begin_bell()
        self.begin_monitor()
        self.begin_patches()
        self.begin_able()
        self.begin_outside()

    # ---- State ----

    def save(self):
        with self.lock:
            safe.write(self.file, json.dumps(self.state, indent=1))
        self.changed()

    def owner(self):
        s = self.state["settings"]
        return s["uid"], s["gid"]

    @staticmethod
    def real(path):
        return real(path)

    def behind_vpn(self, app):
        return not self.brought(app) and ("vpn" in self.state["apps"] or bool(self.tunnel())) and bool(self.apps.get(app, {}).get("vpn")) and self.state["apps"].get(app, {}).get("vpn", True)

    def common(self):
        s, login = self.state["settings"], self.state["login"]
        return {"dns_at": self.dns_at(), "alone": not any(own.get("there") for own in self.state["apps"].values()), "folder": HOME, "data": s["data"], "places": s.get("places", {}), "fast": self.state.get("fast"), "timezone": s["timezone"], "uid": s["uid"], "gid": s["gid"], "host": s["host"], "listen": s.get("listen", ""),
                "graphics": self.graphics(), "selinux": engine.labelled(), "seal": self.seal_on(), "network": self.on_network(), "drives": self.drives(), "volumes": self.volumes(), "ipv4_only": "" if os.path.exists(f"{HOST}/proc/1/net/if_inet6") else "true", "login.user": login["user"], "login.password": login["password"], "login.email": login.get("email") or f"{login['user']}@example.com"}

    @staticmethod
    def dns_at():
        """The addresses to take questions for names on. Empty means all of them.

        Most Linux computers answer their own questions on port 53 of an address that only they can see (127.0.0.53). A NAS of UGREEN does it on
        ::1 too, and programs for virtual machines do it in a network of their own. That is no trouble as long as nobody asks for port 53 on every address at once.
        """
        own = Desk.own_addresses()
        return own if Desk.heard_53(("udp", "tcp", "udp6", "tcp6")) - {"", *own} else []

    @staticmethod
    def heard_53(kinds=("tcp", "tcp6")):
        """Every address on which something answers on port 53. "" stands for all of them at once."""
        out = set()
        for name in kinds:
            with contextlib.suppress(OSError, ValueError, IndexError):
                with open(f"{HOST}/proc/1/net/{name}", encoding="ascii") as f:
                    for line in list(f)[1:]:
                        at, _, port = line.split()[1].rpartition(":")
                        if port == "0035" and (name.startswith("udp") or line.split()[3] == "0A"):
                            raw = b"".join(bytes.fromhex(at[i:i + 8])[::-1] for i in range(0, len(at), 8))
                            one = ipaddress.ip_address(raw)
                            one = getattr(one, "ipv4_mapped", None) or one
                            out.add("" if one.is_unspecified else str(one))
        return out

    @staticmethod
    def who_53():
        """The program that answers on port 53, as far as its name can be told: one of those that usually do"""
        found = set()
        for at in glob.glob(f"{HOST}/proc/[0-9]*/comm"):
            with contextlib.suppress(OSError):
                with open(at, encoding="utf-8", errors="replace") as f:
                    found.add(f.read().strip())
        known = sorted(found & {"dnsmasq", "named", "unbound", "pihole-FTL", "AdGuardHome", "coredns", "connmand", "systemd-resolve", "pdns_server", "dnsdist"})
        return f"another program on this computer, probably {known[0]}" if len(known) == 1 else "another program on this computer"

    @staticmethod
    def home_addresses():
        """The addresses of this computer on the home network."""
        at = outside.home_address()
        return [at] if at else Desk.own_addresses()

    @staticmethod
    def own_addresses():
        try:
            with open(f"{HOST}/proc/1/net/route", encoding="ascii") as f:
                routes = [line.split() for line in list(f)[1:]]
            card = next(r[0] for r in routes if r[1] == "00000000")
            nets = [(int(r[1], 16), int(r[7], 16)) for r in routes if r[0] == card and r[1] != "00000000" and r[7] not in ("00000000", "FFFFFFFF")]
            with open(f"{HOST}/proc/1/net/fib_trie", encoding="ascii") as f:
                own = {m.group(1) for m in re.finditer(r"\|-- ([\d.]+)\n\s+/32 host LOCAL", f.read())}
            number = lambda ip: int.from_bytes(bytes(int(b) for b in ip.split(".")), "little")  # noqa: E731
            return sorted(ip for ip in own if any(number(ip) & mask == net for net, mask in nets))
        except (OSError, StopIteration, ValueError, IndexError):
            return []

    def keep_dns(self):
        """A computer can get another address from the router. AdGuard Home then has to listen there."""
        own = self.state["apps"].get("adguard")
        if not own or own.get("off") or self.active():
            return
        if own.get("there"):
            return
        now, c = self.dns_at(), engine.mine(engine.recent()).get(("adguard", "adguard"))
        if now and c and (own.get("at", now) != now or c["State"] in ("exited", "created")):
            log.info("AdGuard Home listens on %s now", ", ".join(now))
            self.write_compose()
            self.up(["adguard"])
        own["at"] = now

    @staticmethod
    def graphics():
        """The groups that may use the graphics chip, or nothing when there is none."""
        found = set()
        with contextlib.suppress(OSError):
            for name in os.listdir(f"{HOST}/dev/dri"):
                if name.startswith(("render", "card")):
                    found.add(os.stat(f"{HOST}/dev/dri/{name}").st_gid)
        return sorted(found - {0}) or ([0] if found else [])

    @staticmethod
    def drives():
        with contextlib.suppress(OSError):
            found = [f"/dev/{d}" for d in sorted(os.listdir(f"{HOST}/sys/block")) if re.fullmatch(r"sd[a-z]+|nvme\d+n\d+", d)]
            # An NVMe drive tells about its health through its controller, /dev/nvme0. Without that one it is not even found.
            more = [f"/dev/{d}" for d in sorted(os.listdir(f"{HOST}/sys/class/nvme")) if re.fullmatch(r"nvme\d+", d)] if os.path.isdir(f"{HOST}/sys/class/nvme") else []
            return [d for d in found + more if os.path.exists(HOST + d)]
        return []

    def write_compose(self):
        self.ready_seal()
        for a, own in self.state["apps"].items():
            own["locked"] = a in self.tls_apps()
        vault = self.state["apps"].get("vaultwarden", {})
        if vault.get("locked") and "locks" not in vault.setdefault("env", {}):  # a new one knows its address from its first start on
            vault["env"]["locks"] = self.vault_at()
        self.write_doors()
        behind = {a for a in self.state["apps"] if self.behind_vpn(a)}
        text = catalog.compose(self.apps, self.state["apps"], self.common(), behind, {"files": self.files_service(), **self.tunnel_services(behind), **({"family": self.family_service()} if self.care("family")["on"] else {})}, self.tunnel())
        path = COMPOSE
        safe.write(path, text)
        asks = f"{HOME}/config/vpn/auth/config.toml"
        if "vpn" in self.state["apps"] and not self.brought("vpn") and not os.path.exists(asks):  # Gluetun tells nobody where it comes out, unless this one question is allowed
            os.makedirs(os.path.dirname(asks), exist_ok=True)
            safe.write(asks, '[[roles]]\nname = "place"\nroutes = ["GET /v1/publicip/ip"]\nauth = "none"\n')

    # ---- Ports ----

    def ports_taken(self, but=()):
        """{port: who uses it}, apart from the apps in `but`."""
        out = {}
        mine = {c["Id"]: k[0] for k, c in engine.mine().items()}
        for c in engine.containers():
            who = mine.get(c["Id"])
            for p in c.get("Ports") or []:
                if p.get("PublicPort") == 53 and str(p.get("IP") or "").startswith("127.") and self.dns_at():
                    continue
                if p.get("PublicPort"):
                    # what goes through the VPN is published by the VPN container
                    app = next((a for a, own in self.state["apps"].items() if own["port"] == p["PublicPort"]), who) if who in ("vpn", "tunnel") else who
                    if app not in but:
                        out[p["PublicPort"]] = self.apps[app]["name"] if app in self.apps else {"family": "the family page", "names": "the easy addresses", "vpn": "the VPN", "tunnel": "the VPN"}.get(app) or (c["Names"][0].lstrip("/") if c.get("Names") else "another container")
        published = {p.get("PublicPort") for c in engine.containers() if mine.get(c["Id"]) in but or mine.get(c["Id"]) in ("vpn", "tunnel") for p in c.get("Ports") or []}
        for name in ("tcp", "tcp6"):
            with contextlib.suppress(OSError):
                with open(f"{HOST}/proc/1/net/{name}", encoding="ascii") as f:
                    for line in list(f)[1:]:
                        piece = line.split()
                        port = int(piece[1].rsplit(":", 1)[1], 16)
                        if port == 53:
                            continue  # see below
                        if piece[3] == "0A" and port not in published:
                            out.setdefault(port, "another program on this computer")
        answers = self.heard_53()
        if 53 not in published and answers and ("" in answers or not self.dns_at() or answers & set(self.own_addresses())):  # otherwise only the computer itself asks there, see dns_at
            out.setdefault(53, self.who_53())
        for a, own in self.state["apps"].items():  # stopped apps keep their port
            if a not in but and own.get("port"):
                out.setdefault(own["port"], self.apps[a]["name"])
        return out

    def pick_port(self, app, asked, taken):
        spec = self.apps[app]
        if not spec.get("port"):
            return None
        for extra in spec.get("extra_ports", []):
            if extra["port"] in taken and not extra.get("may_miss"):
                raise No(f"{spec['name']} needs port {extra['port']}, but {taken[extra['port']]} already uses it.")
        if asked is not None:
            if not isinstance(asked, int) or not 1024 <= asked <= 65535:
                raise No("Pick a port between 1024 and 65535.")
            if spec.get("inside") == "same" and asked == 8080:
                raise No("qBittorrent can't use 8080 here, because SABnzbd uses it behind the VPN.")
            if asked in taken:
                raise No(f"Port {asked} is already used by {taken[asked]}. Pick another one.")
            return asked
        port = spec["port"]
        while port in taken or (spec.get("inside") == "same" and port == 8080):
            port += 1
        return port

    # ---- Checking what the page sends ----

    def options(self, app, given, old):
        """Checks the answers to an app's questions."""
        out, extra = {}, {}
        given = given if isinstance(given, dict) else {}
        for field in self.apps[app].get("options", []):
            key, kind = field["key"], field["type"]
            value = given.get(key, old.get("options", {}).get(key, field["default"]))
            if kind == "switch":
                value = bool(value)
            elif kind == "number":
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    raise No(f"{field['label']}: type a number.") from None
                if not field["min"] <= value <= field["max"]:
                    raise No(f"{field['label']}: pick a number from {field['min']} to {field['max']}.")
            elif kind == "choice":
                if value not in [c[0] for c in field["choices"]]:
                    raise No(f"{field['label']}: pick one from the list.")
            elif kind == "wireguard":
                if value:
                    if len(str(value)) > 20000:
                        raise No("This file is too large to be a WireGuard file.")
                    try:
                        extra = vpn.read(str(value))
                    except vpn.BadFile as e:
                        raise No(str(e)) from e
                elif not old.get("secrets", {}).get("private_key"):
                    raise No("Pick the WireGuard file from your VPN first.")
                continue
            else:
                value = str(value).strip() if kind == "text" else str(value)
                if "\n" in value or "\r" in value or not re.fullmatch(field.get("pattern", ".{0,300}"), value):
                    raise No(f"{field['label']}: this does not look right. Check it for typing mistakes." if value else f"{field['label']}: fill this in first.")
            out[key] = value
        return out, extra

    def own_secrets(self, a):
        """New passwords for an app's own parts, or the ones it had before: a database that is still there opens with its old one only."""
        names = list(self.apps[a].get("secrets", []))
        if a == "nextcloud" and os.path.exists(f"{HOME}/config/nextcloud/config/config.php"):
            names.remove("database")  # was set up before it had a database next to it, and goes on without
        before = self.state.get("remembered", {}).get(a, {})
        return {s: before.get(s) or secrets.token_hex(20) for s in names}

    def known(self, app, installed=None):
        if app not in self.apps:
            raise No("OneClickarr does not know this app.")
        if installed is not None and (app in self.state["apps"]) != installed:
            raise No(f"{self.apps[app]['name']} is {'not installed' if installed else 'already installed'}.")
        return app

    # ---- Requests from the page ----

    def op_setup(self, ask_):
        """The answers of the first page, and later the settings page."""
        old, dry = self.state["settings"] or {}, bool(self.state.get("look_only"))  # dry: the answers are kept, and nothing on the disk is touched
        data = usable(ask_.get("data", old.get("data", "")))
        places = {}
        for kind, path in (ask_.get("places") if ask_.get("places") is not None else old.get("places", {})).items():
            if kind not in catalog.SPOTS:
                raise No("Unknown kind of folder.")
            if str(path).strip():
                places[kind] = usable(path)
                if not dry:
                    self.make_place(places[kind], kind)
        zone = str(ask_.get("timezone", old.get("timezone", "Etc/UTC")))
        if not re.fullmatch(r"[A-Za-z0-9_+/-]{1,60}", zone):
            raise No("This time zone does not exist.")
        host = str(ask_.get("host", old.get("host", "")))
        if not ADDRESS.fullmatch(host):
            raise No("The address of this server can only have letters, numbers, dots and dashes.")
        name = str(ask_.get("name", old.get("name", ""))).strip()[:40] or "OneClickarr"
        login = self.state["login"] or {}
        if ask_.get("login"):
            new = ask_["login"]
            user, password, email = str(new.get("user", "")).strip().lower(), str(new.get("password", "")) or login.get("password", ""), str(new.get("email", "")).strip()
            if not USER.fullmatch(user):
                raise No("The username needs 3 to 20 letters or numbers and starts with a letter.")
            if not PASSWORD.fullmatch(password):
                raise No("The password needs at least 12 characters, without spaces or accents.")
            if email and not EMAIL.fullmatch(email):
                raise No("This e-mail address does not look right.")
            login = {"user": user, "password": password, "email": email}
        if not login:
            raise No("Choose a username and password for your apps.")
        uid, gid = old.get("uid"), old.get("gid")
        if uid is None:
            uid, gid = int(os.environ.get("OWNER_UID") or 1000), int(os.environ.get("OWNER_GID") or 1000)
            with contextlib.suppress(OSError):  # a folder that is already someone's stays theirs
                if data.startswith("@"):
                    raise OSError
                there = os.stat(HOST + real(data))
                if there.st_uid:
                    uid, gid = there.st_uid, there.st_gid
        if old and self.state["apps"] and (data != old["data"]):
            raise No("The main folder can't change while apps are installed, because they would lose their files.")
        if dry:
            self.state["untouched"] = True
        else:
            self.make_folders(data, uid, gid)
        note = "" if dry else "\n".join(filter(None, [self.check_place(p, k, uid, gid) for k, p in places.items() if old.get("places", {}).get(k) != p]))
        with self.lock:
            if not old:
                self.state["tour"] = True  # somebody new: the page shows them around, once
            self.state["settings"] = {"name": name, "data": data, "places": places, "timezone": zone, "host": host, "uid": uid, "gid": gid, "listen": old.get("listen", "")}
            for own in self.state["apps"].values():  # these keep the address they were set up with
                own.setdefault("email", (self.state["login"] or {}).get("email") or f"{login['user']}@example.com")
            self.state["login"] = login
            self.save()
        if not dry and places != old.get("places", {}):
            with contextlib.suppress(No, engine.EngineError):
                self.fit_owner()
                note = "\n".join(filter(None, [self.check_place(p, k, *self.owner()) for k, p in places.items() if old.get("places", {}).get(k) != p])) if note else note
        self.tell_single()
        if old and any(old.get(k) != v for k, v in (("name", name), ("timezone", zone), ("host", host))):
            self.note("Changed the name, address or time zone of this server", {"kind": "settings", "values": {k: old[k] for k in ("name", "timezone", "host") if k in old}})
        if dry:  # looking into a folder changes nothing in it
            threading.Thread(target=self.show_files, daemon=True).start()
            return {"note": note}
        if not old:
            self.aftercare_begins()
        if not old or places != old.get("places") or data != old["data"] or zone != old.get("timezone"):
            self.queue("Getting your folders ready", lambda job: self.show_files(), quiet=True)
        if self.state["apps"] and (places != old.get("places") or zone != old.get("timezone") or host != old.get("host")):
            return {"job": self.queue("Using the new settings", self.do_refresh), "note": note}
        return {"note": note}

    def check_place(self, path, kind, uid, gid):
        """What the person has to know about a folder that was there already, or None when the apps can use it."""
        uid, gid = (33, 33) if kind == "cloud" else (uid, gid)  # Nextcloud's own user
        worked, text = program(self.mount(path, kind == "cloud"), "folders", str(uid), str(gid), "place")
        can = text.split()[-1] if worked and text else "none"
        if can == "write":
            return None
        there, d = self.spoken(path), self.state.get("drives", {}).get(drives.split(path)[0])
        fix = f"To allow it, let the user {d.get('user') or 'guest'} write in this folder on the NAS." if d and d["kind"] == "smb" else "To allow it, let this computer read and write there in the NFS settings of the NAS, with all users mapped to one that owns the folder." if d and d["kind"] == "nfs" else f"To allow it, open a terminal on the server and type: sudo chown -R {uid}:{gid} {shlex.quote(path)}"
        if can == "read":
            return f"Your apps can play what is in {there}, but they can't add or change anything there. {fix}"
        return f"Your apps can't look into {there}, because it belongs to another user. {fix}"

    def make_folders(self, data, uid, gid, extra=()):
        parent = os.path.dirname(data)
        if data.startswith("@"):
            self.make_place(data, None)
        elif not os.path.isdir(HOST + real(data)) and not os.path.isdir(HOST + real(parent)):
            raise No(f"The folder {parent} does not exist. Check the name, or whether the drive is connected.")
        else:
            self.make_place(data, None)  # when Docker makes it, it wants to own it, which a drive of a Mac or a NAS can refuse
        worked, text = program(self.mount(data), "folders", str(uid), str(gid), json.dumps(list(extra)))
        if not worked:
            raise No(f"OneClickarr can't write in {self.spoken(data)} ({text.splitlines()[-1] if text else 'no reason given'}). On a network drive, allow this server to write there. Otherwise pick another folder.")

    def op_install(self, ask_):
        names = [self.known(a, installed=False) for a in dict.fromkeys(ask_.get("apps", []))]
        if not self.state["settings"]:
            raise No("Finish the first setup page before you install apps.")
        for a in names:
            if self.apps[a].get("unlisted"):
                raise No(f"OneClickarr looks after a {self.apps[a]['name']} that you have already, but it can't install one.")
        wanted = []  # plugins that come along, written as app/plugin
        for x in ask_.get("plugins") or []:
            a, _, p = str(x).partition("/")
            plugin = next((q for q in self.apps.get(a, {}).get("plugins", {}).get("list", []) if q["id"] == p), None)
            if not plugin or a not in plugins.WAYS or a not in names and a not in self.state["apps"]:
                raise No("OneClickarr does not know this plugin.")
            wanted.append((a, plugin))
        if wanted and not names:
            self.queue_plugins(wanted)
            return {}
        if not names:
            raise No("Pick at least one app.")
        plan = self.plan(names, ask_.get("more") or {})
        stack = re.sub(r"[^\w ,&-]", "", str(ask_.get("stack") or ""))[:40]
        self.place_widgets(names, ask_.get("widgets"))
        done = {"job": self.queue_install(plan, stack)}
        self.queue_plugins(wanted)
        return done

    def queue_plugins(self, wanted):
        def work(job, a, plugin):
            if a not in self.state["apps"]:
                raise No(f"{self.apps[a]['name']} was not installed, so {plugin['name']} could not be added.")
            self.do_plugin(job, a, plugin, True)
        for a, plugin in wanted:
            i = self.queue(f"Adding {plugin['name']}", lambda job, a=a, plugin=plugin: work(job, a, plugin), [a])
            for job in self.jobs:
                if job["id"] == i:
                    job["plugin"] = [a, plugin["id"]]
        self.save_line()

    def plan(self, names, asked):
        """How each app will be installed, after a look whether it can be."""
        if "vpn" in names and self.tunnel():
            raise No(f"Your download apps go through {self.tunnel()} already. Switch that off first, in Settings under Already here.")
        if "tailscale" in names and self.own_tailscale():
            raise No("This computer already has Tailscale, and OneClickarr uses that one. There is nothing to install.")
        for a in names:
            for one_of in self.apps[a].get("needs", []):
                if not any(o in self.state["apps"] or o in names or self.in_line(o) for o in one_of):
                    raise No(f"{self.apps[a]['name']} needs {' or '.join(self.apps[o]['name'] for o in one_of)} first.")
        plan = {}
        with self.lock:
            taken = self.ports_taken(but=("names",) if "proxy" in names else ())  # it takes over the easy addresses, with their port
            for a in names:
                more = asked.get(a) or {}
                options, found = self.options(a, more.get("options"), {})
                if self.tunnel() and self.apps[a].get("vpn") and more.get("vpn", True):
                    if self.apps[a].get("inside") == "same":
                        taken.update({p: self.tunnel() for p in self.busy_inside(self.tunnel()) if p not in taken})
                    else:
                        self.room_inside(a, self.tunnel())
                port = self.pick_port(a, more.get("port"), taken)
                missed = [e["port"] for e in self.apps[a].get("extra_ports", []) if e["port"] in taken]
                for p in [port] + [e["port"] for e in self.apps[a].get("extra_ports", [])]:
                    if p:
                        taken[p] = self.apps[a]["name"]
                plan[a] = {"port": port, "options": options, "vpn": bool(more.get("vpn", True)), "email": self.common()["login.email"], "secrets": {**self.own_secrets(a), **found}, "since": int(time.time()), **({"without": missed} if missed else {})}
            if any(j["state"] in ("waiting", "running") and set(j["apps"]) & set(names) for j in self.jobs):
                raise No("This app is already being installed.")
        return plan

    def op_change(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        self.not_from_before(a, "Change it the way you made it")
        own = self.state["apps"][a]
        options, found = self.options(a, ask_.get("options"), own)
        port = own["port"] if ask_.get("port") in (None, own["port"]) else self.pick_port(a, ask_["port"], self.ports_taken(but=(a,)))
        via = bool(ask_.get("vpn", own.get("vpn", True)))
        return {"job": self.queue(f"Changing {self.apps[a]['name']}", lambda job: self.do_change(job, a, options, found, port, via), [a])}

    def op_power(self, ask_):
        a, what = self.known(ask_.get("app"), installed=True), ask_.get("what")
        words = {"start": "Starting", "stop": "Stopping", "restart": "Restarting"}
        if what not in words:
            raise No("Unknown button.")
        return {"job": self.queue(f"{words[what]} {self.apps[a]['name']}", lambda job: self.do_power(job, a, what), [a])}

    def op_update(self, ask_):
        names = [self.known(a, installed=True) for a in dict.fromkeys(ask_.get("apps", []))] or list(self.state["apps"])
        title = f"Updating {self.apps[names[0]]['name']}" if len(names) == 1 else "Updating your apps"
        return {"job": self.queue(title, lambda job: self.do_update(job, names), names)}

    def op_remove(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        self.not_from_before(a, "Press Let go instead")
        self.not_needed(a)
        return {"job": self.queue(f"Removing {self.apps[a]['name']}", lambda job: self.do_remove(job, a), [a])}

    def op_delete(self, ask_):
        """Everything of an app, also what stayed behind when it was removed before. The page asks for the password first."""
        a = self.known(ask_.get("app"))
        if any(j["state"] in ("waiting", "running") and a in j["apps"] for j in self.jobs):
            raise No(f"{self.apps[a]['name']} is busy. Try again in a moment.")
        if a not in self.state["apps"] and a not in self.left():
            raise No(f"There is nothing left of {self.apps[a]['name']}.")
        self.not_from_before(a, "Press Let go instead")
        self.not_needed(a)
        return {"job": self.queue(f"Deleting {self.apps[a]['name']}", lambda job: self.do_delete(job, a, ask_.get("forever") is True), [a])}

    def not_from_before(self, a, what):
        if self.brought(a):
            raise No(f"{self.apps[a]['name']} was on this computer before OneClickarr. {what}.")

    def not_needed(self, a):
        """Refuses to take away what another app still depends on."""
        users = [self.apps[o]["name"] for o in self.apps[a].get("stays_for", []) if o in self.state["apps"] and not self.brought(o)]
        if users:
            raise No(f"{self.apps[a]['name']} can't be removed while {' and '.join(users)} {'are' if len(users) > 1 else 'is'} installed. Delete {'them' if len(users) > 1 else 'it'} first.")
        for other in self.state["apps"]:
            for one_of in self.apps[other].get("needs", []) if not self.brought(other) else []:
                if a in one_of and not any(o in self.state["apps"] for o in one_of if o != a):
                    raise No(f"{self.apps[other]['name']} needs {self.apps[a]['name']}. Remove {self.apps[other]['name']} first.")

    def left(self):
        """Apps that are not installed, but whose settings are still here."""
        return [a for a in self.apps if a not in self.state["apps"] and os.path.isdir(f"{HOME}/config/{a}")]

    def op_connect(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        self.state["apps"][a].pop("alone", None)
        return {"job": self.queue(f"Connecting {self.apps[a]['name']}", lambda job: self.do_connect(job, [a]), [a])}

    def op_plugins(self, _):
        """Which plugins are in the installed apps now."""
        out, box = {}, Box(self)
        for a, way in plugins.WAYS.items():
            if a in self.state["apps"]:
                try:
                    known = self.apps[a]["plugins"]["list"]
                    out[a] = {"on": sorted(way.there(box, known)), "extra": way.extra(box, known)}
                except (Refused, connect.Snag, KeyError, ValueError, TypeError, OSError, engine.EngineError):
                    out[a] = {"on": [], "extra": [], "asleep": True}
        return {"apps": out}

    def op_plugin(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        if ask_.get("extra") and a in plugins.WAYS:  # one that OneClickarr does not have in its list. It can only be taken out.
            plugin = next((p for p in plugins.WAYS[a].extra(Box(self), self.apps[a]["plugins"]["list"]) if p["id"] == ask_["extra"]), None)
            if not plugin:
                raise No("This plugin is gone already.")
            return {"job": self.queue(f"Removing {plugin['name']}", lambda job: self.do_extra_out(job, a, plugin), [a])}
        plugin = next((p for p in self.apps[a]["plugins"]["list"] if p["id"] == ask_.get("plugin")), None)
        if not plugin or a not in plugins.WAYS:
            raise No("OneClickarr does not know this plugin.")
        on = ask_.get("on") is not False
        return {"job": self.queue(f"{'Adding' if on else 'Removing'} {plugin['name']}", lambda job: self.do_plugin(job, a, plugin, on), [a])}

    def op_logs(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        out = [(part, engine.logs(c["Id"])) for (app, part), c in engine.mine().items() if app == a]
        text = "\n\n".join(f"--- {part} ---\n{t}" if len(out) > 1 else t for part, t in out) or "Nothing yet."
        return {"text": re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", self.hide(a, text))[-120000:]}

    # ---- Containers that were here before, or were made somewhere else ----

    def other(self, name):
        self.others = {o["name"]: o for o in others.find(self.apps)}
        if name not in self.others:
            raise No("This container is gone.")
        return self.others[name]

    def op_other(self, ask_):
        one, what = self.other(ask_.get("name")), ask_.get("what")
        name = one["name"]
        if what == "about":
            return {"about": others.details(one)}
        if what == "logs":
            return {"text": re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", engine.logs(one["id"]))[-120000:] or "Nothing yet."}
        if what == "backup":
            return self.other_backup(one)
        if what == "choose":
            self.other_choose(one, ask_)
            return self.other_backup(one)
        if what == "boot":  # starts with the computer, or not
            if not ask_.get("on"):
                self.hands_off(one)
            worked, text = engine.command(["update", "--restart", "unless-stopped" if ask_.get("on") else "no", one["id"]])
            if not worked:
                raise No(f"Docker said: {text[-200:]}")
            return {}
        if what == "show":
            with self.lock:
                self.state["unseen"] = sorted({*self.state.get("unseen", [])} - {name} | (set() if ask_.get("on") else {name}))
                self.save()
            return {}
        words = {"start": "Starting", "stop": "Stopping", "restart": "Restarting", "update": "Updating"}
        if what not in words:
            raise No("Unknown button.")
        if what != "start":
            self.hands_off(one)
        if any(j.get("other") == name and j["state"] in ("waiting", "running") for j in self.jobs):
            raise No(f"{name} is busy. Try again in a moment.")
        return {"job": self.queue(f"{words[what]} {self.said_name(one)}", lambda job: self.do_other(job, name, what), other=name)}

    @staticmethod
    def hands_off(one):
        """Somebody may be connected through it at this moment, and other containers can hang on it. So a Tailscale from before is only looked at."""
        if one["app"] == "tailscale":
            raise No("This is your own Tailscale. OneClickarr leaves it alone, so that everybody who uses it stays connected. Stop, update or change it where you made it.")

    def do_other(self, job, name, what):
        one = self.other(name)
        if what != "update":
            self.step(job, "One moment")
            worked, text = engine.command([what, one["id"]], timeout=120)
            if not worked:
                raise No(f"Docker said: {text[-300:]}")
            if what != "stop":
                for c in others.followers(one["id"]):  # they lost their network
                    if c["State"] == "running":
                        engine.command(["restart", c["Id"]], timeout=120)
            return
        try:
            new = others.newest(one, lambda text: self.step(job, text), lambda n: job["steps"][-1].update(percent=n))
        except others.Stuck as e:
            raise No(str(e)) from e
        self.state.get("news", {}).pop(name, None)
        if not new:
            job["steps"][-1]["text"] = f"{self.said_name(one)} already has the newest version"

    def op_remove_other(self, ask_):
        """Takes the container away. Its folders and Docker volumes stay. The page asks for the password first."""
        one = self.other(ask_.get("name"))
        self.hands_off(one)
        if others.followers(one["id"]):
            raise No(f"Other containers use the internet connection of {one['name']}. Remove those first.")

        def work(job):
            self.step(job, "Stopping it")
            engine.command(["stop", one["id"]], timeout=120)
            self.step(job, "Removing it")
            worked, text = engine.command(["rm", one["id"]])
            if not worked:
                raise No(f"Docker said: {text[-300:]}")
        return {"job": self.queue(f"Removing {self.said_name(one)}", work, other=one["name"])}

    def op_browse(self, ask_):
        if str(ask_.get("path", "")).startswith("@"):
            path = usable(ask_["path"])
            d, sub = drives.split(path)
            return {"path": path, "up": None if not sub else os.path.dirname(path), "folders": self.look_in(path), "drive": self.state.get("drives", {}).get(d, {}).get("name")}
        path = tidy(ask_.get("path", "/"))
        try:
            with os.scandir(HOST + real(path)) as found:
                names = sorted((e.name for e in found if not e.name.startswith(".") and not e.name.endswith(".usr-is-merged") and (e.is_dir() or (e.is_symlink() and os.path.isdir(HOST + real(os.path.join(path, e.name)))))), key=str.lower)
        except OSError as e:
            raise No("This folder can't be opened.") from e
        if path == "/":
            names = [n for n in names if f"/{n}" not in CLOSED and n not in ("host", "swapfile")]
        return {"path": path, "up": os.path.dirname(path) if path != "/" else None, "folders": names[:500], "drives": [{"id": d, "name": v["name"], "share": v.get("share", "")} for d, v in self.state.get("drives", {}).items()]}

    @staticmethod
    def on_nas(volume):
        """The folder for media on a volume of a NAS: the one that is there for it already, or a new one"""
        have = {n.lower(): n for n in sorted(os.listdir(HOST + volume), reverse=True)}
        return os.path.join(volume, next((have[n] for n in ("media", "data", "video") if n in have and os.path.isdir(f"{HOST}{volume}/{have[n]}")), "media"))

    def op_drives(self, ask_):
        """Places with room for media, largest first. everything: also the small ones, for looking into them."""
        if ask_.get("everything"):
            return {"drives": connected()}
        seen, out, near = set(), [], outside.places() if self.outside else {}
        known, nas = {p["path"]: p for p in near.values()}, belongs()
        with open(f"{HOST}/proc/1/mounts", encoding="utf-8", errors="replace") as f:
            for line in f:
                device, path, kind = line.split()[:3]
                path = path.replace("\\040", " ")
                if (path in known and kind in outside.KINDS or kind in ("ext4", "xfs", "btrfs", "zfs", "ext3", "f2fs", "nfs", "nfs4", "cifs", "smb3", "fuseblk", "ntfs3", "exfat", "fuse.mergerfs", "fuse.shfs", "bcachefs", "overlay")) and device not in seen and not path.startswith(("/boot", "/var/", "/snap", "/run", "/proc", "/etc", "/usr", "/mnt/wsl")) and not ((known or nas) and path == "/") and not (nas == "Unraid" and path != "/mnt/user"):  # its own disk is hidden from the person
                    with contextlib.suppress(OSError):
                        room = os.statvfs(HOST + path)
                        seen.add(device)
                        if path != "/" and room.f_blocks * room.f_frsize < 20e9:
                            continue  # too small for media
                        out.append({"path": path, **({"name": known[path]["name"]} if path in known else {}), "free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize, "network": kind in ("nfs", "nfs4", "cifs", "smb3"), "suggest": "/srv/media" if path == "/" else self.on_nas(path) if nas else os.path.join(path, "oneclickarr")})
        out += [{**p, "network": False, "suggest": f"{p['path']}/OneClickarr"} for p in near.values() if self.outside == "mac" and p["size"] >= 20e9]
        with contextlib.suppress(OSError):
            if self.outside == "mac":  # a folder in the home of the person, so that the Finder shows it. The disk of the small Linux is no place for films
                room = os.statvfs(f"{HOST}/OneClickarr")
                free, size = (int(x) * 1024 for x in (outside.told("own") or f"{room.f_bavail * room.f_frsize // 1024} {room.f_blocks * room.f_frsize // 1024}").split()[:2])
                out = [d for d in out if d["path"] != "/"] + [{"path": "/OneClickarr", "name": "This Mac, in your folder OneClickarr", "free": free, "size": size, "network": False, "suggest": "/OneClickarr"}]
        return {"drives": sorted(out, key=lambda d: -d["free"])[:12], "system": nas}

    def op_catalog(self, _):
        """The page itself takes /catalog.json, which is the same and packed already, see serve.py."""
        return catalog.everything()

    def view(self):
        """Everything the page shows. See live.py for how it gets there."""
        s = self.state["settings"]
        with self.lock:
            jobs = [{k: v for k, v in j.items() if k not in ("work", "undo", "undos", "plan", "failed", "kept", "stop", "skip")} for j in [*[j for j in self.jobs if j["state"] not in ("waiting", "running")][-6:], *[j for j in self.jobs if j["state"] in ("waiting", "running")]]]
            busy = {a: j["title"] for j in self.jobs if j["state"] in ("waiting", "running") for a in j["apps"]}
            apps = {}
            for a, own in self.state["apps"].items():
                now = self.health.get(a, {"state": "starting"})
                public = {k: v for k, v in own.get("options", {}).items() if not any(f["key"] == k and f["type"] == "password" for f in self.apps[a].get("options", []))}
                apps[a] = {"port": own["port"], "options": public, "vpn": self.behind_vpn(a), "email": Box(self).mail(a), **({"user": own["user"]} if own.get("user") else {}), "since": own.get("since"), "inside": Box(self).url(a) if own["port"] or own.get("there") and own["there"]["way"] != "none" else None, "tls": bool(self.apps[a].get("https") or own.get("locked")) and not own.get("there"), "there": self.bring_view(a, own) if own.get("there") else None, "signs": None if own.get("there") else self.signs_in(a), "signed_as": (own.get("login") or {}).get("user", ""), "notes": connect.fewer_notes(own.get("notes", [])), "snags": [*own.get("snags", []), *filter(None, [own.get("still_in")])], "busy": busy.get(a), "updated": own.get("updated", own["since"]), "kept": bool(own.get("images")), **now, **(self.usage.get(a, {}) if now["state"] == "running" else {}), **self.numbers.get(a, {})}
        out = {"ready": bool(s), "tour": bool(self.state.get("tour")), "mine": self.mine_view, "apps": apps, "jobs": jobs, "held": bool(self.state.get("line_waits")), "left": self.left(), "machine": self.machine, "vpn_ip": self.vpn_ip, "tailnet": self.tailnet, "far": self.far}
        unseen, busy_too = self.state.get("unseen", []), {j["other"]: j["title"] for j in self.jobs if j.get("other") and j["state"] in ("waiting", "running")}
        out["drives"], out["nas"], out["raid"], out["board"] = self.drive_view(), self.nas_view(), self.raid, self.state.get("board", {})
        out["look"] = self.look_view()
        out["backups"], out["ups"] = self.backups_view(), self.ups_view()
        out["people"], out["links"] = self.people_view(), {k: v for k, v in self.state.get("links", {}).items() if all(a in self.state["apps"] for a in k.split())}
        out["able"], out["seal"], out["dns"], out["outside"] = self.able_view(), self.seal_view(), self.dns_view(), self.outside
        out["single"], out["shelves"], out["fast"] = self.single_view(), self.shelves_view(), self.fast_view()
        out["anime"] = self.anime_view()
        out["owner_away"] = dict(self.state.get("owner_away", {}))
        out["enter"] = [a for a in self.state["apps"] if self.can_enter(a)]
        out["care"], out["trash"], out["look_only"], out["harmed"] = self.care_view(), self.trash_view(), bool(self.state.get("look_only")), self.state.get("harmed")
        out.update(self.more_view())
        out["reports"], out["already"], out["channel"], out["bell"], out["patches"] = self.state.get("reports", []), self.already_view(), self.channel_view(), self.bell_view(), self.patches
        out["others"] = [{**{k: v for k, v in o.items() if k != "id"}, "can": can(o) and o["app"] not in self.state["apps"], "hidden": o["name"] in unseen, "why": self.others_own(o["name"]).get("tried", {}).get("why"), "left": bool(self.others_own(o["name"]).get("left")), **self.fresh_view(o), **({"show": self.picked.get(o["name"], [])} if self.picks(o["name"]) else {}), "busy": busy_too.get(o["name"]), **(self.usage.get(f"other {o['name']}", {}) if o["state"] != "stopped" else {})} for o in self.others.values()]
        if s:
            out["settings"] = {**{k: s[k] for k in ("name", "data", "places", "timezone", "host")}, "user": self.state["login"]["user"], "email": self.state["login"].get("email", ""), "folder": HOME}
            out["mail"] = {k: v for k, v in (self.state.get("mail") or {}).items() if k != "password"} or None
        return out

    def op_request(self, ask_):
        """Yes or no to somebody's wish in Seerr."""
        if self.health.get("seerr", {}).get("state") != "running" or not isinstance(ask_.get("id"), int):
            raise No("Seerr does not answer right now.")
        try:
            brings.answer(self.box(), ask_["id"], ask_.get("yes") is True)
        except (Refused, connect.Snag) as e:
            raise No(f"Seerr said: {connect.plain(e)[:200]}") from None
        self.due.pop("seerr", None)
        self.poke.set()
        return {}

    def op_mail(self, ask_):
        """The mail server for every app that sends e-mail. It is tried before anything changes."""
        if ask_.get("off"):
            new = None
        else:
            old = self.state.get("mail") or {}
            new = mail.check({**ask_, "password": ask_.get("password") or (old.get("password") if ask_.get("host") == old.get("host") else "")})
            mail.test(new, (self.state["settings"] or {}).get("name", "OneClickarr"))
        with self.lock:
            self.state["mail"] = new
            if new and not self.state["login"].get("email"):
                self.state["login"]["email"] = new["address"]
            self.save()
        tell = [a for a in self.state["apps"] if a in connect.MAIL and not self.state["apps"][a].get("off") and not self.brought(a)]
        return {"apps": [self.apps[a]["name"] for a in tell], "job": self.queue("Telling your apps how to send e-mail", lambda job: self.do_connect(job, [a for a in tell if a in self.state["apps"]]), tell) if tell else None}

    def place_widgets(self, names, wanted):
        """Whether the person wants the widget of each app, said while installing. What another app brought already stays as it is."""
        if not isinstance(wanted, dict):
            return
        there = {w for o in self.state["apps"] if o not in names for w in catalog.widgets_of(o)}
        with self.lock:
            now = self.state.get("board") or {}
            away, also = list(now.get("away") or []), list(now.get("also") or [])
            for a in names:
                if a not in wanted:
                    continue
                for w in catalog.widgets_of(a) or [f"app:{a}"]:
                    if wanted[a] is True:
                        away = [x for x in away if x != w]
                        if w in ("feed:ntfy", f"app:{a}") and w not in also:  # these only show when somebody wants them
                            also.append(w)
                    elif w not in there:
                        also = [x for x in also if x != w]
                        if w not in away:
                            away.append(w)
            self.state["board"] = {**now, "away": away, "also": also}
            self.save()

    def op_tour(self, ask_):
        """The tour of the first start was shown. It never opens by itself again, on no device."""
        with self.lock:
            if self.state.pop("tour", None):
                self.save()
        return {}

    def op_board(self, ask_):
        """How the person arranged the Status page: the boxes with their place and size, the ones put away, the notices that were hidden or deleted."""
        ask_ = {**(self.state.get("board") or {}), **ask_}  # what is not said stays, so that two open pages do not undo each other
        name = re.compile(r"[a-z]{2,8}(:[A-Za-z0-9._-]{1,253})?")
        boxes, away, order = ask_.get("boxes") or [], ask_.get("away") or [], ask_.get("order") or []
        also = ask_.get("also") or []  # small ones that only show when somebody wants them. order: on a phone, where they are below each other
        if len(boxes) > 200 or len(away) + len(order) + len(also) > 500 or not all(isinstance(i, str) and name.fullmatch(i) for i in [*away, *order, *also]):
            raise No("This arrangement can't be saved.")
        quiet = [str(q) for q in (ask_.get("quiet") or [])[:200] if re.fullmatch(r"[a-z0-9]{1,16}", str(q))]  # notices that were hidden
        gone = ask_.get("deleted") if isinstance(ask_.get("deleted"), dict) else {}  # 0: for good. 1: until it is solved and happens again. A time: since when it is solved
        gone = dict(list({k: v for k, v in gone.items() if re.fullmatch(r"[a-z0-9]{1,16}", str(k)) and type(v) is int and 0 <= v < 1e11}.items())[-200:])
        clean = []
        for b in boxes:
            place = [b.get(k) for k in ("x", "y", "w", "h")]
            if not (isinstance(b.get("id"), str) and name.fullmatch(b["id"]) and all(isinstance(v, int) and 0 <= v <= 5000 for v in place)):
                raise No("This arrangement can't be saved.")
            clean.append({"id": b["id"], **dict(zip("xywh", place))})
        with self.lock:
            self.state["board"] = {"boxes": clean, "away": away, "also": also, "order": order, "quiet": quiet, "deleted": gone, "side": "right" if ask_.get("side") == "right" else "left", "whole": ask_.get("whole") is True}  # whole: long boxes grow instead of scrolling
            self.save()
        return {}

    def box(self):
        return Box(self)

    @staticmethod
    def usable(path):
        return usable(path)

    # ---- Jobs: one after the other ----

    def queue(self, title, work, apps=(), other=None, quiet=False, plan=None, stack="", soon=False, itself=False):
        """quiet: routine work, which does not go in the history when it goes well. soon: before everything that still waits.
        itself: only changes OneClickarr, so it may also be done while OneClickarr only looks."""
        if self.state.get("look_only") and not itself:
            raise No(OFF)
        with self.lock:
            job = {"id": secrets.token_hex(5), "title": title, "apps": list(apps), "other": other, "state": "waiting", "steps": [], "started": int(time.time()), "work": work, "quiet": quiet, "who": getattr(self.acting, "who", None)}
            if plan:  # an installation, see line.py
                job.update(plan=dict(plan), left=list(apps), stack=stack, work=lambda job: self.do_install(job, job["plan"]))
            at = next((n for n, j in enumerate(self.jobs) if soon and j["state"] == "waiting"), len(self.jobs))
            self.jobs.insert(at, job)
            old = [j for j in self.jobs if j["state"] not in ("waiting", "running")][:-30]
            self.jobs = [j for j in self.jobs if j not in old]
            self.wake.notify_all()
        self.changed()
        return job["id"]

    def step(self, job, text):
        with self.lock:
            if job["steps"] and job["steps"][-1]["state"] == "now":
                job["steps"][-1]["state"] = "done"
            job["steps"].append({"text": text, "state": "now", "percent": None})
        self.changed()
        log.info("%s: %s", job["title"], text)

    def work(self):
        while True:
            with self.lock:
                job = self.next_job()
                if not job:
                    self.wake.wait()
                    continue
                job["state"] = "running"
            self.changed()
            self.acting.who = job.get("who")
            try:
                job["work"](job)
                job["state"] = "done"
            except Again:
                with self.lock:
                    job.update(state="waiting", apps=list(job["left"]), steps=[])
                    several = job.pop("undos", [])
                    for k in ("stop", "skip", "app", "phase"):
                        job.pop(k, None)
                    job["title"] = self.title_of(self.apps, job["left"], job["stack"])
                    self.save_line()
                for title, undo in several:
                    self.note(title, undo)
                self.changed()
                continue
            except (No, engine.EngineError, connect.Snag) as e:
                job["state"], job["error"] = "failed", str(e)
                if isinstance(e, Remains) and job["steps"]:  # everything was done, and something is left for the person
                    job["steps"][-1]["state"] = "done"
            except Exception as e:  # the worker must go on
                log.error("%s\n%s", job["title"], traceback.format_exc())
                gone = isinstance(e, KeyError) and next((a for a in job["apps"] if e.args == (a,) and a not in self.state["apps"]), None)
                job["state"], job["error"] = "failed", f"{self.apps[gone]['name']} is not installed any more." if gone in self.apps else f"Something went wrong that OneClickarr did not expect ({type(e).__name__}: {e})."
            for step in job["steps"]:
                if step["state"] == "now":
                    step["state"] = "done" if job["state"] == "done" else "failed"
            for k in ("work", "plan", "left", "stop", "skip", "phase", "failed"):
                job.pop(k, None)
            with self.lock:
                self.save_line()
            job["ended"] = int(time.time())
            with contextlib.suppress(OSError):
                self.note_job(job)
            self.acting.who = None
            self.tail_seen = self.far_seen = 0
            self.ask_again()
            self.changed()
            with contextlib.suppress(Exception):
                self.look()
            with contextlib.suppress(Exception):
                self.fit_files()

    def note_job(self, job):
        several, one, failed = job.pop("undos", []), job.pop("undo", None), job["state"] == "failed"
        for title, undo in several:
            self.note(title, undo)
        if failed or not several and not job["quiet"]:
            self.note(job["title"], one, not failed, job.get("error"))

    def own_files(self, a):
        """Files from the catalog that an app reads. They have to be there before it starts, or Docker makes a folder of that name."""
        here = os.path.join(catalog.HERE, a, "files")
        for name in os.listdir(here) if os.path.isdir(here) else []:
            with open(os.path.join(here, name), "rb") as f:
                new = f.read()
            path = f"{HOME}/config/{a}/{name}"
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with contextlib.suppress(OSError), open(path, "rb") as f:
                if f.read() == new:
                    continue
            with open(path, "wb") as f:  # written in place, because a running app holds on to this very file
                f.write(new)
            os.chmod(path, 0o644)

    def up(self, apps, fresh=False):
        """Starts the containers of these apps the way the compose file says."""
        for a in [a for a in apps if self.brought(a)]:
            self.power_there(a, "start")
        apps = [a for a in apps if not self.brought(a)]
        if not apps:
            return
        why = self.photos_away() if "immich" in apps else None
        if why:
            log.warning("Immich stays off: %s", why)
            with self.lock:
                own = self.state["apps"]["immich"]
                own["snags"] = [s for s in own.get("snags", []) if not s.startswith(WAITS)] + [why]  # it starts by itself when they are back, see photos_wait
                self.save()
            if apps == ["immich"]:
                raise No(why)
            apps = [a for a in apps if a != "immich"]
        for a in self.state["apps"]:
            if not self.brought(a):
                self.own_files(a)
        parts = [part if part == a else f"{a}-{part}" for a in apps for part in catalog.parts_of(self.apps[a], self.state["apps"][a])]
        if "proxy" not in apps and any(self.state["apps"][a].get("locked") for a in apps):
            parts = ["proxy", *parts]  # their number is one of its doors. Docker leaves it alone when it has that one already
        if self.tunnel() and any(self.behind_vpn(a) for a in apps):
            parts = ["tunnel-in", "tunnel", *parts]
        elif "vpn" in apps or any(self.behind_vpn(a) for a in apps):
            # apps behind the VPN share its network, so they start again whenever it does
            parts = list(dict.fromkeys(["vpn"] + [a for a, own in self.state["apps"].items() if self.behind_vpn(a) and not own.get("off")] + parts))
        worked, text = engine.command(["compose", "-f", COMPOSE, "up", "-d", "--no-build", *(["--force-recreate"] if fresh else []), *parts], timeout=600)
        if not worked:
            lines = [line for line in text.splitlines() if "rror" in line] or text.splitlines()[-3:]
            raise No("Docker could not start it: " + " ".join(lines)[:600])

    def own_folders(self, a):
        uid, gid = self.owner()
        base = f"{HOME}/config/{a}"
        s, extra = self.state["settings"], []
        for path in self.apps[a].get("data", []):
            place = catalog.home_of(path, s["data"], s.get("places", {}))
            if path == "cloud":  # belongs to Nextcloud's own user, and is gone after a Delete, which keeps the files under another name
                self.make_place(place, "cloud")
            elif place == f"{s['data']}/{path}":
                extra.append(path)
            else:
                self.make_place(place, None)
        if extra:
            self.make_folders(s["data"], uid, gid, extra)
        for path in [base] + [f"{base}/{sub}" for sub in self.apps[a].get("folders", [])]:
            if not os.path.isdir(path):
                os.makedirs(path)
                os.chown(path, uid, gid)

    def wait_for(self, a, seconds=240):
        """Waits until an app answers."""
        end = time.time() + seconds
        while time.time() < end:
            self.look([a])
            now = self.health.get(a, {}).get("state")
            if now == "running":  # some apps answer for a moment while they are still starting, so it has to last
                time.sleep(1.5)
                self.look([a])
                if self.health.get(a, {}).get("state") == "running":
                    if a != "proxy" and self.state["apps"].get(a, {}).get("locked"):  # people get in through its lock, which may have started again for it
                        self.wait_for("proxy", min(60, max(0, end - time.time())))
                    return True
                continue
            if now == "problem" and time.time() > end - seconds + 90:
                break
            time.sleep(2)
        return False

    def images(self, a):
        if self.brought(a):
            return {}
        return {part: spec["image"] for part, spec in self.apps[a]["services"].items() if not spec.get("made")}

    def fetch(self, job, a, stop=None):
        images = list(self.images(a).values())
        for n, image in enumerate(images):
            self.step(job, f"Downloading {self.apps[a]['name']}" + (f", part {n + 1} of {len(images)}" if len(images) > 1 else ""))
            step = job["steps"][-1]
            engine.pull(image, lambda p, step=step: step.update(percent=p), stop)
            step["percent"] = None
        for spec in self.apps[a]["services"].values():
            if spec.get("made") and not engine.image_id(spec["image"]):
                self.step(job, f"Getting {self.apps[a]['name']} ready")
                self.make_image(spec["image"], spec["made"])

    def make_image(self, name, packages):
        """For a program that Ubuntu has, but nobody offers as an image."""
        half = name.split(":")[0] + "-new"
        engine.pull(BASE, lambda _: None)
        engine.command(["rm", "-f", half])
        worked, text = engine.command(["run", "--name", half, BASE, "sh", "-c", f"export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq --no-install-recommends {' '.join(packages)} && rm -rf /var/lib/apt/lists/*"], timeout=900)
        if worked:
            worked, text = engine.command(["commit", half, name], timeout=300)
        engine.command(["rm", "-f", half])
        if not worked:
            raise No(f"A part of it could not be downloaded: {text.strip()[-200:] or 'the download stopped. Look whether this computer has internet, and try again.'}")

    def do_install(self, job, plan):
        mine = job.get("left") if job.get("plan") is plan else None  # one from the line, which can be interrupted
        slow, done, failed = {}, [], job.setdefault("failed", []) if mine is not None else []
        if list(plan) == ["vpn"]:  # added by itself, so it is meant for all download apps, also those that first did without
            for own in self.state["apps"].values():
                own["vpn"] = True
        order = mine if mine is not None else sorted(plan, key=lambda a: a != "vpn")  # the VPN first, so nothing starts without it
        while order:
            a, new = self.coming(job) if mine is not None else order[0], False
            if not a:
                break
            try:
                if mine is None:
                    self.fetch(job, a)
                elif not self.fetch_in_line(job, a):
                    continue
                own = plan[a]
                with contextlib.suppress(No, engine.EngineError):
                    self.fit_owner()
                self.ready_for(a, own)
                self.step(job, f"Starting {self.apps[a]['name']}")
                new = not os.path.exists(f"{HOME}/config/{a}")
                with self.lock:
                    self.state["apps"][a] = own
                    for what in ("links", "join"):
                        self.state[what] = {k: v for k, v in self.state.get(what, {}).items() if a not in k.split()}
                    self.state.setdefault("remembered", {})[a] = {s: own["secrets"][s] for s in self.apps[a].get("secrets", []) if s in own["secrets"]}
                if new:
                    self.clear_spot(job, a)
                self.own_folders(a)
                connect.prepare(a, Box(self))
                if self.apps[a].get("mine"):
                    self.ready_mine(job, a)
                self.write_compose()
                if a == "proxy":  # what did the easy addresses in older versions, and has the port. It stops at the last moment
                    engine.command(["stop", "-t", "2", "oneclickarr-names"])
                self.up([a])
                self.save()
                done.append(a)
                if a == "proxy":
                    engine.command(["rm", "-f", "-v", "oneclickarr-names"])
                    engine.command(["rmi", "caddy:2-alpine"])  # Docker refuses it while another container uses it
                job.setdefault("undos", []).append((job["title"] if len(plan) == 1 else f"Installing {self.apps[a]['name']}", {"kind": "install", "app": a}))
            except (No, engine.EngineError) as e:
                with self.lock:
                    self.state["apps"].pop(a, None)
                    if a == "vpn":
                        self.no_tunnel()
                for (app, _), c in engine.mine(made=True).items():
                    if app == a:
                        engine.command(["rm", "-f", c["Id"]])
                if new:  # a database that was stopped while it was being made would never work again
                    with contextlib.suppress(No, engine.EngineError):
                        self.wipe(f"{HOME}/config", [a])
                self.write_compose()
                self.save()
                job["steps"][-1]["state"] = "failed"
                failed.append(f"{self.apps[a]['name']}: {e}")
                if a == "proxy":
                    engine.command(["start", "oneclickarr-names"])
            with self.lock:
                order.remove(a)
                if mine is not None:
                    self.save_line()
        for a in done:
            if a == "immich-kiosk" and not own_key(plan[a]):  # it starts once Immich, which is being installed too, has given it a key
                continue
            if self.apps[a].get("mine"):
                self.learn_mine(job, a)
            self.step(job, f"Waiting for {self.apps[a]['name']} to answer")
            if not self.wait_for(a):
                job["steps"][-1]["state"] = "failed"
                slow[a] = (job["steps"][-1], len(failed))
                if a == "vpn":
                    failed.append("The VPN does not connect. Your download apps have no internet until it does. Try another WireGuard file.")
                else:
                    failed.append(self.silent(a, f"{self.apps[a]['name']} was installed but does not answer yet."))
        if "vpn" in done:  # the download apps moved in with the VPN, so the others must learn their new address
            for a in [x for x in self.state["apps"] if self.behind_vpn(x) and x not in done and not self.state["apps"][x].get("off")]:
                self.step(job, f"Moving {self.apps[a]['name']} behind the VPN")
                self.wait_for(a)
                done.append(a)
        self.do_connect(job, done) if done else None
        for a, (step, n) in reversed(slow.items()):  # on a slow computer some needed longer. What answers by now did not fail
            if self.wait_for(a, 6):
                step["state"] = "done"
                failed.pop(n)
        for a in done:
            self.old_files_in(job, a)
        if "proxy" in done and self.care("names")["on"]:  # the names go on without a pause
            with contextlib.suppress(No):
                self.do_names(job)
        if job["steps"] and job["steps"][-1]["state"] == "now":  # this one worked, whatever went wrong before it
            job["steps"][-1]["state"] = "done"
        if order:
            raise Again
        if failed:
            raise No(" ".join(failed))

    def do_connect(self, job, names):
        """Sets the apps up and links them with each other."""
        box, here = Box(self), set(self.state["apps"])
        if self.own_tailscale():
            here.add("tailscale")
        snags, self.links = {a: [] for a in names}, self.state.setdefault("links", {})  # {"sonarr ntfy": ok, other, later or snag}
        for a in names:
            self.state["apps"][a].pop("later", None)
            self.state["apps"][a]["notes"] = []
        off = {x for x in here if self.is_off(x)}  # nothing is wrong. It is asked when it runs again
        for a in names:
            if self.needs_login(a) or a in off:
                continue
            if self.brought(a) and self.shut_until(a):
                self.state["apps"][a]["later"] = True
            elif self.brought(a):
                self.step(job, f"Getting to know {self.apps[a]['name']}")
                self.first_way_in(job, snags, a, box)
            elif a in connect.ALONE:
                self.step(job, f"Setting up {self.apps[a]['name']}")
                self.one_step(job, snags, a, connect.ALONE[a], box, self.apps[a]["name"], 1 if self.is_down(a) else 4)
        shut = {x for x in here if self.brought(x) and x in LOGIN and (self.state["apps"][x].get("refused") or any(s.startswith(f"{self.apps[x]['name']}: ") for s in (snags[x] if x in names else self.state["apps"][x].get("snags", []))))}  # their login is refused, which is said once, there
        for a, b, how in connect.pairs():
            if (a in shut or b in shut or a in off or b in off) and a in here and b in here:
                self.links[f"{a} {b}"] = "waits"
                for x in {a, b} & off:
                    self.state["apps"].get(x, {})["later"] = True
                what = f"{self.apps[a]['name']} and {self.apps[b]['name']}: "
                for own in self.state["apps"].values():
                    own["snags"] = [s for s in own.get("snags", []) if not s.startswith(what)]
            elif a in here and b in here and (a in names or b in names) and (b != "ntfy" or self.channel()) and (b != "authelia" or self.single_on()) and connect.may_link(a, b, bool(self.brought(a)), bool(self.brought(b))) and not self.needs_login(a) and not self.needs_login(b) and self.may_change(job, a, b):
                self.step(job, f"Connecting {self.apps[a]['name']} to {self.apps[b]['name']}")
                self.links[f"{a} {b}"] = self.one_step(job, snags, a if a in names else b, how, box, f"{self.apps[a]['name']} and {self.apps[b]['name']}", 1 if self.is_down(a) or self.is_down(b) else 4)
                into = self.theirs_in(a, b)
                if self.links[f"{a} {b}"] == "ok" and (job.get("kept") or {}).get(into):
                    job["kept"][into]["to"].append(b if into == a else a)
        self.tell_kept(job)
        m = self.state.get("mail")
        mark = hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16] if m else None
        for a in names:
            if a in connect.MAIL and not self.brought(a) and self.state["apps"][a].get("mailed") != mark:
                self.step(job, f"Telling {self.apps[a]['name']} how to send e-mail")
                if self.one_step(job, snags, a, lambda box, a=a: connect.MAIL[a](box, m), box, f"{self.apps[a]['name']} and e-mail") == "ok":
                    self.state["apps"][a]["mailed"] = mark
        self.people_into(job, names)
        if "uptime-kuma" in here and names and "uptime-kuma" not in names:
            self.keep_watch(job, box)
        with self.lock:
            for a in names:
                if a in self.state["apps"]:
                    self.state["apps"][a]["snags"] = snags[a]
                    with contextlib.suppress(OSError):
                        self.spare_settings(a)
            self.save()
        self.numbers.clear()

    def keep_watch(self, job, box):
        """Uptime Kuma watches every app, so it has to hear when one comes, goes or moves."""
        if self.state["apps"]["uptime-kuma"].get("off") or self.brought("uptime-kuma"):
            return
        mark = lambda: hashlib.sha256(json.dumps(connect.kuma_wants(box), sort_keys=True).encode()).hexdigest()  # noqa: E731
        with contextlib.suppress(No, LookupError, connect.Snag):
            if self.kuma_knows == mark():  # nothing came, went or moved since
                return
        self.step(job, "Telling Uptime Kuma")
        if self.one_step(job, {"uptime-kuma": []}, "uptime-kuma", connect.set_up_uptime_kuma, box, self.apps["uptime-kuma"]["name"]) == "ok":
            self.kuma_knows = mark()

    kuma_knows = None

    def is_off(self, a):
        """Did somebody stop it on purpose?"""
        own = self.state["apps"].get(a)
        if own and not own.get("off") and self.brought(a):
            with contextlib.suppress(No, LookupError, TypeError):
                return engine.inspect(self.container(a))["State"]["Status"] in ("exited", "created", "paused")
        return bool(own and own.get("off"))

    def is_down(self, a):
        """Is it stopped or falling over? Then asking it again and again only costs time."""
        return self.health.get(a, {}).get("state") in ("stopped", "problem")

    def first_way_in(self, job, snags, a, box):
        """The first question to an app from before, and whether it knows the login."""
        own, no = self.state["apps"][a], []
        own.pop("refused", None)
        if own["there"]["way"] == "none":  # it has no page, so there is nobody to ask. Whether it runs is what Docker says
            own["snags"] = [s for s in own.get("snags", []) if not s.startswith(f"{self.apps[a]['name']}: ")]
            return

        def go(box):
            try:
                connect.get_in(a, box)
            except (connect.Stranger, connect.Shut) as e:
                no.append(getattr(e, "until", 0))
                raise
        if self.one_step(job, snags, a, go, box, self.apps[a]["name"], 1 if a == "adguard" else 4) in ("snag", "later") and no:
            own["refused"] = {"until": no[-1]}

    def one_step(self, job, snags, a, how, box, what, tries=4):
        try:
            got = connect.attempt(how, box, tries)
            for own in self.state["apps"].values():  # an old complaint about this is no longer true
                own["snags"] = [s for s in own.get("snags", []) if not s.startswith(f"{what}: ")]
            return "other" if got is False else "ok"
        except connect.Apart as e:  # nothing is wrong, but the person may want to know
            job["steps"][-1]["text"] += f". Left out: {e}"
            self.state["apps"][a].setdefault("notes", []).append(str(e))
            return "other"
        except connect.Later as e:
            job["steps"][-1]["text"] += f". This goes on by itself later: {e}"
            self.state["apps"][a]["later"] = True
            log.info("%s: later. %s", what, e)
            return "later"
        except connect.Snag as e:
            job["steps"][-1]["state"] = "failed"
            for own in self.state["apps"].values():  # said once is enough
                own["snags"] = [s for s in own.get("snags", []) if not s.startswith(f"{what}: ")]
            log.warning("%s: %s", what, e)
            snags[a].append(f"{what}: {'One of them does not answer right now.' if isinstance(e, connect.Silent) and ' and ' in what else 'It does not answer right now.' if isinstance(e, connect.Silent) else e}")
            return "snag"

    def try_again(self):
        """Connections that did not work, or that wait for something, are tried again by themselves, less and less often."""
        now, names = time.time(), []
        if self.active():
            return
        if self.half_made("nextcloud") and not self.state["apps"]["nextcloud"].get("redone"):
            self.queue("Finishing the setup of Nextcloud", lambda job: (self.start_over_app(job, "nextcloud"), self.do_connect(job, ["nextcloud"]), self.old_files_in(job, "nextcloud")), ["nextcloud"])
            return
        for a, own in self.state["apps"].items():
            if not (own.get("snags") or own.get("later")):
                self.tries.pop(a, None)
            elif self.health.get(a, {}).get("state") == "running":
                if self.shut_until(a):
                    continue
                no = own.get("refused")  # the same wrong password again would only close the door for longer
                count, when = self.tries.setdefault(a, (0, 0) if no and no["until"] else (3, now + 3600) if no else (0, now + 180))
                if now > when:
                    names.append(a)
                    self.tries[a] = (count + 1, now + min(300 * 3 ** count, 6 * 3600))
        up = {a for a in self.state["apps"] if self.health.get(a, {}).get("state") == "running"}  # a link that is new in this version
        names += [a for a, b, _ in connect.pairs() if a in up and b in up and a not in names and f"{a} {b}" not in self.state.get("links", {}) and (b != "ntfy" or self.channel()) and connect.may_link(a, b, bool(self.brought(a)), bool(self.brought(b))) and not self.needs_login(a) and not self.needs_login(b) and not (self.state["apps"][a].get("alone") and self.brought(a))]
        if names:
            self.queue("Trying the open connections again", lambda job: self.do_connect(job, [a for a in dict.fromkeys(names) if a in self.state["apps"]]), quiet=True)

    def do_plugin(self, job, a, plugin, on):
        way, box, name = plugins.WAYS[a], Box(self), self.apps[a]["name"]
        known = {p["id"]: p for p in self.apps[a]["plugins"]["list"]}
        missed = []
        connect.attempt(lambda b: way.there(b, [plugin]), box)  # right after a start it can take a moment
        for one in [known[i] for i in plugin.get("with", []) if on] + [plugin]:  # the ones it needs come first
            self.step(job, f"Adding {one['name']} to {name}" if on else f"Taking it out of {name}")
            try:
                if not on:
                    way.remove(box, one)
                elif one["id"] not in way.there(box, [one]):
                    way.add(box, one)
            except (connect.Snag, Refused, KeyError, ValueError, TypeError, IndexError, OSError) as e:
                why = str(e) if isinstance(e, connect.Snag) else f"{name} said: {connect.plain(e)[:240]}"
                if one is plugin:
                    raise No(why) from e
                job["steps"][-1]["state"] = "failed"
                missed.append(f"{one['name']} is still missing. {why}")
        job["undo"] = {"kind": "plugin", "app": a, "plugin": plugin["id"], "on": on}
        if way.restart:
            self.step(job, f"Starting {name} again, so it takes effect")
            engine.command(["restart", self.container(a)], timeout=90)
        with self.lock:
            self.save()
        if not self.wait_for(a):
            raise No(f"{name} does not answer after this change. Its log says why.")
        if on and plugin.get("with"):
            self.step(job, f"Setting up {plugin['name']}")
            try:
                way.after(box, plugin)
            except connect.Snag as e:
                job["steps"][-1]["state"] = "failed"
                missed.append(str(e))
            else:
                job["steps"][-1]["state"] = "done"
        if missed:
            raise No(f"{plugin['name']} is added, but not everything worked. {' '.join(missed)} To try again, press Add there, or Connect in the settings of {name}.")

    def do_extra_out(self, job, a, plugin):
        self.step(job, f"Taking it out of {self.apps[a]['name']}")
        way = plugins.WAYS[a]
        way.extra_out(Box(self), plugin)
        if way.restart:
            self.step(job, f"Starting {self.apps[a]['name']} again, so it takes effect")
            engine.command(["restart", self.container(a)], timeout=90)
            if not self.wait_for(a):
                raise No(f"{self.apps[a]['name']} does not answer after this change. Its log says why.")

    def do_change(self, job, a, options, found, port, via):
        own = self.state["apps"][a]
        was = {"kind": "change", "app": a, "options": dict(own.get("options", {})), "port": own["port"], "vpn": own.get("vpn", True), "secrets": {k: own.get("secrets", {}).get(k) for k in found}}
        moved = via != own.get("vpn", True)
        self.step(job, "Saving")
        with self.lock:
            own.update(options=options, port=port, vpn=via, off=False)
            own.setdefault("secrets", {}).update(found)
            now = next((p for p in own.get("places", []) if p["id"] == own.get("place")), None)
            if now and found:  # a new file for the VPN server that is in use, see monitor.py
                now["values"] = dict(found)
                now.pop("where", None)
            if a in connect.PREPARE and not self.brought(a):
                connect.PREPARE[a](Box(self))
            self.save()
        self.write_compose()
        self.step(job, f"Starting {self.apps[a]['name']} with the new settings")
        job["undo"] = was
        if moved:
            engine.command(["rm", "-f", f"oneclickarr-{a}"])
        self.up([a] + (["vpn"] if moved and "vpn" in self.state["apps"] else []))
        self.clear_tunnel()
        self.step(job, "Waiting for an answer")
        if not self.wait_for(a):
            raise No(self.silent(a, "The new settings are saved, but it does not answer yet."))
        self.do_connect(job, [a])

    def do_refresh(self, job):
        self.step(job, "Starting your apps with the new settings")
        self.write_compose()
        on = [a for a, own in self.state["apps"].items() if not own.get("off") and not own.get("there")]
        try:
            self.up(on)
        except No:  # one that can't start must not hold up the others
            failed = []
            for a in on:
                try:
                    self.up([a])
                except No as e:
                    failed.append(f"{self.apps[a]['name']}: {e}")
            if failed:
                raise No(" ".join(failed)) from None

    def do_power(self, job, a, what):
        self.step(job, "One moment")
        own = self.state["apps"][a]
        moved = own.get("off") and bool(self.apps[a].get("vpn"))
        with self.lock:
            own["off"] = what == "stop"
            if what != "stop" and moved:
                own["snags"] = []
            self.save()
        if own.get("there"):
            self.power_there(a, what)
            if what != "stop":
                for c in others.followers(engine.inspect(self.container(a))["Id"]):  # they lost their network
                    if c["State"] == "running":
                        engine.command(["restart", c["Id"]], timeout=120)
                self.step(job, "Waiting for an answer")
                if not self.wait_for(a):
                    raise No(self.silent(a))
            return
        if what == "stop":
            if a == "authelia":
                self.end_single(job)
            for (app, part), c in engine.mine().items():
                if app == a or (a == "vpn" and self.behind_vpn(app)):
                    engine.command(["stop", c["Id"]], timeout=90)
            return
        self.write_compose()
        if what == "restart" and a != "vpn":
            for (app, _), c in engine.mine().items():
                if app == a:
                    engine.command(["stop", c["Id"]], timeout=90)
        self.up([a], fresh=a == "vpn")
        self.step(job, "Waiting for an answer")
        if not self.wait_for(a):
            raise No(self.silent(a))
        if moved or a == "authelia":  # the VPN may have come or gone while it was off, which changes its address
            self.do_connect(job, [a])
        else:
            self.people_into(job, [a])
            self.save()

    def back_up(self, a):
        """Keeps a copy of an app's settings, the two newest per app."""
        name = f"{HOME}/backups/{a}-{time.strftime('%Y%m%d-%H%M%S')}.tgz"
        with tarfile.open(name + ".new", "w:gz", compresslevel=3) as tar:
            tar.add(f"{HOME}/config/{a}", arcname=a, filter=lambda t: None if t.name.split("/")[-1] in SKIP_BACKUP or not (t.isreg() or t.isdir() or t.issym()) else t)
        os.chmod(name + ".new", 0o600)
        os.replace(name + ".new", name)
        mine = sorted(f for f in os.listdir(f"{HOME}/backups") if re.fullmatch(re.escape(a) + r"-\d{8}-\d{6}\.tgz", f))
        for old in mine[:-2]:
            os.unlink(f"{HOME}/backups/{old}")
        return name

    def do_update(self, job, names, alone=False):
        """alone: at night, when nobody asked. Then a version that did not work is not tried again."""
        failed, job["quiet"] = [], True  # each app that really changes gets a line of its own in the history
        for a in names:
            own = self.state["apps"][a]
            if own.get("there"):
                try:
                    if self.update_there(job, a, alone):
                        job.setdefault("undos", []).append((f"Updating {self.apps[a]['name']}", None))
                except (No, engine.EngineError) as e:
                    if job["steps"][-1]["state"] == "now":
                        job["steps"][-1]["state"] = "failed"
                    failed.append(str(e) if self.apps[a]["name"] in str(e) else f"{self.apps[a]['name']}: {e}")
                continue
            before = {part: own.get("images", {}).get(part) and engine.image_id(own["images"][part]) or engine.image_id(image) for part, image in self.images(a).items()}
            running = {part: c["ImageID"] for (app, part), c in engine.mine().items() if app == a}
            before.update(running)
            self.fetch(job, a)
            if own.get("off"):  # stays stopped, and uses the new version from its next start
                own.pop("images", None)
                own["updated"] = int(time.time())
                self.write_compose()
                self.save()
                continue
            if {part: engine.image_id(image) for part, image in self.images(a).items()} == before:
                job["steps"][-1]["text"] = f"{self.apps[a]['name']} already has the newest version"
                with self.lock:
                    own.pop("images", None)
                    own["updated"] = int(time.time())
                    self.save()
                continue
            if alone and set(own.get("bad", [])) & {engine.image_id(image) for image in self.images(a).values()}:
                job["steps"][-1]["text"] = f"{self.apps[a]['name']} waits for a better version than the newest one"
                continue
            try:
                photos = self.photos_before(job) if a == "immich" else None
            except No as e:
                job["steps"][-1]["state"] = "failed"
                failed.append(f"{self.apps[a]['name']} was left as it is. {e}")
                continue
            self.step(job, f"Saving a copy of {self.apps[a]['name']}'s settings")
            for (app, _), c in engine.mine().items():
                if app == a:
                    engine.command(["stop", c["Id"]], timeout=90)
            copy = self.back_up(a)
            self.step(job, f"Starting the new {self.apps[a]['name']}")
            own.pop("images", None)
            self.write_compose()
            try:
                self.up([a], fresh=a == "vpn")
                if not self.wait_for(a, 300):
                    raise No("no answer")
                if photos:
                    self.photos_after(job, photos)
                own["updated"] = int(time.time())
                own.pop("bad", None)
                keep = self.care("history")["on"]
                if keep:
                    self.keep_old(job, a, before, copy, photos and photos["count"])
                for image in before.values():  # old downloads take a lot of room. Docker keeps what is still in use.
                    if not keep and image and image not in [engine.image_id(i) for i in self.images(a).values()]:
                        engine.command(["rmi", image])
            except No as e:
                job["steps"][-1]["state"] = "failed"
                own["bad"] = sorted({i for i in (engine.image_id(image) for image in self.images(a).values()) if i and i not in before.values()})
                self.step(job, f"Going back to the old {self.apps[a]['name']}")
                back = self.go_back(a, before, copy)
                job["steps"][-1]["state"] = "done" if back else "failed"
                failed.append(f"The new version of {self.apps[a]['name']} {f'did not show all your photos. {e} No file was deleted. So' if isinstance(e, Missing) else 'did not start, so'} " + ("the old one is running again with its old settings." if back else "OneClickarr put the old one back, but that does not answer yet either. Its Log tab may say why."))
            self.save()
        if failed:
            raise No(" ".join(failed))

    def go_back(self, a, before, copy):
        for (app, _), c in engine.mine().items():
            if app == a:
                engine.command(["rm", "-f", c["Id"]])
        keep = {}
        for part, image in before.items():
            if image:
                keep[part] = f"oneclickarr-kept/{a}-{part}:old"
                engine.command(["tag", image, keep[part]])
        try:
            self.swap_config(a, copy)
        except No:
            self.up([a])
            raise
        self.state["apps"][a]["images"] = keep
        self.write_compose()
        self.up([a])
        return self.wait_for(a)

    def do_remove(self, job, a):
        if a not in self.state["apps"]:  # pressed twice
            return
        self.not_from_before(a, "Press Let go instead")
        if a == "authelia":
            self.end_single(job)
        self.names_rest(job, a)
        self.step(job, f"Removing {self.apps[a]['name']}")
        with contextlib.suppress(Refused):
            connect.unlink(a, Box(self))
        behind = [x for x in self.state["apps"] if self.behind_vpn(x)] if a == "vpn" else []
        for (app, _), c in engine.mine().items():
            if app == a or app in behind:
                engine.command(["stop", c["Id"]], timeout=90)
                worked, text = engine.command(["rm", "-fv", c["Id"]])
                if not worked:
                    raise No(f"Docker could not remove it: {text[-300:]}")
        with self.lock:
            job["undo"] = {"kind": "remove", "app": a, "own": self.state["apps"][a]}
            own = self.state["apps"].pop(a).get("secrets", {})
            self.state.setdefault("remembered", {})[a] = {s: own[s] for s in self.apps[a].get("secrets", []) if s in own}
            self.save()
        self.write_compose()
        if job["undo"]["own"].get("locked") and self.proxy_up():  # it gives the number back
            with contextlib.suppress(No):
                self.up(["proxy"])
        self.health.pop(a, None)
        self.numbers.pop(a, None)
        if "uptime-kuma" in self.state["apps"]:
            self.keep_watch(job, Box(self))
        if behind:  # never let them go online without the VPN before the person says so
            with self.lock:
                for x in behind:
                    self.state["apps"][x].update(off=True, snags=["Is stopped, because its VPN was removed. Press Start to use it without a VPN."])
                self.save()
        if a in connect.SORTS or a in connect.DOWN:
            self.numbers.clear()

    def do_delete(self, job, a, forever=True):
        """forever: False puts it in the trash for some time, when the person has that switched on."""
        name, box, forever, was = self.apps[a]["name"], Box(self), forever or not self.care("trash")["on"], self.state["apps"].get(a)
        if a in self.state["apps"]:
            others = [(other, how) for other, how in connect.traces(a) if other in self.state["apps"]]
            if others:
                self.step(job, f"Taking {name} out of your other apps")
            for other, how in others:
                try:
                    how(box)
                except Exception as e:  # the other app may be stopped or changed by hand, which must not keep this one alive
                    log.info("%s still lists %s: %s", other, a, e)
                    note = f"Still lists {name}, which you deleted. Remove it there yourself."
                    self.state["apps"][other]["snags"] = [s for s in self.state["apps"][other].get("snags", []) if s != note] + [note]
            if a == "tailscale" and forever:  # so this computer also disappears from the person's list there
                engine.command(["exec", "oneclickarr-tailscale", "tailscale", "logout"], timeout=30)
            images = set(self.images(a).values()) | {i for i in self.state["apps"][a].get("images", {}).values() if i}
            self.do_remove(job, a)
            if a in ("komga", "kavita") and "komf" in self.state["apps"]:
                with contextlib.suppress(connect.Snag, Refused):
                    connect.link_komf(a, box)
        else:
            images = set(self.images(a).values())
        if not forever:
            self.step(job, "Putting its settings in the trash")
            self.into_trash(job, a, was)
            with self.lock:
                self.state.get("remembered", {}).pop(a, None)
                self.state.get("numbers", {}).pop(a, None)
                self.people_out(a)
                self.save()
            self.free_images(job, images)
            return
        job.pop("undo", None)
        self.step(job, "Deleting its settings and saved copies")
        # As root in a container of its own, because apps keep files that belong to other users
        self.wipe(f"{HOME}/config", [a])
        shutil.rmtree(f"{HOME}/backups/spare/{a}", ignore_errors=True)
        if self.apps[a].get("leftovers"):
            self.wipe(self.state["settings"]["data"], self.apps[a]["leftovers"])
        if self.apps[a].get("set_aside"):  # files the person keeps, but which would be in the way of a new installation
            self.set_aside(self.state["settings"]["data"], self.apps[a]["set_aside"])
        for f in os.listdir(f"{HOME}/backups"):
            if re.fullmatch("(fix-)?" + re.escape(a) + r"-\d{8}-\d{6}\.tgz(\.new)?", f):
                os.unlink(f"{HOME}/backups/{f}")
        if os.path.exists(f"{HOME}/config/{a}"):
            raise No(f"{name} is gone, but its settings could not be deleted. They are in {HOME}/config/{a}.")
        with self.lock:
            self.state.get("remembered", {}).pop(a, None)
            self.people_out(a)
            self.save()
        self.free_images(job, images)

    def free_images(self, job, images):
        self.step(job, "Freeing up the space of its download")
        used = {i for other in self.state["apps"] for i in self.images(other).values()}
        for image in images - used:
            engine.command(["rmi", image])  # Docker refuses this by itself when something else on the computer uses it

    def do_switch(self, job, *_):
        if "tailscale" in self.state["apps"] and self.own_tailscale():
            self.do_delete(job, "tailscale")
        self.switching = False  # not after a failure, or it would try again without end

    def wipe(self, folder, names):
        """Deletes things in a folder. The names come from the catalog, never from the page."""
        worked, text = self.in_folder(folder, "rm -rf -- " + " ".join(names))
        if not worked:
            raise No(f"Some of its files could not be deleted: {text[-300:]}")

    def set_aside(self, folder, name):
        new = f"{name}-old-{time.strftime('%Y-%m-%d')}"
        worked, text = self.in_folder(folder, f'[ -d {name} ] || exit 0; new={new}; n=2; while [ -e "$new" ]; do new={new}-$n; n=$((n+1)); done; mv {name} "$new"; echo "now $new"')
        if not worked:
            raise No(f"The folder {name} could not be renamed: {text[-300:]}")
        found = re.search(r"now ([\w.-]+)", text)
        return found and found[1]

    def in_folder(self, folder, script):
        return engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *self.mount(folder), IMAGE, "-c", f"cd /x && {script}"])

    def close_config(self):
        """The settings of the apps hold their keys and passwords. Other accounts on this computer can't look in, only the owner's."""
        with contextlib.suppress(OSError):  # some drives know no rights
            os.chown(f"{HOME}/config", -1, int((self.state["settings"] or {}).get("gid") or os.environ.get("OWNER_GID") or 0))
            os.chmod(f"{HOME}/config", 0o750)

    def move_in(self):
        """Settings of older versions that are kept in another place now."""
        kiosk = self.state["apps"].get("immich-kiosk")
        if kiosk:
            kiosk.setdefault("secrets", {}).setdefault("immich", kiosk.get("options", {}).pop("key", ""))
        ntfy = self.state["apps"].get("ntfy")
        if ntfy and not ntfy.get("there") and "channel" not in ntfy:  # everything went to a topic that anybody could guess
            ntfy["channel"], ntfy["last_words"] = {"topic": connect.new_topic(), "token": "", "former": [connect.OLD_TOPIC]}, True
            ntfy["moved"] = True
            self.save()

    def retire(self):
        """Takes away apps that a newer OneClickarr no longer has. Their settings stay in the config folder."""
        gone = [a for a in self.state["apps"] if a not in self.apps]
        if not gone:
            return
        for (app, _), c in engine.mine(made=True).items():
            if app in gone:
                engine.command(["rm", "-fv", c["Id"]], timeout=90)
        for a in gone:
            log.info("%s is no longer part of OneClickarr", a)
            self.state["apps"].pop(a)
        self.save()
        self.write_compose()

    @staticmethod
    def drop_old_self():
        """Every update of OneClickarr leaves its program of before behind, 130 MB each time."""
        engine.tidy_brief()
        worked, text = engine.command(["images", "-q", "--filter", "dangling=true", "--filter", "label=com.docker.compose.project=oneclickarr"])
        for old in dict.fromkeys(text.split()) if worked else ():
            engine.command(["rmi", old])  # Docker refuses it for one that is still in use

    def catch_up(self):
        """After an update of OneClickarr some apps may be described differently. Those start again once, the others go on."""
        late = threading.Timer(300, self.drop_old_self)
        late.daemon = True
        late.start()
        sums = hashlib.sha256()
        for name in sorted(["catalog.py", "connect.py", "people.py", "proxy.py", "single_apps.py", *(os.path.join(a, "app.json") for a, app in self.apps.items() if not app.get("mine"))]):
            with open(os.path.join(os.path.dirname(__file__) if name.endswith(".py") else catalog.HERE, name), "rb") as f:
                sums.update(f.read())
        now = sums.hexdigest()
        if self.state.get("version") == now or self.state.get("look_only"):
            return

        def work(job):
            self.do_refresh(job)
            on = [a for a, own in self.state["apps"].items() if not own.get("off")]
            self.step(job, "Waiting for your apps to answer")
            up, end = [], time.time() + 150
            while time.time() < end and len(up) < len(on):
                time.sleep(3)
                self.look(on)
                up = [a for a in on if self.health.get(a, {}).get("state") == "running"]
                if end - time.time() < 90 and not any(self.health.get(a, {}).get("state") == "starting" for a in on):
                    break  # the others are not going to answer
            self.do_connect(job, up)  # a newer version may know more links between them
            if self.state.get("names", {}).get("told") and "proxy" in up:
                with contextlib.suppress(No, connect.Snag, Refused, engine.EngineError):  # the entries stay as they are, and Settings tells
                    self.do_names(job)
            self.state["version"] = now
            self.save()
        self.pass_by()
        if self.state["apps"]:
            self.queue("Getting your apps ready for this version", work, quiet=True)
        else:
            self.state["version"] = now
            self.save()

    # ---- Looking after things ----

    def look(self, only=None):
        """Finds out how the apps are doing. only: just these."""
        everything = engine.recent()
        found = engine.mine(everything)
        self.others = {o["name"]: o for o in others.find(self.apps, everything)}
        self.here = {n.lstrip("/"): a for (a, _), c in found.items() for n in c.get("Names") or []}
        self.running = {c["Id"]: a for (a, _), c in found.items() if c["State"] == "running"} | {o["id"]: f"other {o['name']}" for o in self.others.values() if o["state"] != "stopped"}

        def one(a):
            parts = {a: found.get((a, a))} if self.brought(a) else {part: found.get((a, part)) for part in catalog.parts_of(self.apps[a], self.state["apps"][a])}
            states = [c["State"] if c else "missing" for c in parts.values()]
            sick = any(c and "(unhealthy)" in c.get("Status", "") for c in parts.values())
            main = parts[a]
            if "restarting" in states or "dead" in states:
                state = "problem"
            elif any(s in ("exited", "created", "missing", "paused") for s in states):
                state = "stopped" if main is None or main["State"] != "running" else "problem"
            elif not self.apps[a].get("answers"):  # nothing to ask, so go by Docker's own check
                state = "starting" if "health: starting" in main["Status"] else "problem" if sick else "running"
            else:
                state = "running" if self.answers(a) else "problem" if sick else "starting"
                if self.behind_vpn(a) and state != "running":
                    state = "problem"
            if state == "starting" and main and re.match(r"Up (\d+ (hours?|days?|weeks?|months?)|About an hour|[5-9] minutes|\d\d minutes)", main["Status"]):
                state = "problem"
            self.set_health(a, state)
        with contextlib.suppress(KeyError):  # an app that was removed right now
            list(self.lookers.map(one, [a for a in list(self.state["apps"] if only is None else only) if a in self.state["apps"]]))
        self.changed()

    def mend(self):
        """Apps behind the VPN lose their network when the VPN starts again by itself. This starts them again too."""
        with self.lock:
            if self.active() or "vpn" not in self.state["apps"]:
                return
        found = engine.mine(engine.recent())
        tunnel = found.get(("vpn", "vpn"))
        if not tunnel or tunnel["State"] != "running":
            return
        since = engine.inspect(tunnel["Id"])["State"]["StartedAt"]
        for a, own in list(self.state["apps"].items()):
            c = found.get((a, a))
            if c and self.behind_vpn(a) and not own.get("off") and (c["State"] == "exited" or engine.inspect(c["Id"])["State"]["StartedAt"] < since):
                log.info("Starting %s again, because the VPN started again", a)
                engine.command(["restart", c["Id"]], timeout=90)

    def answers(self, a):
        path = self.apps[a].get("answers")
        if not path:
            return True
        try:
            got = ask(Box(self).url(a) + path, timeout=5, ok=False, headers={"Accept": "*/*"})
            return got.status < 500 and not (a == "nextcloud" and re.search(r'"installed":\s*false', got.body))  # it answers, but its own first setup did not finish
        except Refused:
            return False

    def measure(self):
        """Processor, memory, network and disks of the whole computer."""
        now, before = time.time(), self.samples.get("machine")
        with open("/proc/stat", encoding="ascii") as f:
            ticks = [int(v) for v in f.readline().split()[1:9]]
        with open("/proc/meminfo", encoding="ascii") as f:
            memory = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
        with open("/proc/uptime", encoding="ascii") as f:
            uptime = float(f.read().split()[0])
        moved = self.traffic()
        out = {"memory": round((memory["MemTotal"] - memory["MemAvailable"]) / 1e7) * 10 ** 7, "memory_all": memory["MemTotal"], "uptime": int(uptime // 60 * 60), "cores": os.cpu_count()}
        if before:
            total = sum(ticks) - sum(before["ticks"])
            idle = ticks[3] + ticks[4] - before["ticks"][3] - before["ticks"][4]
            out["cpu"] = round(100 * (1 - idle / total), 1) if total > 0 else 0
            if moved and before["moved"]:
                out["net_down"], out["net_up"] = (max(0, int((m - b) / (now - before["at"]))) for m, b in zip(moved, before["moved"]))
        self.samples["machine"] = {"ticks": ticks, "at": now, "moved": moved}
        if self.state["settings"] and now - self.disks_at > 20:
            self.disks_at, self.raid = now, drives.raid()
            self.aside("disks", self.look_at_disks)
        out["disks"] = self.disks_now
        heat = self.heat()
        if heat:
            out["heat"] = heat
        self.machine = out

    def look_at_disks(self):
        """A NAS that is gone holds up whoever asks how full it is. Then only this waits, and the last numbers stay."""
        self.disks_now = self.disks()
        self.machine = {**self.machine, "disks": self.disks_now}
        self.changed()

    @staticmethod
    def traffic():
        """Bytes in and out of the network card that leads to the internet."""
        with contextlib.suppress(OSError, StopIteration, ValueError):
            with open(f"{HOST}/proc/1/net/route", encoding="ascii") as f:
                card = next(line.split()[0] for line in list(f)[1:] if line.split()[1] == "00000000")
            with open(f"{HOST}/proc/1/net/dev", encoding="ascii") as f:
                line = next(line for line in f if line.strip().startswith(card + ":")).split(":")[1].split()
            return int(line[0]), int(line[8])
        return None

    def disks(self):
        out, seen = [], set()
        s = self.state["settings"]
        for name, path in [("Media", s["data"]), *(({"tv": "TV shows", "cloud": "Nextcloud"}.get(k, k.capitalize()), p) for k, p in s.get("places", {}).items()), ("Apps", HOME), *((k.capitalize() if k != "tv" else "TV shows", p) for p, k in self.outer.items())]:
            if path.startswith("@"):
                room = self.rooms.get("@" + drives.split(path)[0], {})
                if room.get("size") and drives.split(path)[0] not in seen:
                    seen.add(drives.split(path)[0])
                    out.append({"name": name, "path": self.state["drives"][drives.split(path)[0]]["name"], "free": room["free"], "size": room["size"]})
                continue
            with contextlib.suppress(OSError):
                at = HOST + real(path)
                room, device = outside.statvfs(at), os.stat(at).st_dev
                if device not in seen:
                    seen.add(device)
                    out.append({"name": name, "path": path, "free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize})
        return out

    @staticmethod
    def heat():
        with contextlib.suppress(OSError, ValueError):
            for zone in sorted(os.listdir("/sys/class/thermal")):
                with open(f"/sys/class/thermal/{zone}/type", encoding="ascii") as f:
                    kind = f.read().strip()
                if kind in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal", "k10temp"):
                    with open(f"/sys/class/thermal/{zone}/temp", encoding="ascii") as f:
                        return round(int(f.read()) / 1000)
        return None

    def ask_address(self):
        """The address others see behind the VPN."""
        if self.tunnel():
            self.vpn_ip = next((v["ip"] for v in self.already["vpn"] if v["name"] == self.tunnel()), None)
        elif self.health.get("vpn", {}).get("state") != "running":
            self.vpn_ip = None
        else:
            worked, text = engine.command(["exec", self.container("vpn"), "cat", "/tmp/gluetun/ip"], timeout=10)
            self.vpn_ip = text.strip() if worked and re.fullmatch(r"[0-9a-f.:]{3,45}", text.strip()) else None

    def own_tailscale(self, peers=False):
        """What the Tailscale of the computer itself says, when it has one apart from OneClickarr that is switched on and signed in."""
        for path in ("run/tailscale/tailscaled.sock", "var/snap/tailscale/common/socket/tailscaled.sock"):
            got = ask_socket(f"{HOST}/{path}", f"/localapi/v0/status{'' if peers else '?peers=false'}")
            if got and got.get("BackendState") == "Running":
                return got
        with contextlib.suppress(engine.EngineError, ValueError):  # or in a container that somebody made for the whole computer
            name = others.tailscale_there()
            worked, text = engine.command(["exec", name, "tailscale", "status", "--json", *([] if peers else ["--peers=false"])], timeout=10) if name else (False, "")
            got = json.loads(text) if worked else {}
            if got.get("BackendState") == "Running":
                return got
        return None

    def look_at_tailscale(self, now):
        """Each question starts a program, so once everything works it is only asked now and then."""
        near = now - self.near < 30  # the page shows something about it
        looks = time.time() - self.on_status < 30 and "devices" not in (self.state.get("board") or {}).get("away", [])  # the widget with the devices is open
        if now - self.tail_seen > ((60 if looks else 120) if self.tailnet and self.tailnet["on"] else 8 if near else 60):
            self.tail_seen = now
            self.tailnet = self.ask_tailscale(looks)
        whole = self.far and self.far["route"] == self.far["names"] == "ok"
        if now - self.far_seen > (12 if near and not whole else 300) or self.tailnet and self.tailnet["on"] and self.far is None and near and now - self.far_seen > 4:
            self.far_seen = now
            self.far = self.look_far()

    def ask_tailscale(self, peers=False):
        """Is this server signed in to Tailscale, what is it called there, and which devices are online (peers)?"""
        own, got = self.own_tailscale(peers), None
        host = "tailscale" not in self.state["apps"]
        if host:
            got = own
        elif self.health.get("tailscale", {}).get("state") == "running":
            worked, text = engine.command(["exec", "oneclickarr-tailscale", "tailscale", "status", "--json", *([] if peers else ["--peers=false"])], timeout=10)
            with contextlib.suppress(ValueError):
                got = json.loads(text) if worked else None
        if not got:
            return None
        account = lambda t: (t.get("CurrentTailnet") or {}).get("Name")  # noqa: E731
        if own and not host and (got.get("BackendState") != "Running" or account(own) == account(got)) and not self.switching and not self.state.get("look_only"):
            self.switching = True  # one is enough, and the one of the computer itself was there for more than this
            self.queue("Switching to the Tailscale of this computer", self.do_switch, ["tailscale"])
        todo = []
        if got.get("BackendState") != "Running":
            link = got.get("AuthURL") or ""
            waits = got.get("BackendState") in ("NeedsLogin", "NeedsMachineAuth")
            if waits and not link and time.time() - self.asked_in > 45:  # it was started again since, or its sign-in ran out
                self.asked_in = time.time()
                connect.set_up_tailscale(Box(self))
            if waits:
                todo = ["Sign in once, and you can reach your apps from anywhere."]
            self.numbers["tailscale"] = {"show": [], "todo": todo}
            return {"on": False, "host": False, "login": link if re.fullmatch(r"https?://[\w.:/-]+", link) else None, "waits": waits}
        me = got.get("Self") or {}
        address = next((i for i in me.get("TailscaleIPs") or [] if ":" not in i), None)
        full = (me.get("DNSName") or "").rstrip(".")
        names = [n for n in (full, full.split(".")[0], address) if n]
        ends = me.get("KeyExpiry")
        if ends:
            ends = int(feeds.seconds(ends))
            if ends - time.time() < 21 * 86400:
                todo = ["Its sign-in ends soon. Turn off key expiry for this computer on Tailscale's website."]
        if not host:
            self.numbers["tailscale"] = {"show": [], "todo": todo}
        if names != self.state.get("tailnet_names"):  # some apps only answer to names they know
            with self.lock:
                self.state["tailnet_names"] = names
                self.save()
            picky = [a for a in ("nextcloud", "sabnzbd") if a in self.state["apps"] and not self.brought(a)]
            if picky:
                self.queue("Connecting Tailscale", lambda job: self.do_connect(job, picky), picky, quiet=True)
        magic = (got.get("CurrentTailnet") or {}).get("MagicDNSEnabled")
        return {"on": True, "host": host, "name": full if magic else address, "ip": address, "ends": ends or None, "devices": widgets.devices(got) if peers else (self.tailnet or {}).get("devices")}

    def watch(self):
        """Looks closely while a page is open, and rarely when nobody looks: the apps should get the computer, not OneClickarr.

        Most of what happens is not found by looking. Docker tells it, see listen in live.py.
        """
        looked = eyed = tended = seen = address = 0
        placed = time.time() - 570
        while True:
            now, slow = time.time(), self.slow()
            open_page, ready = now - self.watched < 30, bool(self.state["settings"])
            try:
                if self.moved:
                    time.sleep(0.25)  # it rarely stays at one: an update stops, removes, makes and starts
                    names = {self.moved.popleft() for _ in range(len(self.moved))}
                    self.look([a for a in list(self.state["apps"]) if any(self.belongs(n, a) for n in names)])
                    if any(not n.startswith("oneclickarr") for n in names):
                        tended = min(tended, now - 55)  # somebody changed a container of their own
                if self.came or now - looked > (20 * slow if open_page else 60):
                    self.came, looked, eyed = False, now, now
                    self.look()
                elif open_page and now - eyed > 2 * slow:
                    eyed, starting = now, [a for a, h in list(self.health.items()) if h["state"] == "starting"]
                    if starting:
                        self.look(starting)
                if now - tended > 60:
                    tended = now
                    self.aside("tend", self.tend)
                if ready and now - placed > 600:
                    placed = now
                    self.aside("places", self.look_at_places)
                    self.aside("patches", self.look_at_patches)
                if open_page and ready:
                    if self.state.get("computers") and now - seen > 20:
                        seen = now
                        self.aside("computers", self.look_at_computers)
                    if now - address > 60:
                        address = now
                        self.aside("address", self.ask_address)
                    self.ask_around(now)
                    self.aside("tailscale", self.look_at_tailscale, now)
            except Exception:
                log.warning("Looking around failed: %s", traceback.format_exc(limit=2))
            self.poke.wait(1 if open_page else 5)
            self.poke.clear()

    def look_at_places(self):
        self.outer = self.library_places()
        self.look_at_shelves()
        self.look_at_loads()
        self.look_at_anime()

    def finish_halves(self):
        for name in engine.halves(lambda a: self.state["apps"].get(a, {}).get("off")):
            log.info("%s was broken off while it was being renewed. It is whole again", name)

    def tend(self):
        """Once a minute: puts right what changed or broke by itself."""
        if not any(j["state"] == "running" for j in self.jobs):
            everything = engine.recent()
            self.keep_up(everything)
            self.finish(everything)
            self.tell_nextcloud()
        if self.state["settings"] and not self.state.get("look_only"):
            self.mend()
            self.mend_tunnel(engine.recent())
            self.keep_family()
            self.keep_dns()
            self.try_again()
            self.photos_wait()
            self.look_for_news()
            self.come_in()
            self.sort_anime()
            self.aftercare()
        if self.state["settings"]:
            self.look_what_works()
        with contextlib.suppress(engine.EngineError):
            self.keep_page()
        self.try_name()


    def op_beat(self, _):
        """See pulse.py."""
        with self.telling:
            self.view()
        return {}


class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline(9 << 20)
        try:
            ask_ = json.loads(line)
            work = getattr(self.server.desk, f"op_{ask_.get('op')}", None)
            if work is None:
                raise No("Unknown request.")
            if self.server.desk.state.get("look_only") and not allowed(ask_):
                raise No(OFF)
            by = self.server.desk.acting.who = ask_.pop("by", None)
            why = by and self.server.desk.barred(by, ask_)
            if why:
                raise No(why)
            answer = {"ok": True, **work(ask_)}
        except (No, engine.EngineError) as e:
            answer = {"ok": False, "error": str(e)}
        except Exception as e:
            log.error("Request failed: %s", traceback.format_exc())
            answer = {"ok": False, "error": f"The helper did not expect this ({type(e).__name__})."}
        with contextlib.suppress(OSError):
            self.wfile.write(json.dumps(answer).encode() + b"\n")


class Door(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    request_queue_size = 128  # several pages can ask at the same moment


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
    desk = Desk()
    safe.stop_when_told(desk.lock)

    def careful(what):
        """OneClickarr has to come up whatever happens here. Without it nobody could repair anything."""
        try:
            what()
        except Exception:
            log.exception("%s went wrong at the start", what.__name__)
    for what in (desk.finish_halves, desk.tell_page, desk.move_in, desk.retire, desk.catch_up):
        careful(what)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(DOOR)
    door = Door(DOOR, Talk)
    os.chown(DOOR, 10001, 10001)
    os.chmod(DOOR, 0o600)
    door.desk = desk
    threading.Thread(target=desk.work, daemon=True).start()
    threading.Thread(target=desk.watch, daemon=True).start()
    threading.Thread(target=desk.watch_numbers, daemon=True).start()
    threading.Thread(target=desk.listen, daemon=True).start()
    threading.Thread(target=desk.watch_drives, daemon=True).start()
    threading.Thread(target=desk.watch_nas, daemon=True).start()
    threading.Thread(target=desk.watch_backups, daemon=True).start()
    threading.Thread(target=desk.watch_power, daemon=True).start()
    threading.Thread(target=desk.watch_care, daemon=True).start()
    for what in (desk.open_family_door, desk.watch_self, desk.resume_line):
        careful(what)
    log.info("Ready")
    pulse.watch(DOOR)
    door.serve_forever(60)


if __name__ == "__main__":
    main()
