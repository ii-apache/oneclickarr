"""Apps that were on this computer before OneClickarr. They are brought in where they are: nothing is moved or
copied, and the way they were made stays the way to change them. OneClickarr learns where they answer, asks them
for a key of its own, and from then on treats them like the others wherever that changes nothing the person set up.
"""
import contextlib
import logging
import os
import re
import tarfile
import time

from . import catalog, connect, engine, others, people
from .drives import No
from .enter import ENTER
from .net import Refused, ask

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
# Runs in a container of its own that sees only these folders. The copy is read to its end before anything is taken away.
PUT = """import os, shutil, sys, tarfile
with tarfile.open('/copy.tgz') as tar:
    for one in tar:
        if one.isreg():
            f = tar.extractfile(one)
            while f.read(1 << 20):
                pass
skip = set(sys.argv[1:])
def clear(top):
    for e in list(os.scandir(top)):
        if e.name in skip:
            continue
        if e.is_dir(follow_symlinks=False):
            clear(e.path)
            if not os.listdir(e.path):
                os.rmdir(e.path)
        else:
            os.unlink(e.path)
for n in os.listdir('/to'):
    clear(f'/to/{n}')
with tarfile.open('/copy.tgz') as tar:
    tar.extractall('/to', filter='fully_trusted')
"""
NOT = ("vpn", "tailscale", "watchtower", "unpackerr", "komf", "lingarr", "immich-kiosk", "jellystat", "crowdsec", "recyclarr", "kometa")  # these only work the way OneClickarr starts them, or have nothing to look after. They can still be started, stopped and updated
# What the person has to type so OneClickarr can sign in. The rest keep their key in their own settings, which OneClickarr can read.
LOGIN = {"jellyfin": "name", "emby": "name", "qbittorrent": "name", "transmission": "name", "nzbget": "name", "audiobookshelf": "name", "kavita": "name", "navidrome": "name", "romm": "name", "adguard": "name", "portainer": "name", "bindery": "name", "komga": "email", "immich": "email"}
OPEN = {"adguard": "/control/status", "nzbget": "/jsonrpc/version", "transmission": "/transmission/rpc"}  # these can be set up without any login. What only somebody who signed in gets to see
BIG = ("immich", "nextcloud", "romm")  # their database is a container of its own, which a copy of the folder would miss

ALSO = {"navidrome": ["/data"], "ntfy": ["/etc/ntfy", "/var/lib/ntfy"], "scrutiny": ["/scrutiny/config"], "audiobookshelf": ["/config", "/metadata"], "seerr": ["/app/config"]}  # where these keep their settings in most other setups


def can(one):
    return bool(one["app"]) and one["app"] not in NOT and "all-in-one" not in one["image"] and not ("aio" in one["name"] and one["app"] == "nextcloud")


def there_of(own):
    return own.get("there") if own else None


def minutes(seconds):
    n = max(1, round(seconds / 60))
    return "another minute" if n == 1 else f"another {n} minutes"


class Bring:
    """The part of the helper that looks after them."""

    def brought(self, a):
        return there_of(self.state["apps"].get(a))

    def know(self):
        """Tells the engine which containers belong to which app."""
        engine.THERE = {own["there"]["name"]: a for a, own in self.state["apps"].items() if own.get("there")}

    def container(self, a):
        """The name of an app's own container."""
        there = self.brought(a)
        return there["name"] if there else f"oneclickarr-{a}"

    def gateway(self):
        """This computer, as the containers in OneClickarr's network see it."""
        if not getattr(self, "_gateway", None):
            self._gateway = next(c["Gateway"] for c in engine.call("GET", f"/networks/{catalog.NETWORK}")["IPAM"]["Config"] if ":" not in c.get("Gateway", ":")).split("/")[0]
        return self._gateway

    def folders_in(self, a):
        """The folders of an app's container, as they are now."""
        at, news, found = getattr(self, "_mounts", {}).get(a, (0, 0, None))
        if time.time() - at > 60 and (news != engine.news() or time.time() - at > 900):  # they only change with a new container, and Docker tells about that
            news, found = engine.news(), engine.inspect(self.container(a)).get("Mounts", [])
            self._mounts = {**getattr(self, "_mounts", {}), a: (time.time(), news, found)}
        return found

    def file_of(self, a, path):
        """A file of an app, by the place it has in OneClickarr's own config folder, wherever it really is."""
        spec = self.apps[a]["services"][a]
        whole = "{config}" + (f"/{path}" if path else "")
        source, target = max(((v.split(":")[0], v.split(":")[1]) for v in spec.get("volumes", []) if v.startswith("{config}") and (whole + "/").startswith(v.split(":")[0] + "/")), key=lambda v: len(v[0]), default=(None, None))
        if source is None:
            return "/nowhere"
        at = connect.outside(self.folders_in(a), target + whole[len(source):])
        return HOST + self.real(at) if at else "/nowhere"

    # ---- Finding out where it answers ----

    def no_door(self, a):
        """Such as Diun and Unbound: there is no page that could be asked. Whether they run is what Docker says."""
        return bool(self.apps[a].get("no_page")) and not self.apps[a].get("answers")

    def opens(self, a, there):
        """Does it work without a login? Then nobody can type one, and none is asked for."""
        if a not in OPEN or there["way"] == "none":
            return False
        host = a if there["way"] == "join" else there["at"] or self.gateway()
        try:
            got = ask(f"{'https' if there['safe'] else 'http'}://{host}:{there['inside'] if there['way'] == 'join' else there['port']}{there['base']}{OPEN[a]}", timeout=6, ok=False)
        except Refused:
            return False
        return got.status == 200 or a == "transmission" and got.status == 409  # 409: it only wants its session number

    def open_ones(self):
        """The same for the ones that came in already. Asked once each time the helper starts."""
        for a, own in list(self.state["apps"].items()):
            if self.needs_login(a) and a in OPEN and a not in self.asked_open and self.health.get(a, {}).get("state") == "running":
                self.asked_open.add(a)
                if self.opens(a, own["there"]):
                    with self.lock:
                        own.update(login={"user": "", "password": ""}, open=True)
                        self.save()
                    self.queue(f"Getting to know {self.apps[a]['name']}", lambda job, a=a: self.do_connect(job, [a]), [a], quiet=True)

    def try_at(self, a, host, port, safe):
        """The part of the address in front of the app's own paths ("" for most) when the app answers there, otherwise None."""
        at, path = f"{'https' if safe else 'http'}://{host}:{port}", self.apps[a].get("answers") or "/"
        plain = {"Accept": "*/*"}
        try:
            first = ask(f"{at}/", timeout=5, ok=False, headers=plain)
        except Refused:
            return None
        if first.status == 400 and re.search(r"HTTP request (was sent )?to (an )?HTTPS", first.body, re.I):
            return None  # it wants https, which is tried next
        to = re.sub(r"^https?://[^/]+", "", next((v for k, v in first.headers if k.lower() == "location"), ""))
        parts = to.split("?")[0].strip("/").split("/")
        for base in dict.fromkeys(["", f"/{parts[0]}" if re.fullmatch(r"[A-Za-z0-9_.-]+", parts[0]) else ""]):
            try:
                got = ask(f"{at}{base}{path}", timeout=5, ok=False, headers=plain)
            except Refused:
                continue
            if got.status < 300 or path == "/" and got.status < 500 and got.status != 404 or a == "nextcloud" and got.status == 400 and "trusted" in got.body.lower():  # it only talks to names it knows, which does not matter here
                return base
        return None

    def where(self, one, join=True):
        """How to reach a container from OneClickarr's network. The best way changes nothing about it: through the port it has on this computer."""
        a, about = one["app"], engine.inspect(one["id"])
        if self.no_door(a):
            return {"way": "none", "inside": None, "port": None, "at": None, "safe": False, "base": ""}
        mode = about["HostConfig"].get("NetworkMode", "")
        env = dict(e.split("=", 1) for e in about["Config"].get("Env") or [] if "=" in e)
        usual = self.apps[a].get("inside")
        usual = 8080 if usual == "same" else usual or self.apps[a].get("port")
        said = [int(env[k]) for k in ("WEBUI_PORT", "WEBUI_PORTS", "QBT_WEBUI_PORT", "ROCKET_PORT", "UPTIME_KUMA_PORT", "PORT") if env.get(k, "").isdigit()]
        likely = [p for p in dict.fromkeys([*said, *self.said_in_file(a, about), usual]) if p]
        if mode == "host":
            for port in dict.fromkeys([*likely, self.apps[a]["port"]]):
                for safe in (False, True):
                    base = self.try_at(a, self.gateway(), port, safe)
                    if base is not None:
                        return {"way": "door", "inside": port, "port": port, "at": None, "safe": safe, "base": base}
            raise No(f"it uses the network of this computer itself, and OneClickarr can't reach it there. If this computer has a firewall, let {self.net()} reach port {likely[0]}. With ufw that is: sudo ufw allow from {self.net()} to any port {likely[0]} proto tcp")
        published = others.doors(engine.inspect(mode.removeprefix("container:")) if mode.startswith("container:") else about)
        ports = [p for p in dict.fromkeys([*likely, *sorted(published, key=lambda p: (p not in others.USUAL, p)), *(int(p.split("/")[0]) for p in about["Config"].get("ExposedPorts") or {} if p.endswith("/tcp"))]) if p not in others.NOT_WEB]
        for port in ports:
            for at, out in published.get(port, []):
                for safe in (False, True):
                    base = self.try_at(a, at or self.gateway(), out, safe)
                    if base is not None:
                        return {"way": "door", "inside": port, "port": out, "at": at, "safe": safe, "base": base}
        if mode.startswith("container:") or mode == "none":
            raise No("it uses the internet connection of another container, and its page can't be reached through that one")
        if not join:
            raise No("its page is not open to this computer. Press Bring in, and OneClickarr connects it to the network of its own apps")
        if self.api() < (1, 48):
            raise No("its page is not open to this computer, and your Docker is too old to connect it safely. Update Docker, or give the container a port")
        self.plug_in(one["name"], a)
        for port in ports:
            for safe in (False, True):
                base = self.try_at(a, a, port, safe)
                if base is not None:
                    return {"way": "join", "inside": port, "port": None, "safe": safe, "base": base}
        self.unplug(one["name"])
        raise No("its page does not answer. Open it in your browser first to see whether it works")

    @staticmethod
    def said_in_file(a, about):
        """AdGuard Home keeps the port of its page in its own settings file, and nearly everybody picks another one than 3000."""
        if a != "adguard":
            return []
        for m in about.get("Mounts", []):
            for path in (m.get("Source", ""), f"{m.get('Source', '')}/AdGuardHome.yaml"):
                if path.endswith("AdGuardHome.yaml"):
                    with contextlib.suppress(OSError, ValueError), open(HOST + os.path.realpath(path), encoding="utf-8") as f:
                        text = f.read(1 << 20)
                        found = re.search(r"^http:\n(?:[ ].*\n)*?  address: \S*:(\d+)", text, re.M) or re.search(r"^bind_port: (\d+)", text, re.M)
                        return [int(found[1])] if found else []
        return []

    @staticmethod
    def api():
        return tuple(int(n) for n in engine.call("GET", "/version")["ApiVersion"].split("."))

    def net(self):
        return next(c["Subnet"] for c in engine.call("GET", f"/networks/{catalog.NETWORK}")["IPAM"]["Config"] if ":" not in c["Subnet"])

    def plug_in(self, name, a):
        """Lets a container also use the network of OneClickarr's apps. Its way to the internet has to stay the one it has:
        without the priority Docker may send its traffic through the new network, past a VPN or a firewall."""
        if catalog.NETWORK in engine.inspect(name)["NetworkSettings"]["Networks"]:
            return
        worked, text = engine.command(["network", "connect", "--gw-priority", "-1000", "--alias", a, catalog.NETWORK, name], timeout=40)
        if not worked:
            raise No(f"Docker did not connect it: {text[-200:]}")

    def unplug(self, name):
        engine.command(["network", "disconnect", catalog.NETWORK, name], timeout=40)

    def keep_up(self, found):
        """Whoever changes their container, for example with docker compose, gets a new one. It can have another name or port."""
        by_name = {n.lstrip("/"): c for c in found for n in c.get("Names") or []}
        for a, own in list(self.state["apps"].items()):
            there = own.get("there")
            if not there:
                continue
            c = by_name.get(there["name"])
            if not c and there.get("service"):
                c = next((c for c in found if [(c.get("Labels") or {}).get(f"com.docker.compose.{k}") for k in ("project", "service")] == there["service"] and c.get("Names")), None)
                if c:
                    there["name"] = c["Names"][0].lstrip("/")
                    self.know()
                    self.save()
                self.already_at = 0  # its name and its updates belong to the app from now on
            if not c or c["State"] != "running" or there.get("id") == c["Id"]:
                continue
            first = "id" not in there
            there["id"] = c["Id"]
            getattr(self, "_mounts", {}).pop(a, None)
            if first:
                continue
            try:
                time.sleep(3)
                new = self.where({"app": a, "id": c["Id"], "name": there["name"]})
                there.update(new)
                own["port"] = new["port"]
                log.info("%s was made again outside of OneClickarr and answers at port %s", there["name"], new["port"] or new["inside"])
            except (No, engine.EngineError) as e:
                there["id"] = "?"  # looks again the next time
                log.info("%s was made again and does not answer yet: %s", there["name"], e)
            self.save()

    # ---- What the page asks ----

    def op_bring(self, ask_):
        """apps: [{name, user, password}] of containers from before."""
        if not self.state["settings"]:
            raise No("Finish the first setup page first.")
        found, plan = {o["name"]: o for o in others.find(self.apps)}, {}
        for item in ask_.get("apps") or []:
            one = found.get(str(item.get("name")))
            if not one or not can(one):
                raise No("This container is gone.")
            a = one["app"]
            if a in self.state["apps"]:
                raise No(f"OneClickarr looks after {self.apps[a]['name']} already.")
            if a in plan:
                raise No(f"You picked {self.apps[a]['name']} twice. OneClickarr can look after one of each kind. The other one stays where it is, under Also on this computer.")
            plan[a] = {"one": one, "login": self.read_login(item)}
        if not plan:
            raise No("Pick at least one app.")
        title = f"Bringing in {self.apps[next(iter(plan))]['name']}" if len(plan) == 1 else f"Bringing in {len(plan)} apps"
        self.place_widgets(list(plan), ask_.get("widgets"))
        self.leave_be(ask_.get("leave"))
        return {"job": self.queue(title, lambda job: self.do_bring_same(job, plan) if ask_.get("same") is True else self.do_bring(job, plan), list(plan))}

    def do_bring_same(self, job, plan):
        """First in, and then the account in each gets the login of OneClickarr. Only where it could sign in, so that it is the right account."""
        wrong = []
        try:
            self.do_bring(job, plan)
        except No as e:
            wrong.append(str(e))
        fit = {a: None for a in plan if a in self.state["apps"] and self.brought(a) and self.same_view(a, self.state["apps"][a]) == "can" and not self.needs_login(a) and not any(s.startswith(f"{self.apps[a]['name']}: ") for s in self.state["apps"][a].get("snags", []))}
        try:
            self.do_same(job, fit)
        except No as e:
            wrong.append(str(e))
        if wrong:
            raise No(" ".join(wrong))

    def leave_be(self, names):
        """The person saw these and did not pick them, so they do not come in by themselves. Bringing one in later works all the same."""
        known = {o["name"] for o in self.others.values()}
        for name in names if isinstance(names, list) else []:
            if isinstance(name, str) and name in known:
                self.others_set(name, left=True)

    @staticmethod
    def read_login(item):
        user, password = str(item.get("user") or "").strip(), str(item.get("password") or "")
        if len(user) > 200 or len(password) > 400 or "\n" in user + password:
            raise No("This login does not look right.")
        return {"user": user, "password": password} if user or password else None

    def signs_in(self, a):
        """Does OneClickarr sign in to this app with a name (or an address) and a password? "name", "email" or None."""
        return LOGIN.get(a) or ("email" if a == "proxy" else "name" if a in ENTER else None)

    def op_login(self, ask_):
        """The login of an app that was here before, typed or changed later. Also of one that OneClickarr made, when the person changed it there."""
        a = self.known(ask_.get("app"), installed=True)
        if not self.brought(a) and not self.signs_in(a):
            raise No("This app has no login that OneClickarr needs.")
        login = self.read_login(ask_)
        if not login:
            raise No("Type the username and the password.")

        def work(job):
            own = self.state["apps"][a]
            with self.lock:
                own["login"] = login
                own.pop("open", None)
                if not self.shut_until(a):
                    own.pop("refused", None)
                own.get("secrets", {}).pop("api_key", None)
                self.save()
            self.tries.pop(a, None)  # a new login does not wait as long as the old one had to
            self.do_connect(job, [a])
            self.after_bring(job, [a])
            if own["snags"]:
                raise No(own["snags"][0])
            until = self.shut_until(a)
            if until:
                raise No(f"{self.apps[a]['name']} lets nobody sign in from this server for {minutes(until - time.time())}, because a wrong password was tried several times. Your login is saved, and OneClickarr tries it by itself then.")
        return {"job": self.queue(f"Signing in to {self.apps[a]['name']}", work, [a])}

    def op_let_go(self, ask_):
        a = self.known(ask_.get("app"), installed=True)
        if not self.brought(a):
            raise No("OneClickarr made this app. Remove it in its settings.")
        return {"job": self.queue(f"Letting go of {self.apps[a]['name']}", lambda job: self.do_let_go(job, a), [a])}

    # ---- The work ----

    def do_bring(self, job, plan, by_itself=False):
        """by_itself: the person did not ask for it, so nothing is started or connected for it, and what does not work is only written down."""
        done, failed = [], []
        for a, new in plan.items():
            one, name = new["one"], self.apps[a]["name"]
            self.step(job, f"Finding out how to reach {name}")
            try:
                if one["state"] == "stopped":
                    worked, text = engine.command(["start", one["id"]], timeout=90)
                    if not worked:
                        raise No(f"it does not start: {text[-200:]}")
                end = time.time() + (90 if one["state"] in ("stopped", "starting") else 12)
                while True:  # one that just started needs a moment
                    try:
                        there = self.where(one, not by_itself)
                        break
                    except No:
                        if time.time() > end:
                            raise
                        time.sleep(4)
                labels = engine.inspect(one["id"])["Config"].get("Labels") or {}
                service = [labels.get(f"com.docker.compose.{k}") for k in ("project", "service")]
                there.update(name=one["name"], id=one["id"], service=service if all(service) else None)
                free = self.opens(a, there)
                with self.lock:
                    self.state["apps"][a] = {"there": there, **({"open": True} if free else {}), "login": {"user": "", "password": ""} if free else new["login"], "port": there["port"], "options": {}, "vpn": False, "secrets": {}, "since": int(time.time()), "checked": True, "email": self.common()["login.email"]}
                    for p in self.state.get("people", {}).values():  # nobody gets an account in it by surprise
                        p["met"] = sorted({*p.get("met", p["want"]), a})
                    self.know()
                    self.save()
                    self.state.get("other", {}).pop(one["name"], None)
                done.append(a)
                job.setdefault("undos", []).append((f"Bringing in {name}", {"kind": "bring", "app": a}))
            except (No, engine.EngineError, KeyError, StopIteration) as e:
                if by_itself:
                    job["steps"][-1].update(text=f"{name} stays among the other containers", state="done")
                    self.others_set(one["name"], tried={"id": one["id"], "when": int(time.time()), "why": str(e).rstrip(".")})
                    continue
                job["steps"][-1]["state"] = "failed"
                failed.append(f"{name} was left as it is: {str(e).rstrip('.')}.")
        self.others = {o["name"]: o for o in others.find(self.apps)}
        self.look(done)
        if done:
            self.do_connect(job, done)
            self.after_bring(job, done)
            self.look_at_already()  # the names from before belong to these apps now
        job["steps"][-1]["state"] = "done" if job["steps"][-1]["state"] == "now" else job["steps"][-1]["state"]
        if by_itself:
            return
        waits = [self.apps[a]["name"] for a in done if self.state["apps"][a].get("snags") and a in LOGIN]
        if waits:
            failed.append(f"OneClickarr could not sign in to {' and '.join(waits)}. Type the right login in {'its' if len(waits) == 1 else 'their'} settings.")
        if failed:
            raise No(" ".join(failed))

    def after_bring(self, job, names):
        """The plugins show up by themselves, because OneClickarr asks the app for them. The accounts are taken over here."""
        if any(a in people.LISTS for a in names):
            self.import_people(job, [a for a in names if not self.state["apps"][a].get("snags") and not self.needs_login(a)])

    def do_let_go(self, job, a):
        self.step(job, "Leaving it the way it is")
        box, there = self.box(), self.brought(a)
        for other, how in connect.traces(a):  # only what OneClickarr itself put into its own apps
            if other in self.state["apps"] and not self.brought(other):
                with contextlib.suppress(Exception):
                    how(box)
        with contextlib.suppress(Refused, engine.EngineError):
            connect.unlink(a, box)
        with self.lock:
            self.state["apps"].pop(a)
            for i, p in list(self.state.get("people", {}).items()):
                for key in ("have", "want", "raised"):
                    p[key] = [x for x in p.get(key, []) if x != a]
                for key in ("names", "mails", "snags"):
                    p.get(key, {}).pop(a, None)
                if not p["want"] and p.get("found"):
                    self.state["people"].pop(i)
            self.know()
            self.save()
        self.others_set(there["name"], left=True)  # it does not come back by itself
        self.health.pop(a, None)
        self.numbers.pop(a, None)
        if there["way"] == "join":
            self.unplug(there["name"])
        if "uptime-kuma" in self.state["apps"]:
            self.keep_watch(job, box)

    def power_there(self, a, what):
        worked, text = engine.command([what, self.container(a)], timeout=150)
        if not worked:
            raise No(f"Docker said: {text[-300:]}")

    def update_there(self, job, a, alone=False):
        """The newest version, the way the container was made. The old one comes back when the new one does not answer."""
        name, own, one = self.apps[a]["name"], self.state["apps"][a], {"name": self.container(a), "id": engine.inspect(self.container(a))["Id"]}
        whole = bool(self.config_folders(a))  # otherwise there is no way back: its database is apart from it, or its settings are in an unusual place
        if alone and not whole:
            self.step(job, f"{name} was here before OneClickarr, and its settings can't be saved first, so it is only updated by hand")
            return False
        if own.get("off") or engine.inspect(one["id"])["State"]["Status"] in ("exited", "created"):
            self.step(job, f"{name} is stopped, so it is left the way it is")
            return False
        self.look([a])
        worked, had = self.health.get(a, {}).get("state") == "running", {}

        def ready(about, new):
            had.update(image=about["Image"], tag=about["Config"]["Image"], new=new)
            if alone and new in own.get("bad", []):
                engine.command(["tag", had["image"], had["tag"]])
                return False
            if whole and about["State"]["Running"]:
                self.step(job, f"Saving a copy of {name}'s settings")
                engine.command(["stop", one["id"]], timeout=100)
                try:
                    had["copy"] = self.copy_there(a)
                except (OSError, tarfile.TarError) as e:
                    engine.command(["start", one["id"]])
                    engine.command(["tag", had["image"], had["tag"]])
                    raise No(f"Its settings could not be copied first, so nothing was changed. ({e})") from None
            return True
        try:
            new = others.newest(one, lambda text: self.step(job, text), lambda n: job["steps"][-1].update(percent=n), ready)
        except (others.Stuck, engine.EngineError) as e:
            if had.get("copy"):  # it was stopped for the copy
                with contextlib.suppress(engine.EngineError):
                    engine.command(["tag", had["image"], had["tag"]])
                    engine.command(["start", self.container(a)])
            raise No(str(e)) from e
        if not new:
            job["steps"][-1]["text"] = f"{name} waits for a better version than the newest one" if had else f"{name} already has the newest version"
        self.keep_up(engine.containers())
        if new and not self.wait_for(a, 240):
            if not worked or not had.get("copy"):
                raise No(f"The new version of {name} runs, but does not answer yet. Its log says why.")
            job["steps"][-1]["state"] = "failed"
            self.step(job, f"Going back to the old {name}")
            engine.command(["stop", self.container(a)], timeout=100)
            back = self.put_there(a, had["copy"])
            engine.command(["tag", had["image"], had["tag"]])
            with contextlib.suppress(others.Stuck, engine.EngineError):
                others.again({"name": self.container(a)})
            with self.lock:
                own["bad"] = [had["new"]]
                self.save()
            self.keep_up(engine.containers())
            fine = back and self.wait_for(a, 240)
            job["steps"][-1]["state"] = "done" if fine else "failed"
            raise No(f"The new version of {name} did not work, so " + ("the old one is running again with its old settings." if fine else f"OneClickarr put the old one back, but that does not answer yet. A copy of its settings is in {had['copy']}."))
        with self.lock:
            own["updated"] = int(time.time())
            if new:
                own.pop("bad", None)
            self.save()
        if new:
            engine.command(["rmi", had["image"]])
        return bool(new)

    def copy_there(self, a):
        """The settings of an app that was here before, as a file. The newest two are kept."""
        from .helper import SKIP_BACKUP
        name = f"{HOME}/backups/{a}-{time.strftime('%Y%m%d-%H%M%S')}.tgz"
        with tarfile.open(name + ".new", "w:gz", compresslevel=3) as tar:
            for n, (source, _) in enumerate(self.config_folders(a)):
                tar.add(HOST + source, arcname=str(n), filter=lambda t: None if t.name.split("/")[-1] in SKIP_BACKUP or not (t.isreg() or t.isdir() or t.issym()) else t)
        os.chmod(name + ".new", 0o600)
        os.replace(name + ".new", name)
        for old in sorted(f for f in os.listdir(f"{HOME}/backups") if re.fullmatch(re.escape(a) + r"-\d{8}-\d{6}\.tgz", f))[:-2]:
            os.unlink(f"{HOME}/backups/{old}")
        return name

    def put_there(self, a, copy):
        """Such a file back in place. What a copy leaves out, such as downloaded pictures, stays."""
        mounts = [x for n, (source, _) in enumerate(self.config_folders(a)) for x in ("-v", f"{source}:/to/{n}")]
        worked, text = engine.command(["run", "--rm", "--network", "none", *mounts, "-v", f"{copy}:/copy.tgz:ro", "--user", "0:0", "--entrypoint", "python3", IMAGE, "-c", PUT, *self.skipped()], timeout=900)
        if not worked:
            log.error("%s: its old settings could not be put back: %s", a, text[-300:])
        return worked

    @staticmethod
    def skipped():
        from .helper import SKIP_BACKUP
        return sorted(SKIP_BACKUP)

    def config_folders(self, a):
        """The folders with the settings of an app that was here before, for the backup: [(on this computer, inside)]"""
        if a in BIG:
            return []
        inside = {v.split(":")[1] for v in self.apps[a]["services"][a].get("volumes", []) if v.startswith("{config}") and "cache" not in v and "transcode" not in v and "." not in v.split(":")[1].rsplit("/", 1)[-1]}
        out = []
        for m in self.folders_in(a):
            if m["Destination"] in inside or m["Destination"] == "/config" or m["Destination"] in ALSO.get(a, []):
                out.append((m["Source"], m["Destination"]))
        return sorted(set(out))

    def bring_view(self, a, own):
        """What the page shows of an app that was here before."""
        there, whole = own["there"], False
        with contextlib.suppress(engine.EngineError):
            whole = bool(self.config_folders(a))
        return {"name": there["name"], "path": f"{there['base']}/", "safe": there["safe"], "asks": LOGIN.get(a), "user": (own.get("login") or {}).get("user", ""), "waits": self.needs_login(a), "signed": a not in LOGIN or bool(own.get("login")) and not own.get("snags") and not own.get("refused"), "shut": self.shut_until(a), "open": bool(own.get("open")), "saved": whole, "same": self.same_view(a, own), "keeps": a == "immich"}

