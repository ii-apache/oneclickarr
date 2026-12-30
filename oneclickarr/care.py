"""What OneClickarr does by itself: messages to the person, updates at night, looking after disk space and speed.

Everything here can be switched on and off (CARE). A message is only sent after several looks over some minutes said the
same, and what can't be found out counts as not known, never as fine or as broken.
"""
import contextlib
import copy
import datetime
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
import zoneinfo

from . import catalog, connect, drives, engine, fast, feeds, loaders, mail, outside, smarthome
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
ONLINE = os.environ.get("ONECLICKARR_NTFY", "https://ntfy.sh")
DISCORD = os.environ.get("ONECLICKARR_DISCORD", "https://discord.com/api/webhooks/")
KINDS = {"app": "An app stops working", "disk": "A disk is almost full", "drive": "A disk or RAID is failing", "nas": "A NAS or disk does not answer", "updates": "An update did not work", "backup": "A backup did not work", "power": "The power is out", "owner": "An admin takes something of yours away", "family": "Somebody in the family reports a problem", "patches": "Your server needs a security update or a restart",
         "blocking": "Ads are not blocked any more", "others": "A container from before stops working", "watched": "What was watched most, once a week", "certs": "A certificate runs out", "slow": "Your internet is slower than you want"}
COMES = {"blocking": "adguard", "watched": "jellystat", "certs": "proxy", "slow": "speedtest"}  # these are only there with the app that knows it, see monitor.py
URGENT = ("drive", "power")  # these also come at night
GB = 1e9

# Every setting: what it starts with. The kind of value may not change.
CARE = {
    "alerts": {"on": True, "ntfy": True, "mail": True, "online": False, "topic": "", "followed": False, "discord": False, "hook": "", "kuma": True, **{f"kind_{k}": True for k in KINDS}},
    "quiet": {"on": False, "from": 22, "to": 7},
    "report": {"on": False, "day": 6, "hour": 10},
    "updates": {"on": False, "hour": 5, "before": False, "skip": []},
    "brake": {"on": True, "gb": 10, "theirs": False},  # theirs: also the download apps from before
    "anime": {"on": True, "theirs": False},  # theirs: also in a Sonarr from before, see anime.py
    "speed": {"on": False, "clock": True, "from": 8, "to": 23, "watching": True, "mbit": 20, "theirs": False},
    "trial": {"on": True},
    "spare": {"on": True},  # small safety copies for Fix it, see spare.py
    "trash": {"on": True, "days": 30},
    "history": {"on": True},
    "family": {"on": False, "port": 8485, "news": "", "report": True},
    "names": {"on": False, "ending": "home", "far": True, "lock": True},  # far: also through Tailscale. lock: open the apps with https where that works
    "dns": {"on": False, "with": "quad9", "address": "", "self": True},  # encrypted DNS, see dns.py. self: this computer asks AdGuard Home too
    "shown": {"on": False, "key": ""},
    "whole": {"on": True},
    "strangers": {"on": False},  # this page and the family page also answer somebody on the internet, see stranger in doors.py
    "self": {"on": True},
    "patches": {"on": False, "restart": False, "hour": 4, "since": 0},  # on: as OneClickarr left it. What is really set is read each time, see patches.py
    "live": {"on": True},
    "bell": {"on": True},
    "fits": {"on": True},  # says when an app is too much for this computer
    "widgets": {"on": True},  # asks whether the widget of a new app comes to the Status page. Off: it comes
    "others": {"on": True, "backup": True, "names": True, "news": True},  # containers that OneClickarr did not make, see outsiders.py. on: they come in by themselves
    # What was here before, see already.py
    "locks": {"on": True},
    "enter": {"on": True},  # the Open button signs the owner in, see enter.py
    "seal": {"on": True},  # certificates that this server makes itself, see seal.py
    "own_vpn": {"on": False, "name": ""},
    "own_backup": {"on": True, "folder": "", "days": 0, "skip": []},  # days: warn when the last copy is older. 0: what fits how often it runs
    "own_ups": {"on": True},
    "own_updates": {"on": True},
    "own_ntfy": {"on": True},  # finds the topics by itself, see intact.py
    "own_names": {"on": True, "unsure": False},  # unsure: also names that this computer itself can't look up
}
LIMITS = {"from": (0, 23), "to": (0, 23), "hour": (0, 23), "day": (0, 6), "gb": (1, 2000), "mbit": (1, 10000), "days": (0, 365), "port": (1024, 65535)}


def low(free, size):
    """Almost full: 8% of a small disk, but never more than 40 GB, because on a large one that is still a lot."""
    return size > 0 and free < min(size * 0.08, 40 * GB)


def within(hour, start, end):
    """Is an hour of the day between two others, also across midnight?"""
    return start <= hour < end if start <= end else hour >= start or hour < end


class Sure:
    """Remembers what several looks said, so one bad moment does not make an alarm, and one good moment does not end it."""

    def __init__(self, bad=3, bad_for=240, good=2, good_for=60):
        self.need, self.seen, self.on = {True: (bad, bad_for), False: (good, good_for)}, {}, set()

    def look(self, key, wrong, now):
        """wrong: True, False, or None when it can't be told. Returns "bad" or "good" at the moment that is certain."""
        if wrong is None:
            return None
        way, count, since = self.seen.get(key, (None, 0, now))
        way, count, since = (wrong, count + 1, since) if way == wrong else (wrong, 1, now)
        self.seen[key] = (way, count, since)
        times, for_ = self.need[wrong]
        if wrong == (key in self.on) or count < times or now - since < for_:
            return None
        (self.on.add if wrong else self.on.discard)(key)
        return "bad" if wrong else "good"

    def forget(self, keep):
        for key in [k for k in self.seen if k not in keep]:
            self.seen.pop(key)
            self.on.discard(key)


class Care:
    """The part of the helper that looks after things while nobody is there."""

    def begin_care(self):
        self.sure, self.disk_sure, self.brake_sure = Sure(), Sure(bad=3, bad_for=180, good=3, good_for=600), Sure(bad=2, bad_for=50, good=2, good_for=120)
        self.awake, self.watchers, self.newest = time.time(), 0, None
        for one in self.state.get("alarms", []):  # what was already told does not come again after a restart
            for s in (self.sure, self.disk_sure):
                s.on.add(tuple(one))

    # ---- Settings ----

    def care(self, part):
        return {**copy.deepcopy(CARE[part]), **self.state.get("care", {}).get(part, {})}

    def op_care(self, ask_):
        what = ask_.get("what")
        if what == "test":
            return {"said": self.test_ways()}
        if what == "report":
            title, text = self.report()
            return {"title": title, "text": text}
        part = ask_.get("part")
        if what != "set" or part not in CARE or not isinstance(ask_.get("values"), dict):
            raise No("Unknown setting.")
        old = self.care(part)
        new = {**old, **self.check_care(part, ask_["values"])}
        if part == "alerts":
            new["topic"] = old["topic"]  # always a random one, and only op_topic changes it
            if new["online"] and not re.fullmatch(r"[A-Za-z0-9_-]{12,64}", new["topic"]):
                new["topic"] = connect.new_topic()
            if new["discord"] and not (new["hook"].startswith(DISCORD) and re.fullmatch(r"[\w/.:-]+", new["hook"])):
                raise No("This is not the address of a Discord webhook. It starts with https://discord.com/api/webhooks/")
        if part == "shown" and new["on"] and not new["key"]:
            new["key"] = secrets.token_urlsafe(24)
        if new == old:
            return {}
        self.set_care(part, new)
        self.note(f"Changed a setting: {TITLES[part]}{'' if old['on'] == new['on'] else ', on' if new['on'] else ', off'}", {"kind": "care", "part": part, "values": old})
        return {}

    def set_care(self, part, new):
        """Saves a setting and lets it take effect. What can't work is refused before it is saved."""
        old = self.care(part)
        work = getattr(self, f"use_{part}", None)
        if work:
            work(new, old)
        with self.lock:
            self.state.setdefault("care", {})[part] = new
            self.save()
        if part == "strangers":
            self.tell_page()
        if part == "own_names":
            self.keep_names_checked()
        if part == "whole":  # its container gets or loses that place
            threading.Thread(target=self.start_files, daemon=True).start()

    @staticmethod
    def check_care(part, values):
        out = {}
        for key, value in values.items():
            first = CARE[part].get(key)
            if key not in CARE[part] or key in ("key", "since") or (part, key) == ("patches", "on"):
                raise No("Unknown setting.")
            if isinstance(first, bool):
                if not isinstance(value, bool):
                    raise No("This can only be on or off.")
            elif isinstance(first, int):
                least, most = LIMITS[key]
                least = 1 if part == "trash" else least
                if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
                    raise No(f"Pick a number from {least} to {most}.")
            elif isinstance(first, list):
                if not isinstance(value, list) or len(value) > 100 or not all(isinstance(v, str) and re.fullmatch(r"[a-z0-9-]{1,40}", v) for v in value):
                    raise No("This list can't be read.")
            else:
                value = str(value).strip()
                if len(value) > 300 or "\r" in value or "\n" in value:
                    raise No("This text is too long.")
                if key == "name" and value and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}", value):
                    raise No("This is not the name of a container.")
                if key == "ending" and not re.fullmatch(r"[a-z][a-z0-9-]{0,20}(\.[a-z][a-z0-9-]{0,20}){0,3}", value):
                    raise No("The ending can only have small letters, numbers and dots, for example home.")
            out[key] = value
        return out

    def care_view(self):
        out = {part: self.care(part) for part in CARE}
        out["alerts"]["hook"] = "set" if out["alerts"]["hook"] else ""
        out["shown"].pop("key")
        return {**out, "braked": sorted(a for a in self.state.get("braked", {}) if a in self.state["apps"]), "slowed": sorted(a for a in self.state.get("slowed", {}) if a in self.state["apps"]), "kinds": {k: name for k, name in KINDS.items() if (self.admins() if k == "owner" else COMES[k] in self.state["apps"] if k in COMES else k != "patches" or self.patches.get("can"))}, "held": len(self.state.get("held", []))}

    # ---- The time where the person lives ----

    def clock(self):
        try:
            zone = zoneinfo.ZoneInfo(self.state["settings"]["timezone"])
        except (KeyError, TypeError, ValueError, zoneinfo.ZoneInfoNotFoundError):
            zone = datetime.UTC
        return datetime.datetime.now(zone)

    # ---- Messages ----

    def ways(self):
        """Every way to reach the person that is set up: {name: function(title, text)}"""
        a, out = self.care("alerts"), {}
        c = self.channel()
        if a["ntfy"] and c and not self.state["apps"]["ntfy"].get("off"):
            out["ntfy"] = lambda title, text: self.to_ntfy(c, title, text)
        if a["online"] and a["topic"]:
            out["online"] = lambda title, text: ask(ONLINE, "POST", {"topic": a["topic"], "title": title, "message": text, "priority": 4}, sure=True)
        if a["discord"] and a["hook"]:
            out["discord"] = lambda title, text: ask(a["hook"], "POST", {"content": f"**{title}**\n{text}"[:1900], "allowed_mentions": {"parse": []}}, sure=True)
        if a["mail"] and self.state.get("mail"):
            name = (self.state["settings"] or {}).get("name", "OneClickarr")
            out["mail"] = lambda title, text: mail.send(self.state["mail"], name, title, text + "\n\nOneClickarr sent this.\n")
        return out

    def to_ntfy(self, c, title, text):
        ask(self.box().url("ntfy"), "POST", {"topic": c["topic"], "title": title, "message": text, "priority": 4}, headers={"Authorization": f"Bearer {c['token']}"} if c["token"] else {})

    def channel(self):
        """The topic everything goes to in ntfy, or None: without ntfy, and with one from before of which the person has not said the topic yet.
        former: the ones OneClickarr used before, so it knows what it may change in the apps."""
        own = self.state["apps"].get("ntfy")
        if not own:
            return None
        with self.lock:
            c = own.setdefault("channel", {} if own.get("there") else {"topic": connect.new_topic(), "token": "", "former": [connect.OLD_TOPIC]})
        return {"token": "", "former": [], **c} if c.get("topic") else None

    def channel_view(self):
        """For the page: the topic of the ntfy here, and whether the phone follows it."""
        own, c = self.state["apps"].get("ntfy"), self.channel()
        return own and {"topic": c["topic"] if c else "", "token": bool(c and c["token"]), "followed": bool(c and c.get("followed")), "before": bool(own.get("there")), "found": (c or {}).get("found"), "moved": bool(c and connect.OLD_TOPIC in c["former"] and own.get("moved"))}

    def op_topic(self, ask_):
        """The topic in ntfy: a new one, one that the person has already, or the word that the phone follows it."""
        what, own = ask_.get("what"), self.state["apps"].get("ntfy")
        first = what == "set" and own and own.get("there") and not self.channel()  # a phone follows this one already, OneClickarr only learns its name
        if what not in ("followed", "theirs", "here") and not first and ask_.get("sure") is not True:
            raise No("Type your OneClickarr password to change the topic.")
        if what == "set" and own and not own.get("there"):
            raise No("OneClickarr makes the topic itself, so that nobody can guess it.")
        if what == "here":
            return self.send_here()
        if what == "theirs":  # one at ntfy.sh that the person's own apps write to
            if ask_.get("topic") not in [o["topic"] for o in (self.ntfy_theirs or {}).get("online", [])]:
                raise No("This topic is not there any more.")
            self.set_care("alerts", {**self.care("alerts"), "online": True, "topic": ask_["topic"], "followed": True})
            return {}
        if what == "online":  # the one at ntfy.sh
            self.set_care("alerts", {**self.care("alerts"), "topic": connect.new_topic(), "followed": False})
            return {}
        if what == "followed":
            if ask_.get("online"):
                self.set_care("alerts", {**self.care("alerts"), "followed": True})
            elif own and self.channel():
                with self.lock:
                    own["channel"]["followed"] = True
                    self.save()
            return {}
        if not own:
            raise No("ntfy is not installed.")
        topic, token = str(ask_.get("topic") or "").strip(), str(ask_.get("token") or "").strip()
        if what == "new":
            topic = connect.new_topic()
        elif what != "set" or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
            raise No("A topic can only have letters, numbers, dashes and underscores, and at most 64 of them.")
        if token and not re.fullmatch(r"tk_[A-Za-z0-9_]{8,100}", token):
            raise No("An access token of ntfy starts with tk_. You make one in ntfy, on the page Account.")
        old = self.channel() or {}
        new = {"topic": topic, "token": token or (old.get("token", "") if ask_.get("token") is None else ""), "former": list(dict.fromkeys([*old.get("former", []), *filter(None, [old.get("topic")])]))[-20:]}
        try:
            self.to_ntfy(new, "OneClickarr is connected", "Messages from this server arrive here.")
        except (Refused, connect.Snag) as e:
            if getattr(e, "status", None) in (401, 403):
                raise No("This ntfy lets only people with an account send to this topic. Paste an access token of it as well.") from None
            raise No(f"ntfy does not take messages for this topic: {connect.plain(e)[:160]}") from None
        with self.lock:
            own["channel"] = {**new, "followed": what == "set" and bool(own.get("there"))}  # one from before is on the phone already
            self.save()
        self.numbers.pop("ntfy", None)
        self.queue("Telling your apps the topic", self.do_topic, ["ntfy"], quiet=True)
        return {}

    def do_topic(self, job):
        """Only what sends messages, so nothing else is touched."""
        box, here = self.box(), self.state["apps"]
        for a, b, how in connect.pairs():
            if b == "ntfy" and a in here and not here[a].get("off") and connect.may_link(a, b, bool(self.brought(a)), bool(self.brought(b))) and self.may_join(a, b):
                self.step(job, f"Telling {self.apps[a]['name']}")
                self.one_step(job, {a: here[a].setdefault("snags", [])}, a, how, box, f"{self.apps[a]['name']} and {self.apps[b]['name']}")
        if "uptime-kuma" in here:
            self.keep_watch(job, box)
        self.save()

    def last_words(self):
        """Phones still follow the topic from before version 0.9.5. The last message there says where to look for the new one."""
        own = self.state["apps"].get("ntfy", {})
        if own.get("last_words") and self.health.get("ntfy", {}).get("state") == "running":
            with contextlib.suppress(Refused, connect.Snag):
                self.to_ntfy({"topic": connect.OLD_TOPIC, "token": ""}, "This topic has a new name", "Your server now uses a long name that nobody can guess. Open OneClickarr on this phone, then Settings, Messages, and follow the new topic there. Nothing more comes to this one.")
                with self.lock:
                    own.pop("last_words")
                    self.save()

    def test_ways(self):
        ways, out = self.ways(), {}
        if not ways:
            raise No("There is no way to reach you yet. Switch one on below.")
        for name, way in ways.items():
            try:
                way(f"{self.state['settings']['name']}: this is a test", "Messages from OneClickarr arrive here.")
                out[name] = None
            except (No, Refused, connect.Snag, OSError, KeyError) as e:
                out[name] = connect.plain(e)[:200]
        return out

    def tell_owner(self, title, text, kind="backup", but=()):
        """A message to the person, on every way there is. In the quiet hours it waits until the morning, unless it is urgent."""
        a, q = self.care("alerts"), self.care("quiet")
        if not a["on"] or not a.get(f"kind_{kind}", True):
            return
        if q["on"] and kind not in URGENT and within(self.clock().hour, q["from"], q["to"]):
            with self.lock:
                self.state["held"] = [*self.state.get("held", []), [int(time.time()), title, text]][-30:]
                self.save()
            return
        self.send_out(title, text, but)

    def send_out(self, title, text, but=()):
        name = (self.state["settings"] or {}).get("name", "OneClickarr")
        for way, send in self.ways().items():
            if way in but:
                continue
            for wait in (0, 5, 20):  # the internet may just be coming back
                time.sleep(wait)
                try:
                    send(f"{name}: {title}", text)
                    break
                except Exception as e:
                    log.info("The message could not be sent through %s: %s", way, connect.plain(e)[:200])

    def morning(self):
        """After the quiet hours: everything that waited, in one message."""
        held, q = self.state.get("held"), self.care("quiet")
        if not held or q["on"] and within(self.clock().hour, q["from"], q["to"]):
            return
        with self.lock:
            self.state["held"] = []
            self.save()
        zone = self.clock().tzinfo
        lines = [f"{datetime.datetime.fromtimestamp(when, zone):%H:%M}  {title}. {text}" for when, title, text in held]
        self.send_out("Last night" if len(held) > 1 else held[0][1], "\n\n".join(lines) if len(held) > 1 else held[0][2])

    # ---- Looking for trouble ----

    def busy_now(self):
        return bool(self.saving or self.state.get("asleep") or self.active())

    def trouble(self):
        """What is wrong right now: {key: (True, False or None, kind, title, text, what to say when it is over)}"""
        out = {}
        tunnel, theirs = self.tunnel_state(), self.tunnel()
        if theirs and any(self.behind_vpn(a) for a in self.state["apps"]):
            out[("tunnel", theirs)] = (None if tunnel == "starting" else tunnel != "running", "app", f"{theirs} is not connected", "It is your own Gluetun, so look at it where you set it up. Your download apps have no internet until it connects again.", f"{theirs} is connected again")
        out.update(self.backup_trouble())
        out.update(self.patch_trouble())
        out.update(self.place_trouble())
        out.update(self.speak_for())
        for a, own in self.state["apps"].items():
            name, state = self.apps[a]["name"], self.health.get(a, {}).get("state")
            if own.get("off"):
                wrong = False
            elif own.get("there"):
                wrong = self.one_from_before(a, state)
            elif state in (None, "starting"):
                wrong = None
            elif self.behind_vpn(a) and tunnel != "running" and state != "running":
                wrong = None  # the VPN is the reason, and has a message of its own
            else:
                wrong = state != "running"
            why = "It is stopped." if state == "stopped" else "Your download apps have no internet until it connects again." if a == "vpn" else "It runs, but does not answer." if state == "problem" else ""
            out[("app", a)] = (wrong, "app", f"{name} does not work", f"{why} Press Fix it on its page in OneClickarr.", f"{name} works again")
        for r in drives.raid():
            bad = r.get("bad")
            out[("raid", r["name"])] = (bool(bad), "drive", f"A disk in {r['name']} failed" if r.get("safe", True) else f"A disk of {r['name']} is gone", "Your files are still there. Replace the broken disk soon." if r.get("safe", True) else "What was on that disk can't be read until it is back. Check its cable and its power.", f"{r['name']} is healthy again")
        for i, d in self.disks_mine().items():
            waits = [self.apps[a]["name"] for a in d.get("waits") or [] if a in self.apps]
            out[("disk", i)] = (d.get("away") == "lost", "drive", f"{d['name']} is not connected", ("These apps wait for it: " + ", ".join(waits[:6]) + ". " if waits else "") + "Check its cable and its power. Everything goes on by itself when it is back.", f"{d['name']} is back")
        for host, n in self.nas.items():
            name = next((d["name"] for d in self.state.get("drives", {}).values() if d.get("host") == host), host)
            if "away" in n:
                out[("nas", host)] = (bool(n["away"]), "nas", f"{name} does not answer", "Is it switched on? The apps that need it wait for it.", f"{name} is back")
            for d in [*((n.get("health") or {}).get("disks") or []), *((n.get("health") or {}).get("arrays") or [])]:
                out[("nasdisk", host, d["name"])] = (d["state"] == "problem", "drive", f"{d['name']} in {name}: {d['word'].lower()}", "Open the page of your NAS and follow what it says there.", f"{d['name']} in {name} is healthy again")
        return out

    def kuma_tells(self, a, down):
        """Uptime Kuma watches this app and sees the same just now, and writes to ntfy itself. Then one message is enough.

        This reads what Kuma has written down, so a watch that was removed, paused or unlinked there never costs a message."""
        if "uptime-kuma" not in self.state["apps"] or not self.care("alerts")["kuma"] or self.brought("uptime-kuma") or self.health.get("uptime-kuma", {}).get("state") != "running":
            return False
        with contextlib.suppress(OSError, sqlite3.Error, engine.EngineError):
            db = sqlite3.connect(f"file:{self.box().file('uptime-kuma', 'kuma.db')}?mode=ro", uri=True, timeout=3)
            with contextlib.closing(db):
                got = db.execute("select h.status, strftime('%s', 'now') - strftime('%s', h.time) from monitor m join monitor_notification l on l.monitor_id = m.id join notification n on n.id = l.notification_id and n.active and n.name = 'ntfy (OneClickarr)' "
                                 "join heartbeat h on h.id = (select max(id) from heartbeat where monitor_id = m.id) where m.active and m.description like 'Added by OneClickarr%' and m.description like ?", (f"%({a})",)).fetchone()
                return bool(got and got[0] == (0 if down else 1) and got[1] < 300)
        return False

    def drives_checked(self):
        """What Scrutiny says about every drive. None for the ones it can't tell about."""
        if self.health.get("scrutiny", {}).get("state") != "running":
            return {}
        got, _ = feeds.feed("scrutiny", self.box(), whole=True)
        return {("smart", r["name"], r.get("text", "")[:60]): ({"problem": True, "running": False}.get(r["state"]), "drive", f"Scrutiny warns about {r['name']}", f"{r.get('text', '')} {r.get('word', '')}. Copy what matters to another disk, and replace this one soon.".strip(), f"Scrutiny is fine with {r['name']} again") for r in (got or {}).get("rows", [])}

    def look_for_trouble(self, slow):
        now = time.time()
        if now - self.awake < 600 or self.busy_now() or self.out_since:  # everything may still be starting, or is being changed
            return
        found = {**self.trouble(), **(self.checked if hasattr(self, "checked") else {})}
        if slow:
            self.checked = self.drives_checked()
            found.update(self.checked)
        for key, (wrong, kind, title, text, over) in found.items():
            said = self.sure.look(key, wrong, now)
            if said and not self.told_already(key, said == "bad"):
                self.tell_owner(title if said == "bad" else over, text if said == "bad" else "There is nothing left to do.", kind, ("ntfy",) if key[0] == "app" and self.kuma_tells(key[1], said == "bad") else ())
        self.sure.forget(found)
        rooms = {("disk", d["path"]): d for d in self.disks()}
        for key, d in rooms.items():
            was = key in self.disk_sure.on
            wrong = low(d["free"], d["size"]) if not was else low(d["free"] / 1.3, d["size"])
            said = self.disk_sure.look(key, wrong, now)
            if said == "bad":
                self.tell_owner("A disk is almost full", f"Only {d['free'] / GB:.1f} GB is free in {d['path']}. The page What takes up space in OneClickarr shows what is large.", "disk")
        self.disk_sure.forget(rooms)
        alarms = sorted([*map(list, self.sure.on), *map(list, self.disk_sure.on)])
        if alarms != self.state.get("alarms", []):
            with self.lock:
                self.state["alarms"] = alarms
                self.save()

    # ---- Once a week ----

    def report(self):
        """What the person should know about a week, short enough for a phone."""
        apps, week = self.state["apps"], time.time() - 7 * 86400
        states = {a: self.health.get(a, {}).get("state") for a, own in apps.items() if not own.get("off")}
        bad = [self.apps[a]["name"] for a, s in states.items() if s in ("problem", "stopped")]
        unknown = [self.apps[a]["name"] for a, s in states.items() if s in (None, "starting")]
        lines = [f"{len(states) - len(bad) - len(unknown)} of {len(states)} apps work." + (f" Needs a look: {', '.join(bad)}." if bad else "") + (f" Not known: {', '.join(unknown)}." if unknown else "")]
        lines += [f"{d['name']}: {d['free'] / GB:,.0f} GB free of {d['size'] / GB:,.0f} GB" + (", almost full" if low(d["free"], d["size"]) else "") for d in self.disks()]
        new = [e["title"] for e in self.read_history() if e["when"] > week and e["title"].startswith("Updating") and e["ok"]]
        lines.append(f"Updates this week: {len(new)}." if new else "No updates this week.")
        backs = self.state.get("backups", {})
        for b in backs.values():
            good = (b.get("good") or {}).get("when")
            lines.append(f"Backup to {b['place']['name']}: " + (f"last one {max(0, int((time.time() - good) / 86400))} days ago" if good else "none yet") + (f". {b['error']}" if b.get("error") else "."))
            t = b.get("trial")
            if t and t["when"] > week - 30 * 86400:
                lines.append(f"Backup test: {'passed' if t['ok'] else 'failed. ' + t['text']}.".replace("..", "."))
        mine = self.already["backups"] if self.care("own_backup")["on"] else []
        for b in mine:
            lines.append(f"Your own backup {b['name']}: " + ("the last try did not work." if b.get("ok") is False else f"last copy {max(0, int((time.time() - b['last']) / 86400))} days ago." if b.get("last") else "not known when it last ran."))
        if not backs and not mine:
            lines.append("There is no backup yet.")
        seen = self.drives_checked()
        if seen:
            bad = [k[1] for k, v in seen.items() if v[0]]
            lines.append(f"Drives: {', '.join(bad)} need{'s' if len(bad) == 1 else ''} a look." if bad else f"Drives: all {len(seen)} passed." if all(v[0] is False for v in seen.values()) else "Drives: not all of them could be checked.")
        if self.care("alerts")["kind_watched"]:
            most = self.watched_most()
            lines += ["Watched most this week", *most] if most else []
        if self.patches.get("on") and self.patches.get("last"):
            days = max(0, int((time.time() - self.patches["last"]["when"]) / 86400))
            lines.append(f"Security updates: {'did not work' if self.patches['last']['ok'] is False else 'last looked ' + ('today' if not days else f'{days} days ago' if days > 1 else 'yesterday')}." + (" The server needs a restart." if self.patches["restart"] else ""))
        return "Your week", "\n".join(lines)

    # ---- Updates at night ----

    def night(self):
        """Work that has its hour. Each runs once a day at most, and waits while somebody watches something."""
        now, done = self.clock(), self.state.setdefault("nights", {})
        today = now.date().isoformat()

        def due(name, hour, wait=5):
            return done.get(name) != today and within(now.hour, hour, (hour + wait) % 24) and not self.busy_now() and not self.out_since

        def mark(name):
            with self.lock:
                done[name] = today
                self.save()
        r, u = self.care("report"), self.care("updates")
        if r["on"] and now.weekday() == r["day"] and due("report", r["hour"]):
            mark("report")
            self.send_out(*self.report())
        elif self.care("alerts")["kind_watched"] and not r["on"] and now.weekday() == 6 and due("watched", 10):  # with the report it is in there
            mark("watched")
            most = self.watched_most()
            if most:
                self.tell_owner("Watched most this week", "\n".join(most), "watched")
        if self.care("spare")["on"] and due("spare", 3, 20):
            mark("spare")
            self.spare_all()
        p = self.care("patches")
        if p["restart"] and due("restart", p["hour"], 2) and self.restart_due() and self.somebody_watches() is False:
            mark("restart")
            self.queue("Restarting your server", lambda job: self.do_restart(job, "A security update asked for it"))
            return
        if u["on"] and due("updates", u["hour"]):
            watching = self.somebody_watches()
            if watching or watching is None and now.hour != (u["hour"] + 4) % 24:  # when a player does not tell, wait for the last hour
                return
            mark("updates")
            elsewhere = self.updated_elsewhere()
            names = [a for a, own in self.state["apps"].items() if not own.get("off") and a not in u["skip"] and a not in elsewhere and (u["before"] or not own.get("there"))]
            if names:
                self.queue("Updating your apps", lambda job: self.do_night_update(job, [a for a in names if a in self.state["apps"]]), names)

    def do_night_update(self, job, names):
        broken = [a for a in names if self.health.get(a, {}).get("state") != "running"]  # an update would only hide what is wrong with them
        try:
            self.do_update(job, [a for a in names if a not in broken], alone=True)
        except (No, engine.EngineError) as e:
            self.tell_owner("An update did not work", str(e), "updates")
            raise

    # ---- Room for downloads ----

    def download_apps(self, part="speed"):
        """Those that may be paused or slowed. One from before only when the person wants that, or while it is still held."""
        theirs = self.care(part)["theirs"]
        held = {**self.state.get("braked", {}), **self.state.get("slowed", {})}
        return [a for a in connect.DOWN if a in self.state["apps"] and (theirs or a in held or not self.brought(a)) and not self.state["apps"][a].get("off") and self.health.get(a, {}).get("state") == "running"]

    def room_for(self, a):
        """Free bytes where an app puts its downloads, or None when that can't be told."""
        try:
            if self.brought(a):
                place = connect.outside(self.folders_in(a), connect.downloads_of(a, self.box()))
            else:
                s = self.state["settings"]
                place = catalog.fast_places(self.state.get("fast")).get(fast.PARTS.get(a)) or catalog.home_of("downloads", s["data"], s.get("places", {}))
            if not place:
                return None
            if place.startswith("@"):
                return self.rooms.get("@" + drives.split(place)[0], {}).get("free")
            at = outside.statvfs(HOST + self.real(place))
            return at.f_bavail * at.f_frsize
        except (OSError, No, Refused, connect.Snag, KeyError, ValueError):
            return None

    def brake(self):
        """Holds downloads before a disk is full. Only what it held itself goes on later."""
        b, held, now, stopped, gone_on = self.care("brake"), self.state.setdefault("braked", {}), time.time(), [], []
        for a in self.download_apps("brake"):
            mine = b["on"] and (b["theirs"] or not self.brought(a))
            free = self.room_for(a) if mine else None
            on = ("brake", a) in self.brake_sure.on or a in held
            if a in held:
                self.brake_sure.on.add(("brake", a))
            wrong = False if not mine else None if free is None else free < (b["gb"] * GB if not on else b["gb"] * 1.2 * GB + GB)
            said = "good" if not mine and a in held else self.brake_sure.look(("brake", a), wrong, now)
            with contextlib.suppress(Refused, connect.Snag, KeyError, ValueError):
                if said == "bad" or a in held and said != "good":
                    self.hold(a, held)
                if said == "bad":
                    stopped.append((free, self.apps[a]["name"]))
                elif said == "good" and a in held:
                    self.let_run(a, held)
                    gone_on.append(a)
        if stopped:
            self.tell_owner("Downloads are paused", f"Only {min(stopped)[0] / GB:.1f} GB is free where {' and '.join(n for _, n in stopped)} {'save their' if len(stopped) > 1 else 'saves its'} files. They go on by themselves when there is room again.", "disk")
        if gone_on and b["on"]:
            self.tell_owner("Downloads go on", "There is enough room again.", "disk")
        if held != self.state.get("braked_saved"):
            with self.lock:
                self.state["braked_saved"] = copy.deepcopy(held)
                self.save()

    def hold(self, a, held):
        if a in loaders.TOOLS:
            held[a] = loaders.TOOLS[a][0](self.box(), held.get(a))
            return
        if a == "sabnzbd":
            if a not in held:
                paused = connect.sab(self.box(), mode="queue")["queue"]["paused"]
                if not paused:
                    connect.sab(self.box(), mode="pause")
                held[a] = [] if paused else ["all"]  # paused by the person: stays that way afterwards
            return
        call = connect.qbit(self.box())
        loading = [t["hash"] for t in call("torrents/info?filter=downloading").json() if "stopped" not in t["state"].lower() and "paused" not in t["state"].lower()]
        if loading and call("torrents/stop", {"hashes": "|".join(loading)}, ok=False).status == 404:
            call("torrents/pause", {"hashes": "|".join(loading)})
        held[a] = sorted({*held.get(a, []), *loading})

    def let_run(self, a, held):
        if a in loaders.TOOLS:
            loaders.TOOLS[a][1](self.box(), held.pop(a))
            return
        if a == "sabnzbd":
            if held[a]:
                connect.sab(self.box(), mode="resume")
        elif held[a]:
            call = connect.qbit(self.box())
            if call("torrents/start", {"hashes": "|".join(held[a])}, ok=False).status == 404:
                call("torrents/resume", {"hashes": "|".join(held[a])})
        held.pop(a)

    # ---- Speed of downloads ----

    def slow_now(self):
        s = self.care("speed")
        if not s["on"]:
            return False
        if s["clock"] and within(self.clock().hour, s["from"], s["to"]):
            return True
        if s["watching"]:
            if self.somebody_watches():
                self.watchers = time.time()
            return time.time() - self.watchers < 300  # a short break in the film does not count
        return False

    def pace(self):
        """Makes downloads slower, and gives them the speed back that they had."""
        s, slowed, slow_ = self.care("speed"), self.state.setdefault("slowed", {}), self.slow_now()
        before = copy.deepcopy(slowed)
        for a in self.download_apps():
            with contextlib.suppress(Refused, connect.Snag, KeyError, ValueError, TypeError):
                want, slow = int(s["mbit"] * 125000), slow_ and (s["theirs"] or not self.brought(a))
                if slow and slowed.get(a, {}).get("to") != want:
                    old = slowed[a]["old"] if a in slowed else self.limit_of(a)
                    if old and old <= want and a not in slowed:
                        continue  # it is slower than that already
                    self.limit(a, want)
                    slowed[a] = {"old": old, "to": want}
                elif not slow and a in slowed:
                    if abs(self.limit_of(a) - slowed[a]["to"]) < 5000:  # otherwise the person chose another speed since
                        self.limit(a, slowed[a]["old"])
                    slowed.pop(a)
        if slowed != before:
            with self.lock:
                self.save()

    def limit_of(self, a):
        """The limit an app has now, in bytes a second. 0 means none."""
        if a in loaders.TOOLS:
            return loaders.TOOLS[a][2](self.box())
        if a == "sabnzbd":
            return int(float(connect.sab(self.box(), mode="queue")["queue"].get("speedlimit_abs") or 0))
        return int(connect.qbit(self.box())("transfer/downloadLimit").body or 0)

    def limit(self, a, speed):
        if a in loaders.TOOLS:
            loaders.TOOLS[a][3](self.box(), speed)
            return
        if a == "sabnzbd":
            connect.sab(self.box(), mode="config", name="speedlimit", value=f"{speed // 1024}K" if speed else "0")
        else:
            connect.qbit(self.box())("transfer/setDownloadLimit", {"limit": speed})

    # ---- By itself ----

    home_seen = None

    def keep_home(self):
        """Home Assistant started, maybe as a new version that somebody else fetched: does it still have the port and the proxy it was given? See smarthome.py."""
        if "homeassistant" not in self.state["apps"] or self.brought("homeassistant") or self.health.get("homeassistant", {}).get("state") not in ("running", "problem"):
            return None
        started = self.started_at("homeassistant")
        if started == self.home_seen:
            return None
        if self.busy_now():
            return "busy"
        if smarthome.keep_door(self.box()):
            self.home_seen = started
        return None

    def watch_care(self):
        last = {}
        while True:
            time.sleep(10)
            now = time.time()
            if not self.state["settings"]:
                continue
            for name, every, work in (("already", 60, self.look_at_already), ("own names", 600, self.keep_names_checked), ("trouble", 60, lambda: self.look_for_trouble(now - last.get("smart", 0) > 1800)), ("brake", 60, self.brake), ("pace", 60, self.pace), ("night", 60, self.night), ("morning", 60, self.morning), ("trash", 3600, self.empty_old), ("mine", 3600, self.tidy_mine), ("mapped", 300, self.look_mapped), ("trial", 3600, self.trial_due), ("new", 6 * 3600, self.look_for_new), ("own version", 60, self.self_by_night), ("seal", 60, self.keep_seal), ("single", 60, self.keep_single), ("names", 60, self.keep_names), ("named", 20, self.look_named), ("own list", 60, self.keep_own_list), ("dns", 60, self.watch_dns), ("owner", 900, self.keep_owner), ("home", 60, self.keep_home), ("locks", 60, self.keep_locks), ("last words", 60, self.last_words)):
                if now - last.get(name, 0) < every or self.state.get("look_only") and name not in ("new", "own version"):
                    continue
                if name == "trouble" and now - last.get("smart", 0) > 1800:
                    last["smart"] = now
                last[name] = now
                try:
                    if work() == "busy":  # soon again
                        last[name] = now - every + 10
                except (Refused, engine.EngineError, connect.Snag) as e:  # an app that is just starting. The next look comes soon
                    log.info("%s waits: %s", name, str(e)[:200])
                except Exception:
                    log.exception("%s failed", name)


TITLES = {"own_ntfy": "Use the topics of your own ntfy", "others": "Other containers", "live": "Live Status page", "bell": "The bell", "fits": "Warn when an app is too much for this computer", "widgets": "Ask about widgets", "alerts": "Messages to your phone", "quiet": "Quiet hours", "report": "Weekly report", "updates": "Automatic updates", "brake": "Pause downloads when a disk is almost full", "speed": "Slower downloads", "anime": "Anime in a folder of its own", "trial": "Test the backup every month", "spare": "Small safety copies", "trash": "Trash for deleted apps", "history": "History", "whole": "The whole computer in Files", "strangers": "Open this page from the internet", "family": "Page for your family", "names": "Easy addresses", "dns": "Encrypted DNS", "locks": "Names with a lock", "seal": "Certificates made by this server", "enter": "The Open button signs you in", "shown": "Show this computer on another one", "self": "Look for new versions of OneClickarr", "patches": "Security updates of the server", "own_vpn": "Use your own Gluetun", "own_backup": "Show your own backups", "own_ups": "Use the UPS this computer has", "own_updates": "Leave updates to your own program", "own_names": "Use your own names"}

