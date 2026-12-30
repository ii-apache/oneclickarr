"""The file explorer. Runs in a container of its own: no internet, no Docker, and nothing but the media folders at /data.

It answers on a socket file only the web page can reach, and works as the owner of the media, so it can do
exactly what the apps can do. Deleted things go to a trash folder on the same drive for 30 days.

Nextcloud keeps its files as a user of its own, and lets nobody else in. When it is installed there is a second worker,
which is that user and only touches the cloud folder. The first one hands it what is about that folder. What changed is
told to the page ("scan"), so that Nextcloud can be asked to look there.

The whole computer is in here too, below @computer: its own drive and everything that is connected to it. That part is only
for looking and copying from. Linux decides what the owner of the media may read, and the page only opens it for the owner.
"""
import contextlib
import http.client
import http.server
import json
import mmap
import os
import re
import secrets
import shutil
import signal
import socket
import socketserver
import struct
import threading
import time
import urllib.parse

from . import safe

ROOT = os.environ.get("ONECLICKARR_ROOT", "/data")
DRIVES = os.environ.get("ONECLICKARR_DRIVES", "/drives")  # each network drive and extra disk, by its id: a path that begins with @id
WHOLE = "@computer"
NOT_FILES = ("proc", "sys", "dev")  # these look like folders, but Linux only shows what it is doing in them
FAR = {"nfs", "nfs4", "cifs", "smb3", "fuse.sshfs", "fuse.rclone"}  # these can keep one waiting when the other computer is off
SAME = os.environ.get("SAME", "")  # the place on a drive that is also the main folder
DOOR = os.environ.get("ONECLICKARR_FILES", "/files/files.sock")
TRASH, KEEP = ".oneclickarr-trash", 30 * 86400
PART = ".oneclickarr-part"
# Apps that keep a list of every file in here. Changing the files behind their back breaks that list.
CLOUD = "cloud"
INNER = DOOR.replace("files.sock", "cloud.sock")  # where the second worker listens, only for the first one
two = {"on": bool(os.environ.get("CLOUD_AS")), "me": False}  # is there a second worker, and is this the one?
KEPT = {"photos": "Immich", "cloud": "Nextcloud", "media/books/Calibre": "Calibre-Web"}
SHOWN = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif", ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".m4b": "audio/mp4", ".flac": "audio/flac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".wav": "audio/wav", ".txt": "text/plain; charset=utf-8", ".srt": "text/plain; charset=utf-8", ".nfo": "text/plain; charset=utf-8", ".log": "text/plain; charset=utf-8"}


class No(Exception):
    """Told to the person."""


def tidy(path):
    """'/media//movies/' -> 'media/movies'. Never leads out of the media folder."""
    pieces = [p for p in str(path or "").split("/") if p and p != "."]
    if ".." in pieces or any("\0" in p for p in pieces) or TRASH in pieces:
        raise No("This place can't be opened.")
    return "/".join(pieces)


def whole(path):
    return path == WHOLE or path.startswith(WHOLE + "/")


def on_computer(path):
    """The place of '@computer/mnt/films' in here. Links count from the top of the computer, as they do there."""
    top, left, done, links = f"{DRIVES}/{WHOLE[1:]}", path.split("/")[1:], [], 0
    while left:
        piece = left.pop(0)
        if piece in ("", "."):
            continue
        if piece == "..":
            done = done[:-1]
            continue
        full = "/".join([top, *done, piece])
        if os.path.islink(full):
            links += 1
            if links > 40:
                raise No("This link leads nowhere.")
            to = os.readlink(full)
            left, done = to.split("/") + left, [] if to.startswith("/") else done
        else:
            done.append(piece)
    if done[:1] and done[0] in NOT_FILES or done[:1] == ["run"] and done[1:2] not in ([], ["media"]):
        raise No("Linux only shows here what it is doing. There are no files in it.")
    return "/".join([top, *done])


def at(path):
    """The real place of a path. A link that leads somewhere else is refused."""
    path = tidy(path)
    if whole(path):
        return on_computer(path)
    root = DRIVES if path.startswith("@") else ROOT
    full = os.path.normpath(os.path.join(root, path.removeprefix("@")))
    if os.path.realpath(full) != full and not os.path.realpath(full).startswith((os.path.realpath(ROOT) + "/", os.path.realpath(DRIVES) + "/")):
        raise No("This is a link to a place outside your media.")
    return full


def seen_from_main(path):
    """The main folder can be on a drive that can be opened as well. The same files then follow the same rules."""
    path = tidy(path)
    return path[len(SAME):].strip("/") if SAME and (path == SAME or path.startswith(SAME + "/")) else path


def good_name(name):
    name = str(name).strip()
    if not name or name in (".", "..", TRASH) or "/" in name or len(name.encode()) > 240 or any(ord(c) < 32 for c in name):
        raise No("This name can't be used. Leave out slashes, and keep it short.")
    if name.endswith(PART):
        raise No("This name can't be used.")
    return name


def in_cloud(path):
    """Is this place looked after by the second worker?"""
    path = seen_from_main(path)
    return two["on"] and (path == CLOUD or path.startswith(CLOUD + "/"))


def own_files(path):
    """'cloud/anna/files/Trip' -> 'anna/files/Trip'. None for what Nextcloud needs for itself."""
    return path[len(CLOUD) + 1:] if in_cloud(path) and re.match(CLOUD + r"/[^/]+/files(/|$)", path := seen_from_main(path)) else None


def keeper(path):
    """The app that looks after a place itself, or None."""
    path = seen_from_main(path)
    if own_files(path) is not None:
        return None
    return next((app for place, app in KEPT.items() if path == place or path.startswith(place + "/")), None)


def may_change(path):
    path = seen_from_main(path)
    if whole(path):
        raise No("Here you can look, open, download and copy. To change something, connect this drive on the Files page, or do it on the computer itself.")
    app = keeper(path)
    if (own_files(path) or "").count("/") == 1:
        raise No("This is where somebody's files begin in Nextcloud, so it stays.")
    if app:
        raise No(f"{app} looks after these files and keeps a list of them. Change them in {app}, so nothing gets lost.")
    if path in ("", "media", "downloads", "downloads/torrents", "downloads/usenet") or re.fullmatch("@[a-z0-9]{6}", path) or SAME.startswith(path + "/") or re.fullmatch(r"media/[^/]+|downloads/[^/]+/[^/]+", path) and os.path.isdir(os.path.join(ROOT, path)):
        raise No("Your apps need this folder, so it stays where it is.")
    if any(k.startswith(path + "/") for k in KEPT):
        raise No("An app keeps its files in here, so this folder stays where it is.")


def may_fill(path):
    if whole(tidy(path)):
        raise No("Nothing is changed here. Pick one of your media folders or a connected drive.")
    app = keeper(path)
    if app:
        raise No(f"{app} looks after these files. Add new ones in {app}.")
    if seen_from_main(path) in ("", "media", "downloads"):
        raise No("Choose one of the folders in here first.")


def tops():
    """Every drive and extra folder that is in here. Moving inside one takes no time, between two it means copying."""
    if two["me"]:
        return [f"{ROOT}/{CLOUD}"]
    with open("/proc/self/mountinfo", encoding="utf-8") as f:
        places = {re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), line.split()[4]) for line in f}
    return sorted({ROOT} | {p for p in places if p.startswith((ROOT + "/", DRIVES + "/")) and not whole("@" + p[len(DRIVES) + 1:])})


def far():
    """Folders that lie on another computer"""
    with open("/proc/self/mountinfo", encoding="utf-8") as f:
        return {re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), line.split()[4]) for line in f if line.partition(" - ")[2].split()[:1] and line.partition(" - ")[2].split()[0] in FAR}


def drive_of(full):
    """The top of the drive a file is on, so the trash is on the same one."""
    return max((t for t in tops() if full == t or full.startswith(t + "/")), key=len)


def about(entry, away=(), see=False):
    """away: folders that are only named, because asking them could take long. see: also say what may not be opened."""
    if entry.path in away:
        return {"name": entry.name, "folder": True, "size": None, "changed": 0}
    try:
        info = entry.stat()
        folder = entry.is_dir()
    except OSError:
        return None
    out = {"name": entry.name, "folder": folder, "size": None if folder else info.st_size, "changed": int(info.st_mtime)}
    return {**out, "closed": True} if see and not os.access(entry.path, os.R_OK | (os.X_OK if folder else 0)) else out


def of_computer(entry, away):
    """About something of the computer. A link there can lead to a place that is only right as seen from the computer."""
    if entry.is_symlink():
        try:
            full = on_computer("@computer/" + entry.path[len(DRIVES) + len(WHOLE):].strip("/"))
            if any(full == a or full.startswith(a + "/") for a in away):
                return {"name": entry.name, "folder": True, "size": None, "changed": 0}
            info = os.stat(full)
        except (No, OSError):
            return None
        folder = os.path.isdir(full)
        return {"name": entry.name, "folder": folder, "size": None if folder else info.st_size, "changed": int(info.st_mtime), **({} if os.access(full, os.R_OK) else {"closed": True})}
    return about(entry, away, True)


def free_name(folder, name):
    """'Film.mkv' -> 'Film (2).mkv' when the first one is taken."""
    stem, end = os.path.splitext(name)
    if len(end) > 8 or not stem:
        stem, end = name, ""
    n, out = 2, name
    while os.path.lexists(os.path.join(folder, out)):
        out, n = f"{stem} ({n}){end}", n + 1
    return out


def do_list(ask):
    path = tidy(ask.get("path"))
    if two["me"] and re.fullmatch(CLOUD + r"/[^/]+", seen_from_main(path)) and os.path.isdir(at(path + "/files")):
        path += "/files"  # next to it is only what Nextcloud needs for itself
    try:
        with os.scandir(at(path)) as found:
            shown = [e for e in found if (ask.get("hidden") is True and e.name != TRASH or not e.name.startswith((".", "lost+found"))) and not e.name.endswith(PART)]
            if path == WHOLE:
                shown = [e for e in shown if e.name not in NOT_FILES and (e.name != "run" or os.path.isdir(e.path + "/media"))]
            elif path == WHOLE + "/run":
                shown = [e for e in shown if e.name == "media"]
            away = far() if whole(path) else ()
            items = [of_computer(e, away) if whole(path) else about(e) for e in shown]
    except NotADirectoryError as e:
        raise No("This is a file, not a folder.") from e
    except PermissionError as e:
        raise No("Only the system may look in here." if whole(path) else "This folder can't be opened.") from e
    if whole(path):
        room = os.statvfs(at(path))
        items = sorted((i for i in items if i), key=lambda i: (not i["folder"], natural(i["name"])))
        return {"path": path, "items": items[:3000], "more": max(0, len(items) - 3000), "kept": None, "write": False, "look": True, "free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize}
    if two["me"] and seen_from_main(path) == CLOUD:
        items = [i for i in items if i and i["folder"] and os.path.isdir(f"{at(path)}/{i['name']}/files")]
    items = sorted((i for i in items if i), key=lambda i: (not i["folder"], natural(i["name"])))
    room = os.statvfs(at(path))
    can = os.access(at(path), os.W_OK)
    return {"path": path, "items": items[:3000], "more": max(0, len(items) - 3000), "kept": keeper(path), "write": can, "free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize}


def natural(name):
    """Episode 2 comes before episode 10."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", name.lower()) if p]


def do_make(ask):
    folder = at(ask.get("path"))
    may_fill(ask.get("path"))
    name = good_name(ask.get("name"))
    if os.path.lexists(os.path.join(folder, name)):
        raise No("There is something with this name already.")
    os.mkdir(os.path.join(folder, name), 0o775)
    os.chmod(os.path.join(folder, name), 0o755 if two["me"] else 0o775)
    return scan(f"{tidy(ask.get('path'))}/{name}")


def do_rename(ask):
    path = tidy(ask.get("path"))
    may_change(path)
    name, full = good_name(ask.get("name")), at(path)
    new = os.path.join(os.path.dirname(full), name)
    if os.path.lexists(new) and not os.path.samefile(full, new):
        raise No("There is something with this name already.")
    os.rename(full, new)
    return scan(f"{os.path.dirname(path)}/", f"{os.path.dirname(path)}/{name}")


def scan(*paths):
    """What Nextcloud should look at again. With a slash at the end: only the folder itself, because something in it went away."""
    found = [(own_files(p.rstrip("/")) or "") + "/" * p.endswith("/") for p in paths]
    found = [p for p in found if p.strip("/")]
    return {"scan": found} if found and two["me"] else None


def many(ask, copy=False):
    paths = [tidy(p) for p in ask.get("paths") or []]
    if not paths or len(paths) > 1000:
        raise No("Pick something first.")
    for p in paths:
        if not copy:
            may_change(p)
        elif p == WHOLE:
            raise No("Pick something inside.")
        if not os.path.lexists(at(p)):
            raise No(f"{os.path.basename(p)} is not there any more.")
    return paths


def holds(full, folder):
    """Is this folder somewhere in that one? The same place can have two names in here, so the names alone don't tell."""
    if os.path.islink(full) or not os.path.isdir(full):
        return False
    same = lambda a: (a.st_dev, a.st_ino)  # noqa: E731
    it = same(os.stat(folder))
    return same(os.stat(full)) == it or any(same(os.lstat(os.path.join(a, n))) == it for a, names, _ in os.walk(full) for n in names)


def do_copy(ask):
    """The same as moving, but the old one stays. This is how something comes from the computer into a media folder."""
    if in_cloud(ask.get("to")) or any(in_cloud(p) for p in ask.get("paths") or []):
        raise No("Copy it to another folder first, and move it to Nextcloud from there.")
    paths, to = many(ask, True), tidy(ask.get("to"))
    may_fill(to)
    folder = at(to)
    if not os.path.isdir(folder):
        raise No("Pick a folder to copy it to.")
    work, taken = [], set()
    for p in paths:
        full = at(p)
        if holds(full, folder):
            raise No("A folder can't go into itself.")
        name = free_name(folder, os.path.basename(p))
        if name in taken:
            raise No(f"Two of these are called {name}. Copy them one after the other.")
        taken.add(name)
        work.append((full, os.path.join(folder, name)))
    begin("Copying", work, folder, stay=True)
    return scan(*(f"{to}/{n}" for n in taken))


def do_move(ask):
    if not two["me"] and (in_cloud(ask.get("to")) or any(in_cloud(p) for p in ask.get("paths") or [])):
        return across(ask)
    paths, to = many(ask), tidy(ask.get("to"))
    may_fill(to)
    folder = at(to)
    if not os.path.isdir(folder):
        raise No("Pick a folder to move it to.")
    for p in paths:
        if to == p or to.startswith(p + "/"):
            raise No("A folder can't go into itself.")
    work, came = [], []
    for p in paths:
        full = at(p)
        if os.path.dirname(full) == folder:
            continue
        new = os.path.join(folder, free_name(folder, os.path.basename(full)))
        came.append(f"{to}/{os.path.basename(new)}")
        if drive_of(full) == drive_of(os.path.join(folder, "x")):
            os.rename(full, new)
        else:
            work.append((full, new))
    if work:  # to another drive, which can take a while
        begin("Moving", work, folder)
    return scan(*{f"{os.path.dirname(p)}/" for p in paths}, *came)


# ---- Between Nextcloud and the other folders. Each side is only touched by its own worker ----

class Inside(http.client.HTTPConnection):
    """A line to the second worker."""
    def __init__(self):
        super().__init__("cloud", timeout=600)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(INNER)


def inside(op, **more):
    line = Inside()
    line.request("POST", "/", json.dumps({"op": op, **more}))
    got = json.loads(line.getresponse().read())
    line.close()
    if not got.pop("ok"):
        raise No(got["error"])
    return got


def across(ask):
    paths, to = [tidy(p) for p in ask.get("paths") or []], tidy(ask.get("to"))
    if not paths or len(paths) > 1000:
        raise No("Pick something first.")
    if in_cloud(to) and not all(map(in_cloud, paths)) or not in_cloud(to) and all(map(in_cloud, paths)):
        for p in paths:
            may_change(p)
        may_fill(to)
    else:
        raise No("Move the things from Nextcloud and the others one after the other.")
    if in_cloud(to):
        many(ask)
        size = sum(weight(at(p)) for p in paths)
        if size > inside("list", path=to)["free"]:
            raise No("There is not enough room on that drive.")
    else:
        size = inside("weigh", paths=paths)["size"]
        if not os.path.isdir(at(to)):
            raise No("Pick a folder to move it to.")
        if size > shutil.disk_usage(at(to)).free:
            raise No("There is not enough room on that drive.")
    job = {"text": f"Moving {os.path.basename(paths[0]) if len(paths) == 1 else f'{len(paths)} things'}", "size": size, "done": 0, "state": "running", "id": secrets.token_hex(4)}
    JOBS.append(job)
    del JOBS[:-8]
    threading.Thread(target=carry_across, args=(job, paths, to), daemon=True).start()
    return None


def give(job, full, folder, name):
    """Hands a file or a folder to the second worker. Returns the name it got there."""
    if os.path.islink(full):
        raise No("It holds a link to another place, which can't go into Nextcloud.")
    if os.path.isdir(full):
        for n in range(1, 100):  # the first free name
            with contextlib.suppress(No):
                new = name if n == 1 else f"{name} ({n})"
                inside("make", path=folder, name=new)
                break
        else:
            raise No("There is something with this name already.")
        for e in sorted(os.listdir(full)):
            give(job, os.path.join(full, e), f"{folder}/{new}", e)
        return new
    size, start, one = os.path.getsize(full), 0, secrets.token_hex(8)
    with open(full, "rb") as f:
        while True:
            piece = f.read(8 << 20)
            line = Inside()
            line.request("POST", "/upload?" + urllib.parse.urlencode({"path": folder, "name": name, "id": one, "start": start, "size": size, "when": int(os.path.getmtime(full))}), piece)
            got = json.loads(line.getresponse().read())
            line.close()
            if not got["ok"]:
                raise No(got["error"])
            start += len(piece)
            job["done"] += len(piece)
            if got.get("name"):
                return got["name"]
            if not piece:
                raise No("It changed while it was copied.")


def take(job, path, full):
    """Gets a file or a folder from the second worker."""
    about_it = inside("look", path=path)
    if about_it["folder"]:
        os.mkdir(full, 0o775)
        for name in about_it["names"]:
            take(job, f"{path}/{name}", os.path.join(full, name))
        return
    line = Inside()
    line.request("GET", "/get?" + urllib.parse.urlencode({"path": path}))
    got = line.getresponse()
    if got.status != 200:
        raise No("A file can't be read.")
    with open(full, "xb") as f:
        while piece := got.read(1 << 20):
            f.write(piece)
            job["done"] += len(piece)
        if f.tell() != about_it["size"]:
            raise No("A file was cut off.")
    line.close()
    os.chmod(full, 0o664)
    os.utime(full, (about_it["changed"], about_it["changed"]))


def carry_across(job, paths, to):
    """Copies everything first, and only then takes away the old one."""
    for path in paths:
        name, part = os.path.basename(path), None
        try:
            if in_cloud(to):
                new = give(job, at(path), to, name)
                job.setdefault("scan", []).append(own_files(f"{to}/{new}"))
                full = at(path)
                shutil.rmtree(full) if os.path.isdir(full) else os.unlink(full)
            else:
                part = os.path.join(at(to), name + PART)
                take(job, path, part)
                os.rename(part, os.path.join(at(to), free_name(at(to), name)))
                part = None
                inside("gone", paths=[path])
                job.setdefault("scan", []).append(own_files(os.path.dirname(path)) + "/")
        except (No, OSError, ValueError, KeyError, http.client.HTTPException) as e:
            if part and os.path.lexists(part):
                shutil.rmtree(part, ignore_errors=True) if os.path.isdir(part) else os.unlink(part)
            job.update(state="failed", text=f"{name} was not moved: {e if isinstance(e, No) else getattr(e, 'strerror', None) or 'some files could not be copied'} It is still in its old place.")
            return
    job["state"] = "done"


def do_weigh(ask):
    return {"size": sum(weight(at(p)) for p in many(ask))}


def do_look(ask):
    full = at(ask["path"])
    folder = os.path.isdir(full)
    return {"folder": folder, "names": sorted(n for n in os.listdir(full) if not n.endswith(PART)) if folder else [], "size": os.path.getsize(full), "changed": int(os.path.getmtime(full))}


def do_gone(ask):
    for p in many(ask):
        full = at(p)
        shutil.rmtree(full) if os.path.isdir(full) else os.unlink(full)


JOBS = []


def weight(full):
    if os.path.isfile(full) and not os.path.islink(full):
        return os.path.getsize(full)
    return sum(os.lstat(os.path.join(a, n)).st_size for a, _, names in os.walk(full) for n in names)


def begin(word, work, folder, stay=False):
    size = sum(weight(a) for a, _ in work)
    if size > shutil.disk_usage(folder).free:
        raise No("There is not enough room on that drive.")
    job = {"text": f"{word} {os.path.basename(work[0][0]) if len(work) == 1 else f'{len(work)} things'}", "size": size, "done": 0, "state": "running", "id": secrets.token_hex(4)}
    JOBS.append(job)
    del JOBS[:-8]
    threading.Thread(target=carry, args=(job, work, stay), daemon=True).start()


def carry(job, work, stay=False):
    def copy(a, b, **_):
        if not os.path.isfile(a):
            raise OSError(None, "something in it is no file")  # a door between programs would keep us waiting forever
        with open(a, "rb") as f, open(b, "xb") as t:
            while piece := f.read(4 << 20):
                t.write(piece)
                job["done"] += len(piece)
        shutil.copystat(a, b)
        return b
    for old, new in work:
        part = new + PART
        try:
            if os.path.isdir(old) and not os.path.islink(old):
                shutil.copytree(old, part, symlinks=True, copy_function=copy)
            else:
                copy(old, part)
            os.rename(part, new)
            if not stay:
                shutil.rmtree(old) if os.path.isdir(old) and not os.path.islink(old) else os.unlink(old)
        except (OSError, shutil.Error) as e:
            shutil.rmtree(part, ignore_errors=True) if os.path.isdir(part) else os.path.exists(part) and os.unlink(part)
            job.update(state="failed", text=f"{os.path.basename(old)} was not {'copied' if stay else 'moved'}: {getattr(e, 'strerror', None) or 'some files could not be copied'}. It is still in its old place.")
            return
    job["state"] = "done"


def do_trash(ask):
    for p in many(ask):
        full = at(p)
        box = os.path.join(drive_of(full), TRASH)
        if not os.path.isdir(box):
            os.mkdir(box, 0o775)
        for quiet in (".ignore", ".nomedia"):  # media servers pass by folders with these
            with open(os.path.join(box, quiet), "a", encoding="ascii"):
                pass
        place = os.path.join(box, f"{int(time.time())}-{secrets.token_hex(4)}")
        os.mkdir(place, 0o775)
        with open(os.path.join(place, "from.json"), "w", encoding="utf-8") as f:
            json.dump({"path": p, "size": weight(full)}, f)
        os.rename(full, os.path.join(place, "thing"))
    return scan(*{f"{os.path.dirname(tidy(p))}/" for p in ask["paths"]})


def trashed():
    for top in tops():
        box = os.path.join(top, TRASH)
        if os.path.isdir(box):
            for e in os.scandir(box):
                got = re.fullmatch(r"(\d+)-[0-9a-f]{8}", e.name)
                if got and e.is_dir():
                    yield e.name, e.path, int(got[1])


def do_bin(_):
    out = inside("bin")["items"] if two["on"] and not two["me"] else []
    for name, path, when in trashed():
        try:
            with open(os.path.join(path, "from.json"), encoding="utf-8") as f:
                was = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({"id": name, "path": was["path"], "size": was["size"], "when": when, "folder": os.path.isdir(os.path.join(path, "thing"))})
    return {"items": sorted(out, key=lambda i: -i["when"]), "days": KEEP // 86400}


def do_restore(ask):
    wanted, came = set(ask.get("ids") or []), []
    for name, path, _ in list(trashed()):
        if name in wanted:
            with open(os.path.join(path, "from.json"), encoding="utf-8") as f:
                back = at(json.load(f)["path"])
            os.makedirs(os.path.dirname(back), exist_ok=True)
            back = os.path.join(os.path.dirname(back), free_name(os.path.dirname(back), os.path.basename(back)))
            os.rename(os.path.join(path, "thing"), back)
            shutil.rmtree(path)
            came.append(back[len(ROOT) + 1:])
    return inside("restore", ids=[*wanted]) if two["on"] and not two["me"] else scan(*came)


def do_empty(ask):
    wanted = set(ask.get("ids") or [])
    for name, path, _ in list(trashed()):
        if ask.get("all") is True or name in wanted:
            shutil.rmtree(path, ignore_errors=True)
    if two["on"] and not two["me"]:
        inside("empty", ids=[*wanted], all=ask.get("all") is True)


def spoken(top):
    """'/drives/abc123' -> '@abc123', '/data/media/tv' -> 'media/tv'"""
    return "@" + top[len(DRIVES) + 1:] if top.startswith(DRIVES + "/") else top.removeprefix(ROOT).strip("/")


def do_room(_):
    """Free space of each drive, for the status page."""
    out = []
    for top in tops():
        try:
            room = os.statvfs(top)
            out.append({"path": spoken(top), "free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize})
        except OSError:
            out.append({"path": spoken(top), "away": True})
    return {"drives": out, "uid": os.getuid()}


def do_jobs(_):
    out = [dict(j) for j in JOBS]
    for j in JOBS:
        if j["state"] != "running":
            j.pop("scan", None)  # told once
    return {"jobs": [j if j["state"] != "running" else {k: v for k, v in j.items() if k != "scan"} for j in out]}


def clean():
    """Empties what is older than 30 days, and throws away uploads that were given up."""
    while True:
        for _, path, when in list(trashed()):
            if time.time() - when > KEEP:
                shutil.rmtree(path, ignore_errors=True)
        time.sleep(6 * 3600)


OPS = {"list": do_list, "make": do_make, "rename": do_rename, "move": do_move, "copy": do_copy, "trash": do_trash, "bin": do_bin, "restore": do_restore, "empty": do_empty, "room": do_room, "jobs": do_jobs}
BETWEEN = {"weigh": do_weigh, "look": do_look, "gone": do_gone}  # only for the first worker, when it moves something between the two


class Files(http.server.BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version = "HTTP/1.1", "OneClickarr", ""

    def address_string(self):
        return "page"

    def log_message(self, *_):
        pass

    def say(self, status, body):
        body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def query(self):
        parts = urllib.parse.urlsplit(self.path)
        return parts.path, dict(urllib.parse.parse_qsl(parts.query))

    def do_POST(self):
        size, (path, more) = int(self.headers.get("Content-Length") or 0), self.query()
        left = [size]
        try:
            if path == "/upload":
                if not two["me"] and in_cloud(more.get("path")):
                    return self.pass_on("POST", self.rfile.read(size))
                return self.say(200, {"ok": True, **self.upload(more, left)})
            ask = json.loads(self.rfile.read(size))
            if not two["me"] and ask.get("op") not in ("move", "copy"):
                about_ = [in_cloud(p) for p in ([ask.get("path")] if "path" in ask else ask.get("paths") or [])]
                if any(about_):
                    if not all(about_):
                        raise No("Do this with the things from Nextcloud and the others one after the other.")
                    return self.pass_on("POST", json.dumps(ask).encode())
            elif not two["me"] and in_cloud(ask.get("to")) and all(in_cloud(p) for p in ask.get("paths") or [""]):
                return self.pass_on("POST", json.dumps(ask).encode())
            work = OPS.get(ask.get("op")) or two["me"] and BETWEEN.get(ask.get("op"))
            if not work:
                raise No("Unknown request.")
            self.say(200, {"ok": True, **(work(ask) or {})})
        except No as e:
            self.fail(str(e), left if path == "/upload" else None)
        except PermissionError:
            self.fail("The owner of these files does not let OneClickarr change them.", left if path == "/upload" else None)
        except FileNotFoundError:
            self.fail("This is not there any more.", left if path == "/upload" else None)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.fail(f"That did not work ({getattr(e, 'strerror', None) or type(e).__name__}).", left if path == "/upload" else None)

    def pass_on(self, how, body=None):
        """Lets the second worker answer."""
        line = Inside()
        try:
            line.request(how, self.path, body, {k: v for k, v in self.headers.items() if k == "Range"})
            got = line.getresponse()
            self.send_response(got.status)
            for k, v in got.getheaders():
                if k not in ("Date", "Server", "Connection"):
                    self.send_header(k, v)
            self.end_headers()
            while piece := got.read(1 << 18):
                self.wfile.write(piece)
        finally:
            line.close()

    def fail(self, text, left):
        if left and left[0]:  # what was not read yet would be taken for the next question
            self.close_connection = True
        self.say(409, {"ok": False, "error": text})

    def upload(self, more, left):
        """One piece of a file. The last one gives the file its name."""
        folder, name, start, whole = at(more.get("path")), good_name(more.get("name", "")), int(more.get("start", 0)), int(more.get("size", 0))
        may_fill(more.get("path"))
        part = os.path.join(folder, f".{good_name(more.get('id', ''))}{PART}")
        if not re.fullmatch(r"[0-9a-f]{16}", more.get("id", "")):
            raise No("Unknown upload.")
        if start == 0 and whole > shutil.disk_usage(folder).free:
            raise No("There is not enough room on this drive.")
        if start != (os.path.getsize(part) if os.path.exists(part) else 0):
            raise No("The upload was cut off. Start it again.")
        with open(part, "ab") as f:
            while left[0]:
                piece = self.rfile.read(min(1 << 20, left[0]))
                if not piece:
                    raise No("The upload was cut off. Start it again.")
                left[0] -= len(piece)
                f.write(piece)
        if os.path.getsize(part) >= whole:
            os.chmod(part, 0o644 if two["me"] else 0o664)
            if more.get("when", "").isdigit():
                os.utime(part, (int(more["when"]),) * 2)
            name = free_name(folder, name)
            os.rename(part, os.path.join(folder, name))
            return {"name": name, **(scan(f"{tidy(more.get('path'))}/{name}") or {})}
        return {}

    def do_GET(self):
        path, more = self.query()
        try:
            if path == "/get" and not two["me"] and in_cloud(more.get("path")):
                return self.pass_on("GET")
            full = at(more.get("path"))
            if path != "/get" or not os.path.isfile(full):
                raise No("There is no file here.")
            self.send(full, more.get("show") == "1")
        except No as e:
            self.say(404, {"error": str(e)})
        except OSError:
            self.say(404, {"error": "This file can't be opened."})

    def send(self, full, show):
        size, name = os.path.getsize(full), os.path.basename(full)
        kind = SHOWN.get(os.path.splitext(name)[1].lower()) if show else None
        start, end = 0, size - 1
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if asked and (asked[1] or asked[2]):
            start, end = (int(asked[1]), min(int(asked[2] or size), size - 1)) if asked[1] else (max(0, size - int(asked[2])), size - 1)
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        with open(full, "rb") as f:
            self.send_response(206 if asked else 200)
            self.send_header("Content-Type", kind or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            if asked:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Disposition", f"{'inline' if kind else 'attachment'}; filename*=UTF-8''{urllib.parse.quote(name)}")
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            while left > 0 and (piece := f.read(min(1 << 18, left))):
                self.wfile.write(piece)
                left -= len(piece)


REST = 600  # seconds without a question, after which it leaves the memory to the apps. The page wakes it up
at_work = {"now": 0}
used = mmap.mmap(-1, 16)  # when each worker had its last question. Both see it


def note_use():
    struct.pack_into("d", used, 8 if two["me"] else 0, time.time())


def sleep_when_idle():
    while True:
        time.sleep(30)
        if not at_work["now"] and not any(j["state"] == "running" for j in JOBS) and time.time() - max(struct.unpack("dd", used)) > REST:
            os._exit(0)


class Door(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def process_request_thread(self, *a):
        at_work["now"] += 1
        try:
            super().process_request_thread(*a)
        finally:
            at_work["now"] -= 1
            note_use()

    def handle_error(self, *_):
        pass  # somebody closed the page in the middle of a film


def door(path):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    out = Door(path, Files)
    os.chmod(path, 0o666)  # the volume it is in is only given to the page
    return out


def work(at_door):
    os.umask(0o022 if two["me"] else 0o002)
    note_use()
    for task in (sleep_when_idle, clean):
        threading.Thread(target=task, daemon=True).start()
    at_door.serve_forever(60)


def become(who):
    user, group = map(int, who.split(":"))
    os.setgroups([int(g) for g in os.environ.get("FILES_GROUPS", "").split(",") if g and who == os.environ.get("FILES_AS")])
    os.setresgid(group, group, group)
    os.setresuid(user, user, user)  # from here on there is no way back


def main():
    if not two["on"]:
        safe.stop_when_told()
        return work(door(DOOR))
    # Two workers, each with one user of its own. This program only starts them, and ends when one of them does.
    owner = os.environ["FILES_AS"]
    os.setegid(int(owner.split(":")[1]))
    os.seteuid(int(owner.split(":")[0]))  # the folder with the doors belongs to the owner of the media
    doors = door(DOOR), door(INNER)
    os.seteuid(0)
    os.setegid(0)
    children = []
    for n, who in enumerate((owner, os.environ["CLOUD_AS"])):
        pid = os.fork()
        if not pid:
            doors[1 - n].socket.close()
            become(who)
            two["me"] = n == 1
            try:
                work(doors[n])
            finally:
                os._exit(1)
        children.append(pid)

    def end(*_):
        for pid in children:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        os._exit(0)
    signal.signal(signal.SIGTERM, end)
    os.wait()
    end()


if __name__ == "__main__":
    main()
