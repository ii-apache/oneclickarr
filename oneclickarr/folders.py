"""Makes the media folders. Runs in a short-lived container that sees nothing but the chosen folder (/x)."""
import contextlib
import json
import os
import stat
import sys
import time

PART = ".oneclickarr-part"
MEDIA = ("movies", "tv", "anime", "music", "books", "comics", "audiobooks", "podcasts")
WANTED = [".oneclickarr-trash"] + [f"media/{k}" for k in MEDIA] + ["photos"] + [f"downloads/{t}/{k}" for t in ("torrents", "usenet") for k in ("movies", "tv", "music", "books", "incomplete")]


def main(uid, gid, extra):
    made = []
    for path in WANTED + extra:
        so_far = "/x"
        for piece in path.split("/"):
            so_far += "/" + piece
            if not os.path.isdir(so_far):
                os.mkdir(so_far, 0o775)
                made.append(so_far)
    if not os.path.isdir("/x/cloud"):  # Nextcloud's own user keeps its files here
        os.mkdir("/x/cloud", 0o770)
        with contextlib.suppress(OSError):  # a network drive says itself who owns what
            os.chown("/x/cloud", 33, 33)
    for path in made:  # only folders made here: what was there before keeps its owner
        try:
            os.chown(path, uid, gid)
            os.chmod(path, 0o775)
        except OSError:
            pass  # some network drives decide this themselves; the test below tells whether it works
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    for path in ("media/movies", "downloads/torrents"):
        test = f"/x/{path}/.oneclickarr-test"
        with open(test, "w"):
            pass
        os.unlink(test)


def become(uid, gid):
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)


def base(uid, gid, path):
    """Makes one folder on a drive, with the folders above it."""
    so_far = "/x"
    for piece in path.split("/"):
        so_far += "/" + piece
        if not os.path.isdir(so_far):
            os.mkdir(so_far, 0o775)
            with contextlib.suppress(OSError):  # Nextcloud (33) refuses a folder that others can read
                os.chown(so_far, uid, gid)
                os.chmod(so_far, 0o770 if uid == 33 else 0o775)


def probe(uid, gid):
    """Is this drive any good? Tells how much room it has, and whether the apps can write there."""
    room = os.statvfs("/x")
    if os.stat("/x").st_uid == 0 and not [n for n in os.listdir("/x") if n != "lost+found"]:  # a new, empty disk
        with contextlib.suppress(OSError):
            os.chown("/x", uid, gid)
    become(uid, gid)
    test = "/x/.oneclickarr-test"
    try:
        with open(test, "w", encoding="ascii"):
            pass
        os.unlink(test)
        write = True
    except OSError:
        write = False
    return {"free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize, "write": write, "folders": look("")[:12]}


def speed(uid, gid):
    """How fast this drive writes and reads, in bytes a second. Takes at most some 8 seconds for each."""
    become(uid, gid)
    test, piece, size = "/x/.oneclickarr-speed", os.urandom(8 << 20), 0
    try:
        began = time.monotonic()
        with open(test, "wb", buffering=0) as f:
            while time.monotonic() - began < 6 and size < 1 << 30:
                size += f.write(piece)
            os.fsync(f.fileno())
            write = size / (time.monotonic() - began)
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # or it would come from this computer's memory
        began, got = time.monotonic(), 0
        with open(test, "rb", buffering=0) as f:
            while time.monotonic() - began < 8 and (part := f.read(8 << 20)):
                got += len(part)
        return {"write": int(write), "read": int(got / (time.monotonic() - began))}
    finally:
        with contextlib.suppress(OSError):
            os.unlink(test)


def weigh(top):
    """How many bytes are in a folder."""
    total = 0
    for at, folders, names in os.walk(top):
        folders[:] = [f for f in folders if f != ".oneclickarr-trash"]
        for name in names:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(at, name)).st_size
    return total


def mine(uid, gid):
    """Hands everything in a folder over to the person."""
    for at, folders, names in os.walk("/x"):
        for path in [at, *(os.path.join(at, n) for n in names)]:
            with contextlib.suppress(OSError):
                os.chown(path, uid, gid, follow_symlinks=False)


def look(path):
    with os.scandir(os.path.join("/x", path)) as found:
        return sorted((e.name for e in found if not e.name.startswith((".", "lost+found", "@", "#")) and e.is_dir(follow_symlinks=False)), key=str.lower)[:500]


def place(uid, gid):
    """A folder that was there already, for example one full of movies. Says "read" or "none" when the apps can do less than write."""
    if os.stat("/x").st_uid == 0 and not os.listdir("/x"):  # new and empty: it can be handed over without a worry
        os.chown("/x", uid, gid)
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    try:
        inside = [e.path for e in os.scandir("/x") if e.is_dir(follow_symlinks=False)][:300]
    except OSError:
        return "none"
    return "write" if all(os.access(p, os.W_OK | os.X_OK) for p in ["/x", *inside]) else "read"


def things(top):
    """Every file below a folder, as paths from there. The trash and half uploads stay behind."""
    for at, folders, names in os.walk(top):
        folders[:] = [f for f in folders if f != ".oneclickarr-trash"]
        for name in names + [f for f in folders if os.path.islink(os.path.join(at, f))]:
            if not name.endswith(PART):
                yield os.path.relpath(os.path.join(at, name), top)


def same(old, new):
    """Has this file arrived? Looks at the size and at the beginning, the middle and the end."""
    try:
        a, b = os.lstat(old), os.lstat(new)
        if stat.S_IFMT(a.st_mode) != stat.S_IFMT(b.st_mode) or a.st_size != b.st_size:
            return False
        if stat.S_ISLNK(a.st_mode):
            return os.readlink(old) == os.readlink(new)
        with open(old, "rb") as f, open(new, "rb") as g:
            for at in (0, a.st_size // 2, max(0, a.st_size - (1 << 20))):
                f.seek(at)
                g.seek(at)
                if f.read(1 << 20) != g.read(1 << 20):
                    return False
        return True
    except OSError:
        return False


def names_for(path):
    """'Film.mkv', 'Film (2).mkv', 'Film (3).mkv' ..."""
    yield path
    stem, end = os.path.splitext(path)
    for n in range(2, 1000):
        yield f"{stem} ({n}){end}"


def arrived(old, new):
    """The copy of this file, or None."""
    for name in names_for(new):
        if not os.path.lexists(name):
            return None
        if same(old, name):
            return name
    return None


def look_alike(old, new):
    """As much of the owner, rights and date as the other drive can keep."""
    info = os.lstat(old)
    with contextlib.suppress(OSError):
        os.chown(new, info.st_uid, info.st_gid, follow_symlinks=False)
    if not stat.S_ISLNK(info.st_mode):
        with contextlib.suppress(OSError):
            os.chmod(new, stat.S_IMODE(info.st_mode))
            os.utime(new, (info.st_atime, info.st_mtime))


def carry(clear, source="/from", target="/x"):
    """Copies everything from one place to the other, and says how far it is. With clear, what has arrived is then taken away.

    Nothing that is there already is written over: a file with the same name and other contents gets a number.
    """
    paths = sorted(things(source))
    todo = [p for p in paths if not arrived(os.path.join(source, p), os.path.join(target, p))]
    need = sum(os.lstat(os.path.join(source, p)).st_size for p in todo)
    room = os.statvfs(target)
    free = room.f_bavail * room.f_frsize
    if need > free:
        raise OSError(28, f"There is not enough room there. It needs {(need - free) / 1e9:.1f} GB more")
    for at, folders, _ in os.walk(source):
        folders[:] = [f for f in folders if f != ".oneclickarr-trash" and not os.path.islink(os.path.join(at, f))]
        for f in folders:
            here, there = os.path.join(at, f), os.path.join(target, os.path.relpath(os.path.join(at, f), source))
            if not os.path.isdir(there):
                os.mkdir(there, 0o775)
                look_alike(here, there)
    done, said = 0, 0
    for p in todo:
        old = os.path.join(source, p)
        if not os.path.lexists(old):
            continue  # an app took it away meanwhile
        new = next(n for n in names_for(os.path.join(target, p)) if not os.path.lexists(n))
        if os.path.islink(old):
            os.symlink(os.readlink(old), new)
            continue
        with open(old, "rb") as f, open(new + PART, "wb") as t:
            while piece := f.read(4 << 20):
                t.write(piece)
                done += len(piece)
                if time.time() - said > 1:
                    said = time.time()
                    print(int(100 * done / max(need, 1)), flush=True)
        os.replace(new + PART, new)
        look_alike(old, new)
    if clear:
        os.sync()
        for p in paths:
            old = os.path.join(source, p)
            if os.path.lexists(old) and arrived(old, os.path.join(target, p)):
                os.unlink(old)
        for at, folders, _ in os.walk(source, topdown=False):
            for f in folders:
                with contextlib.suppress(OSError):  # not empty: something in it did not arrive
                    os.rmdir(os.path.join(at, f))
    return sum(1 for _ in things(source))


if __name__ == "__main__":
    try:
        if sys.argv[3] == "count":
            print(json.dumps([len([n for n in os.listdir(p) if not n.startswith((".", "lost+found"))]) for p in ("/from", "/x")]))
            sys.exit(0)
        if sys.argv[3] == "carry":
            print("left", carry(sys.argv[4] == "clear"))
            sys.exit(0)
        if sys.argv[3] == "place":
            print(place(int(sys.argv[1]), int(sys.argv[2])))
            sys.exit(0)
        if sys.argv[3] == "probe":
            print(json.dumps(probe(int(sys.argv[1]), int(sys.argv[2]))))
            sys.exit(0)
        if sys.argv[3] == "sizes":
            print(json.dumps({k: weigh(f"/x/{k}") for k in os.listdir("/x")}))
            sys.exit(0)
        if sys.argv[3] == "room":
            room = os.statvfs("/x")
            print(json.dumps({"free": room.f_bavail * room.f_frsize, "size": room.f_blocks * room.f_frsize}))
            sys.exit(0)
        if sys.argv[3] == "mine":
            mine(int(sys.argv[1]), int(sys.argv[2]))
            sys.exit(0)
        if sys.argv[3] == "speed":
            print(json.dumps(speed(int(sys.argv[1]), int(sys.argv[2]))))
            sys.exit(0)
        if sys.argv[3] == "look":
            print(json.dumps(look(sys.argv[4])))
            sys.exit(0)
        if sys.argv[3] == "base":
            base(int(sys.argv[1]), int(sys.argv[2]), sys.argv[4])
            sys.exit(0)
        main(int(sys.argv[1]), int(sys.argv[2]), json.loads(sys.argv[3]))
    except OSError as e:
        print(f"{e.strerror}: {(e.filename or '').replace('/x', '', 1) or 'the folder itself'}")
        sys.exit(3)
