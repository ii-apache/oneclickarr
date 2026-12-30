"""Containers that run on this computer already come in by themselves: OneClickarr looks after them like the apps it installed.
Nothing about them changes for that. They are not moved, not started again and not made anew."""
import contextlib
import json
import logging
import os
import re
import shutil
import time

from . import engine
from .bring import LOGIN, can
from .drives import No
from .outsiders import only
from .storage import program

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
BEFORE = f"{HOME}/backups/before"
DAY = 86400


def best(twins, a):
    """Two of the same kind: the one that is called like the app, otherwise the first that was made. The other one stays among the other containers."""
    return min(twins, key=lambda o: (o["name"] != a, not re.search(rf"(^|[-_]){re.escape(a)}([-_]\d+)?$", o["name"]), len(o["name"]), o["name"]))


def settled(status):
    """Up for two minutes or longer, so not one that somebody only tries, or that starts again and again"""
    return not re.match(r"Up (?:Less than|(?:About )?an? minute|\d+ seconds?)", status) and status.startswith("Up ")


class Come:
    """The part of the helper that brings them in."""

    def needs_login(self, a):
        """It came in by itself and only opens with a login, which nobody has typed yet. That is no fault, so nothing is tried."""
        own = self.state["apps"].get(a) or {}
        return bool(own.get("there")) and a in LOGIN and not own.get("login")

    def shut_until(self, a):
        """Until when the app lets nobody from this server sign in, or None"""
        until = (self.state["apps"].get(a, {}).get("refused") or {}).get("until") or 0
        return until if until > time.time() else None

    def come_in(self):
        """Once a minute. Looks for containers that OneClickarr knows and does not look after yet."""
        if not self.care("others")["on"] or not self.state["settings"] or self.state.get("look_only") or self.busy_now():
            return
        self.open_ones()
        kinds = {}
        for o in self.others.values():
            own = self.others_own(o["name"])
            tried = own.get("tried", {})
            if can(o) and o["app"] not in self.state["apps"] and o["state"] == "running" and settled(o["status"]) and not own.get("left") and not (tried.get("id") == o["id"] and time.time() - tried["when"] < DAY):
                kinds.setdefault(o["app"], []).append(o)
        plan = {a: {"one": best(twins, a), "login": None} for a, twins in kinds.items()}
        if plan:
            names = [self.apps[a]["name"] for a in plan]
            self.queue(f"Getting to know {names[0]}" if len(plan) == 1 else f"Getting to know {len(plan)} apps you already have", lambda job: self.do_bring(job, plan, by_itself=True), list(plan), quiet=True)

    # ---- The settings of an app from before are kept before the first connection is written into them ----

    def keep_before(self, a):
        """A copy of its databases and settings files, while it runs. Returns where it is, or None when there is none to be had."""
        folders = self.config_folders(a)
        if not folders:
            return None
        at = f"{BEFORE}/{a}-{time.strftime('%Y%m%d-%H%M%S')}"
        os.makedirs(at, mode=0o700, exist_ok=True)
        flags, wanted = ["-v", f"{at}:/out"], {}
        for n, (source, _) in enumerate(folders):
            flags += only(source, f"/in/{n}")
            wanted[str(n)] = {"most": 1 << 60, "texts": True}
        worked, text = program(flags, "still", text=json.dumps(wanted), timeout=900)
        said = json.loads(text.splitlines()[-1]) if worked else {}
        if not said or any(s["bad"] or s["more"] for s in said.values()):
            shutil.rmtree(at, ignore_errors=True)
            raise No(f"The settings of {self.apps[a]['name']} could not be kept first, so nothing was written into it.")
        for old in sorted(d for d in os.listdir(BEFORE) if re.fullmatch(re.escape(a) + r"-\d{8}-\d{6}", d))[:-3]:
            shutil.rmtree(f"{BEFORE}/{old}", ignore_errors=True)
        return at

    def do_before(self, job, a, at):
        """The settings go back to what they were before OneClickarr connected it to something."""
        name, folders = self.apps[a]["name"], self.config_folders(a)
        self.step(job, f"Keeping the settings of {name} as they are now")
        now = self.keep_before(a)

        def fill(copy):
            flags = ["-v", f"{copy}:/copy:ro"]
            for n, (source, _) in enumerate(folders):
                flags += only(source, f"/in/{n}", write=True)
            worked, text = program(flags, "still", "back", text=json.dumps([str(n) for n in range(len(folders))]), timeout=900)
            if not worked:
                raise No(f"The old settings could not be written. {text[-160:]}")
        self.step(job, f"Putting back the settings of {name} from before")
        self.power_there(a, "stop")
        try:
            fill(at)
            self.power_there(a, "start")
            if not self.wait_for(a, 200):
                raise No(f"{name} does not start with these settings.")
        except (No, engine.EngineError):
            self.step(job, "Going back to how it was")
            engine.command(["stop", self.container(a)], timeout=120)
            with contextlib.suppress(No):
                fill(now)
            self.power_there(a, "start")
            raise
        with self.lock:
            self.state["apps"][a]["alone"] = True  # otherwise the same connection comes back a minute later
            self.save()

    def may_change(self, job, a, b):
        """Before OneClickarr writes into an app from before for the first time. False: leave it alone."""
        if not self.may_join(a, b):  # nobody said yes to it yet, see intact.py
            return False
        if self.links.get(f"{a} {b}") == "ok" or not self.theirs_in(a, b):
            return True
        a = self.theirs_in(a, b)
        own = self.state["apps"][a]
        if own.get("alone"):
            return False
        kept = job.setdefault("kept", {})
        if a not in kept:
            try:
                kept[a] = {"at": self.keep_before(a), "to": []}
            except (No, engine.EngineError) as e:
                log.warning("%s", e)
                own.setdefault("notes", []).append(str(e))
                kept[a] = None
        return kept[a] is not None

    def tell_kept(self, job):
        """In the history, with a button to undo it"""
        for a, k in job.pop("kept", {}).items():
            if k and k["to"]:
                self.note(f"Connected your {self.apps[a]['name']} to {' and '.join(self.apps[b]['name'] for b in k['to'])}", {"kind": "before", "app": a, "copy": k["at"]} if k["at"] else None)
            elif k and k["at"]:
                shutil.rmtree(k["at"], ignore_errors=True)
