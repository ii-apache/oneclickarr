"""The line of apps that wait to be installed: which one comes now, waiting for a while, and taking one out.
Only a download can be interrupted. What is on the disk of it already is not fetched again later."""
import logging

from . import engine
from .drives import No

log = logging.getLogger("helper")


class Again(Exception):
    """The rest of an installation goes back into the line."""


class Line:
    """The part of the helper for it. An installation is a job with "left": the apps that still have to come, in their order."""

    @staticmethod
    def title_of(apps, names, stack=""):
        return f"Installing {apps[names[0]]['name']}" if len(names) == 1 else f"Installing {stack}: {len(names)} apps" if stack else f"Installing {len(names)} apps"

    def queue_install(self, plan, stack="", first=False):
        """Puts apps in the line. first: in front of everything else that waits."""
        names = sorted(plan, key=lambda a: a != "vpn")  # the VPN first, so nothing starts without it
        i = self.queue(self.title_of(self.apps, names, stack), None, names, plan=plan, stack=stack)
        with self.lock:
            job = next(j for j in self.jobs if j["id"] == i)
            if first:
                self.jobs.remove(job)
                self.jobs.insert(next((n for n, j in enumerate(self.jobs) if j["state"] in ("running", "waiting") and "left" in j), len(self.jobs)), job)
            self.save_line()
        return i

    def save_line(self):
        """So that it goes on after a restart or a power cut"""
        line = [{"stack": j["stack"], "plan": {a: j["plan"][a] for a in j["left"]}, "had": [a for a in j["apps"] if a not in j["left"]], "plugins": [q["plugin"] for q in self.jobs if q.get("plugin") and q["state"] == "waiting" and q["apps"][0] in j["apps"]]} for j in self.jobs if "left" in j and j["state"] in ("waiting", "running")]
        if line != self.state.get("line", []):
            self.state["line"] = line
            self.save()

    def resume_line(self):
        line, self.state["line"] = self.state.get("line", []), []
        for x in line:
            cut = [a for a in [*x["had"], *x["plan"]] if a in self.state["apps"]]  # these were in the middle of it
            if cut:
                self.queue("Finishing what was interrupted", lambda job, cut=cut: self.finish_cut(job, cut), cut)
            plan = {a: own for a, own in x["plan"].items() if a in self.apps and a not in self.state["apps"]}
            if plan:
                self.queue_install(plan, x["stack"])
            self.queue_plugins([(a, p) for a, i in x.get("plugins", []) if (a in plan or a in cut) for p in self.apps[a]["plugins"]["list"] if p["id"] == i])

    def finish_cut(self, job, names):
        self.up(names)
        for a in names:
            self.step(job, f"Waiting for {self.apps[a]['name']} to answer")
            self.wait_for(a)
        self.do_connect(job, names)

    def next_job(self):
        """The job that comes now. Small things, such as a restart, do not wait behind a long line of installations."""
        waiting = [j for j in self.jobs if j["state"] == "waiting"]
        coming = {a for j in waiting if "left" in j for a in j["left"]}
        small = next((j for j in waiting if "left" not in j and not coming & set(j["apps"])), None)
        return small or (None if self.state.get("line_waits") or self.state.get("look_only") else next((j for j in waiting if "left" in j), None))

    def active(self):
        """Is anything going on? A line that waits because the person wants it does not count."""
        return any(j["state"] == "running" or j["state"] == "waiting" and not ("left" in j and self.state.get("line_waits")) for j in self.jobs)

    def in_line(self, a):
        return next((j for j in self.jobs if j["state"] in ("waiting", "running") and a in j.get("left", [])), None)

    def before(self, a, own):
        """Apps in the line that have to come before this one: the VPN of a download app, and what it does not work without"""
        first = ["vpn"] if a != "vpn" and self.apps[a].get("vpn") and own.get("vpn", True) else []
        for one_of in self.apps[a].get("needs", []):
            if not any(o in self.state["apps"] for o in one_of):
                first += [o for o in one_of if self.in_line(o)][:1]
        return [o for o in dict.fromkeys(first) if o not in self.state["apps"] and self.in_line(o)]

    def no_tunnel(self):
        """The VPN could not be installed. What was meant to go through it must not start without it."""
        for own in [own for j in self.jobs for x, own in (j.get("plan") or {}).items() if self.apps[x].get("vpn") and own.get("vpn", True)]:
            own["bare"] = True

    def ready_for(self, a, own):
        if own.pop("bare", False) and "vpn" not in self.state["apps"]:
            raise No("It was not installed, because it would have downloaded without the VPN. Install Gluetun first, then this app.")
        for one_of in self.apps[a].get("needs", []):
            if not any(o in self.state["apps"] for o in one_of):
                raise No(f"It needs {' or '.join(self.apps[o]['name'] for o in one_of)}, which is not installed.")

    def held_by(self, a):
        """An app in the line that can't do without this one"""
        line = [(o, j["plan"][o]) for j in self.jobs if j["state"] in ("waiting", "running") for o in j.get("left", []) if o != a]
        return next((o for o, own in line if a in self.before(o, own)), None)

    def take_out(self, a):
        """One app leaves the line. Returns how it would have been installed."""
        job = self.in_line(a)
        job["left"].remove(a)
        job["apps"].remove(a)
        own = job["plan"].pop(a)
        if job["apps"]:
            job["title"] = self.title_of(self.apps, job["apps"], job["stack"])
        if not job["left"] and job["state"] == "waiting":
            self.jobs.remove(job)
        return own

    def drop_plugins(self, a):
        """What was meant for an app that will not come"""
        for j in [j for j in self.jobs if j["state"] == "waiting" and j.get("plugin") and j["apps"] == [a] and a not in self.state["apps"]]:
            self.jobs.remove(j)

    def op_line(self, ask_):
        what = ask_.get("what")
        with self.lock:
            now = next((j for j in self.jobs if j["state"] == "running" and "left" in j), None)
            if what in ("hold", "go"):
                self.pause_line(what == "hold", now)
            elif what in ("now", "next", "out"):
                a = self.known(ask_.get("app"))
                if not self.in_line(a):
                    raise No(f"{self.apps[a]['name']} does not wait any more.")
                here = bool(now) and now.get("app") == a
                if what == "out":
                    self.leave_line(a, now, here)
                elif here:
                    self.pause_line(False, now)
                else:
                    self.move_up(a, now, what)
            elif what == "clear":
                for a in [a for j in self.jobs if j["state"] in ("waiting", "running") for a in j.get("left", []) if not (j is now and a == j.get("app"))]:
                    self.take_out(a)
                    self.drop_plugins(a)
            else:
                raise No("Unknown button.")
            if not any("left" in j and j["state"] in ("waiting", "running") for j in self.jobs):
                self.state["line_waits"] = False
            self.save_line()
            self.save()
            self.wake.notify_all()
        self.changed()
        return {}

    def pause_line(self, on, now):
        self.state["line_waits"] = on
        if now:
            now["stop"] = on

    def leave_line(self, a, now, here):
        name = self.apps[a]["name"]
        if here and now.get("phase") != "download":
            raise No(f"{name} is being set up already. Let that finish, then you can delete it.")
        if other := self.held_by(a):
            raise No(f"{self.apps[other]['name']} needs {name}. Take {self.apps[other]['name']} out first.")
        if here:
            now["skip"] = True
        self.take_out(a)
        self.drop_plugins(a)

    def move_up(self, a, now, what):
        """To the front, together with what has to come before it. An app that is being set up is finished first."""
        busy, group = now and now.get("app"), []

        def add(x):
            for o in self.before(x, self.in_line(x)["plan"][x]):
                add(o)
            if x not in group and x != busy:
                group.append(x)
        add(a)
        waits = busy in self.before(a, self.in_line(a)["plan"][a]) if busy else False
        plan = {x: self.take_out(x) for x in group}
        if now:
            download = now.get("phase") == "download" and busy in now["left"]
            spot = 1 if download and (what == "next" or waits) else 0
            now["left"][spot:spot] = group
            now["apps"] += group
            now["plan"].update(plan)
            now["title"] = self.title_of(self.apps, now["apps"], now["stack"])
            if what == "now" and download and not waits:
                now["skip"] = True
        else:
            self.queue_install(plan, first=True)
        if what == "now":
            self.pause_line(False, now)

    def coming(self, job):
        """The next app of an installation, or None when there is none or it is held"""
        with self.lock:
            job.pop("skip", None)
            if job.get("stop") or not job["left"]:
                job["app"], job["phase"] = None, "setup"
                return None
            job["app"], job["phase"] = job["left"][0], "download"
            return job["app"]

    def fetch_in_line(self, job, a):
        """Downloads an app of the line. False when the person wants something else first."""
        try:
            self.fetch(job, a, lambda: job.get("stop") or job.get("skip"))
        except engine.Stopped:
            pass
        with self.lock:
            if job.get("skip") or job.get("stop"):
                if job["steps"] and job["steps"][-1]["state"] == "now":
                    job["steps"].pop()
                return False
            job["phase"] = "setup"
        return True
