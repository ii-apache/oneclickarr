"""What takes up space: the largest titles, what nobody watched for a year, and files that are there twice.

As a program (python3 -m oneclickarr.space) it runs in a container that sees the folders read-only and nothing else,
so looking can never delete anything. Class Space is the part of the helper that starts it and asks the players.
"""
import contextlib
import datetime
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time

from . import anime, catalog, connect, drives, engine
from .net import Refused, ask

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
YEAR, SMALL, PLACES = 365 * 86400, 50 << 20, 16
SKIP = {".oneclickarr-trash", "@eaDir", "#recycle", "lost+found", ".Trash-1000"}
KINDS = {"movies": "movies", "tvshows": "tv", "music": "music", "books": "books", "movie": "movies", "show": "tv", "artist": "music"}
PLAYERS = ("jellyfin", "emby", "plex")


# ---- The program ----

def sample(path, size):
    """A fingerprint of a file from 16 places in it. Two files of the same size that agree in all of them are the same."""
    out = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        for n in range(PLACES):
            f.seek(int((size - (1 << 18)) * n / (PLACES - 1)))
            out.update(f.read(1 << 18))
    return out.hexdigest()


def survey(top):
    """top holds one folder per kind of thing. Every file counts once, also when it has several names (hard links)."""
    titles, seen, sizes, kinds = {}, {}, {}, {}
    for kind in sorted(os.listdir(top), key=lambda k: k.startswith("downloads")):  # a file in both counts as media
        root = os.path.join(top, kind)
        for at, folders, names in os.walk(root):
            folders[:] = [f for f in folders if f not in SKIP]
            for name in names:
                path = os.path.join(at, name)
                try:
                    about = os.lstat(path)
                except OSError:
                    continue
                if not os.path.isfile(path) or os.path.islink(path):
                    continue
                key = about.st_dev, about.st_ino
                if key in seen:
                    continue
                seen[key] = path
                kinds[kind] = kinds.get(kind, 0) + about.st_size
                title = os.path.relpath(path, root).split("/")[0]
                one = titles.setdefault((kind, title), [0, 0])
                one[0] += about.st_size
                one[1] = max(one[1], int(about.st_mtime))
                if about.st_size >= SMALL:
                    sizes.setdefault(about.st_size, []).append(path)
    copies = []
    for size, paths in sizes.items():
        same = {}
        for path in paths if len(paths) > 1 else []:
            with contextlib.suppress(OSError):
                same.setdefault(sample(path, size), []).append(os.path.relpath(path, top))
        copies += [{"size": size, "paths": sorted(p)} for p in same.values() if len(p) > 1]
    big = sorted(titles.items(), key=lambda i: -i[1][0])
    return {"titles": [{"kind": k, "name": n, "size": s, "changed": c} for (k, n), (s, c) in big[:3000]], "count": len(titles), "kinds": kinds, "copies": sorted(copies, key=lambda c: -c["size"] * (len(c["paths"]) - 1))[:200]}


# ---- Who watched what ----

def stamp(text):
    try:
        return datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", str(text)).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def watched_there(app, box):
    """What Jellyfin or Emby knows: ({path inside: [added, last watched, watched but nobody knows when]}, since when it knows)."""
    call = connect.jelly if app == "jellyfin" else connect.emby
    out, oldest = {}, None
    for user in call(box, "/Users"):
        start = 0
        while True:
            got = call(box, f"/Users/{user['Id']}/Items?Recursive=true&IncludeItemTypes=Movie,Episode&Fields=Path,DateCreated&EnableImages=false&StartIndex={start}&Limit=2000")
            for item in got["Items"]:
                if not item.get("Path"):
                    continue
                one = out.setdefault(item["Path"], [stamp(item.get("DateCreated")), None, False])
                data = item.get("UserData") or {}
                last = stamp(data.get("LastPlayedDate")) if data.get("LastPlayedDate") else None
                if last:
                    one[1] = max(one[1] or 0, last)
                    oldest = min(oldest or last, last)
                elif data.get("Played") or data.get("PlayCount") or data.get("PlaybackPositionTicks"):
                    one[2] = True
            start += 2000
            if start >= got["TotalRecordCount"]:
                break
    return out, oldest


def watched_plex(box):
    token = connect.key_of("plex", box)
    get = lambda path: json.loads(ask(f"{box.url('plex')}{path}", headers={"X-Plex-Token": token, "Accept": "application/json"}, timeout=60).body)["MediaContainer"]  # noqa: E731
    out, by_key = {}, {}
    for part in get("/library/sections").get("Directory", []):
        if part["type"] not in ("movie", "show"):
            continue
        for item in get(f"/library/sections/{part['key']}/all?type={1 if part['type'] == 'movie' else 4}").get("Metadata", []):
            paths = [p["file"] for m in item.get("Media", []) for p in m.get("Part", []) if p.get("file")]
            by_key[item["ratingKey"]] = paths
            for path in paths:
                out[path] = [item.get("addedAt"), item.get("lastViewedAt"), bool(item.get("viewCount") or item.get("viewOffset")) and not item.get("lastViewedAt")]
    oldest = None
    for play in get("/status/sessions/history/all?sort=viewedAt:asc").get("Metadata", []):  # everybody, not only the owner
        when = play.get("viewedAt")
        oldest = min(oldest or when, when) if when else oldest
        for path in by_key.get(play.get("ratingKey"), []) if when else []:
            out[path][1] = max(out[path][1] or 0, when)
    return out, oldest


class Space:
    looked_space = None

    def library_places(self):
        """Folders with media of apps from before, which are not in OneClickarr's own folders: {place on this computer: kind}"""
        out, box = {}, self.box()
        for a in list(self.state["apps"]):
            if not self.brought(a) or self.health.get(a, {}).get("state") != "running":
                continue
            found = []
            with contextlib.suppress(Refused, connect.Snag, KeyError, ValueError, TypeError, OSError, engine.EngineError):
                if a in connect.SORTS:
                    found = [(f["path"], connect.SORTS[a][0]) for f in connect.arr(a, box, "rootfolder")]
                elif a in ("jellyfin", "emby"):
                    call = connect.jelly if a == "jellyfin" else connect.emby
                    found = [(p, KINDS[v["CollectionType"]]) for v in call(box, "/Library/VirtualFolders") if v.get("CollectionType") in KINDS for p in v["Locations"]]
                elif a == "plex":
                    got = json.loads(ask(f"{box.url(a)}/library/sections", headers={"X-Plex-Token": connect.key_of(a, box), "Accept": "application/json"}).body)
                    found = [(p["path"], KINDS[d["type"]]) for d in got["MediaContainer"].get("Directory", []) if d["type"] in KINDS for p in d["Location"]]
                elif a in connect.DOWN:
                    found = [(connect.downloads_of(a, box), "downloads")]
                for path, kind in found:
                    at = connect.outside(self.folders_in(a), path.rstrip("/"))
                    if at and os.path.isdir(HOST + at):
                        out.setdefault(at.rstrip("/"), anime.kind_of(kind, at))
        return {p: k for p, k in out.items() if not any(p.startswith(o + "/") for o in out if o != p)}

    def space_sources(self):
        """Docker flags for everything there is to look at, and where each folder really is: {name in the program: (kind, place)}"""
        s, flags, where, off = self.state["settings"], [], {}, []
        for kind, spot in {**catalog.SPOTS, "downloads": "downloads"}.items():
            path = catalog.home_of(spot, s["data"], s.get("places", {}))
            d = drives.split(path)[0]
            if d and not self.is_there(d):
                off.append(kind)
                continue
            if d and drives.split(path)[1] and not self.there_on(path) or not d and not os.path.isdir(HOST + path):
                continue
            mount = self.mount(path, kind == "cloud", f"/x/{kind}")
            flags += [mount[0], f"{mount[1]}:ro" if mount[0] == "-v" else f"{mount[1]},readonly"]
            where[kind] = (kind, path)
        own = [p for _, p in where.values()] + [s["data"]]
        for n, (path, kind) in enumerate(sorted(self.library_places().items())):
            if not any(path == o or path.startswith(o + "/") for o in own):
                flags += ["--mount", f"type=bind,src={path},dst=/x/{kind}-{n},readonly"]
                where[f"{kind}-{n}"] = (kind, path)
        return flags, where, off

    def there_on(self, path):
        d, sub = drives.split(path)
        with contextlib.suppress(Exception):
            return sub.split("/")[-1] in self.look_in(f"@{d}" + (f"/{os.path.dirname(sub)}" if os.path.dirname(sub) else ""))
        return False

    def op_space(self, ask_):
        now = self.looked_space or {}
        if ask_.get("again") or not now.get("busy") and time.time() - now.get("when", 0) > 3600:
            if not self.state["settings"]:
                return {"busy": False}
            if not now.get("busy"):
                self.looked_space = {**now, "busy": True, "error": None}
                threading.Thread(target=self.look_at_space, daemon=True).start()
        return {k: v for k, v in (self.looked_space or {}).items()}

    def look_at_space(self):
        out = dict(self.looked_space)
        try:
            flags, where, off = self.space_sources()
            if not flags:
                out.update(titles=[], kinds={}, copies=[], count=0, where={}, off=off, watch=None)
            else:
                worked, text = engine.command(["run", "--rm", "--network", "none", "--cpu-shares", "128", *flags, "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.space"], timeout=3 * 3600)
                if not worked:
                    raise ValueError(text[-200:])
                got = json.loads(text.splitlines()[-1])
                watch, why = self.who_watched(where)
                now = time.time()
                for t in got["titles"]:
                    kind, place = where[t["kind"]]
                    if kind in ("movies", "tv"):
                        w = watch.get(f"{place}/{t['name']}") if watch is not None else None
                        # Only said when everybody's history is known, it was there for the whole year, and no player is in doubt
                        t["idle"] = None if w is None or w["added"] is None or w["doubt"] else w["added"] < now - YEAR and (w["last"] or 0) < now - YEAR
                        t["last"] = w and w["last"]
                    t.update(kind=kind, place=place)
                shown = lambda p: f"{where[p.split('/')[0]][1]}/{p.split('/', 1)[1]}"  # noqa: E731
                got["copies"] = [{"size": c["size"], "paths": [self.spoken(shown(p)) if shown(p).startswith("@") else shown(p) for p in c["paths"]]} for c in got["copies"]]
                sums = {}
                for k, v in got["kinds"].items():
                    sums[where[k][0]] = sums.get(where[k][0], 0) + v
                idle = [t for t in got["titles"] if t.get("idle")]
                out.update(titles=got["titles"][:200], idle=idle[:200], idle_size=sum(t["size"] for t in idle), copies=got["copies"], copies_size=sum(c["size"] * (len(c["paths"]) - 1) for c in got["copies"]), kinds=sums, count=got["count"], off=off, why=why)
            out["when"], out["error"] = int(time.time()), None
        except Exception as e:
            log.warning("Looking at the space did not work: %s", e)
            out["error"], out["when"] = f"This could not be looked at: {str(e)[-200:]}", time.time() - 3300
        out["busy"] = False
        self.looked_space = out

    def who_watched(self, where):
        """({title folder on this computer: {"added", "last", "doubt"}}, None), or (None, why it can't be told)."""
        players, box, out, now = [a for a in PLAYERS if a in self.state["apps"]], self.box(), {}, time.time()
        if not players:
            return None, "There is no Jellyfin, Emby or Plex yet that knows what was watched."
        roots = [(place, kind) for kind, place in where.values() if kind in ("movies", "tv")]
        for a in players:
            name = self.apps[a]["name"]
            if self.health.get(a, {}).get("state") != "running":
                return None, f"{name} does not answer just now, so it can't be told what was watched."
            try:
                got, oldest = watched_plex(box) if a == "plex" else watched_there(a, box)
            except (Refused, connect.Snag, KeyError, ValueError, TypeError, OSError) as e:
                return None, f"{name} did not say what was watched: {connect.plain(e)[:160]}"
            since = self.state["apps"][a].get("since") if not self.brought(a) else None
            if not (oldest and oldest < now - YEAR or since and since < now - YEAR):
                return None, f"{name} knows less than a year of what was watched, so this can't be told yet."
            mounts = self.folders_in(a)
            for path, (added, last, doubt) in got.items():
                at = connect.outside(mounts, path) or ""
                for place, _ in roots:
                    real = self.real_place(place)
                    if real and at.startswith(real + "/"):
                        title = f"{place}/{at[len(real) + 1:].split('/')[0]}"
                        one = out.setdefault(title, {"added": added, "last": last, "doubt": doubt})
                        one["added"] = max(one["added"], added) if one["added"] and added else None
                        one["last"], one["doubt"] = max(one["last"] or 0, last or 0) or None, one["doubt"] or doubt
                        break
        return out, None

    def real_place(self, place):
        """A folder on a drive is a Docker volume. Its path is the one Docker gives it."""
        d, sub = drives.split(place)
        if not d:
            return place
        with contextlib.suppress(engine.EngineError, KeyError):
            volume = next(p.split("=", 1)[1] for x in self.mount(f"@{d}") for p in x.split(",") if p.startswith("src="))
            return os.path.join(engine.call("GET", f"/volumes/{volume}")["Mountpoint"], sub).rstrip("/")
        return None


if __name__ == "__main__":
    print(json.dumps(survey(sys.argv[1] if len(sys.argv) > 1 else "/x")))
