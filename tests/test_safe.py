"""Nobody gets in who should not, and OneClickarr opens nothing that it does not say."""
import contextlib
import http.client
import json
import os
import pathlib
import subprocess
import tempfile
import threading
import unittest
from email.message import Message
from unittest import mock

from oneclickarr import catalog, helper, mine, page
from oneclickarr.doors import Server, stranger
from oneclickarr.helper import No

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMON = {"folder": "/opt/x", "data": "/srv/media", "timezone": "UTC", "uid": 1000, "gid": 1000, "user": "u", "password": "p", "email": "e@example.com", "host": "server.example", "alone": True}


def told(**names):
    out = Message()
    for name, value in names.items():
        out[name.replace("_", "-")] = value
    return out


class Strangers(unittest.TestCase):
    def test_who_is_one(self):
        for at in ("127.0.0.1", "::1", "192.168.1.20", "10.0.0.4", "172.17.0.1", "100.100.4.5", "::ffff:192.168.1.20", "fd00::4", "fe80::1%eth0"):
            self.assertFalse(stranger(at, told()), at)
        for at in ("8.8.4.4", "::ffff:8.8.4.4", "2600::1"):
            self.assertTrue(stranger(at, told()), at)

    def test_somebody_behind_a_page_in_between(self):
        self.assertFalse(stranger("172.18.0.3", told(X_Forwarded_For="192.168.1.20")))
        self.assertFalse(stranger("172.18.0.3", told(X_Forwarded_For="unknown, words")))
        for name in ("X_Forwarded_For", "X_Real_IP", "CF_Connecting_IP"):
            self.assertTrue(stranger("172.18.0.3", told(**{name: "192.168.1.20, 8.8.4.4"})), name)


class Door(unittest.TestCase):
    """The real page, asked over the network."""

    def setUp(self):
        self.spot = tempfile.mkdtemp()
        self.list = os.path.join(self.spot, "admins.json")
        for name, value in (("DATA", self.spot), ("ADMINS", self.list), ("CODE", "ABCD-EFGH"), ("helper", self.answer)):
            patch = mock.patch.object(page, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.asked = []
        self.server = Server(("127.0.0.1", 0), page.Page)
        self.server.keys, self.server.keeper = None, page.Keeper()
        if hasattr(self.server, "keys"):
            self.server.keys = mock.Mock(now=lambda: None)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def answer(self, ask):
        self.asked.append(ask)
        return {"ok": True, "result": {}}

    def go(self, how, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=20)
        with contextlib.closing(link):
            link.request(how, path, json.dumps(body) if body is not None else None, {"X-OneClickarr": "1", "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
            got = link.getresponse()
            text = got.read()
            return got.status, dict(got.getheaders()), text

    def sign_in(self, **headers):
        status, more, text = self.go("POST", "/api/create", {"code": "ABCD-EFGH", "password": "a long enough word"}, **headers)
        self.assertEqual(status, 200, text)
        return more["Set-Cookie"].split(";")[0], json.loads(text), more["Set-Cookie"]

    def test_the_cookie_alone_opens_nothing(self):
        cookie, got, _ = self.sign_in()
        ask = {"op": "state"}
        self.assertEqual(self.go("POST", "/api/do", ask, Cookie=cookie)[0], 401)  # what another app on this computer gets to see
        self.assertEqual(self.go("POST", "/api/do", ask, Cookie=cookie, X_OneClickarr_Key="x" * 43)[0], 401)
        self.assertEqual(self.go("POST", "/api/do", ask, Cookie=cookie, X_OneClickarr_Key=got["pass"])[0], 401)  # links only look
        self.assertEqual(self.go("POST", "/api/do", ask, X_OneClickarr_Key=got["key"])[0], 401)
        self.assertEqual(self.asked, [])
        self.assertEqual(self.go("POST", "/api/do", ask, Cookie=cookie, X_OneClickarr_Key=got["key"])[0], 200)
        self.assertEqual(self.asked[-1]["op"], "state")

    def test_links_need_their_pass(self):
        cookie, got, _ = self.sign_in()
        self.asked.clear()
        for path in ("/files/get?path=a", "/files/get?path=a&pass=", f"/files/get?path=a&pass={got['key']}"):
            self.assertIn(self.go("GET", path, Cookie=cookie)[0], (302, 303, 401, 403), path)
        self.assertEqual(self.asked, [])

    def test_over_https_the_cookie_stays_there(self):
        _, _, line = self.sign_in(X_Forwarded_Proto="https")
        self.assertTrue(line.startswith("__Host-oneclickarr=") and "; Secure" in line and "HttpOnly" in line and "SameSite=Strict" in line, line)

    def test_nothing_is_kept_that_opens_the_page(self):
        cookie, got, _ = self.sign_in()
        kept = "".join(pathlib.Path(self.spot, f).read_text(encoding="utf-8") for f in os.listdir(self.spot))
        for secret in (cookie.split("=")[1], got["key"], got["pass"], "a long enough word"):
            self.assertNotIn(secret, kept)

    def test_strangers_are_turned_away(self):
        far = {"X_Forwarded_For": "8.8.4.4"}
        for how, path, body in (("GET", "/", None), ("GET", "/api/session", None), ("GET", "/app.js", None), ("POST", "/api/login", {"password": "x"}), ("POST", "/api/create", {"code": "ABCD-EFGH", "password": "a long enough word"})):
            self.assertEqual(self.go(how, path, body, **far)[0], 403, path)
        self.assertFalse(self.server.keeper.saved.get("hash"))
        self.assertEqual(self.go("GET", "/api/session")[0], 200)
        with open(self.list, "w", encoding="utf-8") as f:
            json.dump({"owner": "owner", "people": {}, "outside": True}, f)
        self.assertEqual(self.go("GET", "/api/session", **far)[0], 200)  # the owner wants it


class Open(unittest.TestCase):
    """What the apps open."""

    def setUp(self):
        self.apps = catalog.load()[1]

    def test_no_app_opens_the_newer_addresses(self):
        for a, app in self.apps.items():
            for line in catalog.publish(app, {"port": app.get("port"), "options": {}, "secrets": {}}, COMMON):
                self.assertRegex(str(line), r"^(0\.0\.0\.0|127\.0\.0\.1):", a)

    def test_apps_without_a_password_stay_inside(self):
        app = self.apps["flaresolverr"]
        self.assertTrue(all(x.startswith("127.0.0.1:") for x in catalog.publish(app, {"port": 8191, "options": {}, "secrets": {}}, COMMON)))
        self.assertTrue(all(x.startswith("0.0.0.0:") for x in catalog.publish(app, {"port": 8191, "options": {}, "secrets": {}}, {**COMMON, "alone": False})))  # an app from before may use it


class Folders(unittest.TestCase):
    def test_an_app_gets_no_folder_of_the_system(self):
        for path in ("/", "/etc", "/etc/cron.d", "/root/.ssh", "/var/run/docker.sock", "/usr/local/bin", "/home", "/srv/../etc", "/proc/1/root", "/boot/efi"):
            with self.subTest(path), self.assertRaises(No):
                helper.usable(path)

    def test_an_own_app_gets_none_either(self):
        desk = helper.Desk.__new__(helper.Desk)
        desk.state = {"settings": {"name": "x"}, "apps": {}}
        draft = {"when": 0, "id": "spy", "app": {"name": "Spy", "services": {}}, "folders": [{"kind": "own"}], "risks": []}
        with mock.patch.dict(mine.drafts, {"d1": draft}), mock.patch.object(mine.anyapp, "placed", side_effect=ZeroDivisionError):
            for path in ("/etc/cron.d", "/root/.ssh", "/srv/../etc", "/"):
                with self.subTest(path), self.assertRaises(No):
                    desk.mine_add({"draft": "d1", "folders": {"0": path}})
            for path in ("/srv/movies", "own", "movies"):  # goes on to the next step
                with self.subTest(path), self.assertRaises(ZeroDivisionError):
                    desk.mine_add({"draft": "d1", "folders": {"0": path}})

    def test_what_could_take_over_the_computer(self):
        for key in ("privileged", "docker", "device", "network"):
            with mock.patch.dict(mine.drafts, {"d1": {"risks": [{"key": key}]}}):
                self.assertTrue(mine.deep("d1"), key)
        self.assertFalse(mine.deep("d2"))


class Admins(unittest.TestCase):
    def test_not_the_computer_itself(self):
        desk = helper.Desk.__new__(helper.Desk)
        desk.lock = threading.RLock()
        desk.state = {"login": {"user": "owner"}, "people": {"a1": {"name": "anna", "show": "Anna", "password": "river-lamp-4711", "boss": True, "have": []}}}
        desk.mine_deep = lambda draft: draft == "deep"
        for ask in ({"op": "care", "what": "set", "part": "strangers", "on": True}, {"op": "place", "kind": "movies", "path": "/home/x"}, {"op": "setup", "data": "/home/x"}, {"op": "setup", "places": {}},
                    {"op": "mine", "what": "add", "folders": {"0": "/home/x"}}, {"op": "mine", "what": "add", "draft": "deep"}):
            with self.subTest(ask):
                self.assertIn("Only the owner", desk.barred("a1", ask) or "")
        self.assertIsNone(desk.barred("a1", {"op": "mine", "what": "add", "draft": "x", "folders": {"0": "movies"}}))


class Outdoors(unittest.TestCase):
    """Does the installer see that a computer stands on the internet itself?"""

    def seen(self, *lines):
        said = "\\n".join(f"{n}: {name}    inet {at} brd x scope global {name}" for n, (name, at) in enumerate(lines, 2))
        run = subprocess.run(["bash", "-c", f"ip() {{ printf '{said}\\n'; }}; . ./unharmed.sh; outdoors"], capture_output=True, text=True, cwd=HERE, timeout=20)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return run.stdout.strip()

    def test_at_home(self):
        self.assertEqual(self.seen(("eth0", "192.168.1.4/24"), ("docker0", "172.17.0.1/16"), ("wlan0", "10.4.4.4/8"), ("tailscale0", "100.99.1.2/32"), ("eth1", "100.72.1.2/10"), ("eth2", "172.31.0.9/20"), ("wg0", "8.8.4.4/32")), "")

    def test_rented(self):
        self.assertEqual(self.seen(("docker0", "172.17.0.1/16"), ("eth0", "8.8.4.4/24")), "8.8.4.4")
        self.assertEqual(self.seen(("eth0", "172.32.0.9/20")), "172.32.0.9")


if __name__ == "__main__":
    unittest.main()
