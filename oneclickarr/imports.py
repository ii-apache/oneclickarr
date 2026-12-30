"""What the person set up before OneClickarr came: where their movies, shows, music and books are, and the name they sign in with.

Read from the settings files of the apps that run here already. Nothing is written, no app is asked, and no password or key is read.
The first page offers it, so nobody has to type a folder that an app knows already. Photos (Immich) and Nextcloud's files are left out:
those folders belong to one app alone, and a second one in the same folder would harm them."""
import contextlib
import glob
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import urllib.parse

from . import engine, others
from .drives import No

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
# The media servers and managers whose folders are named after what is in them, when their settings can't be read
KINDS = [("movies", r"movies?|films?"), ("tv", r"tv([-_ ]?shows?)?|shows?|series"), ("music", r"music"), ("audiobooks", r"audio[-_ ]?books?"), ("podcasts", r"podcasts?"), ("comics", r"comics?|manga"), ("books", r"(e[-_ ]?)?books?")]
MEDIA = {"jellyfin", "emby", "plex", "sonarr", "radarr", "lidarr", "bazarr", "audiobookshelf", "kavita", "komga", "navidrome", "tdarr"}
MOST = 400 << 20


def rows(path, question):
    """Answers of a SQLite file of another app. Its newest changes can still be in a second file next to it, so then both are copied."""
    def read(at, how):
        link = sqlite3.connect(f"file:{urllib.parse.quote(at)}?{how}", uri=True, timeout=5)
        try:
            return link.execute(question).fetchall()
        finally:
            link.close()
    got = []
    with contextlib.suppress(sqlite3.Error):
        got = read(path, "mode=ro&immutable=1")
    if not got and os.path.exists(path + "-wal") and os.path.getsize(path + "-wal") and os.path.getsize(path) < MOST:
        with tempfile.TemporaryDirectory() as d, contextlib.suppress(sqlite3.Error, OSError):
            for end in ("", "-wal"):
                shutil.copyfile(path + end, f"{d}/copy{end}")
            got = read(f"{d}/copy", "mode=rw")
    return got


def arr(top, file, kind):
    return [(kind, p) for (p,) in rows(f"{top}/{file}", "select Path from RootFolders")]


def jellyfin(top):
    """Each library is a folder with one small file for each place, and one that says of what kind it is"""
    out, sorts = [], {"movies": "movies", "tvshows": "tv", "music": "music", "audiobooks": "audiobooks"}
    for at in ("root/default", "data/root/default"):
        for library in glob.glob(f"{glob.escape(top)}/{at}/*/"):
            kind = next((sorts[k] for k in sorts if os.path.exists(f"{library}{k}.collection")), None)
            for link in glob.glob(f"{glob.escape(library)}*.mblink") if kind else ():
                with open(link, encoding="utf-8", errors="replace") as f:
                    out.append((kind, f.read(4096).strip()))
    return out


def plex(top):
    file = f"{top}/Library/Application Support/Plex Media Server/Plug-in Support/Databases/com.plexapp.plugins.library.db"
    return [({1: "movies", 2: "tv", 8: "music"}[k], p) for p, k in rows(file, "select l.root_path, s.section_type from section_locations l join library_sections s on s.id = l.library_section_id") if k in (1, 2, 8)]


def audiobookshelf(top):
    return [("podcasts" if k == "podcast" else "audiobooks", p) for p, k in rows(f"{top}/absdatabase.sqlite", "select f.path, l.mediaType from libraryFolders f join libraries l on l.id = f.libraryId")]


def kavita(top):
    return [("books" if k in (2, 4) else "comics", p) for p, k in rows(f"{top}/kavita.db", "select f.Path, l.Type from FolderPath f join Library l on l.Id = f.LibraryId")]


def komga(top):
    return [("comics", urllib.parse.unquote(p.removeprefix("file://")) or "/") for (p,) in rows(f"{top}/database.sqlite", "select ROOT from LIBRARY")]


READ = {"sonarr": lambda t: arr(t, "sonarr.db", "tv"), "radarr": lambda t: arr(t, "radarr.db", "movies"), "lidarr": lambda t: arr(t, "lidarr.db", "music"),
        "jellyfin": jellyfin, "emby": jellyfin, "plex": plex, "audiobookshelf": audiobookshelf, "kavita": kavita, "komga": komga}


def outside(path, mounts):
    """The folder of the computer behind a folder in a container, or None when it is not one of the person's folders"""
    path = os.path.normpath(path)
    best = max((m for m in mounts if path == m["Destination"].rstrip("/") or path.startswith(m["Destination"].rstrip("/") + "/")), key=lambda m: len(m["Destination"]), default=None)
    if not best or best.get("Type") != "bind":
        return None
    return os.path.normpath(best["Source"] + "/" + path[len(best["Destination"].rstrip("/")):])


def of_app(app, mounts):
    """[(kind, folder on the computer)] of one container"""
    said = []
    if app in READ:
        for m in mounts:
            if os.path.isdir(HOST + m["Source"]):
                try:
                    said += READ[app](HOST + m["Source"])
                except (OSError, ValueError) as e:
                    log.info("Settings of %s: %s", app, e)
    if not said and app in MEDIA:
        said = [(k, m["Destination"]) for m in mounts for k, words in KINDS if re.fullmatch(words, os.path.basename(m["Destination"].rstrip("/")), re.I)]
    return [(k, there) for k, p in dict.fromkeys(said) if (there := outside(p, mounts))]


def pick(votes, usable):
    """votes: {kind: {folder: names of the apps}}. The folder most apps use for each kind, without any that lies in another one."""
    out = {}
    for kind, places in votes.items():
        for path, names in sorted(places.items(), key=lambda x: (-len(x[1]), len(x[0]), x[0])):
            with contextlib.suppress(No):
                if os.path.isdir(HOST + path):
                    out[kind] = (usable(path), sorted(names))
                    break
    inside = lambda a, b: a == b or a.startswith(b + "/")  # noqa: E731
    return {k: v for k, v in out.items() if not any(k != o and (inside(v[0], w[0]) or inside(w[0], v[0])) for o, w in out.items())}


def main_folder(paths, usable):
    """A new folder next to them, on the same drive, so that finished downloads can be moved at once"""
    if not paths:
        return None
    at = os.path.commonpath([os.path.dirname(p) for p in paths])
    if os.path.basename(at).lower() in ("media", "library", "libraries", "data") and at.count("/") > 2:
        at = os.path.dirname(at)
    if at.count("/") < 2 and at not in ("/data", "/srv", "/tank", "/pool", "/storage"):
        at = os.path.dirname(paths[0])
    with contextlib.suppress(No):
        return usable(f"{at}/oneclickarr")
    return None


class Imports:
    """The part of the helper that offers it."""

    def found_settings(self):
        found = engine.containers()
        sorts = {o["name"]: o["app"] for o in others.find(self.apps, found)}
        for a, own in self.state["apps"].items():
            if own.get("there"):
                sorts[self.container(a)] = a
        votes, names, count = {}, {}, 0
        for c in found:
            name = min((n.lstrip("/") for n in c.get("Names") or ["?"]), key=lambda n: n.count("/"))
            app, mounts = sorts.get(name), [m for m in c.get("Mounts") or [] if m.get("Source", "").startswith("/")]
            if not app:
                continue
            count += 1
            for kind, path in of_app(app, mounts):
                votes.setdefault(kind, {}).setdefault(path, set()).add(self.apps[app]["name"])
            for m in mounts if app in ("sonarr", "radarr", "lidarr", "prowlarr") else ():
                for (who,) in rows(f"{HOST}{m['Source']}/{app}.db", "select Username from Users"):
                    if re.fullmatch(r"[a-z][a-z0-9]{1,30}", str(who).lower()):
                        names[who.lower()] = names.get(who.lower(), 0) + 1
        got = pick(votes, self.usable)
        return {"apps": count, "folders": [{"kind": k, "path": got[k][0], "by": got[k][1]} for k, _ in KINDS if k in got], "data": main_folder([p for p, _ in got.values()], self.usable), "user": max(names, key=names.get) if names else None}
