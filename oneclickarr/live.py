"""Keeps an open page up to date by itself, without keeping the computer busy.

The page asks "what is new since then?" and the answer waits until there is something. So a change shows within a moment, and
while nothing changes nobody works. How it finds out:
- a container that starts, stops or fails tells it by itself, through Docker's events
- processor and memory are read from the kernel, which costs next to nothing
- each app is asked as often as its numbers move (PACE), at most four at once, so a slow one holds up nobody
Nobody is asked anything while no page is open.
"""
import collections
import concurrent.futures
import contextlib
import json
import logging
import os
import secrets
import threading
import time
import traceback

from . import brings, connect, engine, feeds, widgets
from .net import Refused, ask

log = logging.getLogger("live")
HOST = os.environ.get("HOST_ROOT", "/host")
GROUPS = f"{HOST}/sys/fs/cgroup"
LONGEST = 25  # seconds an answer waits for something new
SPLIT = {"apps": None, "jobs": "id", "others": "name"}  # parts with many things in them, of which mostly one changes
# How often each app is asked while somebody looks at the Status page, in seconds. What moves fast often, what changes once a night rarely.
PACE = {"sabnzbd": 2.5, "qbittorrent": 2.5, "transmission": 2.5, "nzbget": 2.5, "jellyfin": 8, "emby": 8, "plex": 8, "tautulli": 10, "ntfy": 4, "seerr": 15, "uptime-kuma": 15, "adguard": 15, "bazarr": 60, "maintainerr": 60, "proxy": 300, "immich": 120, "nextcloud": 60, "vpn": 30, "scrutiny": 120, "watchtower": 300, "diun": 300, "jellystat": 120,
        "dozzle": 30, "speedtest": 60, "cleanuparr": 60, "recyclarr": 300, "kometa": 300, "tdarr": 10, "crowdsec": 45, "paperless": 30, "homeassistant": 8, "authelia": 60}
USUAL, IDLE = 30, 15  # the other apps, and a download app or a player where nothing happens


def fields(file):
    with open(file, encoding="ascii") as f:
        return {k: int(v) for k, v in (line.split()[:2] for line in f)}


def number(file):
    with open(file, encoding="ascii") as f:
        return int(f.read())


def kernel_says(cid):
    """(processor time in nanoseconds, memory in bytes) of a container, counted like `docker stats`. None when the kernel keeps them somewhere unusual."""
    for at in (f"system.slice/docker-{cid}.scope", f"docker/{cid}"):
        with contextlib.suppress(OSError, ValueError, KeyError):
            return fields(f"{GROUPS}/{at}/cpu.stat")["usage_usec"] * 1000, max(0, number(f"{GROUPS}/{at}/memory.current") - fields(f"{GROUPS}/{at}/memory.stat").get("inactive_file", 0))
        with contextlib.suppress(OSError, ValueError, KeyError):  # an older Linux
            return number(f"{GROUPS}/cpuacct/{at}/cpuacct.usage"), max(0, number(f"{GROUPS}/memory/{at}/memory.usage_in_bytes") - fields(f"{GROUPS}/memory/{at}/memory.stat").get("total_inactive_file", 0))
    return None


def docker_says(cid):
    """The same from Docker, which has to work for it."""
    use = engine.usage(cid)
    memory = use["memory_stats"]
    return use["cpu_stats"]["cpu_usage"]["total_usage"], max(0, memory.get("usage", 0) - memory.get("stats", {}).get("inactive_file", memory.get("stats", {}).get("total_inactive_file", 0)))


class Live:
    def begin_live(self):
        self.stir, self.beat = threading.Condition(), 0  # the page is woken up here
        self.poke, self.eyes = threading.Event(), threading.Event()  # poke: look now. eyes: somebody opened a page
        self.told, self.telling, self.round, self.boot = {}, threading.Lock(), 0, secrets.token_hex(4)
        self.watched = self.touched = self.on_status = self.near = 0  # when a page was last open, used, on Status, or on a page about Tailscale
        self.came, self.moved = False, collections.deque(maxlen=500)  # came: somebody opened a page. moved: containers that Docker told about
        self.here, self.running = {}, {}  # {container name: app} and {container id: app}, as of the last look
        self.due, self.missed, self.asking = {}, {}, set()  # when to ask an app again, how often it did not answer, and what is being asked now
        self.disks_at, self.disks_now = 0, []
        self.askers, self.lookers = concurrent.futures.ThreadPoolExecutor(6), concurrent.futures.ThreadPoolExecutor(6)  # threads start when they are needed

    def changed(self):
        """Something is different, so an open page gets it now."""
        with self.stir:
            self.beat += 1
            self.stir.notify_all()

    def aside(self, name, work, *more):
        """Runs something that can take a while next to everything else, but never twice at the same time."""
        if name in self.asking:
            return
        self.asking.add(name)

        def go():
            try:
                work(*more)
            except Exception:
                log.warning("%s failed: %s", name, traceback.format_exc(limit=-4))
            finally:
                self.asking.discard(name)
        self.askers.submit(go)

    def ask_again(self):
        """What the apps said before may be old now."""
        connect.kept.clear()
        self.due.clear()
        self.poke.set()

    # ---- What the page asks ----

    def op_state(self, ask_):
        """mark: what the page has seen already, then it only gets what is new. wait: how many seconds it can wait for that."""
        now = time.time()
        self.came, self.watched = self.came or now - self.watched > 30, now
        if ask_.get("calm") is not True:
            self.touched = now
        if ask_.get("near") is True:
            self.near = now
        if ask_.get("status") is True:
            self.came, self.on_status = self.came or now - self.on_status > 30, now
        if self.came:
            self.eyes.set()
            self.poke.set()
        if "mark" not in ask_:
            return self.view()
        wait = ask_.get("wait")
        end = now + (min(LONGEST, max(0, wait)) if isinstance(wait, (int, float)) else 0)
        while True:
            beat, out = self.beat, self.news(str(ask_["mark"]))
            left = end - time.time()
            if out["new"] or left <= 0:
                return out
            # Not everything rings the bell, such as how far a download is, so it also looks by itself now and then
            busy = any(j["state"] == "running" for j in list(self.jobs))
            with self.stir:
                if self.beat == beat:
                    self.stir.wait(min(left, 1 if busy else 5))

    @staticmethod
    def parts(view):
        """The view in pieces, so that one app that changed does not bring all the others along: {"machine": …, "apps/radarr": …, "apps": [names in order]}"""
        out = {}
        for key, value in view.items():
            if key in SPLIT:
                pairs = list(value.items()) if SPLIT[key] is None else [(v[SPLIT[key]], v) for v in value]
                out[key] = [name for name, _ in pairs]
                out.update((f"{key}/{name}", v) for name, v in pairs)
            else:
                out[key] = value
        return out

    def news(self, mark):
        """What changed since a mark. Without a good mark that is everything. The page takes each piece as a whole, so getting one twice does no harm."""
        boot, _, seen = mark.partition(".")
        with self.telling:  # one at a time, or an older look could come after a newer one
            parts = self.parts(self.view())
            for key in [k for k in self.told if k not in parts]:
                if "/" in key:
                    del self.told[key]
                else:
                    parts[key] = None
            now = {key: hash(json.dumps(value)) for key, value in parts.items()}
            fresh = [key for key, print_ in now.items() if self.told.get(key, (None,))[0] != print_]
            self.round += bool(fresh)
            self.told.update((key, (now[key], self.round)) for key in fresh)
            known = int(seen) if boot == self.boot and seen.isdecimal() and int(seen) <= self.round else None
            new = parts if known is None else {key: value for key, value in parts.items() if self.told[key][1] > known}
            return {"mark": f"{self.boot}.{self.round}", "since": None if known is None else mark, "new": new}

    # ---- How each app is doing ----

    def slow(self):
        """1 while somebody uses the page, 2 when it is only open."""
        return 1 if time.time() - self.touched < 40 else 2

    def set_health(self, a, state):
        if self.health.get(a, {}).get("state") != state:
            self.health[a] = {"state": state}
            if a == "adguard" and state != "running":
                self.dns_away = True  # see dns_back
            if state != "running":
                self.numbers.pop(a, None)
                self.usage.pop(a, None)
            self.due.pop(a, None)  # it has something new to tell
            self.changed()

    def listen(self):
        """Docker says when a container starts, stops or fails, so nobody has to ask all the time."""
        while True:
            try:
                for news in engine.events():
                    if time.time() - self.watched < 30:
                        self.moved.append(((news.get("Actor") or {}).get("Attributes") or {}).get("name") or "?")
                        self.poke.set()
            except Exception as e:
                log.debug("Docker's news stopped: %s", e)
            time.sleep(5)

    def belongs(self, name, app):
        return self.here.get(name) == app or self.container(app) in name or f"oneclickarr-{app}" in name

    # ---- Processor, memory and the network ----

    def weigh(self):
        """What each container uses."""
        now, cores = time.time(), os.cpu_count() or 1
        for cid, a in list(self.running.items()):
            with contextlib.suppress(engine.EngineError, KeyError, TypeError):
                old = self.samples.get(cid)
                got = kernel_says(cid)
                if got is None:
                    if old and now - old[1] < 12:  # Docker is asked less often
                        continue
                    got = docker_says(cid)
                self.samples[cid] = (got[0], now, got[1], a, max(0, (got[0] - old[0]) / 1e7 / (now - old[1]) / cores) if old and now > old[1] else None)
        for cid in [c for c, s in self.samples.items() if c != "machine" and (c not in self.running or now - s[1] > 90)]:
            self.samples.pop(cid, None)
        use = {}
        for cid, s in self.samples.items():
            if cid != "machine":
                use.setdefault(s[3], []).append(s)
        self.usage = {a: {"memory": round(sum(s[2] for s in all_) / 1e6) * 1000000, "cpu": round(sum(s[4] or 0 for s in all_), 1)} for a, all_ in use.items()}

    def watch_numbers(self):
        """Only while a page is open, and closely only when it is the Status page."""
        weighed = 0
        while True:
            now = time.time()
            if now - self.watched > 30:
                self.samples.clear()  # after a pause they say nothing about now
                self.eyes.clear()
                if time.time() - self.watched > 30:
                    self.eyes.wait()
                continue
            try:
                pace = (2 if now - self.on_status < 30 else 10) * self.slow()
                if now - weighed > 2 * pace or len(self.samples) < 2 or any(s[4] is None for k, s in list(self.samples.items()) if k != "machine"):
                    weighed = now
                    self.weigh()
                self.measure()
                self.changed()
            except Exception:
                log.warning("Measuring failed: %s", traceback.format_exc(limit=-4))
            time.sleep(max(0.5, pace - (time.time() - now)))

    # ---- What the apps say ----

    def ask_around(self, now):
        """Asks each app in its own time."""
        self.ask_picked_others(now)
        for a in list(self.state["apps"]):
            if a != "tailscale" and self.talks(a) and (now >= self.due.get(a, 0) or a not in self.numbers):
                self.aside(a, self.ask_app, a)

    def talks(self, a):
        """Whether an app has something to say. A VPN that does not connect has: which other servers there are to change to."""
        state = self.health.get(a, {}).get("state")
        return state == "running" or (a == "vpn" and state == "problem" and not self.brought(a))

    def ask_app(self, a):
        try:
            said = self.facts_of(a)
        except Exception:
            log.warning("Asking %s failed: %s", a, traceback.format_exc(limit=-4))
            said = {"show": [], "todo": []}
        if not self.talks(a) or a not in self.state["apps"]:
            return
        same, self.numbers[a] = self.numbers.get(a) == said, said
        pace = PACE.get(a, USUAL)
        if any(self.missed.get((a, key)) in (1, 2) for key in ("facts", "feed", "brings", "stuck")):
            pace = min(pace, IDLE)  # to know soon whether it was only for a moment
        if brings.BOX.get(a) in ("loads", "watching") and not (said.get("brings") or {}).get("rows"):
            pace = max(pace, IDLE)
        self.due[a] = time.time() + (pace if time.time() - self.on_status < 30 else max(pace, USUAL)) * self.slow()
        if not same:
            self.changed()

    def facts_of(self, a):
        """The numbers of one app, what the person still has to do there, and what it adds to the Status page.

        An app that does not answer keeps what it said before. The third time it is believed.
        """
        box, old = self.box(), self.numbers.get(a, {})

        def said(key, value):
            self.missed[a, key] = misses = 0 if value is not None else self.missed.get((a, key), 0) + 1
            return old.get(key) if misses in (1, 2) else value
        try:
            show, todo = connect.facts(a, box)
            self.missed[a, "facts"] = 0
        except (Refused, connect.Snag, KeyError, ValueError, TypeError, IndexError) as e:
            log.debug("%s: %s", a, e)
            self.missed[a, "facts"] = self.missed.get((a, "facts"), 0) + 1
            return old if old and self.missed[a, "facts"] < 3 else {"show": [], "todo": []}
        out = {"show": [*self.ask_picked(a), *show] if self.picks(a) else show, "todo": todo}
        if a == "jellyfin" and not self.brought(a):  # then the page opens with Moonfin, see catalog/jellyfin/files/start.html
            out["moonfin"] = connect.rarely("moonfin", lambda: ask(f"{box.url(a)}/Moonfin/Web/", ok=False).status == 200, 60)
        if a == "ntfy" and self.channel():
            try:
                self.hear(box)
                self.missed[a, "bell"] = 0
            except (Refused, connect.Snag, ValueError, KeyError, TypeError) as e:
                log.debug("ntfy: %s", e)
        if a in feeds.FEEDS:
            got, more = feeds.feed(a, box)
            out["feed"] = said("feed", got)
            out["todo"] = old.get("todo", todo) if got is None and out["feed"] else todo + more
        if a in brings.BRINGS:
            out["brings"] = said("brings", brings.brought(a, box))
        if a in connect.SORTS:
            try:
                rows = widgets.stuck(a, box)[:brings.MOST]
            except (Refused, connect.Snag, KeyError, ValueError, TypeError, AttributeError):
                rows = None
            out["stuck"] = said("stuck", rows) or []
        return out
