"""An update never costs a photo.

Immich keeps the photos in a folder and the list of them in a database. Both have to stay together, and the folder has to be the same one after
every update. So OneClickarr looks at both before it touches Immich, looks again afterwards, and goes back when anything is missing. An Immich
that was here before is never updated from here at all: its database can't be saved first.
"""
import contextlib
import http.client
import logging
import os
import re
import time
import urllib.parse

from . import catalog, connect, drives, engine
from .drives import No
from .net import Refused

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
PARTS = ("upload", "library", "thumbs", "encoded-video", "profile", "backups")  # Immich puts a file .immich into each, to know its own folder again
LOOK = "import os, sys; print('yes' if any(os.path.exists(f'/x/{p}/.immich') for p in sys.argv[1:]) else 'no')"
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
WAITS = ("The folder with your photos ", "The drive with your photos ")


class Missing(No):
    """Photos that were there before are not there now."""


def readable(box, i):
    """Does Immich hand out the original of a photo? Only its first bytes are read."""
    at = urllib.parse.urlsplit(box.url("immich"))
    link = http.client.HTTPConnection(at.hostname, at.port, timeout=30)
    try:
        link.request("GET", f"/api/assets/{i}/original", headers={"x-api-key": connect.key_of("immich", box), "Range": "bytes=0-99", "Accept": "*/*"})
        got = link.getresponse()
        return got.status in (200, 206) and bool(got.read(50))
    except (OSError, http.client.HTTPException):
        return False
    finally:
        link.close()


def seen(box):
    """{"count": photos and videos, "some": a few that open}"""
    signed = {"x-api-key": connect.key_of("immich", box)}
    whole = connect.immich(box, "server/statistics", signed=signed)
    some = connect.immich(box, "search/random", "POST", {"size": 12}, signed)
    return {"count": whole["photos"] + whole["videos"], "some": [x["id"] for x in some if readable(box, x["id"])]}


class Photos:
    def photos_place(self):
        s = self.state["settings"]
        return catalog.home_of("photos", s["data"], s.get("places", {}))

    def photos_away(self):
        """Why Immich must not start now, or None. Only for one that was running already: a new one makes its folder itself."""
        own = self.state["apps"].get("immich")
        if not own or own.get("there") or not own.get("welcomed"):
            return None
        place = self.photos_place()
        d = drives.split(place)[0]
        if d:
            return None if self.is_there(d) else f"The drive with your photos ({self.spoken(place)}) is not connected. Immich waits for it, so that it never starts with an empty folder. Connect the drive, and it starts by itself."
        with contextlib.suppress(No, OSError):
            if any(os.path.exists(f"{HOST}{self.real(place)}/{p}/.immich") for p in PARTS):
                return None
        # a second look the way Immich itself sees it: on Windows and a Mac the folder is not found from here
        worked, text = engine.command(["run", "--rm", "--network", "none", "--mount", f"type=bind,src={place},dst=/x,readonly", "--user", "0:0", "--entrypoint", "python3", IMAGE, "-c", LOOK, *PARTS], timeout=60)
        if worked and text.strip().endswith("yes") or not worked and not re.search(r"does not exist|no such file", text, re.I):
            return None
        return f"The folder with your photos ({place}) is empty or not there. Immich waits, so that it never starts with an empty folder and nothing gets lost. Connect the drive or put the folder back, and it starts by itself."

    def photos_wait(self):
        """Once a minute: starts Immich when its photos are back."""
        own = self.state["apps"].get("immich") or {}
        if any(s.startswith(WAITS) for s in own.get("snags", [])) and not self.active() and not self.photos_away():
            with self.lock:
                own["snags"] = [s for s in own["snags"] if not s.startswith(WAITS)]
                self.save()
            if not own.get("off"):
                self.queue("Starting Immich, its photos are back", lambda job: self.do_power(job, "immich", "start"), ["immich"])

    def photos_before(self, job):
        """Looks at the photos before an update. Says no when their folder is not the way it has to be."""
        self.step(job, "Counting your photos")
        why = self.photos_away()
        if why:
            raise No(why)
        try:
            got = seen(self.box())
        except (Refused, connect.Snag, KeyError, TypeError, ValueError) as e:
            log.info("The photos could not be counted before the update: %s", connect.plain(e)[:200])
            return None
        n = got["count"]
        job["steps"][-1]["text"] = f"Counted your photos and videos: {n:,}"
        if n and not got["some"]:
            raise No("Immich can't open your photos right now, although it lists them. So it is not updated. Is the drive with the photos connected?")
        return got

    def photos_after(self, job, before):
        """The same look at the new version. Raises Missing when anything is not there."""
        self.step(job, "Checking that all your photos are there")
        end, why = time.time() + 90, "It does not say how many there are."
        while time.time() < end:
            try:
                now = connect.immich(self.box(), "server/statistics", signed={"x-api-key": connect.key_of("immich", self.box())})
                count = now["photos"] + now["videos"]
                lost = [i for i in before["some"] if not readable(self.box(), i)]
                if count >= before["count"] and not lost:
                    job["steps"][-1]["text"] = f"All your photos and videos are there: {count:,}"
                    return
                why = f"It shows {count:,} photos and videos, and before there were {before['count']:,}." if count < before["count"] else "It can't open some of your photos."
            except (Refused, connect.Snag, KeyError, TypeError, ValueError) as e:
                log.info("The photos could not be counted yet: %s", connect.plain(e)[:200])
            time.sleep(3)
        raise Missing(why)

    def photos_since(self, copy, had):
        """Are there photos that came after this copy of the settings? An older database would not know them."""
        with contextlib.suppress(Refused, connect.Snag, KeyError, TypeError, ValueError, engine.EngineError):
            now = connect.immich(self.box(), "server/statistics", signed={"x-api-key": connect.key_of("immich", self.box())})
            if had is not None:
                return now["photos"] + now["videos"] != had
        place, when = self.photos_place(), os.path.getmtime(copy)
        if drives.split(place)[0]:
            return False
        end = time.time() + 60
        for part in ("upload", "library"):
            for top, _, files in os.walk(f"{HOST}{self.real(place)}/{part}"):
                if time.time() > end:
                    return False
                for f in files:
                    with contextlib.suppress(OSError):
                        if f != ".immich" and os.stat(os.path.join(top, f)).st_ctime > when:
                            return True
        return False
