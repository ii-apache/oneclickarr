"""The bell on the Status page: everything that came through ntfy, from every app, in one list.

ntfy keeps the messages itself, so this only remembers what was read and what was put away. While somebody looks at the
Status page it asks ntfy every few seconds for what came after the last one it knows. Nobody looks: it asks nothing.
"""
import json
import re
import threading
import time

from . import connect
from .drives import No
from .net import Refused, ask

MOST, DAYS = 200, 7
TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
# Which app wrote it. ntfy does not say, but each app has a way of its own to begin a message
WHO = [(a, re.compile(p, re.I)) for a, p in (
    ("uptime-kuma", r"\[Uptime-?Kuma\]|^Uptime Kuma"), ("scrutiny", r"^Scrutiny\b"), ("tautulli", r"^Tautulli\b"), ("watchtower", r"^Watchtower\b"), ("diun", r"^(New version: |Diun\b)"),
    ("sonarr", r"^Sonarr\b"), ("radarr", r"^Radarr\b"), ("lidarr", r"^Lidarr\b"), ("prowlarr", r"^Prowlarr\b"), ("maintainerr", r"Maintainerr|^Media (Added|Removed|About|Handled)|^Rule "),
    ("speedtest", r"^(Speedtest|Speed test)\b"), ("dozzle", r"^Dozzle\b"), ("cleanuparr", r"Cleanuparr|^(Download cleaned|Queue item deleted|(Failed import|Stalled|Slow) strike|Strike)\b"), ("kometa", r"^Kometa\b"), ("tdarr", r"^Tdarr\b"),
    ("crowdsec", r"^CrowdSec\b"), ("paperless", r"^Paperless\b"), ("homeassistant", r"^Home Assistant\b"), ("seerr", r"^(Movie|Series|Season|Music)?\s*Request |Request (Pending|Approved|Declined|Processing|Automatically|Available)|Now Available|Issue (Reported|Resolved|Reopened|Comment)"))]


def writer(title, text, server):
    """The app that wrote a message, "oneclickarr", or None when it can't be told."""
    if title.startswith(f"{server}: ") or title in ("OneClickarr is connected", "This topic has a new name"):
        return "oneclickarr"
    return next((a for a, p in WHO if p.search(title)), None) or ("seerr" if re.search(r"^Requested By: ", text, re.M) else None)


class Bell:
    def begin_bell(self):
        self.rung, self.rung_for, self.ringing = {}, None, threading.Lock()  # {id: message}, and for which ntfy and topics

    def topics(self):
        c = self.channel()
        return [c["topic"], *(t for t in c.get("also", []) if t != c["topic"])] if c else []

    def hear(self, box=None):
        """Gets what is new from ntfy. Raises when it does not answer."""
        box, c, topics = box or self.box(), self.channel(), self.topics()
        if not topics:
            return
        with self.ringing:
            place = (box.url("ntfy"), tuple(topics), c["token"])
            if place != self.rung_for:
                self.rung, self.rung_for = {}, place
            newest = max(self.rung.values(), key=lambda m: m["time"])["time"] - 1 if self.rung else f"{DAYS * 24}h"  # by time, because of an id that ntfy has forgotten it would send everything
            try:
                got = [json.loads(line) for line in ask(f"{place[0]}/{','.join(topics)}/json?poll=1&since={newest}", headers={"Authorization": f"Bearer {c['token']}"} if c["token"] else {}).body.splitlines() if line.strip()]
            except Refused as e:
                got = self.heard_in_file(topics, newest if isinstance(newest, int) else int(time.time()) - DAYS * 86400) if e.status in (401, 403) else None
                if got is None:
                    raise
            for m in got:
                self.ring(m)
            old = time.time() - DAYS * 86400
            self.rung = dict(sorted(((k, m) for k, m in self.rung.items() if m["time"] > old), key=lambda i: i[1]["time"])[-MOST:])

    def ring(self, m):
        key = m.get("sequence_id") or m.get("id")  # a message can be changed or taken back later
        if m.get("event") in ("message_delete", "message_clear"):
            self.rung.pop(key, None)
        elif m.get("event") == "message":
            title, text = (m.get("title") or "").strip(), (m.get("message") or "").strip()
            app = writer(title, text, (self.state["settings"] or {}).get("name", "OneClickarr"))
            if app == "uptime-kuma":  # it ends every title with its name, and calls a test by the topic
                title = "Test message" if title == f"{m.get('topic')} [Uptime-Kuma]" else title.removesuffix("[Uptime-Kuma]").strip()
            link = m.get("click") or (m.get("attachment") or {}).get("url") or ""
            self.rung[key] = {"id": key, "time": int(m["time"]), "title": title[:200], "text": text[:2000], "app": app,
                              "level": m.get("priority", 3), "link": link if re.match(r"https?://", link) else "", **({"topic": m["topic"]} if len(self.rung_for[1]) > 1 and m.get("topic") != self.rung_for[1][0] else {})}

    def bell_view(self):
        """None without ntfy or when it is switched off, and then the page has no bell."""
        own = self.state["apps"].get("ntfy")
        if not own or own.get("off") or not self.care("bell")["on"]:
            return None
        kept = self.state.get("bell", {})
        gone, cleared = set(kept.get("gone", [])), kept.get("cleared", 0)
        list_ = [m for m in self.rung.values() if m["id"] not in gone and m["time"] > cleared]
        return {"list": list_[::-1], "seen": kept.get("seen", 0), "also": (own.get("channel") or {}).get("also", []), "days": DAYS}

    def op_bell(self, ask_):
        what, now = ask_.get("what"), int(time.time())
        with self.lock:
            kept = dict(self.state.get("bell", {}))
        newest = max([m["time"] for m in list(self.rung.values())], default=now)  # the clock of ntfy can be another one
        if what == "seen":  # up to the newest one the page has shown, so that one which came just now stays new
            upto = ask_.get("upto")
            if not isinstance(upto, int):
                raise No("Unknown request.")
            kept["seen"] = max(kept.get("seen", 0), min(upto, max(now, newest)))
        elif what == "clear":
            kept.update(cleared=max(newest, 0), seen=max(kept.get("seen", 0), newest), gone=[], before=kept.get("cleared", 0))
        elif what == "back":  # right after "clear"
            kept["cleared"] = kept.pop("before", 0)
        elif what == "gone":
            kept["gone"] = [*kept.get("gone", []), str(ask_.get("id"))[:64]][-MOST * 2:]
        elif what == "topics":
            return self.other_topics(ask_.get("topics"))
        else:
            raise No("Unknown request.")
        with self.lock:
            self.state["bell"] = kept
            self.save()
        self.changed()
        return {}

    def other_topics(self, names):
        """More topics for the list, for an ntfy that other things write to as well."""
        own, c = self.state["apps"].get("ntfy"), self.channel()
        if not c:
            raise No("Say first which topic you follow, in Settings under Messages.")
        if not isinstance(names, list) or len(names) > 10 or not all(isinstance(n, str) and TOPIC.fullmatch(n) for n in names):
            raise No("A topic can only have letters, numbers, dashes and underscores. Ten of them fit here.")
        names = [n for n in dict.fromkeys(names) if n != c["topic"]]
        for n in names:
            try:
                ask(f"{self.box().url('ntfy')}/{n}/json?poll=1&since=1s", headers={"Authorization": f"Bearer {c['token']}"} if c["token"] else {})
            except (Refused, connect.Snag) as e:
                if getattr(e, "status", 0) in (401, 403) and self.ntfy_store:
                    continue  # then it is read from the file of ntfy
                raise No(f"ntfy does not let OneClickarr read {n}: {connect.plain(e)[:160]}") from None
        with self.lock:
            own.setdefault("channel", {})["also"] = names
            self.save()
        self.due.pop("ntfy", None)
        self.poke.set()
        return {}

    # ---- Does every app really reach the phone? ----

    def op_tellers(self, ask_):
        """Lets every app that can send a test do so, and looks in ntfy whether it came: {app: True, or what went wrong}"""
        if not self.channel():
            raise No("ntfy is not set up yet.")
        box, out, began = self.box(), {}, int(time.time()) - 1
        names = [a for a in connect.TRIES if a in self.state["apps"] and self.health.get(a, {}).get("state") == "running" and self.state.get("links", {}).get(f"{a} ntfy", "ok") == "ok"]

        def one(a):
            try:
                connect.TRIES[a](box)
                out[a] = None
            except (Refused, connect.Snag, KeyError, ValueError, TypeError, StopIteration, OSError) as e:
                out[a] = connect.plain(e)[:200] or "It did not work."
        work = [threading.Thread(target=one, args=(a,), daemon=True) for a in names]
        for w in work:
            w.start()
        for w in work:
            w.join(40)
        for _ in range(8):
            self.hear(box)
            came = {m["app"] for m in self.rung.values() if m["time"] >= began}
            if all(a in came for a in names if out.get(a, "") is None):
                break
            time.sleep(1)
        self.changed()
        return {"said": {a: True if a in came else out.get(a, "It took too long.") or "It sent a test, but nothing arrived in ntfy." for a in names}}
