"""Copies databases (SQLite) of apps that keep running, without disturbing them. Runs in a short-lived container that can only read the folders (/in).
Everything else in a folder can be copied as it is. A database can't: half of a change may be in the copy."""
import contextlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import time

MAGIC = b"SQLite format 3\0"
SIDE = ("-wal", "-shm", "-journal")


def same_disk(path, disk):
    with contextlib.suppress(OSError):
        return os.lstat(path).st_dev == disk
    return False


def walk(top, most, seconds=60):
    """All files with their size, until it is clear that the folder is too large."""
    total, files, end = 0, [], time.time() + seconds
    if os.path.isfile(top):
        return os.path.getsize(top), [top], False
    disk = os.stat(top).st_dev
    for at, below, names in os.walk(top):
        below[:] = [b for b in below if same_disk(os.path.join(at, b), disk)]  # what is mounted inside it is something else
        for n in names:
            path = os.path.join(at, n)
            with contextlib.suppress(OSError):
                about = os.lstat(path)
                if stat.S_ISREG(about.st_mode):
                    total += about.st_blocks * 512
                    files.append(path)
        if total > most or time.time() > end:
            return total, files, True
    return total, files, False


def is_database(path):
    with contextlib.suppress(OSError):
        if os.path.getsize(path) % 512 == 0:  # nearly every other file falls out here, without being opened
            with open(path, "rb") as f:
                return f.read(16) == MAGIC
    return False


def asleep(path):
    """Nobody has it open, so there is nothing to wait for. Such a one can't even be opened the usual way in a folder that can only be read."""
    with contextlib.suppress(OSError):
        with open(path, "rb") as f:
            head = f.read(20)
        if head[18:20] == b"\2\2" and not os.path.exists(path + "-shm") and not os.path.exists(path + "-wal"):
            return os.stat(path).st_mtime_ns
    return None


def at_once(path):
    """Databases that write their changes into a file next to them (WAL) can be read in one go, and nobody waits for that."""
    with contextlib.suppress(OSError), open(path, "rb") as f:
        return f.read(20)[18:20] == b"\2\2"
    return False


def save(path, out, seconds=30):
    """A copy that is right, however busy the app is. The older kind of database is read a few pages at a time, so the app never waits long.
    When it changes too often for that, it is read in one go after all, which takes a second or two."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    alone = asleep(path)
    end, link = time.time() + seconds, "file:" + re.sub(r"[%?#]", lambda m: f"%{ord(m[0]):02x}", path) + ("?immutable=1" if alone else "?mode=ro")

    def on(status, left, total):
        if time.time() > end:
            raise TimeoutError
    try:
        with contextlib.closing(sqlite3.connect(link, uri=True, timeout=5)) as a, contextlib.closing(sqlite3.connect(out)) as b:
            if at_once(path):
                a.backup(b)
            else:
                try:
                    a.backup(b, pages=1000, sleep=0.02, progress=on)
                except TimeoutError:
                    if os.path.getsize(path) > 500 << 20:
                        raise
                    a.backup(b)
            b.execute("PRAGMA journal_mode=DELETE")
            if b.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError
        if alone and asleep(path) != alone:
            raise TimeoutError  # somebody opened it in between
        about = os.stat(path)
        os.chown(out, about.st_uid, about.st_gid)
        os.chmod(out, about.st_mode & 0o7777)
        return True
    except (sqlite3.Error, TimeoutError, OSError):
        for end_ in ("", *SIDE):
            with contextlib.suppress(OSError):
                os.unlink(out + end_)
        return False


def copy(path, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copy2(path, out)
    about = os.stat(path)
    os.chown(out, about.st_uid, about.st_gid)


def back(folders):
    """The other way round: what was copied goes back to its place. The app is stopped."""
    for n in folders:
        for at, _, names in os.walk(f"/copy/{n}"):
            for name in names:
                path = os.path.join(at, name)
                to = f"/in/{n}/{os.path.relpath(path, f'/copy/{n}')}"
                for end in SIDE:  # changes that were still on their way into the newer one
                    with contextlib.suppress(OSError):
                        os.unlink(to + end)
                copy(path, to)


def main(wanted):
    """wanted: {number: the most bytes}, 0 to only look."""
    said = {}
    for n, how in wanted.items():
        top = f"/in/{n}"
        size, files, more = walk(top, how["most"])
        said[n] = {"size": size, "more": more, "good": [], "bad": []}
        if more or how.get("look"):
            continue
        for path in files:
            if how.get("texts") and path.lower().endswith((".json", ".xml", ".yaml", ".yml", ".ini", ".conf", ".toml")) and os.path.getsize(path) < 1 << 20:
                copy(path, f"/out/{n}/{os.path.relpath(path, top)}")
            elif is_database(path):
                name = os.path.relpath(path, top) if path != top else "."
                said[n]["good" if save(path, f"/out/{n}/{name if name != '.' else 'file'}") else "bad"].append(name)
    return said


if __name__ == "__main__":
    if sys.argv[1:] == ["back"]:
        back(json.loads(sys.stdin.read()))
        sys.exit()
    print(json.dumps(main(json.loads(sys.stdin.read()))))
