"""The Fix it button: finds out why an app does not work and repairs what can be repaired without losing anything.
Also the look around before OneClickarr goes on a computer that is in use already.
"""
import calendar
import contextlib
import logging
import os
import re
import shutil
import time

from . import catalog, connect, cures, drives, engine, others, outside
from .care import GB
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
def last_run(cid):
    """What a container wrote since it was last started. An older line may be about something that was solved long ago."""
    c = engine.inspect(cid)
    began = calendar.timegm(time.strptime(c["State"]["StartedAt"][:19], "%Y-%m-%dT%H:%M:%S"))
    return engine.logs(cid, 200, since=max(0, began - (60 if c.get("RestartCount") else 0)))  # one that keeps falling over tells it in the run before


class Remains(No):
    """Everything was tried. What is left is up to the person, so no step went wrong."""


class Mend:
    last_run = staticmethod(last_run)

    def finish(self, everything):
        """Finishes what was cut off while a container was being renewed, for example by a power cut: Docker then leaves
        a new one that never started, often with a number in front of its name. Each one is tried once."""
        if self.state.get("look_only"):
            return everything
        halves = {}
        for c in everything:  # not by app: the old and the new one can be there side by side
            app = str((c.get("Labels") or {}).get(engine.LABEL, "")).partition("/")[0]
            if not app or time.time() - c.get("Created", 0) < 180:  # it can be on its way right now
                continue
            name = (c.get("Names") or ["/"])[0].lstrip("/")
            cut = re.fullmatch(r"[0-9a-f]{12}_(oneclickarr-[\w.-]+)", name)
            own = self.state["apps"].get(app, {"off": app not in ("files", "family", "names")})
            if cut or c["State"] == "created" and not own.get("off"):
                halves[c["Id"]] = (cut and cut[1], c["State"] == "created" and not own.get("off"))
        sure, self.halves = [i for i in halves if i in self.halves and i not in self.tried_halves], set(halves)  # seen twice, to be sure
        for i in sure:
            self.tried_halves.add(i)
            name, start = halves[i]
            if name:
                other = next((c for c in everything if f"/{name}" in (c.get("Names") or [])), None)
                if other and other["State"] == "running":
                    engine.command(["rm", "-f", i])  # the old one is still at work
                    continue
                if other:
                    engine.command(["rm", "-f", other["Id"]])
                engine.command(["rename", i, name])
            if start:
                worked, text = engine.command(["start", i], timeout=120)
                log.info("Finished %s, which was cut off%s", name or i[:12], "" if worked else f". It does not start: {text[-200:]}")
        return engine.containers() if sure else everything

    def op_fix(self, ask_):
        if ask_.get("all"):
            names = [a for a, own in self.state["apps"].items() if own.get("snags") or not own.get("off") and self.health.get(a, {}).get("state") in ("problem", "stopped")]
            if not names:
                raise No("Every app works. There is nothing to fix.")
        else:
            names = [self.known(ask_.get("app"), installed=True)]
            if ask_.get("how"):
                a, how, which = names[0], str(ask_["how"]), str(ask_.get("id") or "")
                return {"job": self.queue(f"Fixing {self.apps[a]['name']}", lambda job: (job.update(found=[]), self.do_offer(job, a, how, which)), [a], soon=True)}
        names.sort(key=lambda a: a != "vpn")
        title = f"Fixing {self.apps[names[0]]['name']}" if len(names) == 1 else "Fixing your apps"
        return {"job": self.queue(title, lambda job: self.do_fix(job, names), names, soon=True)}

    def do_fix(self, job, names):
        job["found"], left = [], []
        for a in names:
            if a in self.state["apps"]:
                left += self.fix_one(job, a)
        if left:
            raise Remains(" ".join(left))

    def found(self, job, text, state="ok"):
        """One line of the result. state: ok (was fine), fixed, open (the person has to do something) or tip (nothing is wrong, but good to know)."""
        with self.lock:
            job["found"].append({"text": text, "state": state})

    def fix_one(self, job, a):
        """Returns what is still wrong, in words."""
        name, own, left = self.apps[a]["name"], self.state["apps"][a], []
        if own.get("off"):
            self.step(job, f"{name} was switched off. Starting it")
            own["off"] = False
        self.step(job, f"Looking at {name}")
        self.look([a])
        parts = {part: c for (app, part), c in engine.mine().items() if app == a}
        works = self.health.get(a, {}).get("state") == "running" or self.answers_soon(a, 6)

        if not works and self.half_made(a):
            self.start_over_app(job, a)
            self.found(job, f"{name} had never finished its own first setup, so it was made anew.", "fixed")
            works = True

        # Things that are wrong around the app
        if self.behind_vpn(a) and self.tunnel():
            self.look_at_already(True)
            if self.tunnel_state() != "running":
                self.found(job, f"{self.tunnel()} is not connected, and {name} waits for it so nothing goes past it. It is your own Gluetun, so look at it where you set it up.", "open")
                return [f"{self.tunnel()} is not connected, so {name} can't work."]
            self.mend_tunnel(engine.containers())
        elif self.behind_vpn(a) and a != "vpn":
            self.look(["vpn"])
            if self.health.get("vpn", {}).get("state") != "running":
                self.step(job, "Its VPN is not connected. Starting the VPN again")
                self.up(["vpn"], fresh=True)
                if not self.wait_for("vpn", 120):
                    self.found(job, f"The VPN does not connect, and {name} waits for it so nothing goes past it. Has your VPN plan ended? Otherwise put in a new WireGuard file.", "open")
                    return [f"The VPN does not connect, so {name} can't work."]
                self.found(job, "The VPN was not connected. It is again.", "fixed")
                works = self.wait_for(a, 90)

        if not works:
            fixed = self.start_it(job, a, parts)
            if not fixed:
                return [*left, f"{name} still does not work."]
        else:
            self.found(job, f"{name} runs and answers.")
            with contextlib.suppress(OSError):
                at = outside.statvfs(HOME)
                if at.f_bavail * at.f_frsize < GB:
                    self.found(job, f"Only {at.f_bavail * at.f_frsize / GB:.1f} GB is free where your apps keep their settings. Make room there soon: without it they stop.", "open")
                    left.append("There is almost no room left on the disk with the settings of your apps.")

        # Folders it has to write in
        if not own.get("there"):
            for kind in catalog.holds(self.apps[a]):
                s = self.state["settings"]
                place = catalog.home_of(catalog.SPOTS[kind], s["data"], s.get("places", {}))
                d = drives.split(place)[0]
                with contextlib.suppress(No, engine.EngineError):
                    if d and not self.is_there(d):
                        self.found(job, f"The drive with your {kind} does not answer. Is it switched on and connected?", "open")
                        left.append(f"The drive with your {kind} does not answer.")
                        continue
                    if kind in ("photos", "cloud", "games"):
                        continue  # these apps make their folders themselves, with an owner of their own
                    note = self.check_place(place, kind, *self.owner())
                    if note:
                        self.found(job, note, "open")
                        left.append(f"{name} can't use the folder with your {kind} fully.")

        # What the app itself says is wrong. Before its links, because some of them wait for that
        if not self.needs_login(a):
            self.step(job, f"Looking for the usual problems of {name}")
            left += self.look_inside(job, a)
        had = list(own.get("snags", []))
        self.step(job, f"Checking how {name} works together with your other apps")
        try:
            self.do_connect(job, [a])
        except (No, engine.EngineError) as e:
            log.info("%s: %s", a, e)
        self.old_files_in(job, a)
        now = self.state["apps"][a].get("snags", [])
        for s in now:
            self.found(job, s, "open")
        if any(re.search(r"does not (know|accept) (the|this) login", s) for s in now):
            with self.lock:
                job["found"].append({"text": f"Did you change the name or the password inside {name}? Then type the new one in its settings here, and everything works again.", "state": "offer", "button": "Type the login", "to": f"#/app/{a}/settings"})
        if a in self.state.get("owner_away", {}):  # see bosses.py
            with self.lock:
                job["found"].append({"text": f"Your login does not open {name} any more. OneClickarr can give you your usual one back.", "state": "offer", "button": "Give me my login back", "to": f"#/app/{a}/settings"})
            self.offer_copy(job, a)
        apart = connect.fewer_notes(self.state["apps"][a].get("notes", []))
        for n in apart:
            self.found(job, n, "tip")
        if now:
            left.append(f"{name} works, but not everything around it does.")
        elif had:
            self.found(job, "Its links to your other apps work again.", "fixed")
        elif self.state["apps"][a].get("later"):
            self.found(job, "Some of its links wait until the other app is set up. They are made by themselves then.")
        else:
            self.found(job, "Its other links work." if apart else "Its links to your other apps work.")
        return left

    def look_inside(self, job, a):
        """The usual problems of this app, see cures.py."""
        name, left = self.apps[a]["name"], []

        class Say:
            def __call__(_, text, state):  # noqa: N805
                self.found(job, text, state)
                if state == "open" and not left:
                    left.append(f"{name} runs, but something in it needs you.")

            def offer(_, text, button, what):  # noqa: N805
                self.offer(job, text, button, a, what, "")
        say = Say()
        for look in (lambda: cures.LOOKS.get(a, lambda *_: None)(self.box(), say), lambda: cures.can_ask_names(self.box(), a, say)):
            try:
                look()
            except cures.ERRORS as e:
                log.info("Looking into %s: %s", a, connect.plain(e)[:200])
        return left

    # ---- Files of an earlier installation: a new Nextcloud does not set itself up when they are in its folder ----

    def clear_spot(self, job, a):
        """Before a new installation. The files get another name, and nothing is deleted."""
        spot = self.apps[a].get("set_aside")
        if not spot:
            return
        folder = self.state["settings"]["data"]
        worked, text = self.in_folder(folder, f'[ -d {spot} ] && [ -n "$(ls -A {spot})" ] && echo full || true')
        if worked and "full" in text:
            self.step(job, f"Keeping the files of the {self.apps[a]['name']} you had before")
            self.state["apps"][a]["was"] = self.set_aside(folder, spot)

    def old_files_in(self, job, a):
        """Afterwards they are put into the new one, in a folder of their own."""
        own = self.state["apps"].get(a) or {}
        user, was = self.state["login"]["user"], own.get("was")
        if not was or own.get("snags") or not re.fullmatch(r"[\w.@-]+", user) or not re.fullmatch(r"[\w.-]+", was):
            return
        spot, name = self.apps[a]["set_aside"], f"From before {time.strftime('%Y-%m-%d')}"
        worked, text = self.in_folder(self.state["settings"]["data"], f'[ -n "$(ls -A {was}/{user}/files 2>/dev/null)" ] || exit 0; [ -d {spot}/{user}/files ] || exit 1; [ ! -e "{spot}/{user}/files/{name}" ] || exit 1; mv {was}/{user}/files "{spot}/{user}/files/{name}" && echo moved')
        with self.lock:
            own.pop("was", None)
            self.save()
        if worked and "moved" in text:
            self.step(job, f"Putting your old files into it, in the folder {name}")
            with contextlib.suppress(connect.Snag, engine.EngineError):
                connect.next_words(self.box(), "files:scan", f"--path=/{user}/files/{name}", timeout=1800)

    def half_made(self, a):
        """Its own first setup never finished, so there is nothing in it that could be lost."""
        own = self.state["apps"].get(a)
        if not own or own.get("off") or self.brought(a) or own.get("tidied") or own.get("key"):  # it was set up once. When it does not know that any more, only its settings file is gone
            return False
        for top in (f"{HOME}/config/{a}/config/config.php", f"{HOME}/config/{a}/files/config/config.php", f"{HOME}/config/{a}/html/config/config.php"):
            with contextlib.suppress(OSError), open(top, encoding="utf-8", errors="replace") as f:
                if re.search(r"'installed'\s*=>\s*true", f.read()):
                    return False
        try:
            got = ask(f"{self.box().url(a)}/status.php", timeout=5, ok=False)
        except (Refused, engine.EngineError):
            return False
        return got.status == 200 and bool(re.search(r'"installed":\s*false', got.body))

    def start_over_app(self, job, a):
        """Makes an app anew that never got through its own first setup."""
        self.step(job, f"Starting {self.apps[a]['name']} from the beginning")
        with self.lock:
            self.state["apps"][a]["redone"] = True
        for (app, _), c in engine.mine().items():
            if app == a:
                engine.command(["rm", "-f", c["Id"]], timeout=90)
        config, aside = f"{HOME}/config/{a}", f"{HOME}/backups/half-{a}"
        shutil.rmtree(aside, ignore_errors=True)
        if os.path.isdir(config):  # there can't be anything in it, but it is kept until the next time all the same
            os.rename(config, aside)
        self.clear_spot(job, a)
        self.own_folders(a)
        self.write_compose()
        self.up([a])
        self.step(job, f"Waiting for {self.apps[a]['name']} to answer")
        if not self.wait_for(a):
            raise No(f"{self.apps[a]['name']} does not finish its own setup. Its log says why.")

    def answers_soon(self, a, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.look([a])
            if self.health.get(a, {}).get("state") == "running":
                return True
            time.sleep(1.5)
        return False

    def hide(self, a, text):
        for secret in [self.state["login"]["password"], (self.state["apps"][a].get("login") or {}).get("password", ""), *self.state["apps"][a].get("secrets", {}).values(), *(v for k, v in self.state["apps"][a].get("options", {}).items() if "password" in k)]:
            if len(str(secret)) > 5:
                text = text.replace(str(secret), "********")
        return text

    # ---- Look around first ----

    def op_check(self, _):
        """What OneClickarr finds on this computer that matters for it. Changes nothing."""
        out = []

        def add(what, state, text):
            out.append({"what": what, "state": state, "text": text})  # state: good, look (worth knowing), bad, unknown
        with contextlib.suppress(engine.EngineError):
            about = engine.call("GET", "/version")
            new = tuple(int(x) for x in about["Version"].split(".")[:1])
            add("Docker", "good" if new >= (24,) else "look", f"Version {about['Version']}." + ("" if new >= (24,) else " This is an old one. Update it when you can."))
        with open("/proc/meminfo", encoding="ascii") as f:
            memory = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
        add("Memory", "good" if memory["MemAvailable"] > 2 * GB else "look", f"{memory['MemAvailable'] / 2**30:.1f} GB of {memory['MemTotal'] / 2**30:.1f} GB is free. Most apps need 0.2 to 0.5 GB, Immich and Nextcloud more.")
        at = outside.statvfs(HOME)
        free = at.f_bavail * at.f_frsize
        add("Room for apps", "good" if free > 20 * GB else "look" if free > 5 * GB else "bad", f"{free / GB:.0f} GB is free where the apps go. Each needs about 0.5 to 2 GB.")
        found = others.find(self.apps)
        if found:
            add("Containers that are here already", "good", f"{len(found)}. None of them is changed. The ones OneClickarr knows get their widgets and accounts here.")
        busy = []
        with contextlib.suppress(engine.EngineError):
            taken = self.ports_taken()
            busy = [f"{self.apps[a]['name']} (port {self.apps[a]['port']}, used by {taken[self.apps[a]['port']]})" for a in self.apps if self.apps[a].get("port") in taken and a not in self.state["apps"]]
            add("Ports", "look" if busy else "good", f"The usual port is taken for {', '.join(busy[:6])}{' and others' if len(busy) > 6 else ''}. OneClickarr picks another one by itself when you install them." if busy else "The usual port of every app in the App store is free.")
            if 53 in taken and "adguard" not in self.state["apps"]:
                add("Answering names (port 53)", "look", f"This port is used by {taken[53]}. AdGuard Home and Unbound can't be installed next to it. Everything else can. The guide to encrypted DNS says what to do.")
        fire = [n for n, path, text in (("ufw", "/etc/ufw/ufw.conf", "ENABLED=yes"), ("firewalld", "/run/firewalld.pid", ""), ("firewalld", "/run/firewalld/firewalld.pid", "")) if os.path.exists(HOST + path) and text.lower() in drives._read(HOST + path).lower()]
        if fire:
            add("Firewall", "look", f"{' and '.join(dict.fromkeys(fire))} is on. OneClickarr does not touch it. Docker opens the ports of its containers past ufw, so apps can be reached from everywhere this computer can be reached from.")
        else:
            add("Firewall", "unknown", "OneClickarr sees no ufw or firewalld. Rules you wrote yourself (nftables, iptables) can't be read from here. OneClickarr never changes any.")
        with contextlib.suppress(OSError, StopIteration, IndexError):
            with open(f"{HOST}/proc/1/net/route", encoding="ascii") as f:
                cards = {line.split()[0] for line in list(f)[1:] if line.split()[1] in ("00000000", "00000080") and line.split()[0] != "lo"}
            tunnels = sorted({c for c in [*cards, *os.listdir(f"{HOST}/proc/1/net/dev_snmp6")] if re.match(r"(wg|tun|nordlynx|proton|mullvad|wgpia)", c)}) if os.path.isdir(f"{HOST}/proc/1/net/dev_snmp6") else sorted(c for c in cards if re.match(r"(wg|tun|nordlynx|proton|mullvad|wgpia)", c))
            if tunnels:
                add("VPN of this computer", "look", f"There is one ({', '.join(tunnels)}). OneClickarr does not touch it. Whether new containers go through it depends on its own rules: after installing a download app, compare its address with yours before you rely on it.")
        try:  # asked by Docker itself, so that its own proxy and mirror settings count
            engine.call("GET", "/distribution/busybox:stable/json", timeout=20)
            add("Internet", "good", "Apps can be downloaded.")
        except engine.EngineError as e:
            text = str(e)
            if re.search(r"toomanyrequests|rate limit", text, re.I):
                add("Internet", "look", "The internet works. Docker Hub wants this address to wait a while before more downloads, up to 6 hours.")
            else:
                add("Internet", "bad", f"Docker can't reach the place where apps are downloaded: {connect.plain(e)[:160]}")
        nets = [c["Subnet"] for n in engine.call("GET", "/networks") for c in (n.get("IPAM", {}).get("Config") or []) if c.get("Subnet") and n["Name"] == catalog.NETWORK]
        add("Network of the apps", "good", f"OneClickarr made one of its own ({', '.join(nets) or 'not known'}). The networks of your other containers stay as they are.")
        return {"found": out}
