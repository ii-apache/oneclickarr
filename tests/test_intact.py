"""What was set up before OneClickarr stays as it is: DNS servers, ntfy, a UPS, backups, and the settings inside other apps."""
import json
import os
import pathlib
import sqlite3
import tempfile
import unittest
from unittest import mock

from oneclickarr import already, backup, dns, engine, intact, ups
from oneclickarr.drives import No
from oneclickarr.net import Refused
from tests.test_there import desk as plain_desk

GUARD = """dns:
  bind_hosts:
    - 0.0.0.0
  upstream_dns:
    - '[/shelf.example.org/]192.0.2.1'
    - UPSTREAM
  upstream_dns_file: ""
  bootstrap_dns:
    - 9.9.9.10
"""
TLS = 'server:\n  verbosity: 0\nforward-zone:\n  name: "lan."\n  forward-addr: 192.0.2.1\nforward-zone:\n  name: "."\n  forward-tls-upstream: yes  # locked\n  forward-addr: 9.9.9.9@853#dns.quad9.net\n  forward-addr: 149.112.112.112@853#dns.quad9.net\n'


def desk(**state):
    one = plain_desk(**state)
    one.home_addresses, one.running_here, one.real = lambda: ["192.0.2.5"], lambda: set(), lambda p: p
    one.numbers, one.due, one.links = {}, {}, one.state.setdefault("links", {})
    return one


def box(name, image, **more):
    return {"Id": name, "Names": ["/" + name], "Image": image, "State": "running", "Labels": {}, **more}


class Names(unittest.TestCase):
    def setUp(self):
        spot = tempfile.TemporaryDirectory()
        self.addCleanup(spot.cleanup)
        self.top = pathlib.Path(spot.name)
        self.mounts, self.env = {}, {}
        look = lambda i: {"Mounts": self.mounts.get(i, []), "Config": {"Env": self.env.get(i, [])}}  # noqa: E731
        for what in (mock.patch.object(engine, "inspect", look), mock.patch.object(already, "HOST", ""), mock.patch.object(intact, "HOST", "")):
            what.start()
            self.addCleanup(what.stop)
        real = mock.patch("oneclickarr.helper.real", lambda p: p)
        real.start()
        self.addCleanup(real.stop)

    def keep(self, name, inside, files):
        at = self.top / name
        at.mkdir()
        for f, text in files.items():
            (at / f).parent.mkdir(parents=True, exist_ok=True)
            (at / f).write_text(text)
        self.mounts.setdefault(name, []).append({"Type": "bind", "Source": str(at), "Destination": inside})
        return at

    def test_whom_an_unbound_asks(self):
        self.assertEqual(intact.forwards(TLS), {"safe": True, "to": ["dns.quad9.net"]})
        self.assertEqual(intact.forwards(TLS.replace("forward-tls-upstream: yes", "forward-tls-upstream: no")), {"safe": False, "to": ["dns.quad9.net"]})
        self.assertEqual(intact.forwards("server:\n  tls-upstream: yes\nforward-zone:\n  name: .\n  forward-addr: 192.0.2.9@853\n"), {"safe": True, "to": ["192.0.2.9"]})
        self.assertEqual(intact.forwards("server:\n  verbosity: 1\n# forward-zone:\n#   name: .\n"), {"safe": False, "to": []})

    def test_an_adguard_home_that_asks_unbound(self):
        self.keep("guard", "/opt/adguardhome/conf", {"AdGuardHome.yaml": GUARD.replace("UPSTREAM", "unbound:53")})
        self.keep("resolver", "/etc/unbound/custom.conf.d", {"forward.conf": TLS})
        found = [box("guard", "adguard/adguardhome:latest"), box("resolver", "klutchell/unbound:1", Labels={"com.docker.compose.service": "unbound"})]
        self.assertEqual(desk().find_dns(found), {"where": "guard", "to": [{"name": "Unbound", "safe": True, "to": ["dns.quad9.net"]}], "safe": True, "chosen": True})
        for upstream, safe in (("https://dns.example.org/dns-query", True), ("8.8.8.8", False), ("192.168.7.1", None), ("tls://dns.example.org", True)):
            (self.top / "guard/AdGuardHome.yaml").write_text(GUARD.replace("UPSTREAM", upstream))
            self.assertIs(desk().find_dns(found)["safe"], safe, upstream)
        self.assertIsNone(desk().find_dns([]))

    def test_one_that_oneclickarr_made_can_still_be_set_up(self):
        self.keep("oneclickarr-adguard", "/opt/adguardhome/conf", {"AdGuardHome.yaml": GUARD.replace("UPSTREAM", "https://dns10.quad9.net/dns-query")})
        found = [box("oneclickarr-adguard", "adguard/adguardhome", Labels={engine.LABEL: "adguard/adguard"})]
        self.assertFalse(desk(apps={"adguard": {}}).find_dns(found)["chosen"])
        (self.top / "oneclickarr-adguard/AdGuardHome.yaml").write_text(GUARD.replace("UPSTREAM", "tls://dns.example.org"))
        self.assertTrue(desk(apps={"adguard": {}}).find_dns(found)["chosen"])

    def test_set_up_does_not_replace_them(self):
        one = desk(apps={"adguard": {"there": {}}})
        one.able, one.queue = lambda _: True, mock.Mock(return_value="1")
        with mock.patch.object(engine, "containers", lambda: []), mock.patch.object(one, "find_dns", lambda _: {"chosen": True}):
            with self.assertRaisesRegex(No, "nothing was changed"):
                one.op_dns({"what": "on", "with": "quad9"})
            one.queue.assert_not_called()
            one.op_dns({"what": "on", "with": "quad9", "over": True})
            one.queue.assert_called_once()

    def test_lines_for_single_names_stay(self):
        self.assertEqual(dns.own_lines(["[/home/]192.0.2.1", "# mine", "8.8.8.8"]), ["[/home/]192.0.2.1", "# mine"])

    def test_replacing_them_keeps_those_lines_and_what_was_there(self):
        one = desk(apps={"adguard": {"there": {"name": "guard"}}})
        before = {"upstream_dns": ["[/shelf.example.org/]192.0.2.1", "8.8.8.8"], "bootstrap_dns": ["9.9.9.10"], "fallback_dns": []}
        told = []

        def adguard(_, what, body=None):
            if what == "dns_config":
                told.append(body)
            return mock.Mock(json=lambda: before if what == "dns_info" else {"x": "OK"})
        one.box, one.asks_through, one.look_at_dns, one.dns_self = mock.Mock(), lambda _: 0.1, lambda: None, mock.Mock()
        with mock.patch.object(dns.connect, "adguard", adguard):
            one.do_dns({}, {**one.care("dns"), "with": "quad9", "self": False, "on": True})
            self.assertEqual(told[-1]["upstream_dns"], ["[/shelf.example.org/]192.0.2.1", "https://dns.quad9.net/dns-query"])
            one.dns_self.assert_not_called()  # how this computer itself finds names stays too
            one.use_dns({"on": False}, one.care("dns"))
        self.assertEqual(told[-1], before)

    # ---- ntfy ----

    def ntfy(self):
        at = self.keep("ntfy", "/var/cache/ntfy", {})
        db = sqlite3.connect(at / "cache.db")
        db.execute("create table messages (id integer primary key, topic text)")
        db.executemany("insert into messages (topic) values (?)", [("backups",)] * 9 + [("house",)] * 3 + [("upAbCdEf123456",)] * 50)
        db.commit()
        db.close()
        at = self.keep("sonarr", "/config", {})
        db = sqlite3.connect(at / "sonarr.db")
        db.execute("create table Notifications (Implementation text, Settings text)")
        db.execute("insert into Notifications values ('Ntfy', ?)", (json.dumps({"serverUrl": "http://ntfy", "topics": ["house"], "accessToken": "tk_example12345"}),))
        db.commit()
        db.close()
        self.env["diun"] = ["DIUN_NOTIF_NTFY_ENDPOINT=http://192.0.2.5:8088", "DIUN_NOTIF_NTFY_TOPIC=house"]
        self.env["watch"] = ["WATCHTOWER_NOTIFICATION_URL=ntfy://ntfy.sh/far_away?title=x"]
        one = desk(apps={"ntfy": {"there": {"name": "ntfy"}}, "sonarr": {"there": {"name": "sonarr"}}})
        one.apps["ntfy"] = {"name": "ntfy"}
        one.sorts_of = lambda _: {"sonarr": "sonarr"}
        return one, [box("ntfy", "binwiederhier/ntfy"), box("sonarr", "sonarr"), box("diun", "crazymax/diun"), box("watch", "watchtower")]

    def test_topics_are_found(self):
        one, found = self.ntfy()
        got = one.find_ntfy(found)
        self.assertEqual(got["topics"], [{"topic": "house", "by": ["Sonarr", "diun"], "count": 3}, {"topic": "backups", "by": [], "count": 9}])
        self.assertEqual(got["online"], [{"topic": "far_away", "by": ["watch"]}])
        self.assertEqual(got["tokens"], {"house": "tk_example12345"})
        one.ntfy_theirs = got
        self.assertNotIn("tokens", one.ntfy_found_view())

    def test_they_are_used_without_sending_anything(self):
        one, found = self.ntfy()
        one.ntfy_theirs = one.find_ntfy(found)
        one.box = lambda: mock.Mock(url=lambda _: "http://ntfy")
        asked = []

        def ask(url, method="GET", *_, headers=None, **__):
            asked.append((url, method))
            if not headers:
                raise Refused(403, "forbidden")
        with mock.patch.object(intact, "ask", ask):
            one.take_ntfy()
        self.assertTrue(all(url.endswith("/auth") and method == "GET" for url, method in asked), asked)
        c = one.state["apps"]["ntfy"]["channel"]
        self.assertEqual((c["topic"], c["token"], c["also"], c["found"], c["followed"]), ("house", "tk_example12345", ["backups"], ["Sonarr", "diun"], True))
        one.use_own_ntfy({"on": False}, {"on": True})
        self.assertEqual(one.state["apps"]["ntfy"]["channel"], {})

    def test_a_topic_somebody_typed_is_kept(self):
        one, found = self.ntfy()
        one.state["apps"]["ntfy"]["channel"] = {"topic": "mine", "token": ""}
        one.ntfy_theirs = one.find_ntfy(found)
        with mock.patch.object(intact, "ask", side_effect=AssertionError):
            one.take_ntfy()
        one.use_own_ntfy({"on": False}, {"on": True})
        self.assertEqual(one.state["apps"]["ntfy"]["channel"]["topic"], "mine")

    def test_settings_of_a_container(self):
        self.assertEqual(intact.ntfy_in_env({"URL": "ntfy://:tk_example12345@ntfy:80/one,two?scheme=http"}), [("ntfy:80", "one", "tk_example12345"), ("ntfy:80", "two", "tk_example12345")])
        self.assertEqual(intact.ntfy_in_env({"NTFY_URL": "https://ntfy.example.org/house"}), [("https://ntfy.example.org", "house", "")])
        self.assertEqual(intact.ntfy_in_env({"TOPIC": "x", "HOME": "/root"}), [])

    # ---- Apps from before ----

    def test_nothing_is_written_into_an_app_from_before_without_a_yes(self):
        one = desk(apps={"sonarr": {"there": {"name": "s"}}, "jellyfin": {}, "prowlarr": {}, "seerr": {}})
        one.queue = mock.Mock(return_value="1")
        self.assertFalse(one.may_join("sonarr", "jellyfin"))
        self.assertFalse(one.may_join("prowlarr", "sonarr"))  # Prowlarr writes its sites into Sonarr
        self.assertTrue(one.may_join("seerr", "sonarr"))  # this one only reads
        self.assertTrue(one.may_join("seerr", "jellyfin"))
        self.assertEqual(one.state["links"], {"sonarr jellyfin": "asks", "prowlarr sonarr": "asks"})
        one.op_join({"pairs": ["sonarr jellyfin"], "yes": False})
        self.assertFalse(one.may_join("sonarr", "jellyfin"))
        self.assertEqual(one.state["links"]["sonarr jellyfin"], "no")
        one.queue.assert_not_called()
        one.op_join({"pairs": ["sonarr jellyfin"], "yes": True})
        self.assertTrue(one.may_join("sonarr", "jellyfin"))
        one.queue.assert_called_once()
        one.state["links"]["sonarr emby"] = "ok"  # was connected before this version
        self.assertTrue(one.may_join("sonarr", "emby"))
        with self.assertRaises(No):
            one.op_join({"pairs": ["sonarr nonsense"], "yes": True})

    def test_downloads_from_before_are_not_paused(self):
        one = desk(apps={"sabnzbd": {"there": {"name": "s"}}, "qbittorrent": {}})
        one.health = {a: {"state": "running"} for a in one.state["apps"]}
        self.assertEqual((one.download_apps("brake"), one.download_apps()), (["qbittorrent"], ["qbittorrent"]))
        one.state["care"]["brake"] = {"theirs": True}
        self.assertIn("sabnzbd", one.download_apps("brake"))
        one.state.update(care={}, braked={"sabnzbd": {}})  # held before this version, so it is let go
        self.assertIn("sabnzbd", one.download_apps("brake"))

    # ---- UPS ----

    def test_a_ups_that_another_program_watches(self):
        one = desk()
        one.begin_power()
        self.assertIsNone(one.ups_watcher())
        one.running_here = lambda: {"bash", "usbhid-ups", "upsd"}
        self.assertEqual(one.ups_watcher(), {"by": "NUT", "ends": False})
        one.queue = mock.Mock()
        with mock.patch.object(ups, "plugged_in", lambda: [{"id": "1", "name": "UPS", "driver": "usbhid-ups"}]):
            with self.assertRaisesRegex(No, "NUT watches this UPS already"):
                one.op_ups({"what": "add", "kind": "usb", "id": "1"})
            one.their_ups, one.ports_taken = lambda: None, dict
            self.assertEqual(one.op_ups({"what": "find"}), {"usb": [], "here": False, "by": "NUT"})
        one.queue.assert_not_called()
        self.assertEqual((one.ups_view()["watched"], one.ups_view()["seen"]), ("NUT", []))
        one.running_here = lambda: {"upsmon"}
        one.first_words = lambda ups, tries: setattr(one, "ups", {"model": "x"})
        one.op_ups({"what": "add", "kind": "net", "host": "192.0.2.9"})
        self.assertFalse(one.state["ups"]["off"])  # that program shuts the computer down, by its own rules
        one.state["ups"] = {"kind": "usb"}  # its own container runs the same programs
        self.assertIsNone(one.ups_watcher())


class Copies(unittest.TestCase):
    """A place that another backup program uses"""

    def place(self, now, inside="", snapshots=()):
        one = desk(settings={"host": "192.0.2.5"})
        one.open_place = mock.Mock(side_effect=[now, "new"])
        one.reach = lambda p: ([], {}, [], "/to")
        done = []
        one.restic = lambda place, args, **_: (done.append((place["path"], args[0])), (True, json.dumps(list(snapshots))))[1]
        one.read_place = lambda _: {"kind": "folder", "path": "/mnt/copies", "name": "/mnt/copies"}
        with mock.patch.object(engine, "command", lambda *a, **k: (True, inside)):
            out = one.backup_add({"kind": "folder"})
        return one, out, done

    def test_an_empty_folder_is_used_as_it_is(self):
        one, _, done = self.place("new", "lost+found\n")
        self.assertEqual(next(iter(one.state["backups"].values()))["place"]["path"], "/mnt/copies")
        self.assertEqual(done, [("/mnt/copies", "init")])

    def test_one_with_something_in_it_gets_a_folder_of_its_own(self):
        for now, inside, snapshots in (("new", "kopia.repository.f\nk01", ()), ("locked", "config\ndata\nREADME", ()), ("ready", "", [{"hostname": "somebody"}])):
            one, _, done = self.place(now, inside, snapshots)
            self.assertEqual(next(iter(one.state["backups"].values()))["place"]["path"], "/mnt/copies/OneClickarr backup")
            self.assertEqual([d for d in done if d[1] == "init"], [("/mnt/copies/OneClickarr backup", "init")])

    def test_its_own_copies_are_found_again(self):
        one, out, done = self.place("ready", "", [{"hostname": "oneclickarr"}])
        self.assertTrue(out["again"])
        self.assertNotIn("init", [d[1] for d in done])

    def test_a_locked_one_asks_for_the_key(self):
        one, out, _ = self.place("locked", "config\nkeys\ndata\n")
        self.assertEqual(out, {"locked": True})
        self.assertNotIn("backups", one.state)

    def test_only_its_own_copies_are_tidied_up(self):
        text = pathlib.Path(backup.__file__).read_text(encoding="utf-8")
        for line in text.splitlines():
            if '"forget"' in line and "restic(" in line:
                self.assertIn('"--host", "oneclickarr"', line)


if __name__ == "__main__":
    os.chdir(pathlib.Path(__file__).parent.parent)
    unittest.main()
