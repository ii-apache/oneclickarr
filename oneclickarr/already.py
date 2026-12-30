"""What this computer had before OneClickarr: a Gluetun, backups, a UPS, something that updates containers, and names for the apps.

All of it is found by looking, and nothing about it is changed. OneClickarr shows it, uses it where that helps, and keeps
out of its way. What can't be read counts as not known. Each part has a switch of its own (see CARE in care.py).
"""
import concurrent.futures
import contextlib
import http.client
import json
import logging
import os
import re
import socket
import sqlite3
import ssl
import threading
import time
import urllib.parse

from . import catalog, dns, engine, others
from .drives import No
from .net import Refused, ask
from .sysd import Systemd

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
UNITS = ("/etc/systemd/system", "/run/systemd/system", "/usr/local/lib/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system")
# Programs that make copies: how the call that really makes one looks. A check or a clean-up is not a copy.
TOOLS = [("Borgmatic", r"\bborgmatic\b"), ("restic", r"\brestic\b[^\n]*\bbackup\b|\bbackup\b[^\n]*\brestic\b|\bresticprofile\b"), ("Borg", r"\bborg\b[^\n]*\bcreate\b"), ("Kopia", r"\bkopia\b[^\n]*\bsnapshot\b"), ("Duplicity", r"\bduplicity\b"), ("Duplicacy", r"\bduplicacy\b[^\n]*\bbackup\b"),
         ("rsnapshot", r"\brsnapshot\b"), ("rdiff-backup", r"\brdiff-backup\b"), ("Timeshift", r"\btimeshift\b[^\n]*--(?:create|check)"), ("btrbk", r"\bbtrbk\b"), ("Syncoid", r"\bsyncoid\b"), ("Proxmox Backup", r"\bproxmox-backup-client\b[^\n]*\bbackup\b")]
NO_COPY = re.compile(r"check|verify|test|prune|forget|heartbeat|restore|watch|report|monitor|clean|dpkg-db|alternatives", re.I)
BOXES = {"backrest": "Backrest", "duplicati": "Duplicati", "kopia": "Kopia", "borgmatic": "Borgmatic", "resticker": "restic", "restic-backup-docker": "restic", "docker-volume-backup": "Docker Volume Backup", "urbackup-server": "UrBackup", "duplicacy": "Duplicacy", "duplicacy-web": "Duplicacy", "autorestic": "autorestic"}
UPDATERS = {"watchtower": "Watchtower", "ouroboros": "Ouroboros", "diun": "Diun", "whats-up-docker": "What's up Docker", "wud": "What's up Docker", "tugtainer": "Tugtainer"}
DAY = 86400


def text_of(path, most=1 << 18):
    """A file of this computer, or nothing."""
    with contextlib.suppress(OSError, No):
        from .helper import real
        with open(HOST + real(path), encoding="utf-8", errors="replace") as f:
            return f.read(most)
    return ""


def names_in(folder):
    with contextlib.suppress(OSError):
        return sorted(os.listdir(HOST + folder))
    return []


def short_image(image):
    return engine.split_image(image)[0].rsplit("/", 1)[-1].lower()


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


# ---- Backups ----

NO_WAY = "Is stopped, because its VPN was switched off. Press Start to use it without a VPN."


def how_is(c):
    """running, problem, starting or stopped, from the line Docker shows about a container."""
    return "stopped" if c["State"] != "running" else "problem" if "(unhealthy)" in c["Status"] else "starting" if "health: starting" in c["Status"] else "running"


def tool_in(command):
    """Which program for copies a command calls, looking into the script it starts."""
    text = command
    for path in re.findall(r"(?<![\w.])/[\w./+-]+", command)[:4]:
        if not path.startswith(("/usr/bin/", "/bin/")) or path.endswith((".sh", ".py")):
            body = text_of(path)
            if "\0" not in body:
                text += "\n" + re.sub(r"^\s*#.*$", "", body, flags=re.M).replace("\\\n", " ")
    text = re.sub(r"\$\{?RESTIC\}?|\"\$\{?RESTIC\}?\"", "restic", text)
    return next((name for name, how in TOOLS if re.search(how, text)), None)


def timers():
    """Timers of systemd that make copies: [{id, name, tool, unit, service}]"""
    out = []
    for name in dict.fromkeys(n for folder in UNITS[:2] for n in names_in(f"{folder}/timers.target.wants")):
        stem = name.removesuffix(".timer")
        if not name.endswith(".timer") or NO_COPY.search(stem):
            continue
        timer = next(filter(None, (text_of(f"{u}/{name}") for u in UNITS)), "")
        service = next(iter(re.findall(r"^Unit=(\S+)", timer, re.M)), f"{stem}.service")
        about = next(filter(None, (text_of(f"{u}/{service}") or text_of(f"{u}/{re.sub(r'@.*', '@', stem)}.service") for u in UNITS)), "")
        tool = tool_in("\n".join(re.findall(r"^ExecStart=[-@:+!]*(.+)$", about.replace("\\\n", " "), re.M)))
        if tool or re.search(r"back-?up", stem, re.I):
            title = next(iter(re.findall(r"^Description=(.+)$", about, re.M)), stem)
            out.append({"id": slug(f"timer-{stem}"), "name": title.strip()[:80], "tool": tool, "kind": "timer", "unit": name, "service": service})
    return out


def crons():
    """The same for cron. Cron does not write down how it went."""
    out, lines = [], []
    for path in ["/etc/crontab", *(f"/etc/cron.d/{n}" for n in names_in("/etc/cron.d")), *(f"/var/spool/cron/crontabs/{n}" for n in names_in("/var/spool/cron/crontabs")), *(f"/var/spool/cron/{n}" for n in names_in("/var/spool/cron") if n != "crontabs")]:
        lines += [(path, line.strip()) for line in text_of(path).splitlines() if re.match(r"\s*(?:@\w+|[\d*/,-]+\s+[\d*/,-]+\s+)", line)]
    for day in ("daily", "weekly", "monthly"):
        lines += [(f"/etc/cron.{day}", f"/etc/cron.{day}/{n}") for n in names_in(f"/etc/cron.{day}")]
    for path, line in lines:
        what = line if line.startswith("/") else line.split(None, 1 if line.startswith("@") else 5)[-1]
        script = next(iter(re.findall(r"/([\w.+-]+)(?:\s|$)", what)), "")
        if NO_COPY.search(script):
            continue
        tool = tool_in(what)
        if tool or re.search(r"back-?up", script, re.I):
            every = next((d for d in ("daily", "weekly", "monthly") if path.endswith(d) or line.startswith(f"@{d}")), None)
            out.append({"id": slug(f"cron-{script or tool}"), "name": (re.sub(r"\.\w+$", "", script) or tool)[:80], "tool": tool, "kind": "cron", "every": every})
    return list({b["id"]: b for b in out}.values())


def newest_in(folder):
    """When the last copy arrived in a folder. The programs for copies each write a new file for every one."""
    at = HOST + folder
    names = os.listdir(at)
    spots = [f"{at}/snapshots"] if "snapshots" in names and "config" in names else [f"{at}/{n}" for n in names if re.fullmatch(r"(index|integrity|hints)\.\d+", n)] if "data" in names and "config" in names else [at]
    best = 0
    for spot in spots:
        if spot.endswith("snapshots") or spot == at:
            for n, e in enumerate(os.scandir(spot)):
                if n > 5000:
                    break
                with contextlib.suppress(OSError):
                    best = max(best, e.stat(follow_symlinks=False).st_mtime)
        else:
            best = max(best, os.stat(spot).st_mtime)
    return int(best) or None


# ---- Things that update containers ----

def watchtower_rules(about):
    """How a Watchtower was started: what it may touch, and whether it only looks."""
    env = dict(e.split("=", 1) for e in about["Config"].get("Env") or [] if "=" in e)
    args, out, names = list(about["Config"].get("Cmd") or []), {}, []
    yes = lambda v: str(v).lower() in ("true", "1", "yes")  # noqa: E731
    long = {"-e": "label-enable", "-m": "monitor-only", "-s": "schedule", "-i": "interval", "-x": "disable-containers", "-R": "no-restart", "-S": "include-stopped"}
    takes = {"schedule", "interval", "scope", "disable-containers"}
    known = {"label-enable": yes(env.get("WATCHTOWER_LABEL_ENABLE")), "monitor-only": yes(env.get("WATCHTOWER_MONITOR_ONLY")), "scope": env.get("WATCHTOWER_SCOPE", ""), "schedule": env.get("WATCHTOWER_SCHEDULE", ""), "interval": env.get("WATCHTOWER_POLL_INTERVAL", ""), "disable-containers": env.get("WATCHTOWER_DISABLE_CONTAINERS", "")}
    while args:
        one = args.pop(0)
        if not one.startswith("-"):
            if one not in ("/watchtower", "watchtower"):
                names.append(one)
            continue
        key, _, value = one.partition("=")
        key = long.get(key, key.lstrip("-"))
        if key in takes:
            known[key] = value or (args.pop(0) if args else "")
        elif key in known:
            known[key] = yes(value) if value else True
        elif not value and args and not args[0].startswith("-") and key.startswith(("notification", "host", "tls", "api", "http", "stop", "log", "warn", "registry")) and key not in ("tlsverify", "notification-report", "http-api-update", "http-api-metrics", "http-api-periodic-polls"):
            args.pop(0)
    out.update(only=names, label=known["label-enable"], looks=known["monitor-only"], scope=known["scope"], without=[n for n in re.split(r"[,\s]+", known["disable-containers"]) if n], schedule=known["schedule"], interval=known["interval"])
    return out


def updates_it(rules, c):
    """Does this Watchtower update that container?"""
    labels, name = c.get("Labels") or {}, c["Names"][0].lstrip("/")
    own = {k: labels.get(f"com.centurylinklabs.watchtower.{k}", "").lower() for k in ("enable", "monitor-only", "scope")}
    if rules["looks"] or own["monitor-only"] == "true" or own["enable"] == "false" or c["State"] != "running" or "@sha256:" in c["Image"] or c["Image"].startswith("sha256:"):
        return False
    return not (rules["only"] and name not in rules["only"] or name in rules["without"] or rules["label"] and own["enable"] != "true" or rules["scope"] and own["scope"] != rules["scope"].lower())


def spoken_time(schedule, interval):
    """'0 0 4 * * *' -> 'every day at 4:00'. None when it is more special than that."""
    if schedule:
        parts = schedule.split()
        parts = parts[1:] if len(parts) == 6 else parts
        if len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit() and parts[2:4] == ["*", "*"]:
            days = {"*": "every day", "0": "every Sunday", "1": "every Monday", "2": "every Tuesday", "3": "every Wednesday", "4": "every Thursday", "5": "every Friday", "6": "every Saturday", "7": "every Sunday"}
            if parts[4] in days:
                return f"{days[parts[4]]} at {int(parts[1])}:{int(parts[0]):02}"
        return {"@daily": "every day", "@midnight": "every day at 0:00", "@weekly": "every week", "@hourly": "every hour"}.get(schedule.strip())
    seconds = int(interval) if str(interval).isdigit() else DAY
    return "every day" if seconds == DAY else f"every {seconds // 3600} hours" if seconds >= 7200 and seconds % 3600 == 0 else "every hour" if seconds == 3600 else None


# ---- Names somebody gave to the apps ----

def from_npm(folder):
    """The names in Nginx Proxy Manager: [{name, safe, host, port, inner}]. Read from its file, so no login is needed."""
    path = HOST + folder + "/database.sqlite"
    if not os.path.exists(path):
        raise No("It keeps its list in a database of its own, which can't be read from here.")
    out, link = [], sqlite3.connect(f"file:{urllib.parse.quote(path)}?mode=ro&immutable=1", uri=True, timeout=5)
    try:
        for names, host, port, inner, cert in link.execute("select domain_names, forward_host, forward_port, forward_scheme, certificate_id from proxy_host where is_deleted = 0 and enabled = 1"):
            out += [{"name": n.lower(), "safe": bool(cert), "host": str(host), "port": int(port), "inner": inner, "cert": int(cert or 0)} for n in json.loads(names) if "*" not in n]
        certs = [{"id": i, "names": json.loads(n or "[]"), "title": title or "", "itself": by == "letsencrypt", "until": str(until or "")[:10]} for i, n, title, by, until in link.execute("select id, domain_names, nice_name, provider, expires_on from certificate where is_deleted = 0")]
    finally:
        link.close()
    return out, certs


def rewrites(text):
    """{name: address}, from the settings file of AdGuard Home. A name can begin with a star."""
    out = {}
    if re.search(r"(?m)^\s*rewrites_enabled:\s*false", text):
        return out
    for block in re.findall(r"(?m)^\s*rewrites:\s*\n((?:\s+.*\n?)*)", text):
        for item in re.split(r"(?m)^\s*- ", block)[1:]:
            of = dict(re.findall(r"""(?m)^\s*(domain|answer|enabled):\s*['"]?([^'"\n]*?)['"]?\s*$""", item))
            if of.get("domain") and re.fullmatch(r"[\d.]{7,15}", of.get("answer", "")) and of.get("enabled") != "false":
                out[of["domain"].lower()] = of["answer"]
    return out


def leads_to(name, known):
    """The address a name has in such a list."""
    parts = name.split(".")
    return next((known[n] for n in [name, *(f"*.{'.'.join(parts[i:])}" for i in range(1, len(parts)))] if n in known), None)


def knock(name, at, safe):
    """What the program at this address says when it is asked for a name, as a number, or None without an answer."""
    port = 443 if safe else 80
    link = http.client.HTTPConnection(name, port, timeout=6)
    try:
        link.sock = socket.create_connection((at, port), timeout=6)
        if safe:
            link.sock = ssl._create_unverified_context().wrap_socket(link.sock, server_hostname=name)  # the person's own certificate, on the person's own computer. Whether a device trusts it is asked on the device
        link.request("GET", "/", headers={"Host": name, "Accept": "*/*"})
        return link.getresponse().status
    except (OSError, http.client.HTTPException, ValueError):
        return None
    finally:
        link.close()


def from_labels(found):
    """The names that Traefik and Caddy read from labels on the containers."""
    out = []
    for c in found:
        labels, name = c.get("Labels") or {}, (c.get("Names") or ["/"])[0].lstrip("/")
        if labels.get("traefik.enable", "true").lower() != "false":
            for key, rule in labels.items():
                got = re.fullmatch(r"traefik\.http\.routers\.([^.]+)\.rule", key)
                hosts = re.findall(r"`([^`]+)`", " ".join(re.findall(r"Host\(([^)]*)\)", rule))) if got and "PathPrefix" not in rule else []
                port = next((int(v) for k, v in labels.items() if re.fullmatch(r"traefik\.http\.services\.[^.]+\.loadbalancer\.server\.port", k) and v.isdigit()), None)
                safe = got and (any(k.startswith(f"traefik.http.routers.{got[1]}.tls") for k in labels) or "secure" in labels.get(f"traefik.http.routers.{got[1]}.entrypoints", "") or "443" in labels.get(f"traefik.http.routers.{got[1]}.entrypoints", ""))
                out += [{"name": n.lower(), "safe": bool(safe), "host": name, "port": port, "inner": "http"} for n in hosts if "*" not in n and "{" not in n]
        for key, value in labels.items():
            if re.fullmatch(r"caddy(_\d+)?", key):
                port = next((int(p) for p in re.findall(r"\{\{upstreams[^}]*?(\d+)\}\}", labels.get(f"{key}.reverse_proxy", ""))), None)
                out += [{"name": n.lower().removeprefix("https://").removeprefix("http://"), "safe": not n.startswith("http://"), "host": name, "port": port, "inner": "http"} for n in re.split(r"[,\s]+", value) if "." in n and "*" not in n and "{" not in n]
    return out


def from_caddyfile(text):
    """name.example.org { reverse_proxy host:port }"""
    out = []
    text = re.sub(r"(?m)(^|\s)#.*$", "", text)
    for names, body in re.findall(r"(?m)^([^\s{}(][^\n{}]*?)\s*\{\n(.*?)^\}", text, re.S):
        to = re.search(r"\breverse_proxy\s+(?:\*\s+|/\*?\s+)?(https?://)?([\w.-]+):(\d+)", body)
        if to:
            out += [{"name": re.sub(r"^https?://|:\d+$", "", n).lower(), "safe": not n.startswith("http://") and not n.endswith(":80"), "host": to[2], "port": int(to[3]), "inner": "https" if to[1] == "https://" else "http"} for n in re.split(r"[,\s]+", names) if "." in n and "*" not in n and "{" not in n]
    return out


class Already:
    """The part of the helper that knows about it."""

    def begin_already(self):
        self.already, self.already_at, self.already_lock = {"vpn": [], "backups": [], "updates": [], "names": None}, 0, threading.Lock()
        self.folder_job, self.ups_retry, self.checked_names, self.names_by, self.already_apps = None, 0, {}, None, None

    def look_at_already(self, now=False):
        """Every quarter of an hour, and when the page asks for it. Cheap: a few files, and one list from Docker."""
        with self.already_lock:
            here = sorted(self.state["apps"])
            if not now and time.time() - self.already_at < 900 and here == self.already_apps and not self.tunnel_changed():
                return
            self.already_at, self.already_apps = time.time(), here
            found, out = engine.containers() if now else engine.recent(), dict(self.already)
            for part, work in (("vpn", self.find_vpn), ("backups", self.find_backups), ("updates", self.find_updaters), ("names", self.find_names)):
                try:
                    out[part] = work(found)
                except Exception:
                    log.exception("Looking for what was here before failed (%s)", part)
            self.already = out
            self.look_intact(found)
            if time.time() > self.ups_retry:
                self.ups_retry = time.time() + 3600
                self.use_their_ups()

    def op_already(self, ask_):
        what = ask_.get("what")
        if what == "look":
            self.ups_retry = self.ntfy_tried = 0
            self.look_at_already(True)
            self.check_names()
            return {}
        if what == "settings":
            return {"found": self.found_settings()}
        if what == "name":
            return self.add_name(ask_)
        raise No("Unknown request.")

    def already_view(self):
        a = self.already
        return {"vpn": a["vpn"], "backups": a["backups"] if self.care("own_backup")["on"] else [], "backups_seen": len(a["backups"]), "updates": a["updates"], "names": self.names_shown(), "ntfy": self.ntfy_found_view(), "tunnel": self.tunnel(), "ups": bool((self.state.get("ups") or {}).get("theirs"))}

    # ---- Gluetun ----

    def find_vpn(self, found):
        out = []
        for c in found:
            if (c.get("Labels") or {}).get(engine.LABEL) or short_image(c["Image"]) != "gluetun" or not c.get("Names"):
                continue
            name, on = c["Names"][0].lstrip("/"), c["State"] == "running"
            ip = None
            if on:
                worked, text = engine.command(["exec", c["Id"], "cat", "/tmp/gluetun/ip"], timeout=10)
                ip = text.strip() if worked and re.fullmatch(r"[0-9a-f.:]{3,45}", text.strip()) else None
            users = [f["Names"][0].lstrip("/") for f in found if (f.get("HostConfig") or {}).get("NetworkMode") == f"container:{c['Id']}" and f.get("Names")]
            out.append({"name": name, "state": how_is(c), "ip": ip, "users": [u for u in users if u != "oneclickarr-tunnel-in"]})
        return out

    def tunnel_changed(self):
        """The Gluetun that the downloads need is looked at every minute, the rest four times an hour."""
        name = self.tunnel()
        with contextlib.suppress(engine.EngineError):
            c = next((c for c in engine.recent() if "/" + name in (c.get("Names") or [])), None) if name else None
            return bool(name) and (how_is(c) if c else "gone") != next((v["state"] for v in self.already["vpn"] if v["name"] == name), "gone")
        return False

    def tunnel(self):
        """The name of the person's own Gluetun, when new download apps go through it."""
        own = self.care("own_vpn")
        return own["name"] if own["on"] and own["name"] and "vpn" not in self.state["apps"] else None

    def tunnel_state(self):
        """How the VPN is doing, whoever made it: running, problem, stopped, starting, or None when there is none."""
        if "vpn" in self.state["apps"]:
            return self.health.get("vpn", {}).get("state")
        name = self.tunnel()
        return name and next((v["state"] for v in self.already["vpn"] if v["name"] == name), "stopped")

    def busy_inside(self, name, but=()):
        """Ports that are in use inside the network of a Gluetun already."""
        out = set()
        with contextlib.suppress(engine.EngineError, OSError, ValueError, IndexError):
            pid = engine.inspect(name)["State"]["Pid"]
            for kind in ("tcp", "tcp6"):
                with open(f"{HOST}/proc/{pid}/net/{kind}", encoding="ascii") as f:
                    out |= {int(line.split()[1].split(":")[1], 16) for line in list(f)[1:] if line.split()[3] == "0A"}
        return out - {catalog.inside_port(self.apps[a], own) for a, own in self.state["apps"].items() if self.behind_vpn(a) and a not in but}

    def use_own_vpn(self, new, old):
        if new["on"]:
            if "vpn" in self.state["apps"]:
                raise No("OneClickarr's own Gluetun does this already. Remove that one first.")
            self.look_at_already(True)
            one = next((v for v in self.already["vpn"] if v["name"] == new["name"]), None)
            if not one:
                raise No("This Gluetun is gone.")
            if one["state"] != "running":
                raise No(f"{one['name']} is not connected right now. Bring it up first, so nothing goes past it.")
            if "sabnzbd" in self.state["apps"] and not self.brought("sabnzbd"):
                self.room_inside("sabnzbd", one["name"])
        apps = [a for a in self.state["apps"] if self.apps[a].get("vpn") and not self.brought(a)]
        if apps and (new["on"], new["name"]) != (old["on"], old["name"]):
            self.queue(f"Sending your downloads through {new['name']}" if new["on"] else f"Letting go of {old['name']}", lambda job: self.do_own_vpn(job, new, apps), apps)

    def room_inside(self, a, name):
        port = catalog.inside_port(self.apps[a], self.state["apps"].get(a) or {"port": self.apps[a]["port"]})
        if port in self.busy_inside(name):
            raise No(f"{self.apps[a]['name']} needs port {port} inside {name}, and another app there has it already. Use the one you have, or install this one without the VPN.")

    def do_own_vpn(self, job, new, apps):
        with self.lock:
            self.state.setdefault("care", {})["own_vpn"] = new
            for a in apps:
                own = self.state["apps"][a]
                if new["on"]:
                    own["vpn"] = True
                    if NO_WAY in own.get("snags", []):  # stopped only for this
                        own.pop("off", None)
                        own["snags"].remove(NO_WAY)
                elif own.get("vpn", True) and not own.get("off"):  # never let them go online without the VPN before the person says so
                    own.update(off=True, snags=[NO_WAY])
            self.save()
        self.step(job, "Changing the way of your download apps")
        for a in apps:
            engine.command(["rm", "-f", f"oneclickarr-{a}"], timeout=90)
        self.write_compose()
        self.clear_tunnel()
        on = [a for a in apps if not self.state["apps"][a].get("off")]
        if on:
            self.up(on)
            for a in on:
                self.step(job, f"Waiting for {self.apps[a]['name']} to answer")
                self.wait_for(a)
            self.do_connect(job, on)

    def clear_tunnel(self):
        """The two small doors are only there while something is behind somebody's own Gluetun."""
        if not self.tunnel() or not any(self.behind_vpn(a) for a in self.state["apps"]):
            engine.command(["rm", "-f", "oneclickarr-tunnel", "oneclickarr-tunnel-in"], timeout=60)

    def tunnel_services(self, behind):
        """in: next to the apps. out: with their ports, in the network where the others look for them under the name vpn."""
        name = self.tunnel()
        if not name or not behind:
            return {}
        ports = ",".join(str(catalog.inside_port(self.apps[a], self.state["apps"][a])) for a in sorted(behind))
        same = {"image": IMAGE, "pull_policy": "never", "restart": "unless-stopped", "read_only": True, "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "mem_limit": "96m", "pids_limit": 512, "environment": {"PORTS": ports}, "volumes": [{"type": "volume", "source": "oneclickarr-tunnel", "target": "/tunnel"}]}
        label = lambda part: {"oneclickarr.app": f"tunnel/{part}", "com.centurylinklabs.watchtower.enable": "false"}  # noqa: E731
        return {"tunnel-in": {**same, "container_name": "oneclickarr-tunnel-in", "command": ["python3", "-m", "oneclickarr.tunnel", "in"], "network_mode": f"container:{name}", "labels": label("in")},
                "tunnel": {**same, "container_name": "oneclickarr-tunnel", "command": ["python3", "-m", "oneclickarr.tunnel", "out"], "networks": {catalog.NETWORK: {"aliases": ["vpn"]}}, "labels": label("tunnel"), "ports": [p for a in sorted(behind) for p in catalog.publish(self.apps[a], self.state["apps"][a], self.common())]}}

    def mend_tunnel(self, found):
        """Somebody's Gluetun was started or made again. Everything in its network has lost it, and starts again too."""
        name = self.tunnel()
        behind = [a for a, own in self.state["apps"].items() if self.behind_vpn(a) and not own.get("off")]
        if not name or not behind:
            return
        by = {n.lstrip("/"): c for c in found for n in c.get("Names") or []}
        tunnel = by.get(name)
        if not tunnel or tunnel["State"] != "running":
            return
        since = engine.inspect(tunnel["Id"])["State"]["StartedAt"]
        for one in ["oneclickarr-tunnel-in", *(f"oneclickarr-{a}" for a in behind)]:
            c = by.get(one)
            about = c and engine.inspect(c["Id"])
            if not about or about["HostConfig"]["NetworkMode"] != f"container:{tunnel['Id']}" or about["State"]["StartedAt"] < since or c["State"] in ("exited", "created"):
                log.info("%s was started again, so the download apps are too", name)
                engine.command(["rm", "-f", "oneclickarr-tunnel-in", *(f"oneclickarr-{a}" for a in behind)], timeout=100)
                self.up(behind)
                return

    # ---- Backups ----

    def find_backups(self, found):
        out, own = timers() + crons(), self.care("own_backup")
        for c in found:
            labels = c.get("Labels") or {}
            kind = BOXES.get(short_image(c["Image"]))
            if kind and not labels.get(engine.LABEL) and c.get("Names"):
                name = c["Names"][0].lstrip("/")
                out.append({"id": slug(f"box-{name}"), "name": name, "tool": kind, "kind": "box", "stopped": c["State"] != "running"})
        out = [b for b in out if b["id"] not in own["skip"]]
        seen = self.state.setdefault("own_backups", {})
        with contextlib.suppress(OSError):
            with Systemd() as ask_sys:
                for b in out:
                    if b["kind"] == "timer":
                        self.ask_timer(ask_sys, b, seen)
        if own["folder"]:
            out.append(self.ask_folder(own["folder"]))
        for b in out:
            got = seen.get(b["id"], {})
            b.setdefault("last", got.get("last"))
            b.setdefault("ok", got.get("ok"))
            b["late"] = self.is_late(b, own["days"])
        for gone in [i for i in seen if i not in {b["id"] for b in out}]:
            seen.pop(gone)
        return out

    @staticmethod
    def is_late(b, days):
        """True or False only when both the last time and how often are known."""
        if not b.get("last"):
            return None
        every = b.get("gap") or {"daily": DAY, "weekly": 7 * DAY, "monthly": 31 * DAY}.get(b.get("every"))
        most = days * DAY if days else every and every * 1.5 + DAY / 2
        return time.time() - b["last"] > most if most else None

    def ask_timer(self, ask_sys, b, seen):
        """When it ran, and whether it went well. systemd forgets that when the computer starts again, so it is written down."""
        state, result = ask_sys(b["service"], "Unit", "ActiveState"), ask_sys(b["service"], "Service", "Result")
        ended, last, soon = (int(v or 0) / 1e6 for v in (ask_sys(b["service"], "Service", "ExecMainExitTimestamp"), ask_sys(b["unit"], "Timer", "LastTriggerUSec"), ask_sys(b["unit"], "Timer", "NextElapseUSecRealtime")))
        b["running"] = state in ("activating", "active") and not ended >= last > 0
        b["next"] = int(soon) if time.time() < soon < time.time() + 400 * DAY else None
        old = seen.get(b["id"], {})
        if ended and not b["running"]:
            ok = result == "success"
            new = {"last": int(ended) if ok else old.get("last"), "ok": ok, "tried": int(ended)}
        elif last and last > old.get("tried", 0) + 60 and not b["running"]:
            new = {**old, "last": int(last), "ok": None, "tried": int(last)}  # it ran before the last start of this computer, and nobody wrote down how it went
        else:
            new = old
        if b["next"] and last:
            new = {**new, "gap": max(3600, int(b["next"] - last))}
        if new != old:
            seen[b["id"]] = new
            self.save()
        b.update(last=new.get("last"), ok=new.get("ok"), gap=new.get("gap"), tried=new.get("tried"))

    def ask_folder(self, folder):
        """A drive in the network that does not answer would hold everything up, so this has a thread of its own."""
        b = {"id": "folder", "name": folder, "tool": None, "kind": "folder", "gap": DAY}
        if self.folder_job and self.folder_job.is_alive():
            return {**b, "error": "The folder does not answer."}
        got = {}

        def work():
            try:
                got["last"] = newest_in(self.real(folder))
            except (OSError, No):
                got["error"] = "The folder can't be read. Is its drive connected?"
        self.folder_job = threading.Thread(target=work, daemon=True)
        self.folder_job.start()
        self.folder_job.join(8)
        return {**b, **(got or {"error": "The folder does not answer."})}

    def use_own_backup(self, new, _):
        if new["folder"]:
            if not new["folder"].startswith("/"):
                raise No("Pick the folder where this computer sees the copies, for example under /mnt.")
            if not os.path.isdir(HOST + self.real(new["folder"])):
                raise No("There is no such folder on this computer.")
        self.already_at = 0

    def backup_trouble(self):
        """For the messages: {key: (wrong, kind, title, text, over)}"""
        out = {}
        for b in self.already["backups"] if self.care("own_backup")["on"] else []:
            wrong = True if b.get("ok") is False or b["late"] else False if b.get("last") and b["late"] is False else None
            why = "The last try did not work." if b.get("ok") is False else f"The last good copy is {int((time.time() - b['last']) / DAY)} days old." if b["late"] else ""
            out[("ownbackup", b["id"])] = (wrong, "backup", f"Your backup {b['name']} needs a look", f"{why} It is not one of OneClickarr's, so look at it where you set it up.", f"Your backup {b['name']} is fine again")
        return out

    # ---- UPS ----

    @staticmethod
    def their_ups():
        """The UPS this computer listens to already, through NUT or apcupsd."""
        for path in ("/etc/nut/upsmon.conf", "/etc/ups/upsmon.conf"):
            got = re.search(r"^\s*MONITOR\s+\"?([\w.-]+)@([\w.-]+|\[[0-9a-fA-F:]+\])(?::(\d+))?\"?\s", text_of(path), re.M)
            if got:
                return {"ups": got[1], "host": got[2].strip("[]"), "port": int(got[3] or 3493), "by": "NUT"}
        conf = text_of("/etc/apcupsd/apcupsd.conf")
        if conf and re.search(r"^\s*NETSERVER\s+on", conf, re.M) and os.path.exists(f"{HOST}/etc/apcupsd/apcupsd.conf") and any(n.startswith("apcupsd") for n in names_in("/run")):
            return {"ups": "", "host": "localhost", "port": int(next(iter(re.findall(r"^\s*NISPORT\s+(\d+)", conf, re.M)), 3551)), "by": "apcupsd"}
        return None

    def use_their_ups(self):
        """Shows it by itself, once it has really answered. Shutting down stays with the program that does it already."""
        mine = self.state.get("ups") or {}
        if mine.get("theirs") and self.ups.get("away") and not self.their_ups():  # the program that watched it was removed
            self.forget_ups(False)
        if self.state.get("ups") or self.state.get("no_ups") or not self.care("own_ups")["on"] or not self.state["settings"]:
            return
        one = self.their_ups()
        if not one:
            return
        base = {"percent": 30, "minutes": 5, "after": 0, "off": False, "theirs": True, "by": one["by"], "ups": one["ups"], "port": one["port"]}
        here = one["host"] in ("localhost", "127.0.0.1", "::1")
        for ups in ([{**base, "kind": "net", "host": self.gateway()}, {**base, "kind": "here"}] if here else [{**base, "kind": "net", "host": one["host"]}]):
            try:
                if ups["kind"] == "here":
                    if self.state.get("look_only"):
                        return
                    self.raise_ups(ups)
                self.first_words(ups, 1 if ups["kind"] == "net" else 3)
                self.use(ups)
                log.info("Shows the UPS this computer has already")
                return
            except (No, engine.EngineError):
                if ups["kind"] == "here":
                    engine.command(["rm", "-f", "oneclickarr-ups"], timeout=60)

    def use_own_ups(self, new, old):
        if new["on"] and not old["on"]:
            with self.lock:
                self.state.pop("no_ups", None)
            self.ups_retry = self.already_at = 0
        elif old["on"] and not new["on"] and (self.state.get("ups") or {}).get("theirs"):
            self.op_ups({"what": "forget"})

    # ---- Updates ----

    def find_updaters(self, found):
        out = []
        for c in found:
            kind = UPDATERS.get(short_image(c["Image"]))
            if not kind or not c.get("Names") or c["State"] == "created":
                continue
            one = {"name": c["Names"][0].lstrip("/"), "kind": kind, "state": "running" if c["State"] == "running" else "stopped", "mine": bool((c.get("Labels") or {}).get(engine.LABEL)), "does": "tells" if kind == "Diun" else "unknown", "covers": [], "when": None}
            if kind == "Watchtower":
                rules = watchtower_rules(engine.inspect(c["Id"]))
                one.update(does="tells" if rules["looks"] else "updates", when=spoken_time(rules["schedule"], rules["interval"]))
                if one["state"] == "running":
                    one["covers"] = sorted(o["Names"][0].lstrip("/") for o in found if o.get("Names") and o["Id"] != c["Id"] and updates_it(rules, o))
            out.append(one)
        return out

    def updated_elsewhere(self):
        """Apps that something else updates, so OneClickarr's own round at night leaves them out."""
        if not self.care("own_updates")["on"]:
            return set()
        names = {n for u in self.already["updates"] for n in u["covers"]}
        return {a for a, own in self.state["apps"].items() if own.get("there") and own["there"]["name"] in names}

    # ---- Names ----

    def find_names(self, found):
        """{by, where, at, names, certs, error}: what gives the apps names, and the names it knows."""
        by = next((c for c in found if re.search(r"nginx-proxy-manager", c["Image"].lower()) and c["State"] == "running"), None)
        labelled = from_labels(found)
        if by:
            out = {"by": "Nginx Proxy Manager", "where": by["Names"][0].lstrip("/"), "names": [], "certs": [], "error": None}
            folder = next((m["Source"] for m in engine.inspect(by["Id"])["Mounts"] if m["Destination"] == "/data"), None)
            try:
                if not folder:
                    raise No("It has no folder on this computer.")
                out["names"], out["certs"] = from_npm(self.real(folder))
            except (No, OSError, ValueError, sqlite3.Error) as e:
                out["error"] = str(e) if isinstance(e, No) else "Its list can't be read right now."
            out["doors"] = [p["PublicPort"] for p in by.get("Ports") or [] if p.get("PublicPort") and p["PrivatePort"] in (80, 443)]
        elif labelled:
            by = next((c for c in found if short_image(c["Image"]) in ("traefik", "caddy-docker-proxy", "caddy") and c["State"] == "running"), None)
            if not by:
                return None
            out = {"by": "Traefik" if short_image(by["Image"]) == "traefik" else "Caddy", "where": by["Names"][0].lstrip("/"), "names": labelled, "certs": [], "error": None}
        else:
            by = next((c for c in found if short_image(c["Image"]) == "caddy" and c["State"] == "running" and not (c.get("Labels") or {}).get(engine.LABEL)), None)
            file = by and next((m["Source"] + ("" if m["Destination"].endswith("Caddyfile") else "/Caddyfile") for m in engine.inspect(by["Id"])["Mounts"] if m["Destination"] in ("/etc/caddy", "/etc/caddy/Caddyfile")), None)
            names = from_caddyfile(text_of(file)) if file else []
            if not names:
                return None
            out = {"by": "Caddy", "where": by["Names"][0].lstrip("/"), "names": names, "certs": [], "error": None}
        self.match_names(out, found)
        return out

    def match_names(self, out, found):
        """Which container is behind each name."""
        by_id, home = {c["Id"]: c for c in found}, {"localhost", "127.0.0.1", "host.docker.internal", *self.home_addresses(), self.state["settings"]["host"] if self.state["settings"] else ""}
        with contextlib.suppress(engine.EngineError, StopIteration, KeyError):
            home |= {i["Gateway"].split("/")[0] for n in engine.call("GET", "/networks") for i in (n.get("IPAM") or {}).get("Config") or [] if i.get("Gateway")}
        mine = {(engine.THERE.get(c["Names"][0].lstrip("/")) or (c.get("Labels") or {}).get(engine.LABEL, "/").split("/")[0]): c for c in found if c.get("Names")}
        spots = {}  # (name or address, port) -> what is there
        for c in sorted(found, key=lambda c: not (c.get("HostConfig") or {}).get("NetworkMode", "").startswith("container:")):  # an app behind a VPN before the VPN, whose ports are that app's
            name = c["Names"][0].lstrip("/") if c.get("Names") else ""
            label = (c.get("Labels") or {}).get(engine.LABEL, "")
            app = engine.THERE.get(name) or (label.split("/")[0] if label and label.split("/")[0] == label.split("/")[-1] else None)
            who = f"app:{app}" if app in self.state["apps"] else "oneclickarr" if name == "oneclickarr" else f"other:{name}"
            mode = (c.get("HostConfig") or {}).get("NetworkMode", "")
            carrier = by_id.get(mode.removeprefix("container:")) if mode.startswith("container:") else c
            spec = self.apps.get(app or others.same_app(c["Image"], self.apps) or "")
            inside = {p["PrivatePort"]: p.get("PublicPort") for p in (carrier or c).get("Ports") or [] if p.get("Type") == "tcp"}
            usual = spec and (self.state["apps"].get(app, {}).get("port") if spec.get("inside") == "same" else spec.get("inside"))
            ports = [usual] if carrier is not c else list(inside) or [usual]  # several apps share the ports of a VPN: only its usual one is surely this one's
            called = {n.lstrip("/") for n in (carrier or c).get("Names") or []} | {(c.get("Labels") or {}).get("com.docker.compose.service", name), name}
            called |= {n.get("IPAddress") for n in ((carrier or c).get("NetworkSettings") or {}).get("Networks", {}).values() if n.get("IPAddress")}
            for port in filter(None, ports):
                for at in called:
                    spots.setdefault((at, port), who)
                if inside.get(port):
                    for at in home:
                        spots.setdefault((at, inside[port]), who)
                elif mode == "host":
                    for at in home:
                        spots.setdefault((at, port), who)
            if len(set(filter(None, ports))) == 1:
                for at in called if carrier is c else {name}:
                    spots.setdefault((at, None), who)
        for a, c in mine.items():  # an app that OneClickarr knows better than its image says
            own = self.state["apps"].get(a)
            if own and own.get("port"):
                for at in home:
                    spots[(at, own["port"])] = f"app:{a}"
        for n in out["names"]:
            n["for"] = spots.get((n["host"], n["port"]))

    def check_names(self):
        """Does each name really open? Asked from this computer. Whether the phone in somebody's hand finds it too is asked there, see static/secure.js."""
        got = self.already["names"]
        todo = [n for n in (got or {}).get("names", []) if n.get("for")][:60]
        if not todo or not self.care("own_names")["on"]:
            self.show_safe()
            return
        mine = [ip for ip in dict.fromkeys([*self.home_addresses(), *self.own_addresses()]) if ip]
        known = {}
        for c in engine.recent():
            if short_image(c["Image"]) == "adguardhome" and c["State"] == "running":
                for m in engine.inspect(c["Id"])["Mounts"]:
                    if m["Destination"].startswith("/opt/adguardhome/conf"):
                        known.update(rewrites(text_of(m["Source"] + ("" if m["Destination"].endswith(".yaml") else "/AdGuardHome.yaml"))))

        def find(name):
            """The address of a name: from the DNS this computer uses, from the one that runs on this computer, or from the list of its AdGuard Home."""
            with contextlib.suppress(OSError, UnicodeError):
                return [i[4][0] for i in socket.getaddrinfo(name, 443, socket.AF_INET, socket.SOCK_STREAM)]
            for at in [*mine, self.gateway()]:
                there = dns.look_up(at, name)
                if there:
                    return there
            there = leads_to(name, known)
            return [there] if there else []

        def look(n):
            there = find(n["name"])
            if not there:
                return n["name"], None
            here = any(ip in mine for ip in there)
            for at in dict.fromkeys([*there[:2], *([self.gateway()] if here else [])]):
                says = knock(n["name"], at, n["safe"])
                if says:
                    return n["name"], says not in (404, 421, 502, 503, 504) and says < 520
            return n["name"], None if here else False  # a firewall can keep a container away from the computer it runs on
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.checked_names = dict(pool.map(look, todo))
        self.names_by = next((c["Names"][0].lstrip("/") for c in engine.recent() if c["State"] == "running" and c.get("Names") and short_image(c["Image"]) in ("adguardhome", "pihole")), None)
        self.show_safe()

    def keep_names_checked(self):
        """Every ten minutes, and at once when there is another name."""
        self.aside("own names", self.check_names)

    def names_of(self, a):
        """The own names that lead to an app."""
        return {n["name"] for n in (self.already["names"] or {}).get("names", []) if n.get("for") == f"app:{a}"} if self.care("own_names")["on"] else set()

    def try_doors(self):
        """Some of the own names, for a device to try whether it finds them and trusts their certificate."""
        got = self.already["names"]
        if not got or not self.care("own_names")["on"]:
            return []
        return [n["name"] for n in got["names"] if n["safe"] and n.get("for") and self.checked_names.get(n["name"]) is not False][:4]

    def names_shown(self):
        """For the page: {by, error, for: {what: {url, works}}, spare: names whose app is not known}"""
        got, own = self.already["names"], self.care("own_names")
        if not got:
            return None
        out = {}
        for n in sorted(got["names"], key=lambda n: (not n["safe"], len(n["name"]))):
            if n.get("for") and n["for"] not in out:
                out[n["for"]] = {"url": f"{'https' if n['safe'] else 'http'}://{n['name']}", "works": self.checked_names.get(n["name"])}
        ends = [n["name"].split(".", 1)[1] for n in got["names"] if "." in n["name"]]
        return {"by": got["by"], "where": got["where"], "error": got["error"], "on": own["on"], "unsure": own["unsure"], "for": out, "spare": sum(1 for n in got["names"] if not n.get("for")), "ending": max(set(ends), key=ends.count) if ends else "",
                "cert": self.their_cert(got), "dns": self.names_by, "doors": self.try_doors()}

    @staticmethod
    def their_cert(got):
        """The certificate that most of the names use: {title, until, itself}"""
        used = [n["cert"] for n in got["names"] if n.get("cert") and n.get("for")]
        one = next((c for c in got["certs"] if used and c["id"] == max(set(used), key=used.count)), None)
        return {k: one.get(k) for k in ("title", "until", "itself")} if one else None

    def add_name(self, ask_):
        """Adds a name for an app in the person's own Nginx Proxy Manager, the way the names that are there already look."""
        got, a = self.already["names"], self.known(ask_.get("app"), installed=True)
        if not got or got["by"] != "Nginx Proxy Manager" or got["error"]:
            raise No("This only works with Nginx Proxy Manager.")
        name, port = str(ask_.get("name") or "").strip().lower(), self.state["apps"][a].get("port")
        if not re.fullmatch(r"(?!-)[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63}){1,5}", name):
            raise No("A name looks like films.example.org.")
        if any(n["name"] == name for n in got["names"]):
            raise No("This name is in use already.")
        if not port:
            raise No("This app has no page to open.")
        about = engine.inspect(got["where"])
        door = next((p for i, p in sorted(others.doors(about).items()) if i == 81), None)
        if door:
            at = f"http://{door[0][0] or self.gateway()}:{door[0][1]}"
        elif about["HostConfig"]["NetworkMode"] == "host":
            at = f"http://{self.gateway()}:81"
        else:
            raise No("The page of Nginx Proxy Manager can't be reached from here. Add the name there yourself.")
        try:
            token = ask(f"{at}/api/tokens", "POST", {"identity": str(ask_.get("user") or ""), "secret": str(ask_.get("password") or "")}).json()
        except Refused as e:
            raise No("Nginx Proxy Manager does not accept this login." if e.status in (400, 401, 403) else "Nginx Proxy Manager does not answer.") from None
        if not token.get("token"):
            raise No("This login of Nginx Proxy Manager asks for a second code, which OneClickarr can't type. Add the name there yourself.")
        fits = next((c["id"] for c in got["certs"] if any(n == name or n.startswith("*.") and name.split(".", 1)[1] == n[2:] for n in c["names"])), 0)
        if not fits:  # some certificates don't say in the list what they are for. Then the one that the names next to it use
            fits = next((n["cert"] for n in got["names"] if n.get("cert") and n["name"].split(".", 1)[1:] == name.split(".", 1)[1:]), 0)
        there = self.brought(a) or {}
        body = {"domain_names": [name], "forward_scheme": "https" if there.get("safe") else "http", "forward_host": self.my_address(), "forward_port": port, "certificate_id": fits, "ssl_forced": bool(fits), "http2_support": bool(fits), "hsts_enabled": False, "hsts_subdomains": False, "allow_websocket_upgrade": True, "block_exploits": True, "caching_enabled": False, "access_list_id": 0, "advanced_config": "", "locations": [], "meta": {}}
        try:
            ask(f"{at}/api/nginx/proxy-hosts", "POST", body, headers={"Authorization": f"Bearer {token['token']}"})
        except Refused as e:
            raise No(f"Nginx Proxy Manager said: {connect_plain(e)}") from None
        self.note(f"Added the name {name} for {self.apps[a]['name']} in Nginx Proxy Manager")
        self.look_at_already(True)
        self.check_names()
        return {"safe": bool(fits), "works": self.checked_names.get(name)}


def connect_plain(e):
    from .connect import plain
    return plain(e)[:200]
