"""On a server that is looked after already, OneClickarr keeps quiet about what its owner knows: a container that they stopped by hand, one that
reports "unhealthy" all its life and works, and what their own Uptime Kuma or Scrutiny tells them already. Everything here only reads.

It is only about messages. The Status page always shows how things are."""
import contextlib
import os
import re
import sqlite3
import urllib.parse

from . import engine, others
from .net import Refused

HOST = os.environ.get("HOST_ROOT", "/host")
SELF = {"localhost", "127.0.0.1", "host.docker.internal"}
# The watches that are on and that tell somebody, with what each one saw last
WATCHES = """select m.url, m.hostname, m.port, m.docker_container, m.interval, h.status, strftime('%s', 'now') - strftime('%s', h.time) from monitor m
    join heartbeat h on h.id = (select max(id) from heartbeat where monitor_id = m.id)
    where m.active and exists (select 1 from monitor_notification l join notification n on n.id = l.notification_id and n.active where l.monitor_id = m.id)"""


def watches(row, names, ports, here):
    """Whether this watch in Uptime Kuma is about the container with these names and ports. here: the addresses of this computer"""
    url, host, port, container = row[:4]
    if container:
        return container.lower() in names
    with contextlib.suppress(ValueError):
        at = urllib.parse.urlsplit(url or "")
        if at.scheme in ("http", "https") and at.hostname:
            host, port = at.hostname, at.port or {"http": 80, "https": 443}[at.scheme]
    host = (host or "").lower()
    return host in names or host in here and port in ports


def scrutiny_tells(text):
    """Whether a scrutiny.yaml has an address that it writes to: "urls:" under "notify:", without a # in front"""
    lines = [r for r in text.splitlines() if r.strip() and not r.lstrip().startswith("#")]
    start = next((i for i, r in enumerate(lines) if re.match(r"notify:\s*$", r)), None)
    if start is None:
        return False
    part = []
    for r in lines[start + 1:]:
        if not r[0].isspace():
            break
        part.append(r.strip())
    return any(re.match(r"-\s*\S", r) for r in part) or any(re.match(r"urls:\s*\[\s*\S*?[^\s\]]", r) for r in part)


class Calm:
    """The part of the helper behind it."""

    def one_from_before(self, a, state):
        """Whether an app from before has a problem that its owner doesn't know: True, False, or None when nothing should be said."""
        own = self.state["apps"][a]
        if state == "running":
            if not own.get("well"):
                with self.lock:
                    own["well"] = True
                    self.save()
            return False
        if not own.get("well") or state in (None, "starting"):
            return None
        if state == "stopped":  # by hand, or by a program of theirs. Only one that ended with an error by itself is a problem
            c = engine.mine(engine.recent()).get((a, a))
            return True if c and others.crashed(c.get("Status", "")) else None
        return True

    def told_already(self, key, down):
        """Whether something of theirs sends this message already."""
        with contextlib.suppress(OSError, sqlite3.Error, engine.EngineError, Refused, KeyError, TypeError):
            if key[0] in ("app", "other"):
                return self.their_kuma_tells(key, down)
            if key[0] == "smart":
                return self.their_scrutiny_tells()
        return False

    def their_kuma_tells(self, key, down):
        if not self.brought("uptime-kuma") or not self.care("alerts")["kuma"] or self.health.get("uptime-kuma", {}).get("state") != "running" or key == ("app", "uptime-kuma"):
            return False
        found = engine.recent()
        c = engine.mine(found).get((key[1], key[1])) if key[0] == "app" else next((c for c in found if f"/{key[1]}" in (c.get("Names") or [])), None)
        names = {n.lower() for n in self.names_of(key[1])} if key[0] == "app" else set()
        ports = set()
        if c:
            names |= {n.lstrip("/").lower() for n in c.get("Names") or []}
            bound = engine.inspect(c["Id"])["HostConfig"].get("PortBindings") or {}  # also there while it is stopped
            ports = {int(p["HostPort"]) for each in bound.values() for p in each or [] if str(p.get("HostPort", "")).isdigit()}
        here = SELF | self.all_addresses()
        file = self.box().file("uptime-kuma", "kuma.db")
        with contextlib.closing(sqlite3.connect(f"file:{urllib.parse.quote(file)}?mode=ro", uri=True, timeout=3)) as db:
            # 0: down, 1: up, 2: down, and it tries again before it says so
            return any(r[5] in ((0, 2) if down else (1,)) and r[6] < max(300, 3 * (r[4] or 60)) and watches(r, names, ports, here) for r in db.execute(WATCHES))

    def their_scrutiny_tells(self):
        if not self.brought("scrutiny"):
            return False
        about = engine.inspect(self.state["apps"]["scrutiny"]["there"]["name"])
        if any(re.match(r"SCRUTINY_NOTIFY_URLS=\S", e) for e in about["Config"].get("Env") or []):
            return True
        for m in about["Mounts"]:
            top = HOST + self.real(m["Source"]) if str(m.get("Source", "")).startswith("/") else ""
            for f in ([top] if top.endswith((".yaml", ".yml")) else [f"{top}/scrutiny.yaml", f"{top}/config/scrutiny.yaml"]) if top else ():
                if os.path.isfile(f) and os.path.getsize(f) < 1 << 20:
                    with open(f, encoding="utf-8", errors="replace") as said:
                        if scrutiny_tells(said.read()):
                            return True
        return False
