"""Which folders the Files page shows for movies, shows, music and so on.

There can be several for one kind: the one OneClickarr uses for new things, the ones that apps from before have in their settings,
and the ones the person adds. All of them are opened as they are. Nothing in them is moved, and while OneClickarr only looks, they
are handed over for reading only.
"""
import contextlib
import glob
import hashlib
import logging
import os
import threading

from . import catalog, drives
from .drives import No

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
SORTS = ("movies", "tv", "anime", "music", "books", "comics", "audiobooks", "podcasts", "games", "downloads")
CLOSED = {"root", "adm", "disk", "docker", "kmem", "shadow", "sudo", "wheel", "lxd", "libvirt", "incus-admin", "systemd-journal", "tty", "mem"}  # groups that may do more than read some films


def mark(path):
    """A short name for a folder, written like the one of a drive: the file explorer opens it as @a1b2c3"""
    return hashlib.sha256(path.encode()).hexdigest()[:6]


def inside(a, b):
    return a == b or a.startswith(b.rstrip("/") + "/")


def tidy_list(found):
    """[(folder, names)] without any that lies in another one of the same kind"""
    return [(p, by) for p, by in found if not any(p != o and inside(p, o) for o, _ in found)]


def in_time(work, seconds=25):
    """Asks the disks in a thread of its own: a NAS that is off can keep one waiting for minutes. None when it takes too long."""
    out = []
    t = threading.Thread(target=lambda: out.append(work()), daemon=True)
    t.start()
    t.join(seconds)
    return out[0] if out else None


class Shelves:
    shelves, shelf_marks, shelf_groups, shelf_main = {}, "", [], {}  # what was found the last time

    def main_place(self, kind):
        s = self.state["settings"]
        return catalog.home_of(catalog.SPOTS.get(kind, kind), s["data"], s.get("places", {}))

    def shelf_paths(self):
        """{kind: {folder: names of the apps that have it, or [] for one of the person}}"""
        out = {}
        for kind, paths in self.state.get("shelves", {}).get("more", {}).items():
            for p in paths:
                out.setdefault(kind, {})[p] = []
        votes = {}
        with contextlib.suppress(Exception):  # an app's settings that can't be read only mean that its folder is not found
            votes = self.folder_votes()[0]
        for kind, places in votes.items():
            for path, names in places.items():
                out.setdefault(kind, {}).setdefault(path.rstrip("/") or "/", []).extend(sorted(names))
        for path, kind in self.outer.items():
            if kind in SORTS:
                out.setdefault(kind, {}).setdefault(path, [])
        return out

    def find_shelves(self):
        """Looks which of them are there. Returns what has to be mounted, and marks that change when a drive comes or goes."""
        s, out, marks, groups, main = self.state["settings"], {}, [], set(), {}
        left_out, uses = set(self.state.get("shelves", {}).get("less", [])), []

        def see(path):
            with contextlib.suppress(OSError):
                at = HOST + self.real(path)
                about, names = os.stat(at), [n for n in os.listdir(at) if not n.startswith((".", "lost+found", "@", "#"))]
                marks.append(f"{path}:{about.st_dev}")
                if about.st_gid >= 100 and about.st_gid not in self.closed_groups():
                    groups.add(about.st_gid)
                return len(names)
            return None
        for kind in SORTS:
            path = self.main_place(kind)
            if path.startswith("@"):
                main[kind] = -1  # on a drive that Docker connects: only the file explorer sees it
            else:
                main[kind] = see(path)
                if main[kind] and kind == "downloads":  # OneClickarr made the folders in it, so only what lies in those counts
                    main[kind] = sum(1 for _ in glob.iglob(f"{glob.escape(HOST + self.real(path))}/*/*/*"))
                if main[kind] is not None:
                    uses.append(path)
        if not s["data"].startswith("@"):
            see(s["data"])
        for kind, found in self.shelf_paths().items():
            for path, by in tidy_list(sorted(found.items())):
                if path in left_out or path.startswith("@") or any(inside(path, u) for u in uses):
                    continue
                with contextlib.suppress(No):
                    n = see(self.usable(path))
                    if n is not None:
                        out.setdefault(kind, []).append({"id": mark(path), "path": path, "by": list(dict.fromkeys(by)), "count": n})
        return out, "|".join(sorted(set(marks))), sorted(groups)[:16], main

    closed_ids = None

    def closed_groups(self):
        if self.closed_ids is None:
            self.closed_ids = set()
            with contextlib.suppress(OSError), open(f"{HOST}/etc/group", encoding="utf-8", errors="replace") as f:
                self.closed_ids = {int(x[2]) for x in (line.split(":") for line in f) if len(x) > 2 and x[0] in CLOSED and x[2].isdigit()}
        return self.closed_ids

    def look_at_shelves(self, start=True):
        """The file explorer starts again when there is another folder, or when a drive was connected after it."""
        if not self.state["settings"]:
            return
        found = in_time(self.find_shelves)
        if found is None:
            log.info("A drive does not answer, so the folders for the Files page stay as they were")
            return
        before = self.shelf_state()
        self.shelves, self.shelf_marks, self.shelf_groups, self.shelf_main = found
        if start and self.shelf_state() != before:
            self.start_files()

    def shelf_state(self):
        return self.shelf_marks, self.shelf_groups, sorted(self.shelf_ids())

    def shelf_ids(self):
        return {(x["id"], x["path"]) for found in self.shelves.values() for x in found}

    # ---- For the container of the file explorer, see storage.py ----

    def shelf_volumes(self, volumes, place):
        s, off = self.state["settings"], bool(self.state.get("look_only"))
        plain = lambda path, target: {"type": "bind", "source": path.replace("$", "$$"), "target": target, **({"read_only": True} if off else {})}  # noqa: E731
        fast = [(p, f"/data/downloads/{part}") for part, p in catalog.fast_places(self.state.get("fast")).items()]
        if off and not s["data"].startswith("@"):
            # Nothing may be made in the person's folders now, not even an empty one to connect another folder to. So the main folder is put together from what is there
            out = [{"type": "tmpfs", "target": "/data", "tmpfs": {"mode": 0o755, "size": 1 << 20}}]
            for kind in (*catalog.SPOTS, "downloads"):
                path, target = self.main_place(kind), f"/data/{catalog.SPOTS.get(kind, kind)}"
                if path.startswith("@"):
                    out.append(place(path, target))
                elif os.path.isdir(HOST + self.real(path)) if kind not in self.shelf_main else self.shelf_main[kind] is not None:
                    out.append(plain(path, target))
        else:
            out = [drives.bind(s["data"], "/data", volumes), *(place(p, f"/data/{catalog.SPOTS[kind]}") for kind, p in s.get("places", {}).items()), *(place(p, t) for p, t in fast)]
        return out + [plain(path, f"/drives/{i}") for i, path in sorted(self.shelf_ids())]

    # ---- For the page ----

    def shelves_view(self):
        return {"more": self.shelves, "main": self.shelf_main, "less": self.state.get("shelves", {}).get("less", [])}

    def op_shelf(self, ask_):
        """Shows another folder on the Files page, or leaves one out. The folder itself stays as it is."""
        kind, what = ask_.get("kind"), ask_.get("what")
        if kind not in SORTS or not self.state["settings"]:
            raise No("Unknown kind of folder.")
        path = self.usable(str(ask_.get("path") or ""))
        if path.startswith("@"):
            raise No("This drive is on the Files page already. Pick a folder of this computer.")
        with self.lock:
            mine = self.state.setdefault("shelves", {})
            more, less = mine.setdefault("more", {}).setdefault(kind, []), mine.setdefault("less", [])
            if what == "add":
                if not os.path.isdir(HOST + self.real(path)):
                    raise No(f"There is no folder {path}. Check the name, or whether the drive is connected.")
                if inside(path, self.main_place(kind)) or any(inside(path, x["path"]) for x in self.shelves.get(kind, [])):
                    raise No("The Files page shows this folder already.")
                if path in less:
                    less.remove(path)
                if path not in more:
                    more.append(path)
            elif what == "remove":
                if path in more:
                    more.remove(path)
                if path not in less:
                    less.append(path)
            else:
                raise No("Unknown request.")
            self.save()
        self.look_at_shelves()
        return {}
