"""The buttons in the boxes of the monitoring apps, and what OneClickarr says for the ones that can't write to ntfy themselves.

AdGuard Home, Portainer and Jellystat have no messages of their own. OneClickarr reads them anyway, so it tells instead.
"""
import re
import secrets
import time

from . import connect, extras, guard, others, smarthome, tdarr, vpn, widgets
from .drives import No
from .feeds import RENEWED
from .net import Refused, ask

FILE = ("private_key", "public_key", "preshared_key", "addresses", "endpoint_host", "endpoint_port", "endpoint_ip")
PAUSES = {"10": 10, "60": 60, "0": 0}  # minutes ad blocking can rest. 0: until somebody switches it on


def act_adguard(desk, box, act, ask_):
    if act == "on":
        connect.adguard(box, "protection", {"enabled": True})
    elif act == "pause" and str(ask_.get("key")) in PAUSES:
        minutes = PAUSES[str(ask_["key"])]
        connect.adguard(box, "protection", {"enabled": False, **({"duration": minutes * 60000} if minutes else {})})
    else:
        raise No("Unknown button.")


def act_kuma(desk, box, act, ask_):
    if act in ("pause", "resume", "remove") and isinstance(ask_.get("key"), int):
        connect.uptime_kuma(box, act, id=ask_["key"])
    elif act == "add":
        name, url = str(ask_.get("name") or "").strip()[:60], str(ask_.get("url") or "").strip()
        if url and "://" not in url:
            url = "http://" + url
        if not re.fullmatch(r"https?://[^\s/?#]+\.?[^\s]*", url) or len(url) > 500:
            raise No("Type the address of a page, such as https://example.com")
        connect.uptime_kuma(box, act, url=url, name=name or re.sub(r"^https?://|/.*$", "", url))
    else:
        raise No("Unknown button.")


def act_scrutiny(desk, box, act, ask_):
    if act != "look":
        raise No("Unknown button.")

    def work(job):
        if not desk.brought("scrutiny"):  # a drive that was plugged in since then has to be handed to it
            desk.step(job, "Looking for new drives")
            desk.write_compose()
            desk.up(["scrutiny"])
            desk.wait_for("scrutiny")
        desk.step(job, "Scrutiny reads every drive")
        worked, text = box.run("scrutiny", [], ["/opt/scrutiny/bin/scrutiny-collector-metrics", "run"], {}, timeout=600)
        if not worked:
            raise No(f"Scrutiny said: {text[-300:]}")
        desk.again_soon("scrutiny")
    return desk.queue("Checking your drives", work, ["scrutiny"], quiet=True)


def act_watchtower(desk, box, act, ask_):
    """Watchtower has no button for it, but it can do one round next to the one of the night. That one writes to nobody's log, so its result is kept here."""
    if act != "look":
        raise No("Unknown button.")

    def work(job):
        desk.step(job, "Watchtower looks for new versions, and renews what it finds")
        worked, text = box.run("watchtower", [], ["/watchtower", "--run-once"], {}, timeout=1800)
        lines = [re.sub(r"^time=(\S+)", r"\1", line)[:400] for line in text.splitlines() if RENEWED.search(line)]
        if not any("Update session completed" in line for line in lines):
            raise No(f"Watchtower did not finish: {text[-300:]}")
        with desk.lock:
            own = desk.state["apps"]["watchtower"]
            own["looked"] = "\n".join([*(own.get("looked") or "").splitlines(), *lines][-60:])
            desk.save()
        desk.again_soon("watchtower")
    return desk.queue("Looking for updates", work, ["watchtower"], quiet=True)


def act_diun(desk, box, act, ask_):
    if act != "look":
        raise No("Unknown button.")

    def work(job):
        desk.step(job, "Diun starts again and then looks for new versions")
        box.again("diun")  # that is its way to look right now
        desk.again_soon("diun")
    return desk.queue("Looking for new versions", work, ["diun"], quiet=True)


ACTS = {"watchtower": act_watchtower, "adguard": act_adguard, "uptime-kuma": act_kuma, "scrutiny": act_scrutiny, "diun": act_diun, **widgets.ACTS, **extras.ACTS, "tdarr": tdarr.act, "crowdsec": guard.act, "homeassistant": smarthome.act}


class Monitor:
    def begin_monitor(self):
        self.off_since = None  # since when AdGuard Home lets everything through

    def op_monitor(self, ask_):
        a = ask_.get("app")
        if a not in ACTS or a not in self.state["apps"] or not self.talks(a):
            raise No("This app does not answer right now.")
        try:
            job = ACTS[a](self, self.box(), ask_.get("act"), ask_)
        except (Refused, connect.Snag) as e:
            raise No(f"{self.apps[a]['name']} said: {connect.plain(e)[:240]}") from None
        self.again_soon(a)
        return {"job": job} if job else {}

    def again_soon(self, a):
        """Something changed in this app, so what it said before is old."""
        connect.kept.clear()
        self.due.pop(a, None)
        self.poke.set()

    # ---- More than one VPN server, to change between with one press ----

    def places(self):
        """The list, with the first one in it that was there from the start."""
        own = self.state["apps"].get("vpn")
        if not own or own.get("there"):
            raise No("Gluetun from OneClickarr is not installed.")
        if not own.get("places"):
            own["places"], own["place"] = [{"id": "first", "name": "First server", "values": {k: v for k, v in own.get("secrets", {}).items() if k in FILE}}], "first"
        return own

    def add_place(self, name, file):
        name = re.sub(r"[^\w ,.()&-]", "", str(name or "")).strip().removesuffix(".conf")[:40]
        try:
            values = vpn.read(str(file or "")[:20000])
        except vpn.BadFile as e:
            raise No(str(e)) from e
        with self.lock:
            own = self.places()
            if len(own["places"]) >= 30:
                raise No("Thirty servers are enough. Remove one first.")
            if any(p["values"].get("private_key") == values["private_key"] and p["values"].get("endpoint_ip") == values["endpoint_ip"] for p in own["places"]):
                raise No("This server is in the list already.")
            new = {"id": secrets.token_hex(4), "name": name or f"Server {len(own['places']) + 1}", "values": values}
            own["places"].append(new)
            self.save()
        return self.use_place(new["id"]) if self.health.get("vpn", {}).get("state") == "problem" else None  # nothing goes through the old one anyway

    def place_is(self, key, where):
        """Remembers where a server is, as soon as it was used once."""
        p = next((p for p in self.state["apps"]["vpn"].get("places", []) if p["id"] == key), None)
        if p and p.get("where") != where:
            with self.lock:
                p["where"] = where
                self.save()

    def drop_place(self, key):
        with self.lock:
            own = self.places()
            if key == own["place"]:
                raise No("Your downloads use this one just now. Change to another one first.")
            own["places"] = [p for p in own["places"] if p["id"] != key]
            self.save()

    def use_place(self, key):
        own = self.places()
        new = next((p for p in own["places"] if p["id"] == key), None)
        if not new:
            raise No("This server is not in the list any more.")

        def work(job):
            before = self.health.get("vpn", {}).get("state") != "problem" and next((p for p in own["places"] if p["id"] == own["place"]), None)
            self.go_through(job, own, new)
            if not self.wait_for("vpn", 90):
                if before:
                    self.step(job, f"{new['name']} does not connect, so it goes back to {before['name']}")
                    self.go_through(job, own, before)
                    self.wait_for("vpn", 90)
                raise No(f"{new['name']} did not connect. Download its file again from your VPN's website, because the old one may have ended.")
            self.again_soon("vpn")
        return self.queue(f"Changing the VPN server to {new['name']}", work, ["vpn"])

    def go_through(self, job, own, place):
        self.step(job, f"Connecting to {place['name']}. Downloads wait until it is ready")
        with self.lock:
            own["secrets"].update(place["values"])
            own["place"] = place["id"]
            self.save()
        self.vpn_ip = None
        self.health["vpn"] = {"state": "starting"}
        self.write_compose()
        self.up(["vpn", *(a for a in self.state["apps"] if a != "vpn" and self.behind_vpn(a) and not self.state["apps"][a].get("off"))])

    def speak_for(self):
        """Trouble that AdGuard Home and Portainer know about, see trouble() in care.py."""
        out, now = extras.slow_internet(self), time.time()
        if self.health.get("adguard", {}).get("state") == "running":
            wrong = None
            try:
                got = connect.adguard(self.box(), "status").json()
                if got["protection_enabled"] or got.get("protection_disabled_duration"):
                    self.off_since, wrong = None, False
                else:
                    self.off_since = self.off_since or now
                    wrong = True if now - self.off_since > 3600 else None
            except (Refused, connect.Snag, KeyError, ValueError, TypeError):
                pass
            out[("spoken", "adguard")] = (wrong, "blocking", "Ads are not blocked any more", "Blocking in AdGuard Home has been off for more than an hour. Switch it on again in its box on the Status page.", "Ads are blocked again")
        if self.health.get("proxy", {}).get("state") == "running":
            try:
                for c in connect.rarely("certificates", lambda: widgets.certificates(self.box()), 300, empty=False) or []:
                    out[("lock", c["id"])] = (c["end"] - now < 10 * 86400, "certs", f"The certificate {c['name']} runs out", "It should have been renewed by now. Press Renew now in the widget of Nginx Proxy Manager on the Status page." if c["itself"] else "You put this one there yourself, so replace it in Nginx Proxy Manager.", f"The certificate {c['name']} is new again")
            except (Refused, connect.Snag, KeyError, ValueError, TypeError):
                pass
        out.update(self.others_fail())
        return out

    def others_fail(self):
        """Containers from before that stopped working. Only one that was seen well for a while counts: some report "unhealthy" all their life and work,
        and one that somebody stopped, or a job that ran once, has not failed."""
        out, well = {}, set(self.state.get("well", []))
        fine = {o["name"] for o in self.others.values() if o["state"] == "running" and others.long_up(o["status"])}
        with self.lock:
            now = sorted((well | fine) & set(self.others))
            if now != self.state.get("well", []):
                self.state["well"] = now
                self.save()
        for o in self.others.values():
            if o["name"] in self.state.get("unseen", []) or o["name"] not in well:
                continue
            wrong = {"problem": True, "running": False, "stopped": others.crashed(o["status"])}.get(o["state"])
            out[("other", o["name"])] = (wrong, "others", f"{o['title']} does not work", f"The container {o['name']} is not from OneClickarr. It keeps failing, and its log may say why.", f"{o['title']} works again")
        return out

    def watched_most(self):
        """What Jellystat counted in the last week, as lines for a message."""
        if self.health.get("jellystat", {}).get("state") != "running":
            return []
        out, box = [], self.box()
        try:
            signed = {"Authorization": f"Bearer {connect.jellystat_pass(box)}"}
            for kind, word in (("Movie", "Movies"), ("Series", "Shows")):
                top = ask(f"{box.url('jellystat')}/stats/getMostViewedByType", "POST", {"days": 7, "type": kind}, headers=signed).json() or []
                if top:
                    out.append(f"{word}: " + ", ".join(f"{t['Name']} ({t['Plays']})" for t in sorted(top, key=lambda t: -int(t["Plays"]))[:3]))
        except (Refused, connect.Snag, KeyError, ValueError, TypeError):
            return []
        return out
