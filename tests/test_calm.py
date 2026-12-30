"""On a server that is looked after already, nobody gets a message about what they know."""
import os
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from oneclickarr import calm, engine  # noqa: E402


class Desk(calm.Calm):
    def __init__(self, apps):
        self.state, self.lock, self.saves = {"apps": apps}, threading.RLock(), 0
        self.health = {"uptime-kuma": {"state": "running"}}

    def save(self):
        self.saves += 1

    def brought(self, a):
        return (self.state["apps"].get(a) or {}).get("there")

    def care(self, _):
        return {"kuma": True}

    def names_of(self, a):
        return {f"{a}.example.org"}

    def all_addresses(self):
        return {"192.0.2.5"}

    def real(self, path):
        return path


class Stopped(unittest.TestCase):
    def test_only_what_the_owner_does_not_know(self):
        desk = Desk({"web": {"there": {"name": "web"}}})
        say = lambda state: desk.one_from_before("web", state)  # noqa: E731
        self.assertIsNone(say("problem"))  # it was like this when OneClickarr came
        self.assertFalse(say("running"))
        self.assertFalse(say("running"))
        self.assertEqual(desk.saves, 1)
        self.assertTrue(say("problem"))
        for status, wrong in (("Exited (0) 2 minutes ago", None), ("Exited (137) 2 minutes ago", None), ("Exited (1) 2 minutes ago", True)):
            with mock.patch.object(engine, "recent", lambda s=status: [{"Status": s}]), mock.patch.object(engine, "mine", lambda found: {("web", "web"): found[0]}):
                self.assertIs(say("stopped"), wrong, status)
        with mock.patch.object(engine, "recent", lambda: []):
            self.assertIsNone(say("stopped"))  # taken away by its owner


class TheirKuma(unittest.TestCase):
    def setUp(self):
        self.dir = self.enterContext(tempfile.TemporaryDirectory())
        self.file = f"{self.dir}/kuma.db"
        db = sqlite3.connect(self.file)
        db.executescript("""create table monitor (id integer primary key, active int, url text, hostname text, port int, docker_container text, interval int);
            create table notification (id integer, active int); create table monitor_notification (monitor_id int, notification_id int);
            create table heartbeat (id integer primary key, monitor_id int, status int, time text);
            insert into notification values (1, 1), (2, 0);""")
        for i, (url, host, port, container, bell, status, ago) in enumerate((
                (None, None, None, "sonarr", 1, 0, 10), ("http://192.0.2.5:7878/ping", None, None, None, 1, 0, 10), ("https://lidarr.example.org", None, None, None, 1, 0, 10),
                ("http://192.0.2.9:6767", None, None, None, 1, 0, 10), (None, "192.0.2.5", 9696, None, 2, 0, 10), (None, None, None, "tdarr", 1, 0, 4000), (None, None, None, "komga", 1, 1, 10)), 1):
            db.execute("insert into monitor values (?, 1, ?, ?, ?, ?, 60)", (i, url, host, port, container))
            db.execute("insert into monitor_notification values (?, ?)", (i, bell))
            db.execute("insert into heartbeat (monitor_id, status, time) values (?, ?, datetime('now', ?))", (i, status, f"-{ago} seconds"))
        db.commit()
        db.close()
        self.ports = {"sonarr": 8989, "radarr": 7878, "lidarr": 8686, "bazarr": 6767, "prowlarr": 9696, "tdarr": 8265, "komga": 25600}
        self.desk = Desk({"uptime-kuma": {"there": {"name": "watch"}}, **{a: {"there": {"name": a}} for a in self.ports}})
        self.desk.box = lambda: types.SimpleNamespace(file=lambda a, f: self.file)
        found = [{"Id": a, "Names": [f"/{a}"]} for a in self.ports]
        self.enterContext(mock.patch.object(engine, "recent", lambda: found))
        self.enterContext(mock.patch.object(engine, "mine", lambda all_: {(c["Id"], c["Id"]): c for c in all_}))
        self.enterContext(mock.patch.object(engine, "inspect", lambda i: {"HostConfig": {"PortBindings": {"80/tcp": [{"HostPort": str(self.ports[i])}]}}}))

    def test_it_speaks_first(self):
        tells = lambda a, down=True, kind="app": self.desk.told_already((kind, a), down)  # noqa: E731
        self.assertTrue(tells("sonarr"))  # by its container
        self.assertTrue(tells("sonarr", kind="other"))
        self.assertTrue(tells("radarr"))  # by address and port
        self.assertTrue(tells("lidarr"))  # by its own name
        self.assertFalse(tells("sonarr", False))  # it has not seen yet that it is back
        self.assertTrue(tells("komga", False))
        self.assertFalse(tells("komga"))  # Uptime Kuma thinks it works, so nobody else would say it
        self.assertFalse(tells("bazarr"))  # the same port on another computer
        self.assertFalse(tells("prowlarr"))  # its messages are off there
        self.assertFalse(tells("tdarr"))  # it stopped looking an hour ago
        self.assertFalse(tells("uptime-kuma"))

    def test_when_it_is_not_there(self):
        self.desk.health = {}
        self.assertFalse(self.desk.told_already(("app", "sonarr"), True))
        self.desk.health, self.file = {"uptime-kuma": {"state": "running"}}, f"{self.dir}/nothing.db"
        self.assertFalse(self.desk.told_already(("app", "sonarr"), True))
        self.assertFalse(os.path.exists(self.file))


class TheirScrutiny(unittest.TestCase):
    def test_its_settings(self):
        self.assertTrue(calm.scrutiny_tells("web:\n  a: 1\nnotify:\n  urls:\n    - \"ntfy://x/y\"\n"))
        self.assertTrue(calm.scrutiny_tells("notify:\n  urls: ['ntfy://x/y']\n"))
        for text in ("", "#notify:\n#  urls:\n#    - x\n", "notify:\n  urls:\n#    - x\nweb:\n  - y\n", "notify:\n  urls: []\n", "web:\n  - y\n"):
            self.assertFalse(calm.scrutiny_tells(text), text)

    def test_from_its_container(self):
        desk = Desk({"scrutiny": {"there": {"name": "disks"}}})
        about = {"Config": {"Env": ["SCRUTINY_NOTIFY_URLS=ntfy://x/y"]}, "Mounts": []}
        with mock.patch.object(engine, "inspect", lambda _: about):
            self.assertTrue(desk.told_already(("smart", "sda", ""), True))
            about["Config"]["Env"] = []
            self.assertFalse(desk.told_already(("smart", "sda", ""), True))


if __name__ == "__main__":
    unittest.main()
