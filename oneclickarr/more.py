"""Look only, several computers on one page, easy addresses, and new versions of OneClickarr itself."""
import contextlib
import datetime
import hashlib
import hmac
import io
import logging
import os
import re
import secrets
import shutil
import tarfile
import threading
import time
import urllib.parse
import urllib.request

from . import REPO, VERSION, connect, drives, engine, outside, proxy, seal
from .care import low, within
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
RELEASES = os.environ.get("ONECLICKARR_RELEASES", "https://api.github.com/repos")
NAMES = f"{HOME}/names"
# What may be asked while OneClickarr only looks. "what" words that change something are left out.
LOOKING = {"state": None, "beat": None, "enter": None, "arrive": None, "able": None, "fits": None, "tour": None, "look": None, "picture": None, "files": None, "catalog": None, "plugins": None, "logs": None, "browse": None, "drives": None, "board": None, "check": None, "look_only": None, "glance": None, "already": ("look", "settings"), "computers": None, "setup": None, "space": None, "other": ("about", "logs", "show", "backup"), "history": (None, "list"), "backup": ("find", "sizes", "copies", "apps", "inside"), "people": (), "self": ("look", "update", "tonight", "stay"), "bell": ("seen", "clear", "back", "gone"), "patches": ("look",), "place": None, "shelf": None, "fast": ("look",)}
# Settings that only change this page, not the computer or an app
OWN_PAGE = {"live", "bell", "fits", "widgets", "whole", "self", "history", "shown", "strangers"}
OFF = "Look only is switched on, so OneClickarr changes nothing on this computer. Switch it off in Settings first."


def allowed(ask_):
    """May this be done while OneClickarr only looks?"""
    op = ask_.get("op")
    if op == "care" and ask_.get("what") == "set":
        return ask_.get("part") in OWN_PAGE
    return op in LOOKING and (LOOKING[op] is None or ask_.get("what") in LOOKING[op])


def number(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def newer(one, other):
    return number(one) > number(other)


class More(proxy.Proxy):


    # ---- Look only ----

    def op_look_only(self, ask_):
        on = ask_.get("on") is True
        if ask_.get("seen"):
            with self.lock:
                self.state.pop("harmed", None)
                self.save()
            return {}
        if on == bool(self.state.get("look_only")):
            return {}
        if ask_.get("sure") is not True and self.state["settings"]:  # page.py sets it after the password. Before the first page is done there is nothing to protect
            raise No("Type your password to switch Look only on or off.")
        if on and self.active():
            raise No("OneClickarr is busy just now. Try it again when that is done.")
        s = self.state["settings"]
        if not on and s:
            self.make_folders(s["data"], s["uid"], s["gid"])  # what the first page and a newer version left out
            for kind, path in s.get("places", {}).items():
                self.make_place(path, kind)
            with contextlib.suppress(No, engine.EngineError):
                self.fit_owner()
            self.leave_be(ask_.get("leave"))  # before anything can come in by itself
        with self.lock:
            self.state["look_only"] = on
            self.save()
        self.note(f"Look only: {'on' if on else 'off'}")
        threading.Thread(target=self.show_files, daemon=True).start()  # your folders are only for reading while it is on
        if on:
            return {}
        self.state.pop("untouched", None)
        self.aftercare_begins()
        return {"job": self.queue("Getting your folders ready", lambda job: self.start_files(), quiet=True)} if s else {}

    # ---- Several computers ----

    def op_glance(self, ask_):
        """What another OneClickarr may see of this one, with the right key."""
        shown = self.care("shown")
        if not shown["on"] or not shown["key"] or not hmac.compare_digest(str(ask_.get("key", "")).encode(), shown["key"].encode()):
            raise No("This computer does not show itself, or the code is an old one.")
        self.watched = time.time()  # so the numbers are fresh the next time
        m = self.machine
        apps = [{"id": a, "state": "off" if own.get("off") else self.health.get(a, {}).get("state")} for a, own in self.state["apps"].items()]
        return {"name": self.state["settings"]["name"], "version": VERSION, "apps": apps, "machine": {k: m.get(k) for k in ("cpu", "memory", "memory_all", "uptime", "disks", "heat")}}

    def op_computers(self, ask_):
        what, all_ = ask_.get("what"), self.state.setdefault("computers", {})
        if what == "code":
            shown = self.care("shown")
            if not shown["on"]:
                raise No("Switch it on first.")
            if ask_.get("new"):
                with self.lock:
                    self.state["care"]["shown"]["key"] = secrets.token_urlsafe(24)
                    self.save()
            host = str(ask_.get("host", ""))
            if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}(:\d{1,5})?", host):
                raise No("The address of this page can't be used for a code.")
            if host.split(":")[0] in ("localhost", "127.0.0.1"):
                at = self.home_addresses()
                host = (at[0] if at else self.state["settings"]["host"]) + (":" + host.split(":")[1] if ":" in host else "")
            return {"code": f"{host}/{self.care('shown')['key']}"}
        if what == "add":
            found = re.fullmatch(r"\s*(?:https?://)?([A-Za-z0-9.-]{1,253}(?::\d{1,5})?)/([A-Za-z0-9_-]{20,64})\s*", str(ask_.get("code", "")))
            if not found:
                raise No("This is not a code from OneClickarr. It looks like 192.0.2.10:8484/ followed by many letters.")
            if hmac.compare_digest(found[2], self.care("shown")["key"]):
                raise No("This is the code of this computer itself. Copy the one of the other computer.")
            if any(c["at"] == found[1] for c in all_.values()):
                raise No("This computer is in the list already.")
            one = {"at": found[1], "key": found[2]}
            got = self.see(one)
            if "error" in got:
                raise No(got["error"])
            i = secrets.token_hex(3)
            with self.lock:
                all_[i] = {**one, "name": got["name"], "last": got, "seen": int(time.time())}
                self.save()
            self.note(f"Added the computer {got['name']}")
            return {"id": i}
        if what == "remove":
            with self.lock:
                all_.pop(str(ask_.get("id")), None)
                self.save()
            return {}
        raise No("Unknown request.")

    @staticmethod
    def see(one):
        try:
            got = ask(f"http://{one['at']}/api/glance", headers={"X-OneClickarr-Key": one["key"]}, timeout=6, ok=False)
            if got.status == 200:
                return got.json()
            return {"error": "It does not accept this code any more. Copy a new one there, in Settings under Network." if got.status in (401, 403, 409) else "There is something else at this address, not OneClickarr."}
        except (Refused, ValueError):
            return {"error": f"Nothing answers at {one['at']}. Is that computer on, and in the same network?"}

    def look_at_computers(self):
        """While the page is open."""
        for one in list(self.state.get("computers", {}).values()):
            got = self.see(one)
            one["error"], one["misses"] = got.get("error"), one.get("misses", 0) + 1 if "error" in got else 0
            if "error" not in got:
                one.update(last=got, seen=int(time.time()), name=got["name"])

    def computers_view(self):
        return [{"id": i, "at": c["at"], "name": c["name"], "seen": c.get("seen"), "error": c.get("error") if c.get("misses", 0) > 1 else None, **{k: c.get("last", {}).get(k) for k in ("apps", "machine", "version")}} for i, c in self.state.get("computers", {}).items()]

    # ---- Easy addresses ----

    def name_of(self, a):
        return f"{a}.{self.care('names')['ending']}"

    def use_names(self, new, old):
        self.state.pop("names_wait", None)  # the person decided
        if new["on"] and not old["on"]:
            if any(a not in self.state["apps"] or self.state["apps"][a].get("off") for a in ("adguard", "proxy")):
                raise No("This needs AdGuard Home, which tells your devices where the names are, and Nginx Proxy Manager, which leads them to the right app. Install both first.")
            self.names_fit()
        if new["on"] or old["on"]:
            self.queue("Setting up easy addresses" if new["on"] else "Taking the easy addresses away", self.do_names, ["adguard"], quiet=True)

    def names_fit(self):
        """Browsers look for a name at port 80."""
        who = None if self.proxy_mine() and 80 not in self.state["apps"]["proxy"].get("without", []) else self.ports_taken().get(80)
        if self.brought("proxy") if "proxy" in self.state["apps"] else False:
            raise No("Your own Nginx Proxy Manager has the names here, so make them there. OneClickarr finds them and uses them for its Open buttons.")
        if who and who != "the easy addresses":
            raise No(f"Port 80 is used by {who}. Easy addresses need it, because browsers look there first. Everything stays as it was.")

    def op_names(self, ask_):
        """Switches the easy addresses on together with what they need: AdGuard Home knows the names, and Nginx Proxy Manager leads from a name to its app."""
        new = {**self.care("names"), **self.check_care("names", {k: v for k, v in ask_.items() if k in ("ending", "far")}), "on": True}
        if self.care("names")["on"]:
            return {}
        self.names_fit()
        need = ["adguard", "proxy"]
        new_ones, rest = [a for a in need if a not in self.state["apps"]], [a for a in need if self.state["apps"].get(a, {}).get("off")]
        if not new_ones and not rest:
            self.names_on(new)
            return {}
        who = self.ports_taken().get(53) if "adguard" in new_ones else None
        if who:
            raise No(f"Port 53 is used by {who}, and AdGuard Home needs it. If that is another program for names, such as Pi-hole or dnsmasq, switch it off first. Everything stays as it was.")
        plan = self.plan(new_ones, {"adguard": ask_.get("more") or {}}) if new_ones else {}
        if new_ones:
            self.place_widgets(new_ones, ask_.get("widgets"))

        def work(job):
            for a in rest:
                self.do_power(job, a, "start")
            if plan:
                self.do_install(job, plan)
            if not all(a in self.state["apps"] for a in need):
                raise No("Not everything could be installed, so the easy addresses stay off.")
            self.names_on(new)
        return {"job": self.queue(f"{'Installing' if new_ones else 'Starting'} {' and '.join(self.apps[a]['name'] for a in new_ones or rest)} for the easy addresses", work, need)}

    def names_rest(self, job, a):
        """AdGuard Home or Nginx Proxy Manager goes away, and the easy addresses need both. They come back by themselves with that app."""
        if a not in ("adguard", "proxy") or not self.care("names")["on"]:
            return
        with self.lock:
            self.state.setdefault("care", {})["names"] = {**self.care("names"), "on": False}
            self.state["names_wait"] = True
            self.save()
        try:
            self.do_names(job)
        except No as e:  # it does not answer, and is on its way out anyway
            log.info("The easy addresses stay in %s: %s", a, e)

    def names_on(self, new):
        self.state.pop("names_wait", None)
        old = self.care("names")
        self.set_care("names", new)
        self.note("Changed a setting: Easy addresses, on", {"kind": "care", "part": "names", "values": old})

    def wanted_names(self):
        """{name: where it leads}"""
        out, box = {}, self.box()
        for a, own in self.state["apps"].items():
            if a == "nextcloud" and self.brought(a):
                continue  # it refuses names it does not know, and its settings are not OneClickarr's to change
            if a == "authelia":
                continue  # it only signs people in at the one address in its settings, see single.py
            if own.get("port") and not self.apps[a].get("no_page"):
                with contextlib.suppress(engine.EngineError, KeyError, TypeError):
                    at = urllib.parse.urlsplit(box.url(a))
                    out[self.name_of(a)] = f"{at.scheme}://{at.netloc}"
        for name, container in (("oneclickarr", "oneclickarr"), *([("family", "oneclickarr-family")] if self.care("family")["on"] else [])):
            with contextlib.suppress(engine.EngineError, KeyError, TypeError, IndexError, StopIteration):
                ports = engine.inspect(container)["NetworkSettings"]["Ports"]
                out[self.name_of(name)] = f"http://{self.gateway()}:{next(p[0]['HostPort'] for p in ports.values() if p)}"
        return {**out, **self.other_names(out)}

    # OneClickarr's own page. Its number is published by Docker itself, so it opens whatever happens to AdGuard Home or Nginx Proxy Manager.

    own_port, name_opens, name_tried = None, None, 0

    def doors(self):
        """Every way to this page: {"numbers": [...], "name": ..., "opens": does the name work}"""
        if not self.own_port:
            with contextlib.suppress(engine.EngineError, KeyError, TypeError, IndexError, StopIteration):
                self.own_port = next(p[0]["HostPort"] for p in engine.inspect("oneclickarr")["NetworkSettings"]["Ports"].values() if p)
        port, name = self.own_port or "8484", self.name_of("oneclickarr")
        told = self.care("names")["on"] and name in self.state.get("names", {}).get("told", {})
        return {"port": port, "numbers": [f"http://{at}:{port}" for at in self.home_addresses()], "name": f"http://{name}" if told else None, "opens": self.name_opens if told else None, "safe": self.safe_doors()}

    def safe_doors(self):
        """Names of apps with https that a browser can try (static/secure.js), the best kind first: those that everybody accepts, then those with a certificate of this server."""
        names, locks, out = self.state.get("names", {}), self.state.get("locks", {}).get("mine", {}) if self.proxy_mine() else {}, []
        for some in (locks, names.get("hosts", {}) if self.care("names")["on"] and names.get("locked") else {}):
            of = {n.split(".")[0]: n for n in sorted(some)}
            pick = next((of[a] for a in ["adguard", *self.state["apps"]] if a in of), None)
            if pick and self.care("names")["lock"]:
                out.append(pick)
        return out

    def show_safe(self):
        """The two web pages may only ask addresses they were told about, so they get them in a file."""
        text = " ".join([*self.safe_doors(), *self.try_doors()]).encode()
        for spot in ("/door", "/family"):
            if os.path.isdir(spot):
                with contextlib.suppress(OSError):
                    if seal.read(f"{spot}/safe") != text:
                        seal.write(f"{spot}/safe", text, 0o444, (10001, 10001))

    by_name = {}  # {app: (what was tried, does it answer there like with its number, when)}

    def more_named(self):
        return sorted(a for a, x in list(self.by_name.items()) if x[1])

    def look_named(self):
        if self.proxy_up():
            self.aside("named", self.try_named)

    def try_named(self):
        """An app only opens with its easy address when it answers there as it does with its number. Some apps refuse a name, or a proxy they don't know."""
        door, box, now = f"http://{self.gateway()}", self.box(), time.time()
        told = {n.split(".")[0]: n for n in (self.state.get("names", {}).get("hosts", {}) if self.care("names")["on"] else self.state.get("locks", {}).get("mine", {}))}
        for a in list(self.state["apps"]):
            had = self.by_name.get(a)
            if a not in told or self.apps[a].get("no_page"):
                self.by_name.pop(a, None)
                continue
            if self.health.get(a, {}).get("state") != "running":
                continue
            with contextlib.suppress(Refused, connect.Snag, engine.EngineError, KeyError, TypeError):
                url = box.url(a)
                if had and had[0] == (told[a], url) and now - had[2] < (3600 if had[1] else 300):
                    continue
                path = urllib.parse.urlsplit(self.apps[a].get("open") or "/").path
                number = ask(f"{url}{path}", timeout=8, ok=False, headers={"Accept": "text/html"}).status
                name = ask(f"{door}{path}", timeout=8, ok=False, headers={"Accept": "text/html", "Host": told[a]}).status
                works = name < 400 or name == number and name in (401, 403, 404)
                self.by_name[a] = ((told[a], url), works, now)
                if not had or had[1] != works:
                    self.changed()

    def try_name(self):
        """Does the name of this page really lead here? Two misses in a row count, so that a restart is not an alarm."""
        door = self.doors()
        if not door["name"] or time.time() - self.name_tried < (60 if self.name_opens is not True else 600):
            return
        self.name_tried, name = time.time(), door["name"].removeprefix("http://")
        works = False
        with contextlib.suppress(Refused, connect.Snag, OSError):
            works = ask(f"http://{self.gateway()}/healthz", headers={"Host": name}, timeout=6, ok=False).status == 200 and self.health.get("adguard", {}).get("state") == "running"
        self.name_missed = 0 if works else getattr(self, "name_missed", 0) + 1
        now = True if works else False if self.name_missed > 1 else self.name_opens
        if now != self.name_opens:
            self.name_opens = now
            self.changed()

    def keep_page(self):
        """This page has to be there always. When something stopped it, such as a wrong press in Portainer, it is started again."""
        own = next((c for c in engine.recent() if "/oneclickarr" in (c.get("Names") or [])), None)
        self.page_off = getattr(self, "page_off", 0) + 1 if own and own.get("State") in ("exited", "created") else 0
        if self.page_off > 1:  # not while the installer changes it
            log.warning("OneClickarr's page was stopped, so it is started again")
            engine.command(["start", "oneclickarr"])

    def names_locked(self):
        """Whether the easy addresses also come with https. Port 443 has to be free for that."""
        return self.seal_on() and self.proxy_mine() and 443 not in self.state["apps"]["proxy"].get("without", [])

    def do_names(self, job=None):
        step = (lambda text: self.step(job, text)) if job else (lambda text: None)
        on, had = self.care("names")["on"], self.state.get("names", {})
        want, by_proxy, hosts = self.wanted_names() if on else {}, self.proxy_mine(), had.get("hosts", {})
        locked = on and self.names_locked()
        door = want.get(self.name_of("oneclickarr"))
        if on and not by_proxy:
            raise No("The easy addresses go through Nginx Proxy Manager, which is not installed.")
        if by_proxy and (on or hosts):
            step("Telling Nginx Proxy Manager")
            try:
                call, own = proxy.talk(self.box()), self.state.get("homecert") or {}
                if locked:
                    with open(f"{HOME}/seal/server/server.crt", encoding="ascii") as cert, open(f"{HOME}/seal/server/server.key", encoding="ascii") as key:
                        was, own = own, proxy.hand_in(call, call.send, own, self.state["seal"]["mark"], cert.read(), key.read())
                    if was != own:  # it saves the new certificate, but goes on with the old one until it reads its files again
                        engine.command(["exec", "oneclickarr-proxy", "nginx", "-s", "reload"], timeout=40)
                hosts = proxy.sync(call, {n: (to, own["id"] if locked else 0, False) for n, to in want.items()}, hosts, door)
                self.state["homecert"] = own
                self.proxy_says(None)
            except (Refused, connect.Snag, OSError) as e:
                self.proxy_says(e)
        at = self.my_address()
        step("Telling AdGuard Home")
        self.tell_adguard({n: at for n in want}, had.get("told", {}))
        fresh = sorted(want) != sorted(had.get("told", {}))
        with self.lock:
            self.state["names"] = {"told": {n: at for n in want}, "hosts": hosts, "leads": want, "locked": bool(locked), "door": door, "mark": self.state["seal"]["mark"] if locked else None}
            self.save()
        self.show_safe()
        if on and fresh:
            self.tell_new_names(step)
        self.far = self.look_far()

    def tell_new_names(self, step):
        """These only answer to names they know."""
        box = self.box()
        for a, how in (("nextcloud", connect.link_nextcloud_tailscale), ("sabnzbd", connect.link_sabnzbd_tailscale)):
            if a in self.state["apps"] and not self.brought(a) and not self.state["apps"][a].get("off"):
                step(f"Telling {self.apps[a]['name']} its new name")
                try:
                    connect.attempt(how, box)
                except connect.Snag as e:
                    log.info("%s does not know its new name: %s", a, e)

    def my_address(self):
        at, host = self.home_addresses(), self.state["settings"]["host"]
        return host if host in at or not at and re.fullmatch(r"[\d.]+", host) else at[0] if at else host

    def tell_adguard(self, want, had):
        """Adds and removes only what OneClickarr put there itself."""
        if "adguard" not in self.state["apps"] or self.state["apps"]["adguard"].get("off"):
            return
        box = self.box()
        try:
            now = [(r["domain"], r["answer"]) for r in connect.adguard(box, "rewrite/list").json() or []]
            for name, at in now:
                if had.get(name) == at and want.get(name) != at:
                    connect.adguard(box, "rewrite/delete", {"domain": name, "answer": at})
            for name, at in want.items():
                if (name, at) not in now:
                    if any(n == name and had.get(name) != a for n, a in now):
                        continue  # the person has a name of their own there
                    connect.adguard(box, "rewrite/add", {"domain": name, "answer": at})
        except (Refused, connect.Snag) as e:
            raise No(f"AdGuard Home did not take the names: {connect.plain(e)[:200]}") from None

    def keep_names(self):
        """An app came or went, or this computer has another address now."""
        self.proxy_ready()
        self.ports_back()
        if self.health.get("adguard", {}).get("state") != "running":
            return None
        if self.busy_now():
            return "busy"
        door = self.state["apps"].get("proxy")
        if self.proxy_up() and not door.get("named") and not self.state.get("look_only"):  # names are what it was installed for. Only once, so switching them off counts
            with self.lock:
                door["named"] = True
                self.save()
            if not self.care("names")["on"]:
                self.names_on({**self.care("names"), "on": True})
        if self.state.get("names_wait") and self.proxy_up() and not self.care("names")["on"] and not self.state.get("look_only"):
            self.names_on({**self.care("names"), "on": True})
        if not self.care("names")["on"]:
            return None
        want, at = self.wanted_names(), self.my_address()
        had = self.state.get("names", {})
        if not self.proxy_up():
            return None
        ready = set(want) == set(had.get("hosts", {})) or bool(had.get("hosts")) and set(want) == set(had.get("told", {}))  # a name the person made there is theirs
        if {n: at for n in want} != had.get("told") or had.get("leads", want) != want or had.get("door") != want.get(self.name_of("oneclickarr")) or not ready or (had.get("mark") or None) != (self.state["seal"]["mark"] if self.names_locked() else None):
            if self.not_just_now("names", want, at):
                self.queue("Setting up easy addresses", self.do_names, quiet=True)
        return None

    def not_just_now(self, *what):
        """The same thing that did not work a moment ago is only tried again after ten minutes."""
        mark, now = repr(what), time.time()
        if now - self.tries.get(mark, 0) < 600:
            return False
        self.tries = {k: v for k, v in self.tries.items() if not k.startswith("('") or now - v < 600}
        self.tries[mark] = now
        return True

    # ---- New versions of OneClickarr ----

    def look_for_new(self):
        if not REPO or not self.care("self")["on"]:
            return None
        got = ask(f"{RELEASES}/{REPO}/releases?per_page=15", headers={"User-Agent": "OneClickarr", "Accept": "application/vnd.github+json"}, ok=False, sure=RELEASES.startswith("https"))
        if got.status != 200:
            return got.status
        out = sorted((r for r in got.json() if not r.get("draft") and not r.get("prerelease") and re.fullmatch(r"v?\d+(\.\d+){1,3}", r["tag_name"])), key=lambda r: number(r["tag_name"]), reverse=True)
        if not out:
            return 404
        told = [{"version": r["tag_name"].lstrip("v"), "notes": str(r.get("body") or "")[:4000]} for r in out]
        with self.lock:  # all: what is new since the version that runs here, also in those that were skipped
            self.state["newest"] = {**told[0], "from": out[0]["tarball_url"], "looked": int(time.time()), "all": [t for t in told if newer(t["version"], VERSION)][:6]}
            self.save()
        return 200

    def self_tonight(self, now=None):
        """When a new version that was put off until the night is due: the next time the clock shows the hour for updates."""
        now = now or self.clock()
        at = now.replace(hour=self.care("updates")["hour"], minute=0, second=0, microsecond=0)
        return int((at if at > now else at + datetime.timedelta(days=1)).timestamp())

    def self_by_night(self):
        """Once a minute, also with Look only: puts in the version that somebody chose for tonight."""
        night, new = self.state.get("self_night"), self.self_view()["new"]
        if not night:
            return
        if not new or self.way_to_update():
            self.self_put_off(None)
            return
        now, hour = self.clock(), self.care("updates")["hour"]
        if now.timestamp() < night["at"] or not within(now.hour, hour, (hour + 4) % 24) or self.busy_now() or self.saving:
            return  # a computer that is off at night does it in the next one
        self.self_put_off(None)  # once. When it does not work, a notice says so
        self.queue(f"Updating OneClickarr to {new['version']}", lambda job: self.do_self(job, new), itself=True)

    def self_put_off(self, at):
        with self.lock:
            self.state.pop("self_night", None)
            if at:
                self.state["self_night"] = {"at": at}
            self.save()

    own_way = None

    def way_to_update(self):
        """"" when the button can do it. Otherwise what to do instead: there, OneClickarr is put in place by something outside of its Linux."""
        if self.own_way is None:
            around = outside.kind()
            if around == "windows":
                self.own_way = "Open OneClickarr.cmd on that computer again. It gets the newest version."
            elif around == "mac":
                self.own_way = "Paste the line for the Mac into Terminal again. It gets the newest version."
            else:
                with contextlib.suppress(engine.EngineError, KeyError, TypeError):
                    at = engine.inspect("oneclickarr-helper")["Config"]["Labels"].get("com.docker.compose.project.working_dir", "")
                    starter = os.path.isfile(os.path.join(os.environ.get("HOST_ROOT", "/host"), at.lstrip("/"), "docker-compose.yml")) and not os.path.isfile(os.path.join(os.environ.get("HOST_ROOT", "/host"), at.lstrip("/"), "install.sh"))
                    self.own_way = "Start the project oneclickarr-setup in the Docker app of your NAS again. It gets the newest version." if at and starter else ""
        return self.own_way or ""

    def self_view(self):
        new, night = self.state.get("newest") or {}, self.state.get("self_night")
        return {"way": self.way_to_update(), "repo": REPO, "can": bool(REPO), "version": VERSION, "new": new if new and newer(new["version"], VERSION) else None, "night": night and night["at"], "tonight": self.self_tonight() if new else None, "looked": new.get("looked"), "last": self.state.get("self_said")}

    def op_self(self, ask_):
        if not REPO:
            raise No("This copy of OneClickarr is not from a website, so it can't look for new versions. Unpack the new copy and run its install.sh.")
        if ask_.get("what") == "look":
            try:
                if self.look_for_new() == 404:
                    raise No("There is no published version of OneClickarr yet, so there is nothing to compare with.")
            except (Refused, KeyError, ValueError):
                raise No("The website does not answer. Is this computer online?") from None
            return self.self_view()
        new = self.self_view()["new"]
        if ask_.get("what") == "stay":  # not tonight
            self.self_put_off(None)
            return self.self_view()
        if ask_.get("what") not in ("update", "tonight") or not new:
            raise No("There is no newer version.")
        if self.way_to_update():
            raise No(self.way_to_update())
        if ask_["what"] == "tonight":
            self.self_put_off(self.self_tonight())
            return self.self_view()
        if self.active() or self.saving:
            raise No("OneClickarr is busy just now. Try it again when that is done.")
        return {"job": self.queue(f"Updating OneClickarr to {new['version']}", lambda job: self.do_self(job, new), itself=True)}

    def do_self(self, job, new):
        """The new version is put in place by a container of its own, because this one goes away while it happens."""
        self.step(job, "Downloading the new version")
        place = f"{HOME}/update"
        shutil.rmtree(place, ignore_errors=True)
        os.makedirs(place, mode=0o700)
        try:
            request = urllib.request.Request(new["from"], headers={"User-Agent": "OneClickarr"})
            with urllib.request.urlopen(request, timeout=120) as f:
                raw = f.read(100 << 20)
            with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
                tar.extractall(f"{place}/x", filter="data")
            (top,) = os.listdir(f"{place}/x")
            os.rename(f"{place}/x/{top}", f"{place}/new")
        except (OSError, ValueError, tarfile.TarError) as e:
            raise No(f"The new version could not be downloaded, so nothing was changed. ({connect.plain(e)[:160]})") from None
        if not all(os.path.isfile(f"{place}/new/{f}") for f in ("install.sh", "docker-compose.yml", "oneclickarr/helper.py")):
            raise No("The download is not complete, so nothing was changed.")
        labels = engine.inspect("oneclickarr-helper")["Config"]["Labels"]
        old = labels.get("com.docker.compose.project.working_dir", "")
        env = os.path.join(os.environ.get("HOST_ROOT", "/host"), old.lstrip("/"), ".env")
        if not old or not os.path.isfile(env):
            raise No("The folder OneClickarr was installed from is gone, so it can't be updated from here. Unpack the new version and run its install.sh.")
        shutil.copy(env, f"{place}/new/.env")
        os.chmod(f"{place}/new/.env", 0o600)
        with self.lock:
            self.state["self_said"] = {"to": new["version"], "when": int(time.time()), "ok": None, "all": new.get("all") or []}
            self.state.pop("self_night", None)
            self.save()
        shutil.copy(self.file, f"{place}/state.json")
        with open(f"{place}/go.sh", "w", encoding="utf-8") as f:
            f.write(GO)
        self.step(job, "Building it and starting again. This page comes back by itself in a minute or two")
        engine.command(["rm", "-f", "oneclickarr-update"])
        worked, text = engine.command(["run", "-d", "--name", "oneclickarr-update", "--privileged", "--pid", "host", "--network", "host", "-v", "/:/host" + (":rslave" if "rslave" in drives._read(env) else ""), "--entrypoint", "chroot", IMAGE, "/host", "/bin/bash", f"{place}/go.sh", HOME, old, new["version"]])
        if not worked:
            raise No(f"Docker said: {text[-300:]}")
        end = time.time() + 1500
        while time.time() < end:  # normally this helper is replaced while it waits here
            time.sleep(3)
            if os.path.exists(f"{place}/result"):
                self.after_self()
                said = self.state.get("self_said") or {}
                if not said.get("ok"):
                    raise No(said.get("text") or "The new version did not work, so the old one goes on.")
                return
            with contextlib.suppress(engine.EngineError):
                if engine.inspect("oneclickarr-update")["State"]["Status"] == "exited" and not os.path.exists(f"{place}/result"):
                    text = engine.logs("oneclickarr-update", 5).strip()
                    self.state["self_said"] = {"to": new["version"], "when": int(time.time()), "ok": False, "text": f"The update could not begin, so nothing was changed. {text[-200:]}"}
                    engine.command(["rm", "-f", "oneclickarr-update"])
                    shutil.rmtree(place, ignore_errors=True)
                    self.save()
                    raise No(self.state["self_said"]["text"])
        raise No("The update takes too long. Look at it again in a while.")

    def after_self(self):
        """Told by the script, after the new or the old version is running."""
        with contextlib.suppress(OSError):
            with open(f"{HOME}/helper/alive", "w", encoding="utf-8") as f:
                f.write(f"{VERSION} {hashlib.sha256(str(time.time()).encode()).hexdigest()[:8]}")
        try:
            with open(f"{HOME}/update/result", encoding="utf-8") as f:
                how, _, text = f.read().strip().partition("\n")
        except OSError:
            return
        said = self.state.get("self_said") or {}
        with self.lock:
            self.state["self_said"] = {**said, "ok": how == "good", "text": None if how == "good" else f"The new version did not work, so the old one is running again. {text[-300:]}".strip()}
            self.save()
        self.note(f"Updating OneClickarr to {said.get('to', 'a new version')}", None, how == "good", self.state["self_said"]["text"])
        engine.command(["rm", "-f", "oneclickarr-update"])
        shutil.rmtree(f"{HOME}/update", ignore_errors=True)

    def watch_self(self):
        """The result comes a moment after the new version has started."""
        self.after_self()

        def wait():
            end = time.time() + 1500
            while time.time() < end and os.path.exists(f"{HOME}/update"):
                time.sleep(3)
                self.cut_off()
                if os.path.exists(f"{HOME}/update/result"):
                    self.after_self()
        if os.path.exists(f"{HOME}/update"):
            threading.Thread(target=wait, daemon=True).start()

    def cut_off(self):
        """The computer was switched off in the middle of an update, so nobody writes down any more how it went."""
        if os.path.exists(f"{HOME}/update/result"):
            return
        try:
            if engine.inspect("oneclickarr-update")["State"]["Status"] != "exited" or os.path.exists(f"{HOME}/update/result"):
                return
        except engine.EngineError:
            return
        good = (self.state.get("self_said") or {}).get("to") == VERSION
        with contextlib.suppress(OSError), open(f"{HOME}/update/result", "w", encoding="utf-8") as f:
            f.write("good\n" if good else "bad\nThe update was cut off.\n")

    def more_view(self):
        return {"locks": sorted(self.state.get("locks", {}).get("mine", {})) if self.proxy_mine() else [], "computers": self.computers_view(), "self": self.self_view(), "names": self.state.get("names", {}).get("told", {}) if self.care("names")["on"] else {}, "doors": self.doors(), "named": self.more_named(), "alarms": [d["path"] for d in self.machine.get("disks", []) if low(d["free"], d["size"])]}


GO = r"""#!/bin/bash
# Puts a new version of OneClickarr in place, and the old one back when the new one does not work.
set -u
home="$1" old="$2" version="$3" at="$1/update"
exec >"$at/log" 2>&1
docker tag oneclickarr:local oneclickarr:before
rm -f "$home/helper/alive"
new="$home/program"
rm -rf "$home/program.old"
[ -d "$new" ] && [ "$old" != "$new" ] && rm -rf "$new"
if [ "$old" = "$new" ]; then mv "$new" "$home/program.old"; old="$home/program.old"; fi
mv "$at/new" "$new"
good="" built=""
if bash "$new/install.sh" --yes; then
  built=1
  for _ in $(seq 60); do
    if [ -f "$home/helper/alive" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' oneclickarr)" = healthy ]; then good=1; break; fi
    [ "$(docker inspect -f '{{.RestartCount}}' oneclickarr-helper 2>/dev/null || echo 0)" -ge 4 ] && break  # it falls over again and again
    sleep 2
  done
fi
if [ -n "$good" ]; then
  sleep 5
  [ "$(docker inspect -f '{{.State.Running}} {{.RestartCount}}' oneclickarr-helper)" = "true 0" ] || good=""
fi
if [ -n "$good" ]; then
  docker rmi oneclickarr:before >/dev/null 2>&1
  rm -rf "$home/program.old"
  echo good >"$at/result"
  exit 0
fi
if [ -n "$built" ]; then why="$(docker logs --tail 5 oneclickarr-helper 2>&1 | grep . | tail -1 | cut -c1-200)"; else why="$(grep . "$at/log" | tail -2 | cut -c1-200)"; fi
docker tag oneclickarr:before oneclickarr:local
docker stop oneclickarr-helper >/dev/null 2>&1
cp "$at/state.json" "$home/helper/state.json"
if [ "$old" = "$home/program.old" ]; then rm -rf "$new"; mv "$old" "$new"; old="$new"; else rm -rf "$new"; fi
cd "$old" && docker compose up -d --force-recreate --no-build page helper
docker rmi oneclickarr:before >/dev/null 2>&1
printf 'bad\n%s\n' "$why" >"$at/result"
"""
