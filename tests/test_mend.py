"""Repairing, copying and looking: the parts that have to be right on the worst day. Nothing here needs Docker."""
import contextlib
import os
import re
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from oneclickarr import begin, catalog, come, connect, dns, drives, engine, extras, fresh, heal, keep, outsiders, repair, safe, single, still  # noqa: E402, F401  catalog comes first


class Room(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.at = place.name

    def file(self, name, content=""):
        path = os.path.join(self.at, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())
        return path

    def base(self, name="app.db", rows=3000):
        path = os.path.join(self.at, name)
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE films (id INTEGER PRIMARY KEY, title TEXT, year INTEGER)")
            db.execute("CREATE INDEX by_title ON films (title)")
            db.execute("CREATE TABLE people (name TEXT)")
            db.executemany("INSERT INTO films (title, year) VALUES (?, ?)", ((f"Film number {n} " + "x" * 60, 1950 + n % 70) for n in range(rows)))
            db.execute("INSERT INTO people VALUES ('Ann')")
            db.commit()
        return path

    def rows(self, path, table="films"):
        with contextlib.closing(sqlite3.connect(path)) as db:
            return db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()


class Databases(Room):
    def test_whole_or_not(self):
        self.assertIs(heal.well(self.base()), True)
        self.assertIsNone(heal.well(self.file("empty.db")))
        self.assertIsNone(heal.well(self.file("other.db", "something else entirely")))
        self.assertIs(heal.well(self.file("zeros.db", bytes(4096))), False)
        self.assertIsNone(heal.well(os.path.join(self.at, "not-there.db")))

    def hurt(self, path, table):
        """Breaks one page in the middle of a table"""
        with contextlib.closing(sqlite3.connect(path)) as db:
            size = db.execute("PRAGMA page_size").fetchone()[0]
            count = db.execute("PRAGMA page_count").fetchone()[0]
        with open(path, "rb") as f:
            data = f.read()
        want = b"Film number 1500 "
        page = next(n for n in range(1, count) if data[n * size] == 13 and want in data[n * size:(n + 1) * size])
        with open(path, "r+b") as f:
            f.seek(page * size)
            f.write(b"\xff" * size)

    def test_hole_is_filled_from_the_copy(self):
        path = self.base()
        before = self.rows(path)
        with open(path, "rb") as f:
            copy = f.read()
        with contextlib.closing(sqlite3.connect(path)) as db:  # newer than the copy
            db.execute("INSERT INTO films (title, year) VALUES ('Only here', 2026)")
            db.commit()
        self.hurt(path, "films")
        self.assertIs(heal.well(path), False)
        said = heal.heal_base(path, [(time.time(), lambda to: to.write(copy))])
        self.assertIn("came from the copy", said)
        after = self.rows(path)
        self.assertEqual(after[:3000], before)
        self.assertEqual(after[-1][1], "Only here")
        self.assertIs(heal.well(path), True)

    def test_hole_without_a_copy_is_told(self):
        path = self.base()
        self.hurt(path, "films")
        said = heal.heal_base(path, [])
        self.assertIn("Parts are missing here: films", said)
        self.assertGreater(len(self.rows(path)), 2500)
        self.assertEqual(self.rows(path, "people"), [("Ann",)])

    def test_nothing_left_and_no_copy(self):
        path = self.file("app.db", b"SQLite format 3\0" + b"\xff" * 8000)
        self.assertIsNone(heal.heal_base(path, []))
        with open(path, "rb") as f:
            self.assertTrue(f.read().startswith(b"SQLite format 3"))  # left as it was


class Settings(Room):
    def test_what_a_program_can_read(self):
        for name, content, good in (("a.json", '{"a": 1}', True), ("b.json", '{"a": ', False), ("c.xml", "<A><B>1</B></A>", True), ("d.xml", "<A><B>1</B>", False), ("e.ini", bytes(300), False),
                                    ("f.json", "// words\n{}", True), ("g.yml", "a: 1", True), ("h.json", "", False), ("i.conf", b"abc" + bytes(40) + b"def", False), ("j.json", b"\xef\xbb\xbf{}", True)):
            with self.subTest(name):
                self.assertIs(heal.fine(self.file(name, content)), good)

    def test_an_empty_file_can_be_meant_so(self):
        self.file("app/notes.conf")
        self.file("app/config.xml")
        found = heal.ill(os.path.join(self.at, "app"), lambda p: [])
        self.assertEqual([os.path.basename(p) for p in found], ["config.xml"])
        self.assertEqual(len(heal.ill(os.path.join(self.at, "app"), lambda p: [1])), 2)

    def test_old_texts_go_but_nothing_else(self):
        old = [self.file("app/logs/old.txt", "x" * 100), self.file("app/config/old.txt", "x" * 100)]
        new = self.file("app/logs/new.txt", "x" * 100)
        for p in old:
            os.utime(p, (1, 1))
        self.assertGreater(heal.old_logs(os.path.join(self.at, "app")), 0)
        self.assertEqual([os.path.exists(p) for p in (*old, new)], [False, True, True])

    def test_signs(self):
        first = lambda text: (repair.signs(text) or [(None,)])[0][0]  # noqa: E731
        self.assertEqual(first("write /config/x: no space left on device"), "space")
        self.assertEqual(first("sqlite3.DatabaseError: database disk image is malformed"), "broken")
        self.assertEqual(first("Error: listen EADDRINUSE: address already in use :::8080"), "port")
        self.assertEqual(first("System.UnauthorizedAccessException: Access to the path '/config' is denied."), "rights")
        self.assertEqual(first("exec /init: exec format error"), "chip")
        self.assertIsNone(first("[Info] Everything is fine\nListening on port 80"))
        self.assertEqual([k for k, _ in repair.signs("permission denied\nout of memory")], ["memory", "rights"])  # the newest first


class Careful(Room):
    def test_a_power_cut_leaves_the_one_before(self):
        path = os.path.join(self.at, "state.json")
        safe.write(path, '{"n": 1}')
        safe.write(path, '{"n": 2}')
        self.assertEqual(safe.read(path), {"n": 2})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.file("state.json", '{"n": ')
        self.assertEqual(safe.read(path), {"n": 1})
        with self.assertRaises(FileNotFoundError):
            safe.read(os.path.join(self.at, "never"))

    def test_all_broken_is_not_the_same_as_new(self):
        self.file("state.json", "")
        with self.assertRaises(ValueError):
            safe.read(os.path.join(self.at, "state.json"))

    def test_a_database_in_use_is_copied_whole(self):
        path, out = self.base(), os.path.join(self.at, "out", "app.db")
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("INSERT INTO people VALUES ('Ben')")
            db.commit()
            self.assertTrue(still.is_database(path))
            self.assertTrue(still.save(path, out))
        self.assertEqual(self.rows(out, "people"), [("Ann",), ("Ben",)])
        self.assertFalse(still.is_database(self.file("no.db", "x" * 512)))
        self.assertFalse(still.save(self.file("broken.db", b"SQLite format 3\0" + b"\xff" * 8176), os.path.join(self.at, "out", "b.db")))
        self.assertFalse(os.path.exists(os.path.join(self.at, "out", "b.db")))


class Others(Room):
    def test_which_folder_of_a_container_holds_settings(self):
        os.makedirs(f"{self.at}/srv/app")
        seen = {"/mnt/nas": "nfs4", "/": "ext4"}
        see = lambda **m: outsiders.judge({"Type": "bind", **m}, ["/srv/films"], seen)  # noqa: E731
        with mock.patch.object(outsiders, "HOST", self.at):
            self.assertIsNone(see(Source="/srv/app"))
            self.assertEqual(see(Source="/srv/films/new"), "media")
            self.assertNotEqual(see(Source="/srv/filmsold"), "media")  # only its name begins the same
            self.assertEqual(see(Source="/mnt/nas/x"), "far")
            self.assertEqual(see(Source="/var/run/docker.sock"), "system")
            self.assertEqual(see(Source="/"), "system")
            self.assertEqual(outsiders.judge({"Type": "volume", "Source": "/srv/app", "Name": "v"}, [], seen, {"v": {"type": "nfs"}}), "far")

    def test_databases(self):
        for image, kind in (("postgres:16", "postgres"), ("mariadb:11@sha256:aa", "mariadb"), ("prom/mysqld-exporter", None), ("mongo-express", None), ("linuxserver/sonarr", None)):
            with self.subTest(image):
                self.assertEqual(outsiders.server_kind(image) and image.startswith(kind or "-"), True if kind else None)

    def test_versions_that_were_chosen(self):
        for image, yes in (("app", False), ("app:latest", False), ("app:16", False), ("app:1.2.3", True), ("app@sha256:aa", True), ("registry:5000/app", False), ("app:v2.0.1-alpine", True), ("app:2026-01-02", True)):
            with self.subTest(image):
                self.assertIs(fresh.fixed(image), yes)
        self.assertEqual(fresh.slug("My shop (new)"), "my-shop-new")

    def test_does_a_name_work(self):
        a = lambda n: types.SimpleNamespace(status=n)  # noqa: E731
        self.assertIsNone(fresh.same_answer(None, a(200)))
        for plain, named, good in ((200, 200, True), (302, 200, True), (401, 401, True), (200, 403, False), (200, 502, False), (400, 400, False), (404, 404, True)):
            with self.subTest(f"{plain} {named}"):
                self.assertIs(fresh.same_answer(a(plain), a(named)), good)

    def test_two_of_the_same_kind(self):
        name = lambda *n: come.best([{"name": x} for x in n], "sonarr")["name"]  # noqa: E731
        self.assertEqual(name("sonarr-4k", "sonarr"), "sonarr")
        self.assertEqual(name("media-sonarr-1", "sonarr-anime"), "media-sonarr-1")
        for text, yes in (("Up 3 seconds", False), ("Up About a minute", False), ("Up Less than a second", False), ("Up 5 minutes", True), ("Up 2 days (healthy)", True), ("Restarting (1) 3 seconds ago", False), ("Exited (0) 2 days ago", False)):
            with self.subTest(text):
                self.assertIs(come.settled(text), yes)


class Asking(unittest.TestCase):
    def server(self, answer):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        s.settimeout(3)
        self.addCleanup(s.close)

        def run():
            with contextlib.suppress(OSError):
                got, who = s.recvfrom(2048)
                back = answer(got)
                if back:
                    s.sendto(back, who)
        threading.Thread(target=run, daemon=True).start()
        return s.getsockname()[1]

    def test_dns(self):
        reply = lambda got, flags, count: struct.pack("!6H", struct.unpack("!H", got[:2])[0], flags, 1, count, 0, 0) + got[12:]  # noqa: E731
        ask = lambda answer, name=None: dns.answers("127.0.0.1", name, self.server(answer), 0.5)  # noqa: E731
        self.assertIsNotNone(ask(lambda g: reply(g, 0x8180, 1), "example.com"))
        self.assertIsNone(ask(lambda g: reply(g, 0x8180, 0), "example.com"))
        self.assertIsNone(ask(lambda g: reply(g, 0x8183, 0), "example.com"))
        self.assertIsNotNone(ask(lambda g: reply(g, 0x8183, 0)))  # "there is no such name" comes from the address books
        self.assertIsNone(ask(lambda g: reply(g, 0x8182, 0)))  # it could not find out
        self.assertIsNone(ask(lambda g: None))
        self.assertIsNone(ask(lambda g: b"abc"))

    def test_all_of_them_encrypted(self):
        self.assertTrue(dns.encrypted(["https://dns.example/dns-query", "[/home/]192.0.2.1", "# 192.0.2.5", ""]))
        self.assertFalse(dns.encrypted(["https://dns.example/dns-query", "192.0.2.1"]))
        self.assertFalse(dns.encrypted([]))
        self.assertFalse(dns.encrypted(["[/home/]192.0.2.1"]))

    def test_one_login_keeps_no_password(self):
        kept = single.scrambled("a good word")
        self.assertNotIn("a good word", kept)
        self.assertTrue(single.fits("a good word", kept))
        self.assertFalse(single.fits("another", kept))
        self.assertFalse(single.fits("a good word", "nonsense"))


class Disks(Room):
    def test_what_mount_says_in_plain_words(self):
        drive = {"kind": "smb", "host": "192.0.2.5", "share": "films"}
        for text in ("mount error(13): Permission denied", "mount error(2): No such file or directory", "needed shared library", "Host is down", "something nobody ever saw"):
            with self.subTest(text):
                self.assertGreater(len(drives.explain(text, drive)), 10)
        self.assertNotEqual(drives.explain("mount error(13): Permission denied", drive), drives.explain("Host is down", drive))

    def test_linux_raid(self):
        text = "Personalities : [raid1] [raid6]\nmd0 : active raid1 sdb1[1] sda1[0]\n      976630464 blocks super 1.2 [2/2] [UU]\n\nmd1 : active raid5 sde[2](F) sdd[1] sdc[0]\n      1953260544 blocks level 5, 512k chunk, algorithm 2 [3/2] [UU_]\n\nunused devices: <none>\n"
        got = {r["name"]: r for r in drives.arrays(text, {})}
        self.assertEqual(sorted(got), ["md0", "md1"])
        self.assertNotEqual(got["md0"], got["md1"])

    def test_the_nas_it_starts_on(self):
        with mock.patch.object(begin, "HOST", self.at):
            self.assertEqual(begin.system(), (None, "/opt"))
            os.makedirs(f"{self.at}/ugreen")
            os.makedirs(f"{self.at}/volume2")
            self.assertEqual(begin.system()[1], "/volume2/docker")
            self.file("etc/passwd", "root:x:0:0:r:/root:/bin/sh\nguest:x:1001:100:g:/:/bin/sh\nann:x:1002:10:a:/home/ann:/bin/sh\nben:x:1005:10:b:/home/ben:/bin/sh\nsvc:x:1000:10:s:/:/usr/sbin/nologin\n")
            self.assertEqual(begin.owner("UGOS"), (1002, 10))
            self.assertEqual(begin.owner("Unraid"), (99, 100))
        at = self.file(".env", "A=1\nB=a=b\n# words\n")
        self.assertEqual(begin.settings(at), {"A": "1", "B": "a=b"})
        self.assertEqual(begin.settings(at + "x"), {})

    def test_the_part_that_has_to_be_there(self):
        for folder, part in (("/opt/oneclickarr", "/opt"), ("/volume1/docker/oneclickarr", "/volume1"), ("/mnt/tank/apps/oneclickarr", "/mnt/tank"), ("/share/Container/oneclickarr", "/share/Container"), ("/mnt", "/mnt")):
            self.assertEqual(begin.big(folder), part)


class Answers(unittest.TestCase):
    def test_what_an_app_says_in_one_sentence(self):
        for text, want in (("<!DOCTYPE html><html><head><title>502 Bad Gateway</title></head>x", "502 Bad Gateway"), ("<html><script>a()</script><h1>No &amp; no</h1></html>", "No & no"), ('{"message": "Not now"}', "Not now"),
                           ("Traceback (most recent call last):\n  File x\nKeyError: 1\n\n", "KeyError: 1"), ('[{"errorMessage": "Bad path"}]', "Bad path"), ("two\n  lines", "two lines"), ("", "")):
            self.assertEqual(connect.plain(text), want)


class NoInternet(unittest.TestCase):
    """The internet is away. Then nothing is wrong with the app, and its link is made later."""

    def test_recyclarr(self):
        said = "[WRN] All references failed: fatal: unable to access 'https://redacted/Guides.git/'\n[ERR] fatal: ambiguous argument 'FETCH_HEAD'"
        with self.assertRaises(connect.Later):
            extras.sync(types.SimpleNamespace(run=lambda *_, **__: (False, said)), "sonarr")
        with self.assertRaises(connect.Snag) as told:
            extras.sync(types.SimpleNamespace(run=lambda *_, **__: (False, "[ERR] No such profile")), "sonarr")
        self.assertNotIsInstance(told.exception, connect.Later)

    def test_flaresolverr(self):
        def arr(app, box, path, how="GET", body=None, **_):
            if how == "POST":
                raise connect.Refused(400, 'Unable to connect to proxy: HTTP request failed: [500:InternalServerError] [POST] at [http://a:8191/v1]')
            return {"indexerproxy": [], "tag": [{"id": 1, "label": "flaresolverr"}], "indexerproxy/schema": [{"implementation": "FlareSolverr", "fields": []}]}[path]
        with mock.patch.object(connect, "arr", arr), self.assertRaises(connect.Later):
            connect.link_flaresolverr(types.SimpleNamespace(url=lambda *_: "http://a:8191"))


class Logins(unittest.TestCase):
    def test_busy_is_not_a_wrong_login(self):
        self.assertIsInstance(connect.strange(connect.Refused(401, "no"), "x"), connect.Stranger)
        self.assertIsInstance(connect.strange(connect.Refused(500, "database is locked"), "x"), connect.Refused)

    def test_a_wrong_login_is_not_tried_again_and_again(self):
        tried = []

        def work(_):
            tried.append(1)
            raise connect.Stranger("x")
        with mock.patch.object(connect.time, "sleep"), self.assertRaises(connect.Stranger):
            connect.attempt(work, None)
        self.assertEqual(len(tried), 2)


class Folders(unittest.TestCase):
    def test_one_text_instead_of_three(self):
        say = "{} and {} do not see the same folder, so they can't hand each other files. To change that, give Radarr the folder {} as {}, in the place where you made it, and press Connect."
        three = [say.format("Radarr", "qBittorrent", "/new/downloads", "/data/downloads"), "Something else.", say.format("Radarr", "SABnzbd", "/new/downloads", "/data/downloads"), say.format("Bazarr", "Radarr", "/new/media/movies", "/data/media/movies")]
        self.assertEqual(connect.fewer_notes(three), ["Radarr does not see the same folders as qBittorrent, SABnzbd and Bazarr, so they can't hand each other files. To change that, give Radarr the folder /new/downloads as /data/downloads and /new/media/movies as /data/media/movies, in the place where you made it, and press Connect.", "Something else."])
        self.assertEqual(connect.fewer_notes(three[:2]), three[:2])

    def test_the_advice_names_the_folder_of_the_other_one(self):
        folders = {"radarr": [{"Source": "/old/data", "Destination": "/data"}], "bazarr": [{"Source": "/new", "Destination": "/data"}]}
        box = types.SimpleNamespace(there=lambda a: {"name": a} if a == "radarr" else None, name=str, desk=types.SimpleNamespace(folders_in=folders.get))
        for pair in (("radarr", "bazarr"), ("bazarr", "radarr")):
            with self.assertRaises(connect.Apart) as told:
                connect.same_folder(box, *pair, "/data/media/movies")
            self.assertIn("give radarr the folder /new/media/movies as /data/media/movies", str(told.exception))


class Names(unittest.TestCase):
    def desk(self, on=True, fails=False):
        from oneclickarr import care as settings
        from oneclickarr import more
        asked = []

        class Desk(more.More):
            lock, state = threading.RLock(), {"care": {"names": {**settings.CARE["names"], "on": on}}}

            def __init__(self):
                pass

            def care(self, part):
                return self.state["care"][part]

            def save(self):
                pass

            def do_names(self, job=None):
                asked.append(self.care("names")["on"])
                if fails:
                    raise more.No("It does not answer")
        return Desk(), asked

    def test_they_rest_when_an_app_they_need_goes(self):
        for fails in (False, True):
            for a in ("proxy", "adguard"):
                desk, asked = self.desk(fails=fails)
                desk.names_rest({}, a)
                self.assertEqual((asked, desk.state["care"]["names"]["on"], desk.state["names_wait"]), ([False], False, True))

    def test_other_apps_and_names_that_are_off_change_nothing(self):
        for a, on in (("sonarr", True), ("proxy", False)):
            desk, asked = self.desk(on)
            desk.names_rest({}, a)
            self.assertEqual((asked, desk.state["care"]["names"]["on"], desk.state.get("names_wait")), ([], on, None))


class Installer(Room):
    def test_a_new_folder_goes_on_with_what_runs(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "install.sh"), encoding="utf-8") as f:
            text = f.read()
        ask_ = next(x for x in text.split("\n") if x.startswith("from_env()"))
        start = text.index("if [ ! -f .env ] && docker inspect")
        self.file("bin/docker", """#!/bin/sh
case "$*" in
  *Config.Env*) printf 'PATH=/bin\\nONECLICKARR_CODE=AB\\n\\nONECLICKARR_FOLDER=/data/own\\nOWNER_UID=1005\\nLANG=C\\n' ;;
  *PortBindings*) printf 'ONECLICKARR_LISTEN=10.0.0.2\\nONECLICKARR_PORT=8585\\n' ;;
esac
""")
        os.chmod(f"{self.at}/bin/docker", 0o755)
        script = f'set -euo pipefail; RUNNING=""; {ask_}\n{text[start:text.index("fi", text.index("PortBindings")) + 2]}\nfor k in FOLDER PORT LISTEN CODE; do from_env ONECLICKARR_$k; done; from_env OWNER_UID; from_env OWNER_GID'
        run = lambda: subprocess.run(["bash", "-c", script], cwd=self.at, env={"PATH": f"{self.at}/bin:{os.environ['PATH']}"}, capture_output=True, text=True, timeout=20)  # noqa: E731
        out = run()
        self.assertEqual((out.stdout.split(), out.returncode), (["/data/own", "8585", "10.0.0.2", "AB", "1005"], 0), out.stderr)
        self.file(".env", "ONECLICKARR_FOLDER=/opt/oneclickarr\n")
        self.assertEqual(run().stdout.split(), ["/opt/oneclickarr"], "its own file comes first")

    def test_nobody_stops_reading_early(self):
        """With pipefail, "x | grep -q" says no although it found something, when x is broken off. That made a wrong choice on Debian 13."""
        top = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        with open(os.path.join(top, "install.sh"), encoding="utf-8") as f:
            lines = [x for x in f if not x.lstrip().startswith("#")]
        self.assertEqual([x for x in lines if re.search(r"\| *grep -\w*q", x)], [])



class Halves(unittest.TestCase):
    def run_it(self, *found):
        did = []
        with mock.patch.object(engine, "containers", lambda: [{"Id": i, "Names": [f"/{n}"], "State": s, "Labels": {engine.LABEL: "sonarr/sonarr"} if ours else {}} for i, n, s, ours in found]), \
                mock.patch.object(engine, "call", lambda how, path, query=None, **_: did.append(f"{how} {path.removeprefix('/containers/')}")):
            engine.halves(lambda a: a == "off")
        return did

    def test_what_compose_left_half_done(self):
        new = ("n", "0123456789ab_oneclickarr-sonarr", "created", True)
        self.assertEqual(self.run_it(new, ("o", "oneclickarr-sonarr", "exited", True)), ["DELETE o", "POST n/rename", "POST n/start"])
        self.assertEqual(self.run_it(new), ["POST n/rename", "POST n/start"])
        self.assertEqual(self.run_it(new, ("o", "oneclickarr-sonarr", "running", True)), ["DELETE n"])
        self.assertEqual(self.run_it(new, ("o", "oneclickarr-sonarr", "exited", False)), ["DELETE n"], "somebody else's is never taken away")
        self.assertEqual(self.run_it(("n", "0123456789ab_oneclickarr-sonarr", "created", False)), [], "not ours")


class Trash(unittest.TestCase):
    def bring(self, inside, installed=(), coming=()):
        me = keep.Keep.__new__(keep.Keep)
        me.apps = {"adguard": {"name": "AdGuard Home"}, "unbound": {"name": "Unbound", "needs": [["adguard"]]}}
        me.state = {"apps": dict.fromkeys(installed, {}), "trash": {f"{a}-{n}": {"app": a, "when": n} for n, a in enumerate(inside)}}
        me.jobs = [{"state": "running", "apps": list(coming)}]
        me.queue = lambda name, work, apps=(): me.jobs.append({"state": "waiting", "apps": list(apps)}) or name
        me.op_trash({"what": "restore", "id": next(t for t in me.state["trash"] if t.startswith("unbound"))})
        return [a for j in me.jobs[1:] for a in j["apps"]]

    def test_what_it_needs_comes_back_first(self):
        self.assertEqual(self.bring(["unbound", "adguard"]), ["adguard", "unbound"])
        self.assertEqual(self.bring(["unbound", "adguard"], installed=["adguard"]), ["unbound"])
        self.assertEqual(self.bring(["unbound"], coming=["adguard"]), ["unbound"])
        with self.assertRaises(drives.No):
            self.bring(["unbound"])


if __name__ == "__main__":
    unittest.main()
