"""The files of an app: what is damaged in its settings folder, and how it gets whole again. Used by the Fix it button, see repair.py.

Everything here works on a folder whose app is stopped, and only after a checked copy was made. Nothing in here knows Docker.
"""
import contextlib
import glob
import json
import os
import re
import shutil
import sqlite3
import stat
import tarfile
import time
import xml.etree.ElementTree as xml
import zipfile

BASE = re.compile(r"\.(db|sqlite|sqlite3)$", re.I)
SETTINGS = re.compile(r"\.(xml|json|ya?ml|ini|conf|toml|php)$", re.I)
LEFT = {"lockfile", "ipc-socket", ".ha_run.lock", "postmaster.pid"}  # what a program that did not stop well leaves behind, and then takes for another copy of itself
SKIP = {"cache", "Cache", "metadata", "MediaCover", "logs", "log", "Logs", "transcode", "transcodes", "backups", "Backups", "backup", "node_modules", "models", "resources", "media", "custom_components", "www", "apps", "custom_apps"}
FEW = 400  # files that are looked at


def files(top, deep=3):
    """What lies in the first folders of an app. The big ones with pictures and texts are left out."""
    out = []
    for here, folders, names in os.walk(top):
        level = here[len(top):].count("/")
        folders[:] = [] if level >= deep else sorted(d for d in folders if d not in SKIP and not os.path.islink(os.path.join(here, d)))
        out += [os.path.join(here, n) for n in sorted(names) if not os.path.islink(os.path.join(here, n))]
        if len(out) > FEW * 10:
            break
    return out


# ---- Databases ----

def well(path, seconds=60):
    """Is this SQLite database whole? None when it is not one."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    if not head:
        return None  # a program makes a new one out of an empty file
    if head != b"SQLite format 3\0":
        return False if head.strip(b"\0") == b"" else None  # only zeros: a power cut came while it was written. Other databases also call themselves .db
    end = time.time() + seconds
    try:
        with contextlib.closing(sqlite3.connect(path, timeout=5)) as db:
            db.set_progress_handler(lambda: time.time() > end, 100000)
            said = db.execute("PRAGMA quick_check(1)").fetchone()
            return bool(said) and said[0] == "ok"
    except sqlite3.OperationalError as e:
        return None if re.search(r"interrupted|locked|no such (module|tokenizer|collation)|unable to open", str(e)) else False
    except sqlite3.DatabaseError as e:
        return None if "no such" in str(e) else False


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def rows_of(db, table):
    """Every row that can be read, from the front and then from the back up to the damaged place. Yields (number or None, row)."""
    name, seen = quoted(table), None
    try:
        for n, *row in db.execute(f"SELECT rowid, * FROM {name} ORDER BY rowid"):
            seen = n
            yield n, row
        return
    except sqlite3.OperationalError as e:
        if "no such column: rowid" in str(e):
            with contextlib.suppress(sqlite3.DatabaseError):
                for row in db.execute(f"SELECT * FROM {name}"):
                    yield None, row
                return
            raise Hole(table) from None
    except sqlite3.DatabaseError:
        pass
    back = []
    with contextlib.suppress(sqlite3.DatabaseError):
        for n, *row in db.execute(f"SELECT rowid, * FROM {name} ORDER BY rowid DESC"):
            if seen is not None and n <= seen:
                break
            back.append((n, row))
    yield from reversed(back)
    raise Hole(table)


class Hole(Exception):
    """A part of a table can't be read any more."""


def rescue(path):
    """Writes everything that can still be read into a new database next to it. Returns (path of the new one, [tables with a hole]) or None."""
    new, holes = f"{path}.rescued", []
    with contextlib.suppress(OSError):
        os.unlink(new)
    try:
        with contextlib.closing(sqlite3.connect(path, timeout=5)) as old, contextlib.closing(sqlite3.connect(new)) as db:
            old.text_factory = bytes  # a damaged text must not stop the rest
            say = lambda q: [[x.decode(errors="replace") if isinstance(x, bytes) else x for x in r] for r in old.execute(q)]  # noqa: E731
            things = say("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL")
            for word in ("page_size", "auto_vacuum", "user_version", "application_id"):
                db.execute(f"PRAGMA {word} = {int(old.execute(f'PRAGMA {word}').fetchone()[0])}")
            virtual = [n for t, n, q in things if t == "table" and re.match(r"create\s+virtual", q, re.I)]
            inner = {n for t, n, _ in things for v in virtual if t == "table" and n.startswith(f"{v}_")}
            db.execute("PRAGMA foreign_keys = OFF")
            for t, n, q in things:
                if t == "table" and n not in inner and not n.startswith("sqlite_"):
                    db.execute(q)
            for t, n, _ in things:
                if t != "table" or n in virtual:
                    continue
                if n in inner:
                    db.execute(f"DELETE FROM {quoted(n)}")
                try:
                    count = len(old.execute(f"PRAGMA table_info({quoted(n)})").fetchall())
                    asked = ", ".join(f"typeof({quoted(c)})" for c in [r[1].decode() if isinstance(r[1], bytes) else r[1] for r in old.execute(f"PRAGMA table_info({quoted(n)})")])
                    marks = ", ".join("?" * count)
                    whole = not re.search(r"without\s+rowid", next(q for t2, n2, q in things if n2 == n and t2 == "table"), re.I)
                    for number, row in rows_of(old, n):
                        if any(isinstance(x, bytes) for x in row):
                            kinds = old.execute(f"SELECT {asked} FROM {quoted(n)} WHERE rowid = ?", (number,)).fetchone() if number is not None else [b"text"] * count
                            kinds = [k.decode() if isinstance(k, bytes) else k for k in kinds]
                            row = [x.decode(errors="replace") if isinstance(x, bytes) and k == "text" else x for x, k in zip(row, kinds)]
                        if whole and number is not None and not has_rowid(db, n):
                            db.execute(f"INSERT OR REPLACE INTO {quoted(n)} (rowid, {names(db, n)}) VALUES (?, {marks})", (number, *row))
                        else:
                            db.execute(f"INSERT OR REPLACE INTO {quoted(n)} VALUES ({marks})", row)
                except (Hole, sqlite3.DatabaseError):
                    holes.append(n)
            with contextlib.suppress(sqlite3.DatabaseError):
                for name, number in say("SELECT name, seq FROM sqlite_sequence"):
                    db.execute("DELETE FROM sqlite_sequence WHERE name = ?", (name,))
                    db.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (name, number))
            for v in virtual:  # a register of words can be written again from the texts
                if any(h.startswith(f"{v}_") for h in holes):
                    with contextlib.suppress(sqlite3.DatabaseError):
                        db.execute(f"INSERT INTO {quoted(v)} ({quoted(v)}) VALUES ('rebuild')")
                        holes = [h for h in holes if not h.startswith(f"{v}_") or h.endswith("_content")]
            for t, n, q in things:
                if t != "table":
                    try:
                        db.execute(q)
                    except sqlite3.DatabaseError:
                        if t != "index" or "unique" not in q.lower():
                            holes.append(n)
            db.commit()
            if old.execute("PRAGMA journal_mode").fetchone()[0] in ("wal", b"wal"):
                db.execute("PRAGMA journal_mode = WAL")
    except (sqlite3.DatabaseError, OSError, StopIteration, UnicodeError):
        with contextlib.suppress(OSError):
            os.unlink(new)
        return None
    return (new, holes) if well(new) else None


def names(db, table):
    return ", ".join(quoted(r[1]) for r in db.execute(f"PRAGMA table_info({quoted(table)})"))


def has_rowid(db, table):
    """Does a column of the table stand for its row number itself?"""
    return any(str(r[2]).upper() == "INTEGER" and r[5] == 1 for r in db.execute(f"PRAGMA table_info({quoted(table)})")) and sum(1 for r in db.execute(f"PRAGMA table_info({quoted(table)})") if r[5]) == 1


def trade(new, path):
    """Puts a file in the place of another one, with the same owner."""
    was = os.stat(path) if os.path.exists(path) else os.stat(os.path.dirname(path))
    os.chown(new, was.st_uid, was.st_gid)
    os.chmod(new, stat.S_IMODE(was.st_mode) if os.path.exists(path) else 0o600)
    os.replace(new, path)
    for tail in ("-wal", "-shm", "-journal"):
        with contextlib.suppress(OSError):
            os.unlink(path + tail)


def heal_base(path, copies):
    """Returns what was done, in words, or None when nothing helped. copies: [(when, read)] of the same file, the newest first."""
    name = os.path.basename(path)
    with contextlib.suppress(sqlite3.DatabaseError), contextlib.closing(sqlite3.connect(path, timeout=5)) as db:
        db.execute("REINDEX")
        db.commit()
    if well(path):
        return f"Its database {name} was damaged in its register only. It is whole again, and nothing is missing."
    got = rescue(path)
    if got and not got[1]:
        trade(got[0], path)
        return f"Its database {name} was damaged. Everything in it could be read, so nothing is missing."
    for when, read in copies:
        if got and fill(got[0], got[1], path, read):
            trade(got[0], path)
            return f"Its database {name} was damaged. What could not be read any more came from the copy of {when_text(when)}. The rest is as new as before."
        if old_one(path, read):
            with contextlib.suppress(OSError):
                os.unlink(f"{path}.rescued")
            return f"Its database {name} was damaged. The copy from {when_text(when)} is back in place. What changed in the app since then is missing."
    if got:
        trade(got[0], path)
        return f"Its database {name} was damaged. Most of it could be read. Parts are missing here: {', '.join(got[1][:4])}{' and others' if len(got[1]) > 4 else ''}."
    return None


def fill(new, holes, path, read):
    """Takes the rows that could not be read from an older copy. Says whether that worked for all of them."""
    old = f"{path}.older"
    try:
        with open(old, "wb") as f:
            read(f)
        if not well(old):
            return False
        with contextlib.closing(sqlite3.connect(new)) as db:
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute("ATTACH ? AS old", (old,))
            for t in holes:
                now, was = ([r[1] for r in db.execute(f"PRAGMA {where}table_info({quoted(t)})")] for where in ("", "old."))
                if not now or set(now) - set(was):
                    return False
                columns, whole = ", ".join(map(quoted, now)), not has_rowid(db, t) and "without rowid" not in db.execute("SELECT lower(sql) FROM sqlite_master WHERE name = ?", (t,)).fetchone()[0]
                row = "rowid, " if whole else ""
                db.execute(f"INSERT OR IGNORE INTO {quoted(t)} ({row}{columns}) SELECT {row}{columns} FROM old.{quoted(t)}")
            db.commit()
            db.execute("DETACH old")
        return bool(well(new))
    except (OSError, KeyError, zipfile.BadZipFile, tarfile.TarError, EOFError, ValueError, TypeError, sqlite3.DatabaseError):
        return False
    finally:
        with contextlib.suppress(OSError):
            os.unlink(old)


def old_one(path, read):
    """Puts an older copy in place when it is whole."""
    new = f"{path}.older"
    try:
        with open(new, "wb") as f:
            read(f)
        good = well(new) if BASE.search(path) else fine(new, path)
        if good:
            trade(new, path)
        return bool(good)
    except (OSError, KeyError, zipfile.BadZipFile, tarfile.TarError, EOFError, ValueError):
        return False
    finally:
        for tail in ("", "-wal", "-shm"):
            with contextlib.suppress(OSError):
                os.unlink(new + tail)


def when_text(when):
    t = time.localtime(when)
    return f"{t.tm_mday} {time.strftime('%B %Y, %H:%M', t)}"


# ---- Settings ----

def fine(path, called=None):
    """Can the app read this settings file? Empty and cut off files are what a power cut or a full disk leaves behind."""
    called = called or path
    try:
        if os.path.getsize(path) > 5_000_000:
            return True
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return True
    if data and not data.strip(b"\0"):
        return False
    if b"\0\0\0\0" in data:
        return False
    text = data.decode("utf-8-sig", "replace").strip()
    try:
        if called.lower().endswith(".xml"):
            xml.fromstring(text.encode())
        elif called.lower().endswith(".json") and not re.search(r"^\s*(//|/\*)", text, re.M):
            json.loads(text)
    except (ValueError, xml.ParseError):
        return False
    return bool(text)


def ill(top, copies):
    """[path] of settings that no program can read. An empty file only counts when an older copy has something in it, or when it can never be empty."""
    out = []
    for path in files(top):
        if SETTINGS.search(path) and not fine(path):
            with open(path, "rb") as f:
                empty = not f.read(4096).strip()
            if not empty or path.lower().endswith((".xml", ".json")) or any(True for _ in copies(path)):
                out.append(path)
    return out[:20]


# ---- Older copies ----

def spare(path, top, tars):
    """Older copies of one file, the newest first: [(when, read)]. tars: the copies that OneClickarr made, which have the app's folder in them."""
    out, name, inside = [], os.path.basename(path), os.path.relpath(path, os.path.dirname(top))

    def from_tar(tar):
        def read(to):
            with tarfile.open(tar) as t:
                shutil.copyfileobj(t.extractfile(inside), to)
        return read

    def from_zip(pack, member):
        def read(to):
            with zipfile.ZipFile(pack) as z, z.open(member) as f:
                shutil.copyfileobj(f, to)
        return read

    def from_file(other):
        def read(to):
            with open(other, "rb") as f:
                shutil.copyfileobj(f, to)
        return read
    for tar in tars:
        with contextlib.suppress(OSError, tarfile.TarError, KeyError), tarfile.open(tar) as t:
            if t.getmember(inside).size:
                out.append((os.path.getmtime(tar), from_tar(tar)))
    for sub in ("Backups", "backups", "backup", "config/backups", "metadata/backups", "config/data/backups", "data/backups"):  # the ones that the apps make themselves
        for pack in glob.glob(f"{glob.escape(top)}/{sub}/**/*", recursive=True):
            when = os.path.getmtime(pack) if os.path.isfile(pack) else 0
            if when and zipfile.is_zipfile(pack):
                with contextlib.suppress(OSError, zipfile.BadZipFile), zipfile.ZipFile(pack) as z:
                    member = next((m for m in z.namelist() if m == inside.partition("/")[2]), None) or next((m for m in z.namelist() if os.path.basename(m) == name), None)
                    if member:
                        out.append((when, from_zip(pack, member)))
            elif when and re.fullmatch(re.escape(name.rsplit(".", 1)[0]) + r"\.(backup|bak)?.*" + re.escape(name.rsplit(".", 1)[-1]), os.path.basename(pack)):
                out.append((when, from_file(pack)))
    for other in glob.glob(f"{glob.escape(path)}-20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]"):  # Plex keeps some next to the real one
        out.append((os.path.getmtime(other), from_file(other)))
    return sorted(out, key=lambda c: -c[0])


# ---- What was left behind, and who may read ----

def leftovers(top):
    """Marks of a program that is not running any more. Only asked while the app is stopped."""
    return [p for p in files(top, 4) if os.path.basename(p) in LEFT or p.endswith(".pid")]


def give_back(top, uid=None, gid=None):
    """Gives files that belong to somebody else back to the app. Without uid it goes by the owner that most of its files have. Returns how many."""
    everything, owners = [], {}
    for here, folders, names_ in os.walk(top):
        for n in (*folders, *names_):
            path = os.path.join(here, n)
            with contextlib.suppress(OSError):
                s = os.lstat(path)
                everything.append((path, s))
                owners[(s.st_uid, s.st_gid)] = owners.get((s.st_uid, s.st_gid), 0) + 1
    if not owners:
        return 0
    if uid is None:
        (uid, gid), many = max(owners.items(), key=lambda o: o[1])
        if many * 2 < len(everything):  # nobody knows whose they are
            return 0
    count = 0
    for path, s in [(top, os.lstat(top)), *everything]:
        want = 0o700 if stat.S_ISDIR(s.st_mode) else 0o600
        with contextlib.suppress(OSError):
            if s.st_uid != uid:
                os.lchown(path, uid, gid)
                count += 1
            if not stat.S_ISLNK(s.st_mode) and s.st_mode & want != want:
                os.chmod(path, stat.S_IMODE(s.st_mode) | want)
                count += 1
    return count


def strange(top, uid):
    """Is there something in the first folders that its app may not use?"""
    for path in [top, *(os.path.join(top, n) for n in os.listdir(top))]:
        with contextlib.suppress(OSError):
            s = os.lstat(path)
            if s.st_uid != uid and not stat.S_ISLNK(s.st_mode) and not s.st_mode & 0o002:
                return True
    return False


def old_logs(top, age=3 * 86400):
    """Room that texts nobody reads any more take: deletes logs older than some days. Returns the bytes."""
    got = 0
    for here, _, names_ in os.walk(top):
        if os.path.basename(here).lower() in ("logs", "log", "crash reports", "transcode", "transcodes"):
            for n in names_:
                path = os.path.join(here, n)
                with contextlib.suppress(OSError):
                    s = os.lstat(path)
                    if stat.S_ISREG(s.st_mode) and time.time() - s.st_mtime > age:
                        os.unlink(path)
                        got += s.st_blocks * 512
    return got
