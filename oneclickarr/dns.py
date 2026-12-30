"""Encrypted DNS: nobody on the way can read or change which websites this home asks for.

AdGuard Home does the asking for every device, so it is the one place where it has to be switched on. What it used before is kept,
and comes back when the new way does not answer. The computer itself can ask AdGuard Home too, and with it every container.
"""
import contextlib
import logging
import os
import re
import secrets
import socket
import struct
import time

from . import connect, engine
from .connect import Snag
from .drives import No

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
# Every one of them two ways, both encrypted: over the port of websites, which hardly any network blocks, and over a port of its own.
# first: the plain addresses of the provider itself, only used to find its own name. own: how systemd writes it
PROVIDERS = {
    "quad9": {"name": "Quad9", "ways": ["https://dns.quad9.net/dns-query"], "spare": ["tls://dns.quad9.net"], "first": ["9.9.9.9", "149.112.112.112"], "own": ["9.9.9.9#dns.quad9.net", "149.112.112.112#dns.quad9.net"]},
    "cloudflare": {"name": "Cloudflare", "ways": ["https://cloudflare-dns.com/dns-query"], "spare": ["tls://one.one.one.one"], "first": ["1.1.1.1", "1.0.0.1"], "own": ["1.1.1.1#one.one.one.one", "1.0.0.1#one.one.one.one"]},
    "adguard": {"name": "AdGuard DNS", "ways": ["https://unfiltered.adguard-dns.com/dns-query"], "spare": ["tls://unfiltered.adguard-dns.com"], "first": ["94.140.14.140", "94.140.14.141"], "own": ["94.140.14.140#unfiltered.adguard-dns.com", "94.140.14.141#unfiltered.adguard-dns.com"]},
}
OWN = re.compile(r"(https://[a-z0-9.-]+\.[a-z0-9-]+(:\d{1,5})?/[\w./~-]*|(tls|quic)://[a-z0-9.-]+\.[a-z0-9-]+(:\d{1,5})?)", re.I)
SAFE = ("https://", "tls://", "quic://", "h3://", "sdns://")
FILE = "/etc/systemd/resolved.conf.d/oneclickarr.conf"
# Which server does Linux use now? When it is not AdGuard Home, it starts again with the first of its list
BACK = """now=$(LC_ALL=C resolvectl status --no-pager 2>/dev/null | sed -n '/^Global/,/^Link/s/.*Current DNS Server: *//p' | head -n 1)
case "$now" in ''|{at}|{at}[:#%]*) ;; *) systemctl restart systemd-resolved && echo back ;; esac"""
KEYS = ("upstream_dns", "bootstrap_dns", "fallback_dns")


def question(name, number):
    """A question for the address of a name, the way every device asks it."""
    return struct.pack("!6H", number, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack("!2H", 1, 1)


def answers(host, name=None, port=53, wait=6):
    """Is there an answer? How long it took in seconds, or None.

    Without a name it asks for one that nobody can have asked for before, so the answer can't come from memory. "There is no such name" is
    an answer too then: only somebody who reached the address books of the internet can say that."""
    fine = (0,) if name else (0, 3)
    name = name or f"check-{secrets.token_hex(6)}.example.com"
    number, began = secrets.randbelow(65536), time.time()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(wait)
            s.sendto(question(name, number), (host, port))
            got = s.recv(2048)
    except OSError:
        return None
    if len(got) < 12:
        return None
    back, flags, _, count, _, _ = struct.unpack("!6H", got[:12])
    return time.time() - began if back == number and flags & 0x8000 and flags & 0xF in fine and (count or 3 in fine) else None


def look_up(host, name, port=53, wait=2):
    """The addresses that this DNS server knows for a name, [] when it knows none, None without an answer."""
    number = secrets.randbelow(65536)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(wait)
            s.sendto(question(name, number), (host, port))
            got = s.recv(4096)
        back, flags, asked, count, _, _ = struct.unpack("!6H", got[:12])
        if back != number or not flags & 0x8000:
            return None

        def past(at):
            """Where the name that begins here ends. It can lead back to an earlier one, which is two bytes then."""
            while got[at]:
                if got[at] >= 0xC0:
                    return at + 2
                at += got[at] + 1
            return at + 1
        at, out = 12, []
        for _ in range(asked):
            at = past(at) + 4
        for _ in range(count):
            at = past(at)
            kind, _, _, size = struct.unpack("!2HIH", got[at:at + 10])
            at += 10
            if kind == 1 and size == 4:
                out.append(".".join(map(str, got[at:at + 4])))
            at += size
        return out
    except (OSError, IndexError, struct.error):
        return None


def plain_lines(upstreams):
    """The servers for everything. Lines for single domains and notes are left out."""
    return [u.strip() for u in upstreams if u.strip() and not u.lstrip().startswith(("#", "["))]


def own_lines(upstreams):
    """Lines for single domains, such as those of the home, and notes. They stay, whoever answers the rest."""
    return [u for u in upstreams if u.lstrip().startswith(("#", "["))]


def encrypted(upstreams):
    """Is every one of them asked in an encrypted way? Lines for single domains, such as those of the home, don't count."""
    plain = plain_lines(upstreams)
    return bool(plain) and all(u.startswith(SAFE) for u in plain)


class Dns:
    dns_seen = {}  # {"ok", "why", "at", "ms", "devices", "other"}

    def dns_wanted(self, care):
        """What AdGuard Home has to be told."""
        if care["with"] == "own":
            if not OWN.fullmatch(care["address"]):
                raise No("This is not an address for encrypted DNS. It starts with https:// or tls://, and your provider shows it on its website.")
            return {"upstream_dns": [care["address"]], "bootstrap_dns": PROVIDERS["quad9"]["first"], "fallback_dns": []}
        p = PROVIDERS[care["with"]]
        return {"upstream_dns": p["ways"], "bootstrap_dns": p["first"], "fallback_dns": p["spare"]}

    def op_dns(self, ask_):
        """Switches it on together with what it needs, or looks whether it works."""
        if ask_.get("what") == "test":
            self.look_at_dns()
            self.changed()
            return {}
        if ask_.get("what") != "on":
            raise No("Unknown request.")
        if self.state.get("look_only"):
            raise No("“Only look for now” is on, so nothing is changed.")
        new = {**self.care("dns"), "with": ask_.get("with") or "quad9", "address": str(ask_.get("address") or "").strip(), "on": True}
        if new["with"] not in (*PROVIDERS, "own"):
            raise No("Pick one from the list.")
        if self.able("names") is False:
            raise No(self.state["able"]["got"]["names"]["why"])
        self.dns_wanted(new)
        own = self.state["apps"].get("adguard")
        if not self.care("dns")["on"]:
            self.dns_theirs = self.find_dns(engine.containers())
            if self.dns_theirs and self.dns_theirs["chosen"]:
                if ask_.get("over") is not True:
                    raise No("Your AdGuard Home has its servers already, so nothing was changed.")
                new["self"] = False  # how this computer itself finds names was set up before too
        if own and not own.get("off"):
            return {"job": self.queue("Setting up encrypted DNS", lambda job: self.do_dns(job, new), ["adguard"])}
        if own:
            return {"job": self.queue("Setting up encrypted DNS", lambda job: (self.do_power(job, "adguard", "start"), self.do_dns(job, new)), ["adguard"])}
        who = self.ports_taken().get(53)
        if who:
            raise No(f"Port 53 is used by {who}, and AdGuard Home needs it. If that is another program for names, such as Pi-hole or dnsmasq, it can do encrypted DNS itself or has to be switched off first. The guide says more. Everything stays as it was.")
        plan = self.plan(["adguard"], {"adguard": ask_.get("more") or {}})
        self.place_widgets(["adguard"], ask_.get("widgets"))
        return {"job": self.queue("Installing AdGuard Home for encrypted DNS", lambda job: (self.do_install(job, plan), self.do_dns(job, new)), ["adguard"])}

    def do_dns(self, job, new):
        name = PROVIDERS[new["with"]]["name"] if new["with"] != "own" else "your provider"
        self.step(job, f"Asking {name} in an encrypted way")
        box, want = self.box(), self.dns_wanted(new)
        end = time.time() + 60
        while True:  # right after an install it needs a moment
            try:
                now = connect.adguard(box, "dns_info").json()
                break
            except (Snag, OSError):
                if time.time() > end:
                    raise No("AdGuard Home does not answer, or has another password than OneClickarr knows. Nothing was changed.") from None
                time.sleep(2)
        tried, good = {}, []
        for u in (*want["upstream_dns"], *want["fallback_dns"]):  # one at a time, because it writes them down in a form of its own
            tried[u] = connect.adguard(box, "test_upstream_dns", {"upstream_dns": [u], "bootstrap_dns": want["bootstrap_dns"], "fallback_dns": [], "private_upstream": []}).json()
            if list(tried[u].values()) == ["OK"]:
                good.append(u)
        if not good:
            log.warning("Encrypted DNS: %s", tried)
            raise No(f"{name[0].upper() + name[1:]} did not answer. Some networks, such as those of schools, companies and a few providers, block encrypted DNS. Nothing was changed, and your devices go on as before.")
        if want["upstream_dns"][0] not in good:  # only the second way gets through here
            want["upstream_dns"], want["fallback_dns"] = want["fallback_dns"], want["upstream_dns"]
        own = self.state["apps"]["adguard"]
        before = own.get("before_dns") or {k: now.get(k) or [] for k in KEYS}
        self.step(job, "Switching AdGuard Home to it")
        want["upstream_dns"] = [*own_lines(now.get("upstream_dns") or []), *want["upstream_dns"]]
        connect.adguard(box, "dns_config", want)
        if not any(self.asks_through(box) for _ in range(4)):
            connect.adguard(box, "dns_config", {k: now.get(k) or [] for k in KEYS})
            raise No("Websites could not be found this way, so AdGuard Home is back to what it used before. Nothing else was changed.")
        with self.lock:
            own["before_dns"] = before
            self.state.setdefault("care", {})["dns"] = new
            self.save()
        self.note(f"Changed a setting: Encrypted DNS, with {name}")
        if new["self"] and self.dns_can():
            self.step(job, "Letting this computer ask AdGuard Home")
            self.dns_self(True)
        self.look_at_dns()
        self.changed()

    def asks_through(self, box):
        """How long AdGuard Home needs for a new name. None: no answer."""
        host = re.sub(r"^\w+://|[:/].*$", "", box.url("adguard"))
        took = answers(host)
        if took is None:
            time.sleep(1.5)
        return took

    def use_dns(self, new, old):
        """The switch in Settings."""
        if new["on"] and not old["on"]:
            raise No("Press Set it up.")
        if not new["on"] and old["on"]:
            self.dns_self(False)
            own = self.state["apps"].get("adguard")
            before = (own or {}).get("before_dns")
            if before:
                try:
                    connect.adguard(self.box(), "dns_config", before)
                except (Snag, OSError):
                    raise No("AdGuard Home does not answer, so it can't be told. Start it first, then switch this off.") from None
                with self.lock:
                    own.pop("before_dns", None)
            self.dns_seen = {}
        elif new["on"] and new["self"] != old["self"] and not self.dns_self(new["self"]) and new["self"]:
            raise No("With this, the computer could not find websites, so it is back to what it used before.")

    # ---- This computer and its containers ----

    def dns_can(self):
        """Only where systemd keeps the list of servers, which is so on most Linux computers. Elsewhere the router does it."""
        return os.path.exists(f"{HOST}/run/systemd/resolve/stub-resolv.conf") and "127.0.0.53" in self.resolv() and not self.nas_system() and not self.state.get("look_only")

    @staticmethod
    def resolv():
        try:
            at = f"{HOST}/etc/resolv.conf"
            if os.path.islink(at):  # it leads to a place of the computer, not of this container
                at = HOST + os.path.normpath(os.path.join("/etc", os.readlink(at)))
            with open(at, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def dns_file(self):
        care = self.care("dns")
        spare = PROVIDERS[care["with"]]["own"] if care["with"] in PROVIDERS else []
        at = self.my_address()
        if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", at):
            return ""
        return f"# Made by OneClickarr: Settings, Network, Encrypted DNS\n[Resolve]\nDNS={' '.join([at, *spare])}\nDomains=~.\nDNSOverTLS=opportunistic\n"

    def dns_self(self, on):
        """The computer asks AdGuard Home, and the provider in an encrypted way when AdGuard Home is off. Goes back by itself when it does not work."""
        there = os.path.exists(HOST + FILE)
        if not on:
            return not there or self.on_host(f"rm -f {FILE} && systemctl restart systemd-resolved", 60)[0]
        text = self.dns_file()
        if not self.dns_can() or not text:
            return False
        lines = " ".join(f"'{line}'" for line in text.splitlines())
        worked, said = self.on_host(f"mkdir -p {os.path.dirname(FILE)} && printf '%s\\n' {lines} > {FILE} && chmod 644 {FILE} && systemctl restart systemd-resolved; for n in 1 2 3 4 5; do sleep 1; getent ahostsv4 example.com >/dev/null && exit 0; done; rm -f {FILE}; systemctl restart systemd-resolved; exit 7", 90)
        if not worked:
            log.warning("The computer could not find names through AdGuard Home: %s", said[-200:])
        return worked

    dns_away, dns_checked = False, 0

    def dns_back(self):
        """When AdGuard Home was slow once, Linux goes on with the spare server and never comes back by itself: no blocking, no easy addresses.

        So after every pause of AdGuard Home, and now and then, this computer is asked which one it uses."""
        since = time.time() - self.dns_checked
        if since < (60 if self.dns_away else 900) or not self.dns_seen.get("ok") or self.health.get("adguard", {}).get("state") != "running" or self.told_here() is None:
            return
        self.dns_checked, self.dns_away = time.time(), False
        at = self.my_address()
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", at):
            _, said = self.on_host(BACK.format(at=at), 60)
            if "back" in said:
                log.info("This computer asks AdGuard Home again. It had gone on with the spare server")

    # ---- Is it still so? ----

    def look_at_dns(self):
        """Asks AdGuard Home what it uses now, and whether it gets answers."""
        care, seen = self.care("dns"), {"at": int(time.time())}
        if not care["on"]:
            self.dns_seen = {}
            if self.health.get("adguard", {}).get("state") == "running":  # a new AdGuard Home is encrypted from the start, which is worth knowing
                with contextlib.suppress(Snag, OSError, ValueError):
                    self.dns_seen = {**seen, "already": encrypted(connect.adguard(self.box(), "dns_info").json().get("upstream_dns") or [])}
            return
        if self.health.get("adguard", {}).get("state") != "running":
            self.dns_seen = {**seen, "ok": False, "why": "AdGuard Home is not running."}
            return
        try:
            box = self.box()
            now = connect.adguard(box, "dns_info").json()
            stats = connect.adguard(box, "stats").json()
        except (Snag, OSError, ValueError):
            self.dns_seen = {**seen, "ok": False, "why": "AdGuard Home does not answer."}
            return
        safe, took = encrypted([*(now.get("upstream_dns") or []), *(now.get("fallback_dns") or [])]), self.asks_through(box) or self.asks_through(box)
        home = set(self.home_addresses())
        who = {ip for one in stats.get("top_clients") or [] for ip in one if ip not in home and not ip.startswith(("127.", "172.", "::1"))}
        self.dns_seen = {**seen, "ok": safe and took is not None, "ms": round(1000 * took) if took else None, "devices": len(who),
                         "why": None if safe and took is not None else "Somebody chose other servers in AdGuard Home, and those are not encrypted." if not safe else "The provider does not answer. Is the internet there? Otherwise pick another one."}

    def watch_dns(self):
        """Every few minutes, and only while it is switched on."""
        care, since = self.care("dns"), time.time() - self.dns_seen.get("at", 0)
        if not care["on"]:
            if since > 3600 and "adguard" in self.state["apps"]:
                was = self.dns_seen.get("already")
                self.look_at_dns()
                self.dns_seen.setdefault("at", int(time.time()))
                if was != self.dns_seen.get("already"):
                    self.changed()
            return
        if care["self"]:
            self.dns_back()
        if since < (300 if self.dns_seen.get("ok") else 60):
            return
        if "adguard" not in self.state["apps"]:  # it was removed
            self.dns_self(False)
            with self.lock:
                self.state["care"]["dns"] = {**care, "on": False}
                self.save()
            self.dns_seen = {}
        else:
            was = (self.dns_seen.get("ok"), self.dns_seen.get("devices"))
            self.look_at_dns()
            if care["self"] and self.dns_can() and self.not_just_now("dns", self.my_address()) and self.told_here() != self.dns_file():
                self.dns_self(True)
            if was == (self.dns_seen.get("ok"), self.dns_seen.get("devices")):
                return
        self.changed()

    @staticmethod
    def told_here():
        try:
            with open(HOST + FILE, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def dns_view(self):
        unbound = "unbound" in self.state["apps"]
        return {**{k: v for k, v in self.dns_seen.items() if k != "at"}, "can": self.dns_can(), "unbound": unbound, "theirs": None if self.care("dns")["on"] else self.dns_theirs}
