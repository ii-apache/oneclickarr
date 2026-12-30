"""Containers that OneClickarr did not make: an easy address for each, and word of a new version. Nothing about them changes for either."""
import contextlib
import logging
import re
import time

from . import engine
from .net import Refused, ask

log = logging.getLogger("helper")
DAY = 86400


def slug(text):
    """'My shop (new)' -> 'my-shop-new'"""
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40].strip("-")


def fixed(image):
    """Is this image one exact version, chosen on purpose? Then a newer one has another name, and there is nothing to look for."""
    name = image.split("@")[0].rsplit("/", 1)[-1]
    tag = name.split(":", 1)[1] if ":" in name else "latest"
    return "@" in image or image.startswith("sha256:") or bool(re.fullmatch(r"v?\d+\.\d+\.\d+.*|[0-9a-f]{7,40}|\d{4}[-.]\d{2}[-.]\d{2}.*", tag))


def same_answer(plain, named):
    """Does an app answer to a new name the way it does to its number? Some refuse every name they were not told."""
    if plain is None or named is None:
        return None
    if named.status in (400, 421):  # it refuses the name, and maybe this number too
        return False
    if named.status in (400, 403, 404, 421) and plain.status != named.status or named.status >= 500 > plain.status:
        return False
    return named.status == plain.status or named.status < 400


class Fresh:
    """The part of the helper for them. In state: "other", see outsiders.py."""

    named, news_turn = {}, 0  # {container id: (does a name work, when that was tried)}

    # ---- Easy addresses ----

    def name_works(self, o):
        """True, False, or None when it does not answer. Asked twice before a no, and again after some hours."""
        had, when = self.named.get(o["id"], (None, 0))
        if time.time() - when < (6 * 3600 if had is not None else 300):
            return had
        at, says = f"{'https' if o['web']['safe'] else 'http'}://{self.gateway()}:{o['web']['port']}/", None
        for _ in range(2):
            got = []
            for headers in ({}, {"Host": self.address_of(o)}):
                try:
                    got.append(ask(at, headers=headers, timeout=6, ok=False))
                except (Refused, OSError):
                    got.append(None)
            says = same_answer(*got)
            if says:
                break
            time.sleep(1)
        if says is None and had is not None:
            says = had  # it only restarts
        self.named[o["id"]] = (says, time.time())
        return says

    def address_of(self, o):
        return f"{slug(self.said_name(o)) or slug(o['name']) or 'container'}.{self.care('names')['ending']}"

    def said_name(self, o):
        """What the person calls it, or what it is known as"""
        return ((self.state.get("look") or {}).get("others") or {}).get(o["name"], {}).get("name") or o["title"]

    def other_names(self, taken):
        """{name: where it leads} for the other containers with a page"""
        out, unseen = {}, set(self.state.get("unseen", []))
        for o in sorted(self.others.values(), key=lambda o: o["name"]) if self.care("others")["names"] else []:
            if o["name"] in unseen or o.get("kind"):
                continue
            had = next((n for n, x in self.owners.items() if x["for"] == o["name"]), None)
            if o["state"] == "stopped" and had and had not in taken:
                out[had] = self.owners[had]["to"]  # it is only off, and its address waits for it
            elif o["web"] and o["state"] in ("running", "starting"):
                name = self.address_of(o)
                with contextlib.suppress(engine.EngineError, KeyError, StopIteration):
                    if name not in taken and name not in out and self.name_works(o):
                        out[name] = f"{'https' if o['web']['safe'] else 'http'}://{self.gateway()}:{o['web']['port']}"
                        self.owners[name] = {"for": o["name"], "to": out[name]}
        for gone in set(self.owners) - set(out):
            self.owners.pop(gone)
        return out

    @property
    def owners(self):
        """{name: {for: container, to: where it leads}}"""
        return self.state.setdefault("names_of", {})

    # ---- New versions ----

    def look_for_news(self):
        """One container each time, so nobody notices. Each is asked about once a day, and nothing is downloaded."""
        if not self.care("others")["news"] or self.state.get("look_only"):
            return
        found = self.state.setdefault("news", {})
        for gone in set(found) - set(self.others):
            found.pop(gone)
        for o in sorted(self.others.values(), key=lambda o: found.get(o["name"], {}).get("when", 0)):
            had = found.get(o["name"], {})
            if o["app"] == "tailscale":  # it is left alone, see hands_off
                found.pop(o["name"], None)
                continue
            if o["state"] == "stopped" or had.get("id") == o["id"] and time.time() - had.get("when", 0) < DAY:
                continue
            found[o["name"]] = {"id": o["id"], "when": int(time.time()), "new": self.has_news(o, had.get("new") if had.get("id") == o["id"] else None)}
            with self.lock:
                self.save()
            self.changed()
            return

    @staticmethod
    def has_news(o, before=None):
        """True, False, "fixed" (one exact version), "own" (built here) or None when the place it comes from does not say."""
        try:
            about = engine.inspect(o["id"])
            image = about["Config"]["Image"]
            if fixed(image):
                return "fixed"
            now = engine.call("GET", f"/images/{about['Image']}/json").get("RepoDigests") or []
            if not now:
                return "own"
            there = engine.call("GET", f"/distribution/{image}/json", timeout=30)["Descriptor"]["digest"]
            return there not in {d.split("@")[1] for d in now}
        except (engine.EngineError, KeyError, IndexError, TypeError, OSError) as e:
            log.info("No word about new versions of %s: %s", o["name"], str(e)[:200])
            return before

    def fresh_view(self, o):
        """What the page shows of both"""
        told = self.state.get("names", {}).get("told", {}) if self.care("names")["on"] else {}
        name = next((n for n, x in self.state.get("names_of", {}).items() if x["for"] == o["name"] and n in told), None)
        works = self.named.get(o["id"], (None, 0))[0]
        return {"address": name, "refuses": works is False, "news": None if o.get("keeps") else self.state.get("news", {}).get(o["name"], {}).get("new")}
