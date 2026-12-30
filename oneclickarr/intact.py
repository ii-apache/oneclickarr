"""What was set up before OneClickarr stays as it is: the DNS servers in an AdGuard Home, the topics in an ntfy, the program that
watches a UPS, and the settings inside the apps from before.

It is read from their own files, so no login is needed and nothing is asked twice. Nothing in here writes into any of them."""
import contextlib
import glob
import json
import logging
import os
import re
import time

from . import dns, engine
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
# What an AdGuard Home uses when nobody chose anything
FRESH = {"https://dns10.quad9.net/dns-query"}
# Programs that hold on to a UPS. A second one on the same cable cuts both off
WATCHERS = {"usbhid-ups": "NUT", "nutdrv_qx": "NUT", "blazer_usb": "NUT", "blazer_ser": "NUT", "apcsmart": "NUT", "upsd": "NUT", "upsmon": "NUT", "apcupsd": "apcupsd", "pwrstatd": "PowerPanel", "ppbed": "PowerPanel"}
ENDERS = {"upsmon", "apcupsd", "pwrstatd", "ppbed"}  # those that also shut the computer down
TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
AT_HOME = re.compile(r"(10|100|192\.168|172\.(1[6-9]|2\d|3[01]))\.[\d.]+$|[^.]+$|.*\.(local|lan|home|internal|home\.arpa|ts\.net)$")
TOKEN = re.compile(r"tk_[A-Za-z0-9_]{8,100}")
PHONES = re.compile(r"up[A-Za-z0-9]{12}")  # topics that other apps on a phone make for themselves (UnifiedPush)
# Links in which the first app also changes something in the second one. Others only look, or do what somebody asks for in them
INTO = {("prowlarr", a) for a in ("sonarr", "radarr", "lidarr")} | {(a, b) for a in ("recyclarr", "cleanuparr", "kometa") for b in ("sonarr", "radarr", "lidarr", "jellyfin", "emby", "plex", "qbittorrent", "sabnzbd", "seerr")} | {("komf", "komga"), ("komf", "kavita")}


def list_in(text, key):
    """One list out of a settings file like the one of AdGuard Home."""
    got = re.search(rf"(?m)^([ \t]*){key}:[ \t]*(\[\])?[ \t]*\n((?:\1[ \t]*- .*\n?)*)", text + "\n")
    return [re.sub(r"^\s*- ", "", line).strip().strip("'\"") for line in got[3].splitlines()] if got else []


def forwards(text):
    """Whom an Unbound asks: {"safe": True or False, "to": [names]}. to is empty when it asks the address books of the internet itself."""
    text = re.sub(r"(?m)(^|\s)#.*$", "", text)
    everywhere = bool(re.search(r"(?m)^\s*(?:tls|ssl)-upstream:\s*yes", text))
    for zone in re.split(r"(?m)^\s*(?=(?:forward|server|stub|auth|remote-control|view|python|dnstap|cachedb|rpz)[\w-]*:\s*$)", text):
        if zone.startswith("forward-zone:") and re.search(r'(?m)^\s*name:\s*"?\."?\s*$', zone):
            to = [a.split("#")[1] if "#" in a else a.split("@")[0] for a in re.findall(r'(?m)^\s*forward-(?:addr|host):\s*"?([^\s"]+)', zone)]
            return {"safe": everywhere or bool(re.search(r"(?m)^\s*forward-(?:tls|ssl)-upstream:\s*yes", zone)), "to": list(dict.fromkeys(to))[:4]}
    return {"safe": False, "to": []}


def host_of(upstream):
    """The name or address in a line such as tls://dns.example.org:853 or 192.0.2.5:5335, and its number"""
    got = re.fullmatch(r"(?:\w+://)?(\[[0-9a-fA-F:]+\]|[^:/\s]+)(?::(\d+))?(?:/.*)?", upstream.strip())
    return (got[1].strip("[]").lower(), int(got[2] or 53)) if got else ("", 0)


def ntfy_in_env(env):
    """[(server, topic, token)] from the settings that a container was started with"""
    out, texts = [], [str(v) for v in env.values()]
    for text in texts:
        for user, server, topics in re.findall(r"\bntfys?://(?:([^@/\s]*)@)?([\w.:-]+)/([\w,-]+)", text):
            token = next((t for t in TOKEN.findall(user)), "")
            out += [(server, t, token) for t in topics.split(",")]
    for key, topic in env.items():
        got = re.fullmatch(r"(.*NTFY.*?)_?TOPICS?", key, re.I)
        if got and topic:
            near = {k.upper(): v for k, v in env.items() if k.upper().startswith(got[1].upper())}
            server = next((v for k, v in near.items() if re.search(r"(URL|ENDPOINT|SERVER|HOST|ADDRESS)$", k)), "")
            token = next((v for k, v in near.items() if k.endswith("TOKEN")), "")
            out += [(server, t.strip(), token) for t in topic.split(",")]
    for key, value in env.items():
        got = re.fullmatch(r"(https?://[^/\s]+)/([\w-]{1,64})/?(?:\?.*)?", str(value)) if re.search("NTFY", key, re.I) else None
        if got:
            out.append((got[1], got[2], next((v for k, v in env.items() if re.search(r"NTFY.*TOKEN$", k, re.I)), "")))
    return out


def ntfy_in_files(app, folder):
    """The same from the settings that an app keeps itself"""
    from .imports import rows
    out = []

    def take(server, topics, token):
        out.extend((str(server or ""), str(t), str(token or "")) for t in topics or [] if t)
    with contextlib.suppress(OSError, ValueError, TypeError, AttributeError):
        if app in ("sonarr", "radarr", "lidarr", "prowlarr"):
            for (text,) in rows(f"{folder}/{app}.db", "select Settings from Notifications where Implementation = 'Ntfy'", fresh=True):
                s = json.loads(text)
                take(s.get("serverUrl") or "https://ntfy.sh", s.get("topics"), s.get("accessToken"))
        elif app == "uptime-kuma":
            for (text,) in rows(f"{folder}/kuma.db", "select config from notification where active = 1", fresh=True):
                s = json.loads(text)
                if s.get("type") == "ntfy":
                    take(s.get("ntfyserverurl"), [s.get("ntfytopic")], s.get("ntfyaccesstoken"))
        elif app == "seerr" and os.path.isfile(f"{folder}/settings.json"):
            with open(f"{folder}/settings.json", encoding="utf-8") as f:
                s = json.load(f)["notifications"]["agents"].get("ntfy") or {}
            if s.get("enabled"):
                o = s.get("options") or {}
                take(o.get("url"), [o.get("topic")], o.get("token"))
    return out


def best_topic(used, counts):
    """The topic that the person follows, most likely: what most apps write to, then where most messages are. used: {topic: names of apps}"""
    all_ = sorted({*used, *counts}, key=lambda t: (-len(used.get(t, ())), -counts.get(t, 0), t))
    return all_


class Intact:
    """The part of the helper that looks after this."""

    dns_theirs, ntfy_theirs, ups_theirs, ntfy_tried, ntfy_locked, ntfy_store = None, None, None, 0, False, None

    # ---- DNS ----

    def conf_of(self, c, inside, ends):
        """The settings files of a container under a folder, as one text. None when they are not on this computer."""
        from .already import text_of
        out = []
        for m in engine.inspect(c["Id"])["Mounts"]:
            if not any(m["Destination"].rstrip("/") == i or m["Destination"].startswith(i + "/") for i in inside) or not str(m.get("Source", "")).startswith("/"):
                continue
            top = HOST + self.real(m["Source"])
            if os.path.isfile(top):
                out.append(text_of(m["Source"]))
                continue
            for folder, inner, files in os.walk(top):
                inner[:] = [d for d in inner if folder.count("/") - top.count("/") < 3]
                out += [text_of(os.path.join(folder, f)[len(HOST):]) for f in sorted(files)[:60] if f.endswith(ends)]
        return "\n".join(out) or None

    def running_here(self):
        """The programs that run on this computer, in containers too: {name}"""
        out = set()
        with contextlib.suppress(OSError):
            for p in os.listdir(f"{HOST}/proc"):
                if p.isdigit():
                    with contextlib.suppress(OSError), open(f"{HOST}/proc/{p}/comm", encoding="utf-8", errors="replace") as f:
                        out.add(f.read().strip())
        return out

    def find_dns(self, found):
        """Whom the AdGuard Home on this computer asks: {where, to: [{name, safe}], safe, chosen}, or None without one.
        safe: True encrypted, False not, None can't be told. chosen: somebody picked these servers, so OneClickarr does not replace them."""
        from .already import short_image, text_of
        c = next((c for c in found if short_image(c["Image"]) == "adguardhome" and c["State"] == "running" and c.get("Names")), None)
        text, mine = None, False
        if c:
            text = self.conf_of(c, ("/opt/adguardhome/conf",), (".yaml",))
            mine = bool((c.get("Labels") or {}).get(engine.LABEL))
        else:
            text = text_of("/opt/AdGuardHome/AdGuardHome.yaml") if "AdGuardHome" in self.running_here() else None
        if not text:
            return None
        lines = dns.plain_lines(list_in(text, "upstream_dns"))
        if re.search(r"(?m)^\s*upstream_dns_file:\s*['\"]?[^'\"\s]", text):
            to = [{"name": "a list in a file", "safe": None}]
        else:
            to = [self.asked(u, found) for u in lines]
        safe = None if not to or any(t["safe"] is None for t in to) else all(t["safe"] for t in to)
        own = self.state["apps"].get("adguard", {})
        linked = mine and own.get("before_unbound") is not None or mine and self.care("dns")["on"]
        return {"where": c["Names"][0].lstrip("/") if c else "AdGuard Home", "to": to[:6], "safe": safe, "chosen": not linked and (not mine or not set(lines) <= FRESH)}

    def asked(self, upstream, found):
        """One of its servers: what it is, and whether the way there is encrypted"""
        host, port = host_of(upstream)
        if upstream.startswith(dns.SAFE):
            return {"name": host if not upstream.startswith("sdns") else "a DNSCrypt server", "safe": True}
        home = {"localhost", "127.0.0.1", "host.docker.internal", "172.17.0.1", *self.home_addresses()}
        for c in found:
            if "unbound" not in c["Image"].lower() or c["State"] != "running" or not c.get("Names"):
                continue
            nets = ((c.get("NetworkSettings") or {}).get("Networks") or {}).values()
            called = {c["Names"][0].lstrip("/").lower(), (c.get("Labels") or {}).get("com.docker.compose.service", "").lower(), *(n.get("IPAddress") for n in nets), *(n.get("Gateway") for n in nets)}
            doors = {p.get("PublicPort") for p in c.get("Ports") or []}
            open_ = (c.get("HostConfig") or {}).get("NetworkMode") == "host" or port in doors
            if host in called - {"", None} or host in home and open_:
                return self.through_unbound(self.conf_of(c, ("/etc/unbound", "/opt/unbound"), (".conf",)))
        if host in home and "unbound" in self.running_here():
            from .already import names_in, text_of
            return self.through_unbound("\n".join([text_of("/etc/unbound/unbound.conf"), *(text_of(f"/etc/unbound/unbound.conf.d/{n}") for n in names_in("/etc/unbound/unbound.conf.d"))]))
        return {"name": host, "safe": None if re.match(r"(10|127|192\.168|172\.(1[6-9]|2\d|3[01]))\.", host) or "." not in host else False}

    @staticmethod
    def through_unbound(text):
        if text is None:
            return {"name": "Unbound", "safe": None}
        got = forwards(text)
        return {"name": "Unbound", "safe": got["safe"], "to": got["to"]}

    # ---- UPS ----

    def ups_watcher(self):
        """The program that holds the UPS of this computer, when it is not the one of OneClickarr: {by, ends}"""
        if (self.state.get("ups") or {}).get("kind") == "usb":
            return None
        here = self.running_here() & set(WATCHERS)
        return {"by": WATCHERS[min(here, key=list(WATCHERS).index)], "ends": bool(here & ENDERS)} if here else None

    # ---- ntfy ----

    @staticmethod
    def all_addresses():
        """Every address that leads to this computer: at home, through a VPN, from its own containers"""
        try:
            with open(f"{HOST}/proc/1/net/fib_trie", encoding="ascii") as f:
                return set(re.findall(r"\|-- ([\d.]+)\n\s+/32 host LOCAL", f.read()))
        except OSError:
            return set()

    def find_ntfy(self, found):
        """The topics that the ntfy from before knows, and those at ntfy.sh that somebody's apps write to: {topics: [{topic, by, count}],
        online: [{topic, by}], tokens}. tokens never leaves the helper."""
        from .already import short_image
        from .imports import rows
        own = self.state["apps"].get("ntfy")
        theirs = bool(own and own.get("there"))
        names, used, online, tokens, counts, plain = self.sorts_of(found), {}, {}, {}, {}, set()
        me = theirs and next((c for c in found if (c.get("Names") or ["/"])[0].lstrip("/") == own["there"]["name"]), None)
        mine, doors = {"localhost", "127.0.0.1", "host.docker.internal", *self.home_addresses(), *self.all_addresses(), *(self.names_of("ntfy") if theirs else ())}, set()
        if me:
            doors = {p.get("PublicPort") for p in me.get("Ports") or []} - {None}
            mine |= {n.lstrip("/").lower() for n in me["Names"]} | {(me.get("Labels") or {}).get("com.docker.compose.service", "").lower()}
            for net in ((me.get("NetworkSettings") or {}).get("Networks") or {}).values():
                mine |= {net.get("IPAddress"), net.get("Gateway"), *(a.lower() for a in net.get("Aliases") or [])}
        for c in found:
            if c is me or not c.get("Names") or (c.get("Labels") or {}).get(engine.LABEL):
                continue
            name = c["Names"][0].lstrip("/")
            app = names.get(name)
            try:
                about = engine.inspect(c["Id"])
                env = dict(e.split("=", 1) for e in about["Config"].get("Env") or [] if "=" in e)
                said = ntfy_in_env(env)
                for m in about["Mounts"] if app else ():
                    if str(m.get("Source", "")).startswith("/") and os.path.isdir(HOST + m["Source"]):
                        said += ntfy_in_files(app, HOST + m["Source"])
            except (engine.EngineError, OSError, KeyError):
                continue
            who = self.apps[app]["name"] if app else name
            for server, topic, token in said:
                host, port = host_of(server)
                if not TOPIC.fullmatch(topic) or short_image(c["Image"]) == "ntfy":
                    continue
                if host in ("ntfy.sh", ""):
                    online.setdefault(topic, {})[who] = app
                elif theirs and (host in mine or port in doors and AT_HOME.match(host)):  # a computer with more than one way out has addresses that are not easy to find
                    used.setdefault(topic, set()).add(who)
                    if TOKEN.fullmatch(token):
                        tokens.setdefault(topic, token)
                    elif not token:
                        plain.add(topic)
        rights, store = {}, None  # what anybody may do without a login: {topic, or a pattern: may send}
        for m in engine.inspect(me["Id"])["Mounts"] if me else ():
            if str(m.get("Source", "")).startswith("/"):
                top = HOST + self.real(m["Source"])
                for f in [top] if top.endswith(".db") else [*glob.glob(f"{glob.escape(top)}/*.db"), *glob.glob(f"{glob.escape(top)}/*/*.db")][:20]:
                    said = rows(f, "select topic, count(*) from messages group by topic", fresh=True)
                    if said:
                        store = f
                        counts.update({t: n for t, n in said if TOPIC.fullmatch(str(t)) and not PHONES.fullmatch(t)})
                    else:
                        rights.update(rows(f, "select a.topic, a.write from user_access a join user u on u.id = a.user_id where u.user = '*'", fresh=True))
        self.ntfy_store = store

        def lets_in(t):
            """May everybody send to it? Many people let their apps send without a login, and only let themselves read"""
            told = [w for pattern, w in rights.items() if re.fullmatch(re.escape(pattern.replace("\\_", "_")).replace("%", ".*"), t)]
            return bool(told[0]) if len(told) == 1 else counts.get(t, 0) > 0 and t in plain
        return {"topics": [{"topic": t, "by": sorted(used.get(t, ())), "count": counts.get(t, 0), "open": lets_in(t)} for t in best_topic(used, counts)[:12]], "online": [{"topic": t, "by": sorted(b), "apps": sorted(a for a in b.values() if a in ("sonarr", "radarr", "lidarr", "prowlarr") and self.brought(a))} for t, b in sorted(online.items())][:5], "tokens": tokens}

    def sorts_of(self, found):
        """{name of a container: which app it is}"""
        from . import others
        return {**{o["name"]: o["app"] for o in others.find(self.apps, found)}, **engine.THERE}

    def take_ntfy(self):
        """Uses the topics of the ntfy from before, so nobody has to type them. It only asks ntfy whether it may read them, and sends nothing."""
        own, got = self.state["apps"].get("ntfy"), self.ntfy_theirs
        if not own or not own.get("there") or not self.care("own_ntfy")["on"] or not got or (own.get("channel") or {}).get("topic"):
            return
        self.ntfy_tried = time.time() + 600
        url, good, token = self.box().url("ntfy"), [], ""
        if not got["topics"]:  # an app without a server writes to ntfy.sh. Does somebody else write to the same topic here?
            for one in got["online"]:
                with contextlib.suppress(Refused, OSError):
                    if ask(f"{url}/{one['topic']}/json?poll=1&since=all").body.strip():
                        got["topics"].append({"topic": one["topic"], "by": [], "count": 1, "open": False})
            if not got["topics"]:
                return
        for one in got["topics"]:
            for key in dict.fromkeys([got["tokens"].get(one["topic"], token), "", *got["tokens"].values()]):
                try:
                    ask(f"{url}/{one['topic']}/auth", headers={"Authorization": f"Bearer {key}"} if key else {})
                    good.append((one, key))
                    token = token or key
                    break
                except (Refused, OSError):
                    continue
            else:
                if one.get("open"):  # it may be sent to, and what comes there is read from the file of ntfy, see bell.py
                    good.append((one, ""))
        self.ntfy_locked = not good
        if not good:
            return
        first, key = good[0]
        with self.lock:
            own["channel"] = {"topic": first["topic"], "token": key, "former": [], "followed": True, "also": [o["topic"] for o, k in good[1:11] if k == key], "found": first["by"]}  # it is on the phone already
            self.save()
        self.numbers.pop("ntfy", None)
        self.due.pop("ntfy", None)
        self.note("Uses the topics of your ntfy")
        log.info("Uses the ntfy from before, with %s topics", len(good))
        self.changed()

    def use_own_ntfy(self, new, _):
        """Off: forgets what it found by itself, not what the person typed."""
        self.ntfy_tried = self.already_at = 0
        own = self.state["apps"].get("ntfy") or {}
        if not new["on"] and "found" in (own.get("channel") or {}):
            with self.lock:
                own["channel"] = {}

    # ---- Connections into apps from before ----

    def theirs_in(self, a, b):
        """The app from before that this link would change, or None"""
        return a if self.brought(a) else b if self.brought(b) and (a, b) in INTO else None

    def may_join(self, a, b):
        """Nothing is written into an app from before until the person says yes. What was connected before goes on."""
        key = f"{a} {b}"
        links = self.state.setdefault("links", {})
        if not self.theirs_in(a, b) or links.get(key) == "ok" or self.state.get("join", {}).get(key):
            return True
        links[key] = "asks" if self.state.get("join", {}).get(key) is None else "no"
        return False

    def op_join(self, ask_):
        """The answer: {"pairs": ["sonarr jellyfin"], "yes": True}"""
        from . import connect
        known = {f"{a} {b}" for a, b, _ in connect.pairs()}
        pairs = [p for p in ask_.get("pairs") or [] if isinstance(p, str) and p in known and all(a in self.state["apps"] for a in p.split())]
        if not pairs:
            raise No("These two can't be connected any more.")
        yes = ask_.get("yes") is True
        with self.lock:
            for p in pairs:
                self.state.setdefault("join", {})[p] = yes
                if yes:
                    for a in p.split():
                        self.state["apps"][a].pop("alone", None)
                    self.state.get("links", {}).pop(p, None)
                elif self.state.get("links", {}).get(p) == "asks":
                    self.state["links"][p] = "no"
            self.save()
        self.changed()
        apps = list(dict.fromkeys(p.split()[0] for p in pairs))
        return {"job": self.queue("Connecting your apps", lambda job: self.do_connect(job, [a for a in apps if a in self.state["apps"]]), apps)} if yes else {}

    # ---- All of it, every quarter of an hour ----

    def look_intact(self, found):
        for name, work in (("dns_theirs", lambda: self.find_dns(found)), ("ntfy_theirs", lambda: self.find_ntfy(found)), ("ups_theirs", self.ups_watcher)):
            try:
                setattr(self, name, work())
            except Exception:
                log.exception("Looking for what was here before failed (%s)", name)
        if time.time() > self.ntfy_tried and not self.state.get("look_only"):
            with contextlib.suppress(Exception):
                self.take_ntfy()

    def ntfy_server(self):
        """Where an app on this computer finds the ntfy from before"""
        own = self.state["apps"].get("ntfy")
        try:
            return self.box().url("ntfy") if own and own.get("there") else None
        except Exception:  # it is being set up
            return None

    def send_here(self):
        """Apps that write to the person's topic, but at ntfy.sh, where the phone does not look. Only after the person said yes"""
        c = self.channel()
        apps = [a for o in (self.ntfy_theirs or {}).get("online", []) if c and o["topic"] == c["topic"] for a in o["apps"] if a in self.state["apps"]]
        if not apps:
            raise No("They write to your ntfy already.")
        names = " and ".join(self.apps[a]["name"] for a in apps)
        return {"job": self.queue(f"Sending the messages of {names} to your ntfy", lambda job: self.do_send_here(job, apps, c), apps)}

    def do_send_here(self, job, apps, c):
        from . import connect
        box = self.box()
        for a in apps:
            self.step(job, f"Keeping the settings of {self.apps[a]['name']}")
            copy, server, changed = self.keep_before(a), box.url("ntfy", a), 0
            self.step(job, f"Telling {self.apps[a]['name']} where your ntfy is")
            for old in connect.arr(a, box, "notification"):
                now = {f["name"]: f.get("value") for f in old["fields"]}
                if old["implementation"] == "Ntfy" and c["topic"] in (now.get("topics") or []) and host_of(now.get("serverUrl") or "ntfy.sh")[0] == "ntfy.sh":
                    connect.arr(a, box, f"notification/{old['id']}?forceSave=true", "PUT", connect.fields(old, {"serverUrl": server}), timeout=60)
                    changed += 1
            if changed:
                self.note(f"The messages of your {self.apps[a]['name']} go to your own ntfy now", {"kind": "before", "app": a, "copy": copy} if copy else None)
        self.already_at = 0

    def heard_in_file(self, topics, since):
        """The messages of these topics from the file of the ntfy from before, for one that lets nobody read without a login"""
        from .imports import rows
        if not self.ntfy_store:
            return None
        keys = ("id", "time", "event", "topic", "message", "title", "priority", "click")
        return [dict(zip(keys, r)) for r in rows(self.ntfy_store, f"select mid, time, 'message', topic, message, title, priority, click from messages where topic in ({','.join('?' * len(topics))}) and time >= ? and encoding = '' order by time desc limit 200", (*topics, since), fresh=True)]

    def ntfy_found_view(self):
        got = self.ntfy_theirs
        return got and {"topics": got["topics"], "online": got["online"], "server": self.ntfy_server(), "locked": self.ntfy_locked}
