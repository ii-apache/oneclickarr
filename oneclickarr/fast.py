"""Downloads go to a fast drive first, and what is finished then goes to the large one.

Downloading and unpacking writes everything two or three times. An SSD does that quickly and without a sound, while a NAS or a hard
disk only gets each finished film once. No app has to know about it: they all keep seeing /data/downloads, only that this place is
on the other drive now. Sonarr, Radarr and Lidarr notice that the media are on another drive, copy instead of making a second name
for the same file, and clear the download away afterwards.

Somebody can have this already, with apps from before. Then it is only shown, and stays as it is.
"""
import contextlib
import logging
import os

from . import catalog, connect, drives, engine
from .drives import No

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
NETWORK = {"nfs", "nfs4", "cifs", "smb3", "fuse.sshfs", "fuse.rclone"}
ROOM = 50e9  # a large film in 4K, unpacked, next to its own pieces
KINDS = ("movies", "tv", "music", "books")
PARTS = {"sabnzbd": "usenet", "nzbget": "usenet", "qbittorrent": "torrents", "transmission": "torrents"}


def spins(device, seen=0):
    """Does this disk turn? Looks through RAID and encryption. None when Linux does not say."""
    at = os.path.realpath(f"{HOST}/sys/class/block/{os.path.basename(device)}")
    with contextlib.suppress(OSError):
        below = os.listdir(f"{at}/slaves")
        if below and seen < 5:
            said = [spins(b, seen + 1) for b in below]
            return True if True in said else None if None in said else False
    for place in (at, os.path.dirname(at)):  # a partition stands in the folder of its disk
        with contextlib.suppress(OSError), open(f"{place}/queue/rotational", encoding="ascii") as f:
            return f.read().strip() == "1"
    return None


def mounted(path, lines):
    """(device, top, kind) of the drive a folder is on"""
    best = ("", "/", "")
    for line in lines:
        device, top, kind = (x.replace("\\040", " ") for x in line.split()[:3])
        if (path == top or path.startswith(top.rstrip("/") + "/")) and len(top) >= len(best[1]):
            best = (device, top, kind)
    return best


def sort_of(path, lines=None):
    """"ssd", "disk" (it turns), "network", or "" when that is not known"""
    if lines is None:
        try:
            with open(f"{HOST}/proc/1/mounts", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            return ""
    device, _, kind = mounted(path, lines)
    if kind in NETWORK:
        return "network"
    if not device.startswith("/dev/"):
        return ""
    turns = spins(os.path.basename(os.path.realpath(HOST + device)) if os.path.islink(HOST + device) else device)
    return {True: "disk", False: "ssd"}.get(turns, "")


class Fast:
    loads = []  # download apps from before, and where they put things

    def sort_of_place(self, path):
        d = drives.split(path)[0]
        if d:
            one = self.state.get("drives", {}).get(d, {})
            return "network" if one.get("kind") in ("smb", "nfs") else ""
        return sort_of(self.real(path))

    def look_at_loads(self):
        """The apps from before: does one of them download to another drive than the one with the films?

        Either all of it is on the fast drive, or only what is not finished yet ("half"). Both count."""
        votes, _, _, loads = self.folder_votes()
        media = sorted({p for k in ("movies", "tv", "music") for p in votes.get(k, {})})

        def drive(path):
            with contextlib.suppress(OSError):
                return os.stat(HOST + self.real(path)).st_dev
            return None
        out = []
        for one in loads:
            for path, half in ((one["path"], False), (one.get("part"), True)):
                on, sort = drive(path) if path else None, self.sort_of_place(path) if path else ""
                to = [] if on is None else [p for p in ([one["path"]] if half else media) if drive(p) not in (None, on)]
                if to and sort != "network":
                    break
            else:
                path, sort, to, half = one["path"], self.sort_of_place(one["path"]), [], False
            out.append({**one, "path": path, "sort": sort, "to": to, "large": self.sort_of_place(to[0]) if to else "", "half": half, "done": one["path"]})
        self.loads, fast = out, self.state.get("fast")
        self.fast_sort = self.sort_of_place(fast["path"]) if fast else ""

    def fast_view(self):
        """before: this is how the person's own apps do it already"""
        fast = self.state.get("fast")
        if fast:
            fast = {"path": fast["path"], "torrents": bool(fast.get("torrents")), "sort": self.fast_sort}
        return {"on": fast, "before": [x for x in self.loads if x["to"] and x["sort"] != "network"]}

    fast_sort = ""

    def fast_drives(self):
        """The drives that could take the downloads, the best one first"""
        s = self.state["settings"]
        media = {self.disk_below(catalog.home_of(catalog.SPOTS[k], s["data"], s.get("places", {}))) for k in ("movies", "tv")}
        near = [os.path.dirname(x["path"]) for x in self.loads if x["to"]]  # next to what the apps from before use
        out = []
        for d in self.op_drives({})["drives"]:
            if d.get("network"):
                continue
            at, sort = d["path"], self.sort_of_place(d["path"])
            top = next((p for p in near if self.disk_below(p) == self.disk_below(at)), None) or ("/srv" if at == "/" else at)
            out.append({"name": d.get("name") or ("This computer's own drive" if at == "/" else at), "path": f"{top.rstrip('/')}/oneclickarr-downloads", "free": d["free"], "size": d["size"], "sort": sort, "same": self.disk_below(at) in media, "small": d["free"] < ROOM})
        return sorted(out, key=lambda d: (d["same"], d["small"], d["sort"] != "ssd", -d["free"]))

    def disk_below(self, path):
        d = drives.split(path)[0]
        if d:
            return d
        at = HOST + self.real(path)
        while not os.path.exists(at) and len(at) > len(HOST) + 1:
            at = os.path.dirname(at)
        with contextlib.suppress(OSError):
            return os.stat(at).st_dev
        return None

    def fast_apps(self):
        """The apps from OneClickarr that see the folder with the downloads"""
        return [a for a in self.state["apps"] if not self.brought(a) and any(v.split(":")[0] == "{data}" for part in self.apps[a]["services"].values() for v in part.get("volumes", []))]

    def op_fast(self, ask_):
        s, old = self.state["settings"], self.state.get("fast")
        if not s:
            raise No("Finish the first setup page first.")
        if ask_.get("what") == "look":
            return {"drives": self.fast_drives()}
        if ask_.get("what") == "off":
            if not old:
                return {}
            new = None
        elif ask_.get("what") == "on":
            path = self.usable(str(ask_.get("path") or ""))
            if (path + "/").startswith(s["data"] + "/") or (s["data"] + "/").startswith(path + "/") or any((path + "/").startswith(p + "/") or (p + "/").startswith(path + "/") for p in s.get("places", {}).values()):
                raise No("This folder belongs to your media. Pick one of its own, on the fast drive.")
            if any((path + "/").startswith(x["path"] + "/") or (x["path"] + "/").startswith(path + "/") for x in ({"path": p} for y in self.loads for p in (y["path"], y.get("part"), y.get("done")) if p)):
                raise No("An app from before downloads into this folder. Pick one of its own next to it.")
            if self.disk_below(path) == self.disk_below(s["data"]) and self.disk_below(path) in {self.disk_below(catalog.home_of(catalog.SPOTS[k], s["data"], s.get("places", {}))) for k in ("movies", "tv")}:
                raise No("Your media are on this drive too, so nothing would get faster. Pick another drive.")
            new = {"path": path, "torrents": ask_.get("torrents") is True}
        else:
            raise No("Unknown request.")
        if new == old:
            raise No("That is how it is now.")
        apps = self.fast_apps()
        return {"job": self.queue("Downloads go to the fast drive first" if new else "Downloads go to the main folder again", lambda job: self.do_fast(job, old, new, apps), apps)}

    def do_fast(self, job, old, new, apps):
        s = self.state["settings"]
        self.step(job, "Getting the folders ready")
        where = lambda fast, part: catalog.fast_places(fast).get(part) or f"{s['data']}/downloads/{part}"  # noqa: E731
        if new:
            if not drives.split(new["path"])[0]:
                self.make_place(new["path"], "downloads")
            for part, path in catalog.fast_places(new).items():
                self.make_place(path, "downloads")
                for kind in ("incomplete", *KINDS):
                    self.make_place(f"{path}/{kind}", "downloads")
            note = self.check_place(new["path"], "downloads", *self.owner())
            if note:
                raise No(note)
        moves = [(where(old, part), where(new, part)) for part in ("usenet", "torrents") if where(old, part) != where(new, part)]
        self.step(job, "Stopping the apps that use the downloads for a moment")
        cids = [c["Id"] for (a, _), c in engine.mine().items() if a in apps and c["State"] == "running"]
        if cids:
            engine.command(["stop", *cids], timeout=300)
        try:
            self.step(job, "Taking along what is there now")
            for a, b in moves:
                self.carry_downloads(job, a, b, "copy")
            with self.lock:
                self.state["fast"] = new
                if not new:
                    self.state.pop("fast")
                self.save()
            self.fast_sort = self.sort_of_place(new["path"]) if new else ""
        finally:
            self.step(job, "Starting your apps again")
            self.show_files()
            self.do_refresh(job)
        self.step(job, "Clearing the old place, now that everything has arrived")
        left = sum(self.carry_downloads(job, a, b, "clear") for a, b in moves)
        if left:
            raise No(f"Your downloads use the new place now. {left} files could not be moved and are still in the old one.")

    def carry_downloads(self, job, old, new, how):
        def heard(line):
            if line.isdigit():
                job["steps"][-1]["percent"] = int(line)
        worked, last = engine.follow(["run", "--rm", "--network", "none", *self.mount(old, at="/from"), *self.mount(new), "--entrypoint", "python3", IMAGE, "-m", "oneclickarr.folders", "0", "0", "carry", how], heard)
        if not worked:
            raise No(f"{last.split(': the folder')[0][:300]}. Nothing was lost: everything is still in its old place.")
        return int(last.split()[-1])

    def share_downloads(self, a, tool, path):
        """An app from OneClickarr gets the folder of a download app from before, at the place where that one has it. Then a finished
        download can be taken over, also when it is on a fast drive of its own. Says whether something changed."""
        at = connect.outside(self.folders_in(tool), path)
        own = self.state["apps"][a]
        if not at or path in ("/", "/data", "/config") or path.startswith(("/data/media", "/data/downloads", "/config/", "/etc", "/usr", "/app")) or not os.path.isdir(HOST + self.real(at)):
            return False
        with contextlib.suppress(No):
            line = f"{self.usable(at)}:{path}"
            if line in own.get("mounts", []):
                return False
            with self.lock:
                own["mounts"] = [m for m in own.get("mounts", []) if m.split(":")[1] != path] + [line]
                self.save()
            self._mounts.pop(a, None)
            return True
        return False
