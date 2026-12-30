"""Apps, names and certificates that were here before: found by looking, used as they are, and nothing offered twice."""
import http.server
import pathlib
import socket
import struct
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

from oneclickarr import already, connect, dns, helper
from oneclickarr.already import knock, leads_to, rewrites
from oneclickarr.drives import No

YAML = """http:
  address: 0.0.0.0:3000
users: []
filtering:
  rewrites:
    - domain: '*.shelf.example.org'
      answer: 192.0.2.5
      enabled: true
    - domain: films.example.org
      answer: 192.0.2.6
    - domain: off.example.org
      answer: 192.0.2.7
      enabled: false
    - domain: other.example.org
      answer: somewhere.example.org
  rewrites_enabled: true
clients:
  persistent: []
"""


def desk(**state):
    one = helper.Desk.__new__(helper.Desk)
    one.lock = threading.RLock()
    one.state = {"settings": {"host": "192.0.2.5"}, "apps": {}, "care": {}, **state}
    one.apps = {a: {"name": a.title()} for a in ("jellyfin", "sonarr", "adguard", "proxy")} | {"unbound": {"name": "Unbound", "no_page": True}, "vpn": {"name": "VPN", "no_page": True, "answers": "/v1"}}
    one.save = one.changed = one.note = one.step = lambda *a, **k: None
    one.already, one.checked_names, one.names_by, one.tries, one.health = {"names": None}, {}, None, {}, {}
    return one


class Names(unittest.TestCase):
    def test_the_list_of_adguard_home(self):
        self.assertEqual(rewrites(YAML), {"*.shelf.example.org": "192.0.2.5", "films.example.org": "192.0.2.6"})
        self.assertEqual(rewrites(YAML.replace("rewrites_enabled: true", "rewrites_enabled: false")), {})
        self.assertEqual(rewrites("filtering:\n  rewrites: []\n"), {})
        known = rewrites(YAML)
        self.assertEqual([leads_to(n, known) for n in ("films.example.org", "a.shelf.example.org", "a.b.shelf.example.org", "shelf.example.org", "off.example.org")], ["192.0.2.6", "192.0.2.5", "192.0.2.5", None, None])

    def test_asking_a_dns_server(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(("127.0.0.1", 0))
        self.addCleanup(server.close)

        def serve(kind):
            asked, who = server.recvfrom(2048)
            back, end = asked[:2], asked[12:]
            alias = b"\xc0\x0c" + struct.pack("!2HIH", 5, 1, 60, 4) + b"\x01a\xc0\x0c"
            real = b"\x01a\xc0\x0c" + struct.pack("!2HIH", 1, 1, 60, 4) + bytes([192, 0, 2, 5])
            answer = {"yes": back + struct.pack("!5H", 0x8180, 1, 2, 0, 0) + end + alias + real, "no": back + struct.pack("!5H", 0x8183, 1, 0, 0, 0) + end, "cut": back + struct.pack("!5H", 0x8180, 1, 2, 0, 0) + end + alias[:7]}[kind]
            server.sendto(answer, who)
        for kind, want in (("yes", ["192.0.2.5"]), ("no", []), ("cut", None)):
            t = threading.Thread(target=serve, args=(kind,))
            t.start()
            self.assertEqual(dns.look_up("127.0.0.1", "films.example.org", server.getsockname()[1], 3), want, kind)
            t.join()

    def test_a_name_that_nobody_can_look_up_is_asked_at_the_own_proxy(self):
        one = desk()
        one.already = {"names": {"by": "Nginx Proxy Manager", "where": "p", "error": None, "certs": [{"id": 3, "names": [], "title": "Mine", "itself": False, "until": "2030-01-01"}],
                                 "names": [{"name": f"{n}.shelf.example.org", "safe": True, "host": "h", "port": 1, "cert": 3, "for": what} for n, what in (("films", "app:jellyfin"), ("dead", "app:sonarr"), ("else", None))]}}
        with tempfile.TemporaryDirectory() as folder:
            with open(f"{folder}/AdGuardHome.yaml", "w", encoding="utf-8") as f:
                f.write(YAML)
            box = {"Id": "1", "Image": "adguard/adguardhome:latest", "State": "running", "Names": ["/blocker"]}
            asked = []

            def says(name, at, safe):
                asked.append((name, at))
                return None if at == "192.0.2.5" else 200 if name.startswith("films") else 502
            with mock.patch.object(already.engine, "containers", lambda *a, **k: [box]), mock.patch.object(already.engine, "inspect", lambda i: {"Mounts": [{"Destination": "/opt/adguardhome/conf", "Source": folder}]}), \
                    mock.patch.object(already, "text_of", lambda p: pathlib.Path(p).read_text(encoding="utf-8")), mock.patch.object(already.socket, "getaddrinfo", side_effect=OSError), mock.patch.object(already.dns, "look_up", return_value=None), \
                    mock.patch.object(already, "knock", says), mock.patch.object(helper.Desk, "home_addresses", staticmethod(lambda: ["192.0.2.5"])), mock.patch.object(helper.Desk, "own_addresses", staticmethod(lambda: [])):
                one.gateway, one.show_safe = lambda: "192.0.2.1", lambda: None
                one.check_names()
        self.assertEqual(one.checked_names, {"films.shelf.example.org": True, "dead.shelf.example.org": False})
        self.assertIn(("films.shelf.example.org", "192.0.2.1"), asked)  # a firewall in front of the first way
        shown = one.names_shown()
        self.assertEqual((shown["dns"], shown["cert"], shown["doors"], shown["spare"]), ("blocker", {"title": "Mine", "until": "2030-01-01", "itself": False}, ["films.shelf.example.org"], 1))
        self.assertEqual(one.names_of("jellyfin"), {"films.shelf.example.org"})
        one.state["care"]["own_names"] = {"on": False}
        self.assertEqual((one.names_of("jellyfin"), one.try_doors()), (set(), []))

    def test_knock_asks_with_the_name(self):
        seen = []

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers["Host"])
                self.send_response(302)
                self.end_headers()
            log_message = lambda *a: None  # noqa: E731
        server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        real = socket.create_connection
        with mock.patch.object(already.socket, "create_connection", lambda at, timeout: real((at[0], server.server_port), timeout)):
            self.assertEqual(knock("films.example.org", "127.0.0.1", False), 302)
        self.assertEqual(seen, ["films.example.org"])
        with mock.patch.object(already.socket, "create_connection", side_effect=OSError):
            self.assertIsNone(knock("films.example.org", "127.0.0.1", True))


class Opening(unittest.TestCase):
    def setUp(self):
        self.one = desk(apps={"jellyfin": {"port": 8096, "there": {"name": "films", "way": "door"}, "login": {"user": "a", "password": "b"}}, "sonarr": {"port": 8989, "there": {"name": "s", "way": "door"}, "login": {"user": "a", "password": "b"}}})
        self.one.needs_login = lambda a: False
        self.one.admins = dict

    def test_a_jellyfin_from_before_gets_its_own_page(self):
        self.assertFalse(self.one.can_enter("jellyfin"))  # the page that signs in is only in one that OneClickarr made
        self.assertTrue(self.one.can_enter("sonarr"))
        del self.one.state["apps"]["jellyfin"]["there"]
        self.assertTrue(self.one.can_enter("jellyfin"))

    def test_the_own_name_of_an_app_opens(self):
        self.one.already = {"names": {"names": [{"name": "shows.example.org", "for": "app:sonarr"}]}}
        go = lambda to: self.one.op_enter({"app": "sonarr", "to": to, "host": "192.0.2.5"})  # noqa: E731
        self.assertEqual(go("https://shows.example.org/"), {"to": "https://shows.example.org/"})
        for to in ("https://films.example.org/", "javascript:alert(1)//shows.example.org", "https://shows.example.org.evil.example/"):
            self.assertRaises(No, go, to)


class Coming(unittest.TestCase):
    def test_an_app_without_a_page_is_not_asked(self):
        one = desk(apps={"unbound": {"there": {"name": "dns", "way": "none"}, "snags": ["Unbound: Unbound has no page.", "Other: stays"]}})
        self.assertTrue(one.no_door("unbound"))
        self.assertFalse(one.no_door("vpn"))
        with mock.patch.object(connect, "get_in", side_effect=AssertionError):
            one.first_way_in({"steps": []}, {"unbound": []}, "unbound", None)
        self.assertEqual(one.state["apps"]["unbound"]["snags"], ["Other: stays"])

    def test_adguard_home_without_a_login(self):
        one = desk()
        there = {"way": "door", "at": "192.0.2.5", "port": 8080, "inside": 3000, "safe": False, "base": ""}
        for status, want in ((200, True), (401, False), (403, False)):
            with mock.patch("oneclickarr.bring.ask", return_value=types.SimpleNamespace(status=status)) as asked:
                self.assertEqual(one.opens("adguard", there), want)
                self.assertEqual(asked.call_args[0][0], "http://192.0.2.5:8080/control/status")
        self.assertFalse(one.opens("sonarr", there))

    def test_a_closed_door_waits_and_a_wrong_password_is_not_repeated(self):
        one = desk(apps={"adguard": {"there": {"name": "a", "way": "door"}, "login": {"user": "a", "password": "b"}}})
        job, snags = {"steps": [{"text": "", "state": "now"}]}, {"adguard": []}
        with mock.patch.object(connect, "get_in", side_effect=connect.Shut("Closed", time.time() + 600)):
            one.first_way_in(job, snags, "adguard", None)
        self.assertGreater(one.shut_until("adguard"), time.time())
        tries = []

        def no(*a):
            tries.append(1)
            raise connect.Stranger("AdGuard Home does not accept this login.")
        with mock.patch.object(connect, "get_in", no), mock.patch.object(connect.time, "sleep"):
            one.first_way_in(job, snags, "adguard", None)
        self.assertEqual(len(tries), 1)
        self.assertFalse(one.shut_until("adguard"))
        self.assertTrue(one.state["apps"]["adguard"]["refused"])

    def test_look_only_needs_the_password(self):
        one = desk(look_only=True)
        with self.assertRaisesRegex(No, "password"):
            one.op_look_only({"on": False})
        self.assertTrue(one.state["look_only"])
        one.state["look_only"] = False
        with self.assertRaisesRegex(No, "password"):
            one.op_look_only({"on": True})
        one.state["settings"], one.active = None, lambda: False  # the very first page switches it on before anybody has a password
        with mock.patch.object(helper.Desk, "queue", create=True):
            one.op_look_only({"on": True})
        self.assertTrue(one.state["look_only"])


if __name__ == "__main__":
    unittest.main()
