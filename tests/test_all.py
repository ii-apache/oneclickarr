"""Checks that need no Docker and no internet:  python3 -m unittest discover tests"""
import base64
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOME)
from oneclickarr import line  # noqa: E402
from oneclickarr import already, backup, bell, brings, bring, care, catalog, connect, dns, drives, enter, family, far, feeds, files, folders, helper, live, mail, mend, more, net, others, ownlist, people, plugins, prices, proxy, repair, hardware, look, safe, serve, patches, snmp, space, ups, vpn  # noqa: E402

ORDER, APPS = catalog.load()
LINK = re.compile(r"\]\(((?:guide|page|app|https?):[^)]*)\)")
COMMON = {"folder": "/opt/x", "data": "/srv/media", "places": {"movies": "/mnt/movies"}, "timezone": "Etc/UTC", "uid": 1000, "gid": 1000, "host": "server",
          "listen": "", "graphics": [44], "drives": ["/dev/sda"], "ipv4_only": "false", "login.user": "owner", "login.password": "x" * 12, "login.email": "owner@example.com"}


def text_of(*path):
    with open(os.path.join(HOME, *path), encoding="utf-8") as f:
        return f.read()


def pages():
    yield "start", None, text_of("catalog", "start.md")
    for name, app in APPS.items():
        yield name, app, app["guide"]
        for p in app["plugins"]["list"]:
            yield f"{name}/{p['id']}", app, p["guide"]


class Catalog(unittest.TestCase):
    def test_every_app_is_complete(self):
        icons = text_of("static", "icons.js")
        for name, app in APPS.items():
            with self.subTest(name):
                for key in ("name", "tagline", "about", "icon", "color", "does", "website", "signin", "download", "services"):
                    self.assertIn(key, app)
                self.assertIn(name, app["services"])
                self.assertGreater(len(app["guide"]), 300)
                self.assertRegex(icons, rf'["\s,{{]"?{re.escape(app["icon"])}"?:')
                for other in app.get("better_with", []) + app.get("addon_to", []) + app.get("stays_for", []):
                    self.assertIn(other, APPS)

    def test_every_folder_is_listed(self):
        there = {n for n in os.listdir(catalog.HERE) if os.path.isdir(os.path.join(catalog.HERE, n))}
        self.assertEqual(there, set(APPS))

    def test_every_plugin_has_a_guide_and_a_way_in(self):
        for name, app in APPS.items():
            for p in app["plugins"]["list"]:
                with self.subTest(f"{name}/{p['id']}"):
                    self.assertGreater(len(p["guide"]), 200)
                    self.assertTrue(name in plugins.WAYS or app["plugins"].get("by_hand") or p.get("by_hand") or name == "emby")

    def test_links_in_guides_lead_somewhere(self):
        for where, _, text in pages():
            for to in LINK.findall(text):
                with self.subTest(f"{where}: {to}"):
                    kind, _, rest = to.partition(":")
                    if kind == "guide":
                        self.assertIn(rest.split("/")[0], APPS)
                    elif kind == "page":
                        self.assertIn(rest.split("/")[0], ("store", "files", "apps", "plugins", "plugin", "guides", "choose", "settings", "app", "backups", "space", "check", ""))
                    elif kind in ("http", "https"):
                        self.assertEqual(kind, "https")

    def test_every_guide_says_where_to_get_more_help(self):
        places = json.loads(text_of("catalog", "help.json"))
        known = {w for w, app, _ in pages() if app}
        self.assertEqual(set(places) - known, set())
        for where, app, text in pages():
            if app:
                with self.subTest(where):
                    last = text.split("\n## ")[-1]
                    self.assertTrue(last.startswith("Where to get more help\n"))
                    self.assertRegex(last, r"\]\(https://")
                    self.assertIn(f"page:app/{app['id']}/log", last)
                    self.assertIn("## If something goes wrong\n" if "/" not in where else "## ", text)
                    titles = re.findall(r"^## (.+)$", text, re.M)
                    self.assertEqual(len(titles), len(set(titles)))
        for name in APPS:
            self.assertGreaterEqual(len(places.get(name, [])), 2, name)

    def test_guides_are_built_alike(self):
        """Somebody who has read one guide finds everything in the next one, and no sentence is a riddle."""
        for name, app in APPS.items():
            with self.subTest(name):
                parts = re.findall(r"^# (.+)$", app["guide"], re.M)
                self.assertEqual((parts[0], parts[-1]), ("Start here", "When you need help"))
                self.assertLessEqual(len(parts), 3)
                self.assertTrue(app["guide"].startswith("# Start here\n## What it does\n"))
        for where, _, text in pages():
            with self.subTest(where):
                self.assertNotRegex(text, r"(?m)^\|", "the page can't show tables")
                for line in re.sub(r"\]\([^)]*\)|[*`#\[]", "", text).split("\n"):
                    for sentence in re.split(r"(?<=[.!?:])\s+", line):
                        self.assertLessEqual(len(sentence.split()), 32, sentence)

    def test_links_to_chapters_lead_to_a_chapter(self):
        slug = lambda t: re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")  # noqa: E731
        for where, _, text in pages():
            for to in LINK.findall(text):
                if to.startswith("guide:") and "/" in to:
                    app, spot = to[6:].split("/")
                    self.assertIn(spot, [slug(t) for t in re.findall(r"^## (.+)$", APPS[app]["guide"], re.M)], where)
                if to.startswith("page:plugin/"):
                    _, app, plugin = to[5:].split("/")
                    self.assertIn(plugin, [p["id"] for p in APPS[app]["plugins"]["list"]], where)

    def test_ports_do_not_clash(self):
        ports = [(a["port"], k) for a in APPS.values() if a.get("port") and not a.get("unlisted") for k in a.get("port_kinds", ["tcp"])] + [(p["port"], p.get("kind", "tcp")) for a in APPS.values() for p in a.get("extra_ports", [])]
        self.assertEqual(sorted(ports), sorted(set(ports)))

    def test_every_app_makes_a_compose_file(self):
        slots = re.compile(r"\{secret\.([a-z0-9_]+)\}")
        for name, app in APPS.items():
            for behind in ({name}, set()) if app.get("vpn") else (set(),):
                with self.subTest(name, vpn=bool(behind)):
                    secrets = {s: "abc" for s in slots.findall(json.dumps(app["services"]))}
                    secrets.update({s["waits_for"]: "abc" for s in app["services"].values() if s.get("waits_for")})
                    own = {"port": app.get("port") or 1, "options": {o["key"]: o.get("default", "") for o in app.get("options", [])}, "secrets": secrets}
                    text = catalog.compose(APPS, {name: own}, COMMON, behind)
                    self.assertIn(f'container_name: "oneclickarr-{name}"', text)
                    self.assertNotRegex(text, r"\{(secret|option)\.")
                    self.assertNotIn(":latest-", text.replace("crowdsec:latest-debian", ""))  # that one can read the journal

    def test_choices(self):
        choose = json.loads(text_of("catalog", "choose.json"))
        self.assertEqual([k["id"] for k in choose["kinds"]], ["vpn", "usenet", "indexer"])
        for kind in choose["kinds"]:
            self.assertGreater(len(kind["items"]), 4)
            for item in kind["items"]:
                self.assertTrue(item["url"].startswith("https://"), item["name"])


class Deleting(unittest.TestCase):
    def test_needs_the_password(self):
        page = text_of("oneclickarr", "page.py")
        self.assertNotIn("delete", re.search(r"^OPS = \{(.*)\}", page, re.M).group(1))  # only /api/delete may ask for it, which checks the password

    def test_other_apps_are_known(self):
        for name in APPS:
            for other, how in connect.traces(name):
                self.assertIn(other, APPS)
                self.assertTrue(callable(how))

    def test_leftovers_stay_inside_the_data_folder(self):
        for name, app in APPS.items():
            self.assertRegex(app.get("set_aside", "cloud"), r"^[a-z]+$")
            for path in app.get("leftovers", []):
                with self.subTest(f"{name}: {path}"):
                    self.assertRegex(path, r"^[a-z]+/[a-z]+[._][a-z*]+\*?$")


class Feeds(unittest.TestCase):
    def fed(self, app, **more):
        desk = type("Desk", (), {"state": {"apps": {}, "settings": {}}, "drives_missing": []})()
        return feeds.FEEDS[app](type("Box", (), {"desk": desk, "own": lambda self, a: {}, "there": lambda self, a: None, **more})())

    def drives(self, status, threshold=3, smart=True):
        class Said:
            def __init__(self, body):
                self.json = lambda: body
        device = {"device_name": "sda", "model_name": "Disk", "capacity": 14000519643136, "device_status": status}
        said = {"/api/summary": {"data": {"summary": {"x": {"device": device, **({"smart": {"collector_date": "2026-12-28T20:03:33.161970067Z", "temp": 33, "power_on_hours": 19497}} if smart else {})}}}},
                "/api/settings": {"settings": {"metrics": {"status_threshold": threshold}}}}
        real, feeds.ask = feeds.ask, lambda url: Said(said[url.removeprefix("http://scrutiny")])
        try:
            return self.fed("scrutiny", url=lambda self, app: "http://scrutiny", log=lambda self, app, **_: "")
        finally:
            feeds.ask = real

    def test_drives(self):
        for status, threshold, smart, word, todos in ((0, 3, True, "Passed", 0), (2, 3, True, "Failed", 1), (2, 1, True, "Passed", 0), (1, 1, True, "Failed", 1), (8, 3, True, "Passed", 0), (0, 3, False, "Not checked yet", 0)):
            with self.subTest(status=status, threshold=threshold, smart=smart):
                got, todo = self.drives(status, threshold, smart)
                self.assertEqual((got["rows"][0]["word"], len(todo)), (word, todos))
                self.assertIn("14 TB", got["rows"][0]["text"])

    def test_every_feed_belongs_to_an_app(self):
        self.assertLessEqual(set(feeds.FEEDS), set(APPS))

    def test_updates_diun_found(self):
        now = feeds.datetime.datetime.now(feeds.datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456789Z")
        line = " \x1b[90mMon, 28 Dec 2026 20:06:05 EST\x1b[0m \x1b[32mINF\x1b[0m \x1b[1mImage update found\x1b[0m \x1b[36mimage=\x1b[0mdocker.io/library/redis:8 \x1b[36mprovider=\x1b[0mdocker\n"
        with mock.patch.object(feeds.engine, "recent", lambda *_, **__: []):
            got, _ = self.fed("diun", log=lambda self, app, times: now + line + "2020-01-01T00:00:00Z" + line.replace("redis", "old"))
        self.assertEqual([r["name"] for r in got["rows"]], ["redis:8"])


class TwoTailscales(unittest.TestCase):
    """OneClickarr's Tailscale next to one of the computer itself. Which one counts, and does OneClickarr's step back?"""
    def look(self, own, ours):
        desk = helper.Desk.__new__(helper.Desk)
        desk.state = {"apps": {"tailscale": {}} if ours else {}, "tailnet_names": ["pc.net", "pc", "100.64.0.1"]}
        desk.health, desk.numbers, desk.asked_in, desk.switching, queued = {"tailscale": {"state": "running"}}, {}, time.time(), False, []
        desk.queue = lambda title, *_: queued.append(title)
        said = lambda account, state="Running": {"BackendState": state, "CurrentTailnet": {"Name": account}, "Self": {"DNSName": "pc.net.", "TailscaleIPs": ["100.64.0.1"]}}  # noqa: E731
        desk.tailnet = None
        desk.own_tailscale = lambda peers=False: said(own) if own else None
        with mock.patch.object(helper.engine, "command", lambda *_, **__: (True, json.dumps(said(*ours)))):
            return desk.ask_tailscale(), queued

    def test_only_the_computers_own(self):
        net, queued = self.look("me", None)
        self.assertTrue(net["on"] and net["host"] and not queued)

    def test_own_one_came_later(self):
        self.assertTrue(self.look("me", ("me",))[1])

    def test_ours_never_signed_in(self):
        self.assertTrue(self.look("me", ("", "NeedsLogin"))[1])

    def test_another_account_stays_apart(self):
        net, queued = self.look("work", ("me",))
        self.assertTrue(net["on"] and not net["host"] and not queued)

    def test_own_one_is_off(self):
        net, queued = self.look(None, ("me",))
        self.assertTrue(net["on"] and not net["host"] and not queued)
        self.assertIsNone(self.look(None, None)[0])


class Vpn(unittest.TestCase):
    KEY = "yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk="

    def test_reads_a_wireguard_file(self):
        self.assertTrue(vpn.read(f"[Interface]\nPrivateKey = {self.KEY}\nAddress = 10.2.0.2/32\nDNS = 10.2.0.1\n[Peer]\nPublicKey = {self.KEY}\nAllowedIPs = 0.0.0.0/0\nEndpoint = 192.0.2.10:51820\n"))

    def test_refuses_anything_else(self):
        for text in ("", "hello", "[Interface]\nPrivateKey = short\n", "client\ndev tun\nremote example.com 1194\n"):
            with self.assertRaises(Exception):
                vpn.read(text)


class GraphicsChip(unittest.TestCase):
    def test_only_what_the_chip_knows(self):
        said = """vainfo: Driver version: Intel iHD driver
      VAProfileMPEG2Main              :	VAEntrypointVLD
      VAProfileH264High               :	VAEntrypointVLD
      VAProfileH264High               :	VAEntrypointEncSliceLP
      VAProfileHEVCMain               :	VAEntrypointVLD
      VAProfileHEVCMain               :	VAEntrypointEncSlice
      VAProfileHEVCMain10             :	VAEntrypointVLD
      VAProfileVP9Profile0            :	VAEntrypointVLD"""
        can = connect.chip_can(said)
        self.assertEqual(can["HardwareDecodingCodecs"], ["h264", "hevc", "mpeg2video", "vp9"])
        self.assertEqual((can["EnableDecodingColorDepth10Hevc"], can["EnableDecodingColorDepth10Vp9"], can["EnableHardwareEncoding"], can["AllowHevcEncoding"]), (True, False, True, True))
        self.assertIsNone(connect.chip_can("error: failed to initialize display"))


class OtherContainers(unittest.TestCase):
    def test_known_apps(self):
        for image, app in {"lscr.io/linuxserver/sonarr:latest": "sonarr", "ghcr.io/hotio/radarr:nightly": "radarr", "binhex/arch-qbittorrentvpn": "qbittorrent", "linuxserver/plex": "plex", "ghcr.io/immich-app/immich-server:release": "immich", "docker.io/library/nextcloud:31": "nextcloud",
                           "fallenbagel/jellyseerr:latest": "seerr", "vaultwarden/server:latest": "vaultwarden", "localhost:5000/tools/sonarr:1": "sonarr", "postgres:17": None, "someone/server": None, "nginx": None}.items():
            with self.subTest(image):
                self.assertEqual(others.same_app(image, APPS), app)

    def test_a_version_and_a_fingerprint_together(self):
        fixed = "@sha256:" + "a" * 64
        for image, app in {"ghcr.io/advplyr/audiobookshelf:2.39.0": "audiobookshelf", "klutchell/unbound:1.26.3": "unbound", "qmcgaw/gluetun": "vpn", "localhost:5000/tools/sonarr": "sonarr"}.items():
            with self.subTest(image):
                self.assertEqual(others.same_app(image + fixed, APPS), app)

    def test_a_tailscale_in_a_container(self):
        one = lambda name, net, image="tailscale/tailscale:v1.2@sha256:ab", **more: {"Names": [f"/{name}"], "State": "running", "Image": image, "HostConfig": {"NetworkMode": net}, "Labels": {}, **more}  # noqa: E731
        self.assertEqual(others.tailscale_there([one("beside-an-app", "mynet"), one("whole", "host")]), "whole")
        self.assertIsNone(others.tailscale_there([one("beside-an-app", "mynet"), one("off", "host", State="exited"), one("ours", "host", Labels={"oneclickarr.app": "tailscale/tailscale"}), one("x", "host", "nginx")]))

    def test_the_port_adguard_says(self):
        with tempfile.TemporaryDirectory() as top, mock.patch.object(bring, "HOST", ""):
            for text, port in {"http:\n  doh:\n    routes:\n      - GET /x\n  address: 0.0.0.0:8889\n  session_ttl: 1h\ndns:\n  address: 1.1.1.1:53\n": [8889], "bind_host: 0.0.0.0\nbind_port: 81\n": [81], "dns:\n  address: 1.1.1.1:53\n": []}.items():
                with open(f"{top}/AdGuardHome.yaml", "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(bring.Bring.said_in_file("adguard", {"Mounts": [{"Source": "/nowhere"}, {"Source": top}]}), port)

    def test_a_page_that_wants_https(self):
        box = bring.Bring()
        box.apps = {"adguard": {}}
        answers = {"http": net.Answer(400, [], "Client sent an HTTP request to an HTTPS server.\n"), "https": net.Answer(302, [("Location", "/login.html")], "")}
        with mock.patch.object(bring, "ask", lambda url, **_: answers[url.split(":")[0]]):
            self.assertIsNone(box.try_at("adguard", "h", 3000, False))
            self.assertEqual(box.try_at("adguard", "h", 3000, True), "")

    def test_the_port_with_the_page(self):
        self.assertEqual(others.web_port([(6881, 6881), (8080, 9000)], None), (9000, False))
        self.assertEqual(others.web_port([(80, 8000), (8989, 18989)], {"inside": 8989}), (18989, False))
        self.assertEqual(others.web_port([(8443, 8443)], None), (8443, True))
        self.assertIsNone(others.web_port([(5432, 5432)], None))

    def test_leaves_its_own_alone(self):
        make = lambda name, **labels: {"Id": name, "Names": ["/" + name], "Image": "x", "State": "running", "Status": "Up", "Labels": {k.replace("_", "."): v for k, v in labels.items()}}  # noqa: E731
        found = others.find(APPS, [make("a", oneclickarr_app="sonarr/sonarr"), make("b", com_docker_compose_project="oneclickarr"), make("c", com_docker_compose_project="mine"), make("d")])
        self.assertEqual([o["name"] for o in found], ["c", "d"])

    def test_the_new_image_brings_its_own_settings(self):
        image = {"Env": ["PATH=/bin", "VERSION=1"], "Cmd": ["run"], "Labels": {"v": "1"}, "ExposedPorts": {"80/tcp": {}}}
        mine = {"Env": ["PATH=/bin", "VERSION=1", "TZ=UTC"], "Cmd": ["run"], "Labels": {"v": "1", "my": "x"}, "ExposedPorts": {"80/tcp": {}, "90/tcp": {}}}
        self.assertEqual(others.without_defaults(mine, image), {"Env": ["TZ=UTC"], "Labels": {"my": "x"}, "ExposedPorts": {"90/tcp": {}}, "Volumes": {}})


class PricesRead(unittest.TestCase):
    """The rules in choose.json against the words that stood on the companies' pages on December 28, 2026."""
    SAID = {
        "https://protonvpn.com/pricing": "65% off VPN Plus <s>$9.99</s> $3.49/month Save $156 Billed at $83.76 for the first 24 months, then renews at $83.88 every 12 months.",
        "https://nordvpn.com/pricing/": "<b>$2.99</b>per month /mo + 3 EXTRA months $312.93 <b>$80.73</b> for the first 27 months. Sales tax may apply. Renews at $139.08/year. $4.99 per month $173.85 $74.85 for the first 15 months",
        "https://surfshark.com/pricing": "Save 89% Surfshark Starter $2.09/mo. +3 EXTRA months old price <span>$511.65</span> sale price $56.43 for the first 27 months",
        "https://mullvad.net/en/pricing/": "1 month <h3>\u20ac5</h3> per month 1 year \u20ac5 per month",
        "https://windscribe.com/upgrade": "Billed $9.00 USD every month Billed $69 USD every 12 months",
        "https://airvpn.org/buy/": "One month 7 \u20ac Three months 15 \u20ac Save 28% (5 \u20ac/month) One year 49 \u20ac 39.20 \u20ac Save 53% (3.27 \u20ac/month) Two years 79 \u20ac",
        "https://www.privateinternetaccess.com/buy-vpn-online": "3 Years + 3 Months EXTRA $2.03/moSelect Plan Autorenews at $79 every 3 years",
        "https://www.expressvpn.com/order": "2 Years + 4 Months Billed $419.72 $83.72 for the first 28 Months. Then autorenews at $99.95 annually.",
        "https://www.eweka.nl/en": "Select a Plan 1 Month \u20ac9,50 14,49/mo Save 52% Special Offer \u20ac6,99/mo 12 Months \u20ac9,00",
        "https://www.newshosting.com": "Lite for only $10.00/mo Regularly: $19.94/mo $12.95/mo Unlimited Usenet Data",
        "https://signup.easynews.com/checkout/": "Unlimited $29.94 $ 9.99 /mo Today's Total: $9.99/mo $119.88 billed annually",
        "https://www.tweaknews.eu": "Ultimate + VPN \u20ac155,40/yr \u20ac 9,07 /mo",
        "https://www.newsdemon.com": "UNL GB Recurring + VPN Unlimited Speed 50 Connections $6 /mth Less than $0.20/day",
        "https://www.usenetserver.com/pricing": "1 Month - $ 14.95 /mo - Total Price: $14.95 12 Months Regular Price: $19.94/mo $ 7.95 /mo Total Price: $95.40 Days of",
        "https://www.newsgroup.ninja/en/signup": "MONTHLY $7.99 /mo YEARLY $5.83 /mo",
        "https://newsgroupdirect.com": "$50 / year <del>$90</del> regular price Renews at $50 a year.",
        "https://frugalusenet.com": "$ <b>5</b> <sup>.99</sup> Per Month w/ 5000+ Days $60 per year - incl",
        "https://www.vipernews.com": "VIPER10 As low as $1.79/month VIPERUNL As low as $3.59/month",
        "https://4usenet.com/": "Frugal Usenet Netnews $1.99 per 5 GB Newshosting Highwinds 6,708d deal was $19.94 $1.67 /mo Newshosting deal $1.67 /mo Easynews deal $1.99 /mo",
        prices.RATES: "<Cube currency='USD' rate='1.0700'/><Cube currency='GBP' rate='0.8359'/>",
    }

    def make(self, said):
        def get(url):
            if url not in said:
                raise OSError("refused")
            return said[url]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return prices.Prices(folder.name, json.loads(text_of("catalog", "choose.json")), get)

    def test_every_rule(self):
        read = self.make(self.SAID)
        read.read()
        for name, item in read.items.items():
            with self.subTest(name):
                got = read.saved["items"][name]
                self.assertEqual(got["price"].split(",")[0].split(" with")[0], item["price"].split(",")[0].split(" with")[0])
                self.assertAlmostEqual(got["start"], item["start"], delta=0.12)
                if "later" in got:
                    self.assertEqual((got["later"], round(got["year"])), (item["later"], round(item["year"])))
        self.assertEqual(read.saved["items"]["Newshosting"]["deal"], "$1.67 a month")
        self.assertNotIn("deal", read.saved["items"]["Frugal Usenet"])

    def test_a_page_that_fails_keeps_the_last_price(self):
        read = self.make(dict(self.SAID))
        read.read()
        before = dict(read.saved["items"])
        read.get = lambda url: {"https://www.vipernews.com": "VIPERUNL As low as $99.00/month", "https://mullvad.net/en/pricing/": "1 month \u20ac6 per month"}.get(url, "")
        read.read()
        self.assertEqual(read.saved["items"]["ViperNews"], before["ViperNews"])  # 99 dollars can't be right
        self.assertEqual(read.saved["items"]["NordVPN"], before["NordVPN"])
        self.assertEqual(read.saved["items"]["Mullvad"]["price"], "\u20ac6 a month")

class Drives(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(drives.split("@abc123/Films/HD"), ("abc123", "Films/HD"))
        self.assertEqual(drives.split("@abc123"), ("abc123", ""))
        self.assertEqual(drives.split("/srv/media"), (None, "/srv/media"))

    def test_books_follow_their_place(self):
        self.assertEqual(catalog.home_of("media/books/Calibre", "/srv/media", {"books": "@abc123/Books"}), "@abc123/Books/Calibre")
        self.assertEqual(catalog.home_of("media/bookshelf", "/srv/media", {"books": "@abc123/Books"}), "/srv/media/media/bookshelf")

    def test_the_compose_file_gets_volumes(self):
        got = drives.bind("@abc123/Films", "/data/media/movies", {"abc123": "vol"}, read_only=True)
        self.assertEqual(got, {"type": "volume", "source": "vol", "target": "/data/media/movies", "read_only": True, "volume": {"nocopy": True, "subpath": "Films"}})
        self.assertEqual(drives.bind("/srv/tv", "/data/media/tv", {}, read_only=True), "/srv/tv:/data/media/tv:ro")

    def test_options(self):
        smb = {"kind": "smb", "host": "10.0.0.9", "share": "media", "user": "sam", "password": "p w", "version": "3.0"}
        o = drives.options(smb, 1000, 1001)
        self.assertEqual((o["type"], o["device"]), ("cifs", "//10.0.0.9/media"))
        self.assertIn("uid=1000,gid=1001", o["o"])
        self.assertIn("password=p w,vers=3.0", o["o"])
        self.assertIn("uid=33,gid=33", drives.options(smb, 1000, 1001, web=True)["o"])
        self.assertNotEqual(drives.volume_name("abc123", o), drives.volume_name("abc123", {**o, "o": "x"}))
        self.assertEqual(drives.options({"kind": "nfs", "host": "nas", "share": "/export/media", "version": "3"}, 1, 1)["device"], ":/export/media")

    def test_raid(self):
        text = ("Personalities : [raid1] [raid6] [raid5] [raid4]\nmd1 : active raid5 sdd1[3] sdc1[1](F) sdb1[0]\n      7813770240 blocks super 1.2 level 5, 512k chunk, algorithm 2 [3/2] [U_U]\n"
                "      [===>.......]  recovery = 18.4% (1/2) finish=300min speed=1K/sec\n\nmd0 : active raid1 sda1[0] sde1[1]\n      976630336 blocks super 1.2 [2/2] [UU]\n\nunused devices: <none>\n")
        one, two, pool = drives.arrays(text, {"tank": "DEGRADED"})
        self.assertEqual((one["name"], one["kind"], one["disks"], one["working"], one["bad"], one["busy"], one["percent"]), ("md1", "RAID 5", 3, 2, True, "Rebuilding", 18.4))
        self.assertEqual((two["name"], two["bad"], two["busy"]), ("md0", False, None))
        self.assertTrue(pool["bad"])
        self.assertEqual(drives.arrays("", {}), [])


class NasHealth(unittest.TestCase):
    def test_language(self):
        ask = snmp.question("public", ["1.3.6.1.2.1.1.5.0", "1.3.6.1.4.1.6574.1.2.0"], 77)
        got = snmp.answer(ask, 77)  # a question has the shape of an answer without values
        self.assertEqual([o for o, _ in got], ["1.3.6.1.2.1.1.5.0", "1.3.6.1.4.1.6574.1.2.0"])
        with self.assertRaises(ValueError):
            snmp.answer(ask, 78)
        self.assertEqual(snmp._value(2, snmp._number(-5)[2:]), -5)
        self.assertEqual(snmp._value(2, snmp._number(300)[2:]), 300)

    def test_large_volumes(self):
        disk = "1.3.6.1.2.1.25.2.1.4"
        rows = {f"{c}.{r}": v for r, line in {"1": (disk, "/", 4096, 600000, 400000), "51": (disk, "/volume1", 4096, -386547056, 1000000000)}.items() for c, v in zip((2, 3, 4, 5, 6), line)}
        self.assertEqual(snmp.volumes(rows), [{"name": "volume1", "size": (2**32 - 386547056) * 4096, "free": (2**32 - 386547056 - 1000000000) * 4096}])


class WholeComputer(unittest.TestCase):
    """The file explorer shows every drive, and changes nothing there."""

    def setUp(self):
        self.d = os.path.realpath(self.enterContext(tempfile.TemporaryDirectory()))
        for at in ("data/media/movies", "drives/computer/home/me", "drives/computer/mnt/nas/films", "drives/computer/proc/1", "drives/computer/run/lock", "drives/computer/run/media/me/STICK"):
            os.makedirs(f"{self.d}/{at}")
        for name in ("home/me/a.txt", "home/me/.hidden", "mnt/nas/films/Heat.mkv"):
            with open(f"{self.d}/drives/computer/{name}", "w") as f:
                f.write("hello")
        os.symlink("/mnt/nas/films", f"{self.d}/drives/computer/home/me/films")
        os.symlink("../../../../../../etc", f"{self.d}/drives/computer/home/me/out")
        os.symlink("/home/me/loop", f"{self.d}/drives/computer/home/me/loop")
        for name, value in (("ROOT", f"{self.d}/data"), ("DRIVES", f"{self.d}/drives")):
            self.enterContext(mock.patch.object(files, name, value))

    def names(self, path, **more):
        return [i["name"] for i in files.do_list({"path": path, **more})["items"]]

    def test_it_shows_what_is_there(self):
        self.assertEqual(self.names("@computer"), ["home", "mnt", "run"])  # not proc
        self.assertEqual(self.names("@computer/run"), ["media"])
        self.assertEqual(self.names("@computer/run/media/me"), ["STICK"])
        self.assertEqual(self.names("@computer/home/me"), ["films", "a.txt"])
        self.assertIn(".hidden", self.names("@computer/home/me", hidden=True))
        self.assertEqual(self.names("@computer/home/me/films"), ["Heat.mkv"])  # a link counts from the top of the computer

    def test_no_way_out_and_nothing_that_is_no_file(self):
        self.assertEqual(files.at("@computer/home/me/out"), f"{self.d}/drives/computer/etc")
        for path in ("@computer/proc/1", "@computer/run/lock", "@computer/home/me/loop", "@computer/../x"):
            with self.subTest(path), self.assertRaises(files.No):
                files.at(path)

    def test_it_changes_nothing_there(self):
        for work, ask in ((files.do_move, {"paths": ["@computer/home/me/a.txt"], "to": "media/movies"}), (files.do_trash, {"paths": ["@computer/home/me/a.txt"]}), (files.do_rename, {"path": "@computer/home/me/a.txt", "name": "b"}), (files.do_make, {"path": "@computer/home/me", "name": "b"}),
                          (files.do_copy, {"paths": ["media/movies"], "to": "@computer/home/me"}), (files.do_move, {"paths": ["media/movies"], "to": "@computer/mnt"})):
            with self.subTest(work.__name__), self.assertRaises(files.No):
                work(ask)
        self.assertEqual(sorted(os.listdir(f"{self.d}/drives/computer/home/me")), [".hidden", "a.txt", "films", "loop", "out"])

    def test_copying_from_there(self):
        files.do_copy({"paths": ["@computer/home/me/films", "@computer/home/me/a.txt"], "to": "media/movies"})
        for _ in range(100):
            if files.JOBS[-1]["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(files.JOBS[-1]["state"], "done", files.JOBS[-1])
        self.assertEqual(sorted(os.listdir(f"{self.d}/data/media/movies")), ["a.txt", "films"])
        self.assertTrue(os.path.exists(f"{self.d}/data/media/movies/films/Heat.mkv"))
        self.assertTrue(os.path.exists(f"{self.d}/drives/computer/mnt/nas/films/Heat.mkv"))

    def test_every_drive_is_listed_and_a_nas_that_is_off_keeps_nobody_waiting(self):
        os.makedirs(f"{self.d}/proc/1")
        with open(f"{self.d}/proc/1/mounts", "w") as f:
            f.write("/dev/sda2 / ext4 rw 0 0\n/dev/sda1 /boot/efi vfat rw 0 0\nproc /proc proc rw 0 0\ntmpfs /run tmpfs rw 0 0\n/dev/sdb1 /run/media/me/My\\040Stick vfat rw 0 0\n"
                    "/dev/sda2 /var/lib/docker/x ext4 rw 0 0\n/dev/sdc1 /mnt/disk btrfs rw 0 0\n/dev/sdc1 /mnt/again btrfs rw 0 0\n10.0.0.2:/films /mnt/films nfs4 rw 0 0\n//10.0.0.2/tv /mnt/tv cifs rw 0 0\noverlay /var/lib/docker/y overlay rw 0 0\n")
        real, off = os.statvfs, threading.Event()

        def statvfs(path):
            if path.endswith("/mnt/films"):
                off.wait(20)
            return real("/")
        started = time.time()
        with mock.patch.object(helper, "HOST", self.d), mock.patch.object(helper.os, "statvfs", statvfs), mock.patch.object(helper.boxes, "usb_of", lambda p: ("1-2", 5000) if p.endswith("sdb1") else (None, 0)), mock.patch.object(helper, "PATIENCE", 0.2):
            got = helper.connected()
        off.set()
        self.assertLess(time.time() - started, 3)
        self.assertEqual([(d["path"], d["kind"], "size" in d) for d in got], [("/", "disk", True), ("/mnt/disk", "disk", True), ("/mnt/films", "network", False), ("/mnt/tv", "network", True), ("/run/media/me/My Stick", "usb", True)])

    def test_the_compose_file_takes_the_whole_computer(self):
        whole = {"type": "bind", "source": "/", "target": "/drives/computer", "read_only": True}
        text = catalog.compose(APPS, {}, COMMON, set(), {"files": {"image": "x", "volumes": [whole, {"type": "volume", "source": "oneclickarr-files", "target": "/files"}]}})
        self.assertIn('"source": "/"', text)
        self.assertIn("oneclickarr-files", text.split("\nvolumes:")[-1])
        self.assertNotIn("/:", text.split("\nvolumes:")[-1].replace(" ", "").replace('"', ""))

    def test_a_folder_does_not_go_into_itself_by_its_other_name(self):
        shutil.rmtree(f"{self.d}/data/media/movies")
        os.symlink(f"{self.d}/drives/computer/mnt/nas/films", f"{self.d}/data/media/movies")  # stands for a folder that is in here twice
        for path in ("@computer/mnt/nas/films", "@computer/mnt/nas", "@computer/mnt", "@computer"):
            with self.subTest(path), self.assertRaises(files.No):
                files.do_copy({"paths": [path], "to": "media/movies"})
        self.assertEqual(os.listdir(f"{self.d}/drives/computer/mnt/nas/films"), ["Heat.mkv"])

    def test_only_the_owner(self):
        from oneclickarr import page
        for ask in ({"op": "list", "path": "@computer"}, {"op": "copy", "paths": ["media/x", "/@computer/etc"], "to": "media"}, {"path": ["./@computer/etc/passwd"]}):
            self.assertTrue(page.names_computer(ask))
        self.assertFalse(page.names_computer({"op": "list", "path": "media/movies", "hidden": True, "n": 3}))


class MovingFiles(unittest.TestCase):
    def test_nothing_is_lost_or_written_over(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            def put(top, name, text):
                os.makedirs(os.path.dirname(os.path.join(top, name)), exist_ok=True)
                with open(os.path.join(top, name), "w", encoding="ascii") as f:
                    f.write(text)
            put(old, "Film (1999)/film.mkv", "film")
            put(old, "Film (1999)/poster.jpg", "mine")
            put(new, "Film (1999)/poster.jpg", "theirs")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(folders.carry(False, old, new), 2)  # everything is still in the old place
                put(old, "late.txt", "came in meanwhile")
                self.assertEqual(folders.carry(True, old, new), 0)
            got = {p: text_of(new, p) for p in folders.things(new)}
            self.assertEqual(got, {"Film (1999)/film.mkv": "film", "Film (1999)/poster.jpg": "theirs", "Film (1999)/poster (2).jpg": "mine", "late.txt": "came in meanwhile"})


class Explorer(unittest.TestCase):
    def test_paths_stay_inside(self):
        self.assertEqual(files.tidy("/media//movies/./x/"), "media/movies/x")
        for bad in ("../etc", "media/../../etc", ".oneclickarr-trash/x"):
            with self.assertRaises(files.No):
                files.tidy(bad)

    def test_apps_keep_their_folders(self):
        for path in ("media", "downloads/torrents", "photos/library/a.jpg", "media/books", "@abc123"):
            with self.subTest(path), self.assertRaises(files.No):
                files.may_change(path)
        files.may_change("media/movies/Film (1999)/film.mkv")
        self.assertEqual(files.keeper("media/books/Calibre/x"), "Calibre-Web")

    def test_order_and_names(self):
        self.assertEqual(sorted(["Episode 10", "episode 2", "Episode 1"], key=files.natural), ["Episode 1", "episode 2", "Episode 10"])
        for bad in ("", "..", "a/b", "x\ny"):
            with self.assertRaises(files.No):
                files.good_name(bad)


class Mail(unittest.TestCase):
    def test_check(self):
        good = {"address": "me@example.com", "host": "smtp.gmail.com", "port": "465", "security": "ssl", "password": "abcd efgh"}
        self.assertEqual(mail.check(good), {"address": "me@example.com", "host": "smtp.gmail.com", "user": "me@example.com", "security": "ssl", "password": "abcdefgh", "port": 465})
        for wrong in ({"address": "me"}, {"address": "a@b.c>\nBcc: x@y.z"}, {"host": "smtp://x"}, {"port": "many"}, {"security": "maybe"}):
            with self.subTest(wrong), self.assertRaises(drives.No):
                mail.check({**good, **wrong})
        self.assertTrue(set(connect.MAIL) <= set(catalog.load()[1]))


class Backups(unittest.TestCase):
    def test_when(self):
        def at(day, hour, minute=0):
            return datetime.datetime(2027, 1, day, hour, minute, tzinfo=datetime.UTC).timestamp()

        night, sunday = {"hour": 4, "every": "day"}, {"hour": 4, "every": "week"}
        self.assertEqual(backup.moment(night, "Etc/UTC", at(6, 5)), at(6, 4))
        self.assertEqual(backup.moment(night, "Etc/UTC", at(6, 3, 59)), at(5, 4))
        self.assertEqual(backup.moment(sunday, "Etc/UTC", at(6, 5)), at(3, 4))  # January 3, 2027 is a Sunday
        self.assertEqual(backup.moment(sunday, "Etc/UTC", at(3, 3)), datetime.datetime(2026, 12, 27, 4, tzinfo=datetime.UTC).timestamp())
        self.assertEqual(backup.moment(night, "America/New_York", at(6, 10)), at(6, 9))
        self.assertEqual(backup.moment(night, "Not/AZone", at(6, 5)), at(6, 4))


class PowerCuts(unittest.TestCase):
    def test_picture(self):
        raw = {"ups.status": "OB DISCHRG LB", "battery.charge": "18", "battery.runtime": "240", "ups.load": "25", "ups.realpower.nominal": "400", "ups.mfr": "Example", "ups.model": "Back 500 FW:1.2"}
        self.assertEqual({k: v for k, v in ups.picture(raw).items() if k in ("battery", "low", "charge", "left", "watts", "model")}, {"battery": True, "low": True, "charge": 18, "left": 240, "watts": 100, "model": "Example Back 500"})
        self.assertFalse(ups.picture({"ups.status": "OL CHRG"})["battery"])
        with self.assertRaises(ValueError):
            ups.picture({})

    def test_a_ups_that_goes_silent_during_a_power_cut(self):
        said = []
        desk = types.SimpleNamespace(state={"ups": {"kind": "net", "percent": 30, "minutes": 5, "after": 0, "off": False}}, ups={"battery": True, "charge": 90, "when": 1000}, ups_misses=0, ups_fresh=True, out_since=1000, told_out=True, turning_off=None, say_power=lambda *a: said.append(a))
        with mock.patch.object(ups, "read", side_effect=OSError):
            for now in range(1003, 1500, 3):
                ups.Power.look_at_ups(desk, now)
            self.assertTrue(desk.ups["away"] and desk.out_since)
            ups.Power.look_at_ups(desk, 1700)
        self.assertIsNone(desk.out_since)  # the other checks go on
        self.assertEqual(said, [])  # and nobody is told that the power is back


class Persons(unittest.TestCase):
    def setUp(self):
        self.desk = helper.Desk.__new__(helper.Desk)
        self.desk.state = {"login": {"user": "owner", "email": "owner@example.com"}, "apps": {"jellyfin": {}, "seerr": {}, "komga": {}}, "people": {}}
        self.good = {"show": "Anna", "name": "anna", "password": "river-lamp-47", "apps": ["seerr", "komga", "sonarr"]}

    def test_who_may_be_added(self):
        new = self.desk.check_person(self.good, {"have": [], "want": []}, {})
        self.assertEqual(new["want"], ["jellyfin", "seerr", "komga"])  # Seerr needs Jellyfin, and Sonarr has no such accounts
        self.assertEqual((new["email"], new["mail"]), ("anna@example.com", False))
        for wrong in ({"name": "owner"}, {"name": "a b"}, {"name": "ben"}, {"password": "short"}, {"password": "with a space in it"}, {"email": "owner@example.com"}, {"email": "x"}, {"show": ""}, {"age": 5}):
            with self.subTest(wrong), self.assertRaises(drives.No):
                self.desk.check_person({**self.good, **wrong}, {"have": [], "want": []}, {"x": {"name": "ben", "email": "ben@example.com"}})

    def test_only_what_changed(self):
        old = {**self.desk.check_person(self.good, {"have": [], "want": []}, {}), "have": ["jellyfin", "seerr"]}
        self.assertEqual(self.desk.check_person({**self.good, "password": ""}, old, {})["fresh"], ["komga"])
        self.assertEqual(self.desk.check_person({**self.good, "password": "another-one-12"}, old, {})["fresh"], ["jellyfin", "seerr", "komga"])

    def test_every_app_is_known(self):
        self.assertTrue(set(people.PEOPLE) <= set(catalog.load()[1]))


class Settings(unittest.TestCase):
    """The parts that work by themselves: every one has a switch, and nothing odd can be saved."""

    def test_every_part_has_a_switch_and_a_name(self):
        page = text_of("static", "settings.js") + text_of("static", "patches.js")
        for name, fields in care.CARE.items():
            self.assertIn("on", fields, name)
            self.assertIsInstance(fields["on"], bool, name)
            self.assertIn(name, care.TITLES)
            self.assertTrue(f'part("{name}"' in page or f'toggle("{name}"' in page or f"care.{name}" in page, f"{name} has a place on the Settings page")

    def test_every_kind_of_message_has_a_switch(self):
        for kind in care.KINDS:
            self.assertIn(f"kind_{kind}", care.CARE["alerts"])

    def test_what_low_means(self):
        self.assertFalse(care.low(300 * care.GB, 10000 * care.GB))  # plenty, although it is a small part
        self.assertTrue(care.low(30 * care.GB, 10000 * care.GB))
        self.assertTrue(care.low(7 * care.GB, 100 * care.GB))
        self.assertFalse(care.low(9 * care.GB, 100 * care.GB))


class Certain(unittest.TestCase):
    """Nothing is called broken after one look, and nothing repaired either."""

    def run_through(self, looks, every=60):
        sure, said = care.Sure(), []
        for i, bad in enumerate(looks):
            got = sure.look("app", bad, 1000.0 + i * every)
            if got:
                said.append((i, got))
        return said

    def test_a_hiccup_is_not_told(self):
        self.assertEqual(self.run_through([False, True, True, False, False, False]), [])

    def test_real_trouble_is_told_once(self):
        self.assertEqual(self.run_through([False] + [True] * 12), [(5, "bad")])

    def test_the_end_of_it_is_told_once(self):
        self.assertEqual([w for _, w in self.run_through([True] * 6 + [False] * 8)], ["bad", "good"])

    def test_not_known_is_neither(self):
        self.assertEqual(self.run_through([None] * 20), [])


class LookOnly(unittest.TestCase):
    def test_only_questions_are_allowed(self):
        for op in ("state", "check", "browse", "logs", "history", "space"):
            self.assertTrue(more.allowed({"op": op}), op)
        for ask_ in ({"op": "install"}, {"op": "fix"}, {"op": "care", "what": "set"}, {"op": "history", "what": "undo"}, {"op": "backup", "what": "run"}, {"op": "other", "what": "restart"}, {"op": "people", "what": "add"}, {"op": "bring"}, {"op": "unheard of"}):
            self.assertFalse(more.allowed(ask_), ask_)

    def test_it_may_update_itself_and_change_its_own_page(self):
        self.assertTrue(more.allowed({"op": "self", "what": "update"}))
        for part in more.OWN_PAGE:
            self.assertIn(part, care.CARE)
            self.assertFalse(hasattr(helper.Desk, f"use_{part}"), part)  # nothing outside of this page changes with it
            self.assertTrue(more.allowed({"op": "care", "what": "set", "part": part}))
        for part in ("names", "dns", "patches", "family", "own_vpn", "updates"):
            self.assertFalse(more.allowed({"op": "care", "what": "set", "part": part}))

    def test_an_update_that_was_cut_off_ends_too(self):
        desk = helper.Desk.__new__(helper.Desk)
        for state, to, said in (("running", more.VERSION, None), ("exited", more.VERSION, "good"), ("exited", "99.0.0", "bad")):
            with self.subTest(state=state, to=to), tempfile.TemporaryDirectory() as home, mock.patch.object(more, "HOME", home), mock.patch.object(more.engine, "inspect", return_value={"State": {"Status": state}}):
                os.makedirs(f"{home}/update")
                desk.state = {"self_said": {"to": to}}
                desk.cut_off()
                at = f"{home}/update/result"
                got = None
                if os.path.exists(at):
                    with open(at, encoding="utf-8") as f:
                        got = f.readline().strip()
                self.assertEqual(got, said)

    def test_versions(self):
        self.assertTrue(more.newer("0.10.0", "0.9.9"))
        self.assertFalse(more.newer("0.8.0", "0.8.0"))
        self.assertFalse(more.newer("0.7.9", "0.8.0"))


class Mending(unittest.TestCase):
    def test_signs(self):
        self.assertEqual(repair.signs("all fine\nlistening on 80"), [])
        self.assertEqual(repair.signs("OSError: [Errno 28] No space left on device")[0][0], "space")
        self.assertEqual(repair.signs("sqlite3.DatabaseError: database disk image is malformed")[0][0], "broken")
        self.assertEqual(repair.signs("bind: address already in use")[0][0], "port")


class Space(unittest.TestCase):
    def test_copies_but_not_second_names(self):
        with tempfile.TemporaryDirectory() as top:
            os.makedirs(f"{top}/movies/A")
            os.makedirs(f"{top}/movies/B")
            blob = os.urandom(1 << 20) * int(space.SMALL / 2**20 + 1)
            for path in ("A/a.mkv", "B/b.mkv"):
                with open(f"{top}/movies/{path}", "wb") as f:
                    f.write(blob)
            os.link(f"{top}/movies/A/a.mkv", f"{top}/movies/A/a2.mkv")
            got = space.survey(top)
            self.assertEqual(got["kinds"], {"movies": 2 * len(blob)})  # the second name of a file takes no room
            self.assertEqual([len(c["paths"]) for c in got["copies"]], [2])


class FamilyPage(unittest.TestCase):
    def test_devices(self):
        devices = json.loads(text_of("catalog", "devices.json"))
        icons = text_of("static", "icons.js")
        for app, kinds in devices.items():
            self.assertIn(app, [*APPS, "moonfin"])  # Moonfin is a plugin of Jellyfin with apps of its own
            self.assertEqual(kinds[-1]["id"], "browser")
            for d in kinds:
                self.assertIn(f'"{d["icon"]}":', icons)
                self.assertTrue(d.get("link", "https://").startswith("https://"))

    def test_only_its_own_files(self):
        for name in family.FILES.values():
            self.assertTrue(os.path.isfile(os.path.join(HOME, "static", name)), name)
            self.assertNotIn(name, ("app.js", "settings.js", "index.html"))


class AwayFromHome(unittest.TestCase):
    AT = "192.0.2.10"

    def test_who_leads_here(self):
        me = {"Self": {"AllowedIPs": ["100.64.0.1/32"]}}
        self.assertFalse(far.covered(me, self.AT))
        self.assertTrue(far.covered({"Self": {"AllowedIPs": ["100.64.0.1/32", "192.0.2.10/32"]}}, self.AT))
        other = {"AllowedIPs": ["100.64.0.2/32", "192.0.2.0/24"], "Online": True}
        self.assertTrue(far.covered({**me, "Peer": {"a": other}}, self.AT))
        self.assertFalse(far.covered({**me, "Peer": {"a": {**other, "Online": False}}}, self.AT))
        self.assertFalse(far.covered({**me, "Peer": {"a": {"AllowedIPs": ["0.0.0.0/0"], "Online": True}}}, self.AT))  # an exit node

    def test_who_knows_the_names(self):
        def ask_(routes, resolvers=(), ending="home"):
            return far.who_knows({"SplitDNSRoutes": {k: [{"Addr": a} for a in v] for k, v in routes.items()}, "Resolvers": [{"Addr": a} for a in resolvers]}, ending, [self.AT])[0]
        self.assertEqual(ask_({}), "missing")
        self.assertEqual(ask_({"home.": [self.AT]}), "ok")
        self.assertEqual(ask_({"home": [self.AT + ":53"]}), "ok")
        self.assertEqual(ask_({"home": ["192.0.2.99"]}), "other")
        self.assertEqual(ask_({"home": [self.AT]}, ending="lan"), "missing")
        self.assertEqual(ask_({"arpa": ["192.0.2.99"], "home.arpa": [self.AT]}, ending="home.arpa"), "ok")
        self.assertEqual(ask_({}, [self.AT]), "ok")  # AdGuard Home answers everything
        self.assertEqual(far.who_knows(None, "home", [self.AT]), (None, None))

    def test_invitations(self):
        for good in ("https://login.tailscale.com/admin/invite/AbCdEf123456", "https://login.tailscale.com/uinv/i0123456789abcdef"):
            self.assertTrue(far.is_invite(good), good)
        for bad in ("http://login.tailscale.com/admin/invite/AbCdEf123456", "https://login.tailscale.com.example.org/admin/invite/AbCdEf123456", "https://login.tailscale.com/admin/machines", "javascript:alert(1)", ""):
            self.assertFalse(far.is_invite(bad), bad)

    def desk(self, routes, host=False, on=True, ours=None):
        box = helper.Desk.__new__(helper.Desk)
        box.lock, box.sent = contextlib.nullcontext(), []
        box.state = {"apps": {} if host else {"tailscale": {}}, "care": {"names": {"on": on, "ending": "home", "far": True}}, **({"far_route": ours} if ours else {})}
        box.tailnet = {"on": True, "ip": "100.64.0.1", "host": host}
        answers = {"debug": {"AdvertiseRoutes": routes}, "status": {"Self": {"AllowedIPs": ["100.64.0.1/32"]}}, "dns": {"SplitDNSRoutes": {}, "Resolvers": []}}
        box.tail_json, box.save, box.my_address, box.dns_at = lambda words, question=None: answers[words[0]], lambda: None, lambda: self.AT, lambda: True
        box.tail = lambda *words: (box.sent.append(words), (True, ""))[1]
        return box

    def test_offers_only_this_address(self):
        box = self.desk(["198.51.100.0/24"])
        self.assertEqual(box.look_far()["route"], "waits")
        self.assertEqual(box.sent, [("set", "--advertise-routes=198.51.100.0/24,192.0.2.10/32")])  # what was there stays

    def test_asks_before_it_changes_the_computers_own(self):
        box = self.desk([], host=True)
        self.assertEqual((box.look_far()["route"], box.sent), ("offer", []))

    def test_takes_back_only_its_own(self):
        box = self.desk(["198.51.100.0/24", "192.0.2.10/32"], on=False, ours="192.0.2.10/32")
        self.assertIsNone(box.look_far())
        self.assertEqual(box.sent, [("set", "--advertise-routes=198.51.100.0/24")])
        self.assertNotIn("far_route", box.state)

    def test_goes_along_with_a_new_address(self):
        box = self.desk(["192.0.2.7/32"], ours="192.0.2.7/32")
        box.look_far()
        self.assertEqual(box.sent, [("set", "--advertise-routes=192.0.2.10/32")])


class Stacks(unittest.TestCase):
    ALL = json.loads(text_of("catalog", "stacks.json"))

    def test_everything_in_them_exists_and_fits_together(self):
        icons = text_of("static", "icons.js")
        self.assertEqual(len({s["id"] for s in self.ALL}), len(self.ALL))
        for s in self.ALL:
            self.assertIn(f'"{s["icon"]}":', icons)
            for main, others_ in s.get("swap", {}).items():
                self.assertIn(main, s["apps"])
                self.assertTrue(set(others_) <= set(APPS))
            for player in s.get("swap", {}).get(s["apps"][0], [s["apps"][0]]):  # with every choice, each app has what it needs
                names = {player, *s["apps"][1:]}
                for a in names:
                    for one_of in APPS[a].get("needs", []):
                        self.assertTrue(names & set(one_of), (s["id"], a))
                    self.assertFalse([o for o in APPS[a].get("options", []) if o.get("required")], a)  # nothing to fill in before it can start
            for x in s["extras"]:
                a, _, plugin = x.partition("/")
                self.assertIn(a, APPS)
                if plugin:
                    self.assertIn(plugin, [p["id"] for p in APPS[a]["plugins"]["list"]])
            self.assertTrue(set(s["open"]) <= set(APPS))

    def desk(self, installed=()):
        box = helper.Desk.__new__(helper.Desk)
        box.apps, box.state, box.asked_for = APPS, {"settings": {"x": 1}, "apps": {a: {} for a in installed}}, []
        box.plan = lambda names, _: {a: {} for a in names}
        box.jobs, box.lock, box.save = [], threading.RLock(), lambda: None
        box.queue = lambda title, work, apps=(): (box.asked_for.append((title, list(apps))), "job")[1]
        box.queue_install = lambda plan, stack="": box.queue(box.title_of(APPS, list(plan), stack), None, plan)
        return box

    def test_plugins_come_after_the_apps(self):
        box = self.desk()
        box.op_install({"apps": ["jellyfin", "seerr"], "stack": "Movies and shows", "plugins": ["jellyfin/moonfin"]})
        self.assertEqual(box.asked_for, [("Installing Movies and shows: 2 apps", ["jellyfin", "seerr"]), ("Adding Moonfin", ["jellyfin"])])

    def test_only_a_plugin(self):
        box = self.desk(["jellyfin"])
        box.op_install({"apps": [], "plugins": ["jellyfin/moonfin"]})
        self.assertEqual(box.asked_for, [("Adding Moonfin", ["jellyfin"])])

    def test_unknown_plugin_stops_it_before_anything_starts(self):
        box = self.desk()
        for wrong in ("jellyfin/nothing", "sonarr", "../x", "jellyfin/moonfin"):
            with self.assertRaises(drives.No):
                box.op_install({"apps": ["seerr"], "plugins": [wrong]})
        self.assertEqual(box.asked_for, [])


class Arranging(unittest.TestCase):
    def test_keeps_what_was_hidden(self):
        box = helper.Desk.__new__(helper.Desk)
        box.lock, box.state, box.save = contextlib.nullcontext(), {}, lambda: None
        box.op_board({"boxes": [{"id": "apps", "x": 0, "y": 0, "w": 8, "h": 0}], "away": ["first"], "order": [], "quiet": ["1a2b", "<b>", "x" * 99], "side": "right"})
        self.assertEqual((box.state["board"]["quiet"], box.state["board"]["side"], box.state["board"]["away"]), (["1a2b"], "right", ["first"]))
        box.op_board({"deleted": {"1a2b": 0, "x3": 1, "y4": 1798669000, "<b>": 0, "no": "1", "neg": -1, "yes": True}})
        self.assertEqual(box.state["board"]["deleted"], {"1a2b": 0, "x3": 1, "y4": 1798669000})
        box.op_board({"deleted": {}})
        box.op_board({"boxes": [], "away": [], "order": []})  # starting over, or another open page: the rest stays
        self.assertEqual(box.state["board"], {"boxes": [], "away": [], "also": [], "order": [], "quiet": ["1a2b"], "deleted": {}, "side": "right", "whole": False})
        box.op_board({"whole": True})
        box.op_board({"side": "right"})
        self.assertTrue(box.state["board"]["whole"])
        box.op_board({"side": "up"})
        self.assertEqual(box.state["board"]["side"], "left")


class FirstStart(unittest.TestCase):
    def test_komf_has_its_file_before_it_starts(self):
        wrote = {}
        box = mock.Mock(config=lambda a: f"/nowhere/{a}", write=lambda path, text: wrote.update({path: text}))
        connect.prepare("komf", box)
        self.assertIn("metadataProviders", json.loads(wrote["/nowhere/komf/application.yml"]))


class CutOff(unittest.TestCase):
    """Docker leaves a container with a number in front of its name when it is stopped in the middle of renewing one."""
    def run_(self, *containers, made=0):
        box = helper.Desk.__new__(helper.Desk)
        box.state, box.halves, box.tried_halves, sent = {"apps": {"sonarr": {}}}, set(), set(), []
        found = [{"Id": i, "Names": ["/" + n], "State": s, "Created": made, "Labels": {"oneclickarr.app": "sonarr/sonarr"}} for i, n, s in containers]
        with mock.patch.object(mend.engine, "command", lambda words, **_: (sent.append(words), (True, ""))[1]), mock.patch.object(mend.engine, "containers", lambda: found):
            box.finish(found)
            self.assertEqual(sent, [])  # it is normal for a moment
            for _ in range(3):
                box.finish(found)
        return sent

    def test_finishes_it_once(self):
        self.assertEqual(self.run_(("n", "0123456789ab_oneclickarr-sonarr", "created")), [["rename", "n", "oneclickarr-sonarr"], ["start", "n"]])

    def test_keeps_the_one_at_work(self):
        self.assertEqual(self.run_(("n", "0123456789ab_oneclickarr-sonarr", "created"), ("o", "oneclickarr-sonarr", "running")), [["rm", "-f", "n"]])

    def test_does_not_disturb_one_on_its_way(self):
        self.assertEqual(self.run_(("n", "0123456789ab_oneclickarr-sonarr", "created"), ("o", "oneclickarr-sonarr", "running"), made=time.time() - 20), [])

    def test_leaves_healthy_ones_alone(self):
        self.assertEqual(self.run_(("o", "oneclickarr-sonarr", "running")), [])
        self.assertEqual(self.run_(("o", "oneclickarr-sonarr", "exited")), [])

class WhatIsThere(unittest.TestCase):
    """Programs the person had before OneClickarr."""

    def test_backup_programs(self):
        for command, tool in (("/usr/bin/restic -r /mnt/x backup /srv", "restic"), ("borg create ::x /srv", "Borg"), ("/usr/bin/python3 /opt/x.py", None), ("echo arrest", None)):
            self.assertEqual(already.tool_in(command) and already.tool_in(command).lower(), tool and tool.lower(), command)

    def test_watchtower_covers(self):
        about = lambda env, cmd=(): {"Config": {"Env": env, "Cmd": list(cmd)}}  # noqa: E731
        one = lambda name, **labels: {"Names": [f"/{name}"], "Labels": labels, "State": "running", "Image": "x:latest"}  # noqa: E731
        every = already.watchtower_rules(about([]))
        self.assertTrue(already.updates_it(every, one("jellyfin")))
        self.assertFalse(already.updates_it(every, one("jellyfin", **{"com.centurylinklabs.watchtower.enable": "false"})))
        some = already.watchtower_rules(about(["WATCHTOWER_LABEL_ENABLE=true"]))
        self.assertFalse(already.updates_it(some, one("jellyfin")))
        self.assertTrue(already.updates_it(some, one("jellyfin", **{"com.centurylinklabs.watchtower.enable": "true"})))

    def test_images_are_recognized(self):
        self.assertEqual(already.short_image("docker.io/library/caddy:2-alpine"), "caddy")
        self.assertEqual(already.slug("My Movies!"), "my-movies")


class Names(unittest.TestCase):
    """Nginx Proxy Manager from the App store does the names."""

    def test_only_whole_domains_count(self):
        cert = lambda i, *names: {"id": i, "names": list(names)}  # noqa: E731
        self.assertEqual(proxy.domain([cert(1, "*.example.com"), cert(2, "movies.example.org")]), ("example.com", 1))
        self.assertEqual(proxy.domain([cert(1, "*.example.com"), cert(3, "example.org", "*.home.example.org")]), ("home.example.org", 3))
        self.assertIsNone(proxy.domain([cert(1, "movies.example.com"), cert(2, "*.com")]))

    def test_entries_of_the_person_stay(self):
        hosts, asked = {7: {"id": 7, "domain_names": ["sonarr.home"], "forward_scheme": "http", "forward_host": "other", "forward_port": 1, "certificate_id": 0}, 8: {"id": 8, "domain_names": ["old.home"], "forward_scheme": "http", "forward_host": "old", "forward_port": 1, "certificate_id": 0}}, []

        def call(path, method="GET", data=None):
            asked.append((method, path))
            number = int(path.split("/")[1]) if "/" in path else None
            if method == "GET":
                return list(hosts.values())
            if method == "DELETE":
                return bool(hosts.pop(number))
            if method == "PUT":
                hosts[number].update(data)
                return hosts[number]
            hosts[99 + len(hosts)] = {**data, "id": 99 + len(hosts)}
            return hosts[98 + len(hosts)]

        mine = proxy.sync(call, {"sonarr.home": ("http://sonarr:8989", 0), "radarr.home": ("http://radarr:7878", 0)}, {"old.home": 8})
        self.assertEqual(hosts[7]["forward_host"], "other", "an entry the person made is not touched")
        self.assertNotIn(8, hosts, "an own entry that is no longer wanted goes away")
        self.assertEqual(list(mine), ["radarr.home"])
        asked.clear()
        self.assertEqual(proxy.sync(call, {"radarr.home": ("http://radarr:7878", 0)}, mine), mine)
        self.assertEqual(asked, [("GET", "proxy-hosts")], "nothing is sent when all is right")
        proxy.sync(call, {"radarr.home": ("http://vpn:7878", 0)}, mine)
        self.assertEqual(hosts[mine["radarr.home"]]["forward_host"], "vpn")


class Unharmed(unittest.TestCase):
    """The installer compares the computer before and after."""

    def sh(self, text):
        return subprocess.run(["bash", "-euo", "pipefail", "-c", f". {HOME}/unharmed.sh; {text}"], capture_output=True, text=True, check=False)

    def worse(self, **changed):
        well = {"containers": "a|running|1\nb|exited|0\nc|running|1", "pages": "127.0.0.1:80|200\n127.0.0.1:81|000\n127.0.0.1:82|302", "ports": "22\n80", "routes": "default via 192.0.2.1 dev eth0", "firewall": "table inet mine",
                "drives": "/ ext4\n/mnt/nas nfs4", "failed": "old.service", "internet": "names\ninternet"}
        with tempfile.TemporaryDirectory() as d:
            for at, what in (("a", well), ("b", {**well, **changed})):
                os.makedirs(f"{d}/{at}")
                for name, text in what.items():
                    with open(f"{d}/{at}/{name}", "w") as f:
                        f.write(text + "\n" if text else "")
            done = self.sh(f"worse {d}/a {d}/b")
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.splitlines()

    def test_the_same_or_more_is_fine(self):
        self.assertEqual(self.worse(), [])
        self.assertEqual(self.worse(containers="a|running|2\nb|running|3\nc|running|1\nnew|exited|0", ports="22\n80\n8484", firewall="table inet mine\ntable ip nat", failed="", pages="127.0.0.1:80|401\n127.0.0.1:81|200\n127.0.0.1:82|200"), [])

    def test_what_stopped_is_told(self):
        for changed, word in (({"containers": "a|exited|1\nb|exited|0\nc|running|1"}, "The container a was running and is now: exited."), ({"containers": "a|running|1\nb|exited|0"}, "The container c was running and is not there"), ({"containers": "a|unhealthy|1\nc|running|1"}, "now: unhealthy"),
                              ({"pages": "127.0.0.1:80|000\n127.0.0.1:82|302"}, "The page at 127.0.0.1:80 answered"), ({"pages": "127.0.0.1:80|502\n127.0.0.1:82|302"}, "reports a fault (502)"), ({"ports": "80"}, "port 22"), ({"routes": ""}, "A route"),
                              ({"firewall": ""}, "firewall is gone"), ({"drives": "/ ext4"}, "/mnt/nas"), ({"failed": "old.service\nnew.service"}, "new.service"), ({"internet": "internet"}, "names"), ({"internet": "names"}, "reach the internet")):
            told = self.worse(**changed)
            self.assertEqual(len(told), 1, (changed, told))
            self.assertIn(word, told[0])

    def test_it_does_not_count_itself(self):
        lines = "oneclickarr|running|Up\noneclickarr-helper|running|Up\noneclickarr 0.0.0.0:8484->8484/tcp\noneclickarr_page|x|y\nsonarr|running|Up\noneclickarrs|running|Up"
        self.assertEqual(self.sh(f"printf %s '{lines}' | grep -vE \"$OURS\"").stdout, "sonarr|running|Up\noneclickarrs|running|Up\n")

    def test_its_networks_keep_away_from_the_rules_of_the_person(self):
        fake = 'ip() { case "$*" in *rule*) printf "%b" "$RULES";; *) printf "172.17.0.0/16 dev docker0\n172.31.0.0/16 dev br-1\n";; esac; }; nft() { :; }; iptables-save() { :; }; docker() { :; }; '
        self.assertEqual(self.sh(fake + 'RULES="100: from 172.31.0.0/16 lookup 7"; own_nets').stdout, "")  # that one is up, so Docker knows
        self.assertEqual(self.sh(fake + 'RULES="100: from 172.16.0.0/12 lookup 7"; own_nets').stdout, "")
        self.assertEqual(self.sh(fake + 'RULES="100: from 172.30.0.0/16 lookup 7"; own_nets').stdout, "172.29.0.0/16,172.28.0.0/16\n")


class OwnVersion(unittest.TestCase):
    """A new version of OneClickarr: what is new in it, and putting it in tonight"""

    def desk(self, releases=(), status=200):
        from oneclickarr import more

        class Desk(more.More):
            own_way, saving = "", False

            def __init__(self):
                self.lock, self.state, self.done, self.at, self.hour = threading.RLock(), {}, [], datetime.datetime(2026, 5, 1, 22, 30, tzinfo=datetime.UTC), 5

            def save(self):
                pass

            def care(self, _):
                return {"on": True, "hour": self.hour}

            def clock(self):
                return self.at

            def busy_now(self):
                return False
            active = busy_now

            def queue(self, title, work, **_):
                self.done.append(title)
        d = Desk()
        for name, value in (("VERSION", "1.0.0"), ("REPO", "a/b")):
            self.enterContext(mock.patch.object(more, name, value))
        self.enterContext(mock.patch.object(more, "ask", lambda *a, **k: types.SimpleNamespace(status=status, json=lambda: list(releases))))
        d.look_for_new()
        return d

    @staticmethod
    def one(version, **more):
        return {"tag_name": f"v{version}", "body": f"- **New in {version}**", "tarball_url": f"https://x/{version}", **more}

    def test_what_is_new_in_all_versions_since(self):
        new = self.desk([self.one("0.9.0"), self.one("1.0.0"), self.one("1.0.9"), self.one("1.0.10"), self.one("2.0.0", prerelease=True), self.one("3.0.0", draft=True), self.one("nightly")]).self_view()["new"]
        self.assertEqual((new["version"], new["from"]), ("1.0.10", "https://x/1.0.10"))
        self.assertEqual([v["version"] for v in new["all"]], ["1.0.10", "1.0.9"])
        self.assertIsNone(self.desk([self.one("1.0.0")]).self_view()["new"])
        self.assertIsNone(self.desk([]).self_view()["new"])
        self.assertIsNone(self.desk([], 403).self_view()["new"])

    def test_tonight(self):
        d = self.desk([self.one("1.1.0")])
        d.self_by_night()
        d.op_self({"what": "tonight"})
        self.assertEqual(d.state["self_night"]["at"], datetime.datetime(2026, 5, 2, 5, tzinfo=datetime.UTC).timestamp())
        d.self_by_night()
        d.at = datetime.datetime(2026, 5, 2, 12, tzinfo=datetime.UTC)  # the computer was off in the night
        d.self_by_night()
        self.assertEqual(d.done, [])
        d.at = datetime.datetime(2026, 5, 3, 5, 1, tzinfo=datetime.UTC)
        d.self_by_night(), d.self_by_night()
        self.assertEqual(d.done, ["Updating OneClickarr to 1.1.0"])  # once, also when it does not work

    def test_not_tonight(self):
        d = self.desk([self.one("1.1.0")])
        d.op_self({"what": "tonight"})
        d.op_self({"what": "stay"})
        d.at = datetime.datetime(2026, 5, 2, 5, 1, tzinfo=datetime.UTC)
        d.self_by_night()
        self.assertEqual(d.done, [])
        d.state["newest"]["version"] = "1.0.0"  # it was put in by hand
        d.state["self_night"] = {"at": 0}
        d.self_by_night()
        self.assertNotIn("self_night", d.state)
        with self.assertRaises(drives.No):
            d.op_self({"what": "tonight"})


class Aftercare(unittest.TestCase):
    """The first hour after Look only is switched off."""

    def desk(self, found):
        from oneclickarr import aftercare

        class Desk(aftercare.Aftercare):
            def __init__(self):
                self.lock, self.state, self.told = threading.RLock(), {"apps": {}}, []
            active, save = (lambda self: False), (lambda self: None)

            def note(self, text):
                self.told.append(text)

            def tell_owner(self, *_):
                self.told.append("owner")

            def container(self, a):
                return a
        self.found = found
        self.enterContext(mock.patch.object(aftercare.engine, "containers", lambda: [{"Id": n, "Names": [f"/{n}"], "State": s, "Status": "Exited (0) 1 minute ago" if s == "exited" else "", "Labels": {}} for n, s in self.found.items()]))
        self.enterContext(mock.patch.object(aftercare, "up_since", lambda: 1e6))
        d = Desk()
        d.aftercare_begins()
        return d

    def test_one_that_stays_down_brings_look_only_back(self):
        d = self.desk({"db": "running", "web": "running", "old": "exited"})
        self.found["web"] = "exited"
        d.aftercare(), d.aftercare()
        self.assertNotIn("look_only", d.state)
        d.aftercare()
        self.assertTrue(d.state["look_only"])
        self.assertEqual(d.state["harmed"]["names"], ["web"])
        self.assertEqual(len(d.told), 2)

    def test_a_job_that_ended_and_a_restart_of_the_computer_are_fine(self):
        from oneclickarr import aftercare
        policy = {"job": {"RestartPolicy": {"Name": "no"}}, "copy": {"AutoRemove": True}, "web": {"RestartPolicy": {"Name": "always"}}}
        self.enterContext(mock.patch.object(aftercare.engine, "inspect", lambda i: {"HostConfig": policy.get(i, {})}))
        d = self.desk({"job": "running", "copy": "running", "web": "running"})
        self.assertEqual(d.state["aftercare"]["were"], ["job", "web"])  # a copy that Docker removes afterwards says nothing
        self.found.pop("copy")
        self.found["job"] = "exited"
        for _ in range(4):
            d.aftercare()
        self.assertNotIn("look_only", d.state)
        self.found["web"] = "exited"
        with mock.patch.object(aftercare, "up_since", lambda: 60):  # the computer has just started
            for _ in range(5):
                d.aftercare()
            self.assertNotIn("look_only", d.state)
        for _ in range(3):
            d.aftercare()
        self.assertEqual(d.state["harmed"]["names"], ["web"])

    def test_a_short_stop_and_a_stop_on_purpose_are_fine(self):
        d = self.desk({"db": "running", "web": "running"})
        for state in ("exited", "exited", "running", "exited", "exited"):
            self.found["web"] = state
            d.aftercare()
        d.state["apps"]["web"] = {"off": True, "there": {"name": "web"}}
        d.aftercare(), d.aftercare(), d.aftercare()
        self.assertNotIn("look_only", d.state)
        d.state["aftercare"]["since"] -= 4000
        d.aftercare()
        self.assertNotIn("aftercare", d.state)
        self.assertEqual(d.told, ["All 2 containers from before ran well in the first hour"])


class Imported(unittest.TestCase):
    """Folders that the apps from before know"""

    def test_it_reads_them(self):
        import sqlite3
        from oneclickarr import imports
        with tempfile.TemporaryDirectory() as d, mock.patch.object(imports, "HOST", d):
            for at in ("cfg/sonarr", "cfg/jelly/root/default/Films", "cfg/kavita", "big/Media/films", "big/Media/shows", "big/Media/novels"):
                os.makedirs(f"{d}/{at}")
            for file, make in (("sonarr/sonarr.db", ["create table RootFolders (Path)", "insert into RootFolders values ('/data/Media/shows/')", "create table Users (Username)", "insert into Users values ('Owner')"]),
                               ("kavita/kavita.db", ["create table Library (Id, Type)", "insert into Library values (1, 2)", "create table FolderPath (Path, LibraryId)", "insert into FolderPath values ('/novels', 1)"])):
                link = sqlite3.connect(f"{d}/cfg/{file}")
                for one in make:
                    link.execute(one)
                link.commit()
                link.close()
            for name, text in (("movies.collection", ""), ("Films.mblink", "/films")):
                with open(f"{d}/cfg/jelly/root/default/Films/{name}", "w") as f:
                    f.write(text)
            bind = lambda a, b: {"Type": "bind", "Source": a, "Destination": b}  # noqa: E731
            self.assertEqual(imports.of_app("sonarr", [bind("/cfg/sonarr", "/config"), bind("/big", "/data")]), [("tv", "/big/Media/shows")])
            self.assertEqual(imports.of_app("jellyfin", [bind("/cfg/jelly", "/config"), bind("/big/Media/films", "/films")]), [("movies", "/big/Media/films")])
            self.assertEqual(imports.of_app("kavita", [bind("/cfg/kavita", "/config"), bind("/big/Media/novels", "/novels")]), [("books", "/big/Media/novels")])
            self.assertEqual(imports.of_app("navidrome", [bind("/big/songs", "/music"), {"Type": "volume", "Source": "/v", "Destination": "/data"}]), [("music", "/big/songs")])
            self.assertEqual(imports.of_app("radarr", [{"Type": "volume", "Source": "/v", "Destination": "/movies"}]), [])
            self.assertEqual(imports.rows(f"{d}/cfg/sonarr/sonarr.db", "select Username from Users"), [("Owner",)])
            same = lambda p: p  # noqa: E731
            self.assertEqual(imports.pick({"tv": {"/big/Media/shows": {"Sonarr", "Jellyfin"}, "/gone": {"A", "B", "C"}}, "movies": {"/big/Media/films": {"Radarr"}}}, same), {"tv": ("/big/Media/shows", ["Jellyfin", "Sonarr"]), "movies": ("/big/Media/films", ["Radarr"])})
            self.assertEqual(imports.pick({"tv": {"/big/Media": {"Sonarr"}}, "movies": {"/big/Media/films": {"Radarr"}}}, same), {})  # one in the other: which is which is not clear
            self.assertEqual(imports.main_folder(["/media/disk/Media/films", "/media/disk/Media/shows"], same), "/media/disk/oneclickarr")
            self.assertEqual(imports.main_folder(["/mnt/a/films", "/mnt/b/shows"], same), "/mnt/a/oneclickarr")
            self.assertIsNone(imports.main_folder([], same))


class Steady(unittest.TestCase):
    """The installer only says that OneClickarr runs when the helper stays up, too."""

    def stays(self, answers):
        with open(os.path.join(HOME, "install.sh")) as f:
            part = re.search(r"^steady\(\) \{.*?^\}$", f.read(), re.S | re.M)[0]
        with tempfile.TemporaryDirectory() as d:
            with open(f"{d}/answers", "w") as f:
                f.write("\n".join(answers) + "\n")
            fake = f'docker() {{ head -1 {d}/answers; if [ "$(wc -l < {d}/answers)" -gt 1 ]; then sed -i 1d {d}/answers; fi; }}; sleep() {{ :; }}'
            return subprocess.run(["bash", "-euo", "pipefail", "-c", f"{fake}\n{part}\nsteady"], check=False).returncode == 0

    def test_it_runs_and_stays(self):
        self.assertTrue(self.stays(["running a"]))

    def test_one_bad_start_is_fine(self):
        self.assertTrue(self.stays(["running a", "restarting a", "running b"]))

    def test_it_ends_again_and_again(self):
        self.assertFalse(self.stays([x for n in range(20) for x in (f"running {n}", f"restarting {n}")]))
        self.assertFalse(self.stays(["exited a"]))


class Getting(unittest.TestCase):
    """The one line that installs OneClickarr. A stand-in for the internet gives it a small version of the program."""

    def get(self, *words, works=True, complete=True, root=None):
        d = root or tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bin"), exist_ok=True)
        os.makedirs(os.path.join(d, "src/oneclickarr"), exist_ok=True)
        for name, body in (("install.sh", f'echo "installs $* in $PWD: $ONECLICKARR_LINE"; cd "$(dirname "$0")"; [ -f .env ] || echo made > .env; exit {0 if works else 1}'), ("docker-compose.yml", "")):
            if complete or name != "install.sh":
                with open(os.path.join(d, "src/oneclickarr", name), "w") as f:
                    f.write(body + "\n")
        subprocess.run(["tar", "czf", f"{d}/new.tar.gz", "-C", f"{d}/src", "oneclickarr"], check=True)
        shutil.rmtree(f"{d}/src")
        for name, body in (("curl", f'while [ "$1" != -o ]; do shift; done; cp {d}/new.tar.gz "$2"'), ("id", "echo 0"), ("docker", "exit 1"), ("uname", "echo Linux")):
            with open(os.path.join(d, "bin", name), "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(os.path.join(d, "bin", name), 0o755)
        with open(os.path.join(HOME, "get.sh")) as f:
            done = subprocess.run(["bash", "-s", "--", *words], stdin=f, capture_output=True, text=True, env={**os.environ, "PATH": f"{d}/bin:{os.environ['PATH']}"}, check=False)
        return d, done

    def test_it_installs_updates_and_goes_back(self):
        d, done = self.get("--folder", tempfile.mkdtemp() + "/one", "--port", "8585")
        self.addCleanup(shutil.rmtree, d)
        self.assertEqual(done.returncode, 0, done.stderr)
        folder = re.search(r"--folder (\S+)", done.stdout)[1]
        self.addCleanup(shutil.rmtree, os.path.dirname(folder))
        self.assertIn("--port 8585", done.stdout)
        self.assertEqual(os.listdir(folder), ["program"])
        with open(f"{folder}/program/.env", "w") as f:
            f.write("mine\n")
        self.assertEqual(self.get("--folder", folder, root=d)[1].returncode, 0)
        with open(f"{folder}/program/.env") as f:
            self.assertEqual(f.read(), "mine\n", "its settings stay")
        with open(f"{folder}/program/old", "w"):
            pass
        self.assertEqual(self.get("--folder", folder, root=d, works=False)[1].returncode, 1)
        self.assertTrue(os.path.exists(f"{folder}/program/old"), "the old one comes back")
        self.assertIn("not complete", self.get("--folder", folder, root=d, complete=False)[1].stderr)
        self.assertTrue(os.path.exists(f"{folder}/program/old"))
        self.assertEqual(os.listdir(folder), ["program"])

    def test_looking_leaves_nothing_behind(self):
        where = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, where)
        d, done = self.get("--check", "--folder", where + "/one")
        self.addCleanup(shutil.rmtree, d)
        self.assertEqual((done.returncode, os.listdir(where)), (0, []))
        self.assertNotEqual(self.get("--folder", "/opt/../etc", root=d)[1].returncode, 0)

    def test_half_a_download_does_nothing(self):
        text = text_of("get.sh")
        for part in (0.3, 0.6, 0.9):
            done = subprocess.run(["bash"], input=text[:int(len(text) * part)], capture_output=True, text=True, check=False)
            self.assertNotIn("Downloading", done.stdout)

    def test_the_name_of_the_project_is_the_same_everywhere(self):
        from oneclickarr import REPO
        for file in ("get.sh", "mac/OneClickarr.command", "windows/OneClickarr.cmd", "nas/docker-compose.yml", "README.md", "Dockerfile"):
            found = set(re.findall(r"(?:github\.com/|githubusercontent\.com/|ghcr\.io/|REPO=\"|Repo = ')([\w.-]+/oneclickarr)\b", text_of(*file.split("/"))))
            self.assertEqual(found, {REPO}, file)


class NasText(unittest.TestCase):
    def test_nothing_that_a_docker_app_refuses(self):
        """The Docker app of UGREEN says "Invalid configuration file" to a project that has the whole disk among its folders"""
        text = text_of("nas", "docker-compose.yml")
        plain = [line.strip() for line in text.splitlines() if not line.strip().startswith("#")]
        self.assertEqual([line for line in plain if line.startswith("- ")], ["- /var/run/docker.sock:/var/run/docker.sock"])
        self.assertTrue(text.isascii())
        for word in ("name:", "pull_policy:", "network_mode:", "security_opt:"):
            self.assertFalse(any(line.startswith(word) for line in plain), word)
        run = json.loads(next(line for line in plain if line.startswith("command:")).partition(":")[2])
        self.assertEqual((run[:2], run[-3:]), (["docker", "run"], ["python3", "-m", "oneclickarr.begin"]))
        self.assertIn("/:/host", run)


class Sources(unittest.TestCase):
    """What apt says when a source of programs does not work."""

    def test_only_the_system_itself_counts(self):
        other = "Hit:1 http://archive.ubuntu.com/ubuntu noble-security InRelease\nErr:2 https://repository.example.com stable InRelease\n  The following signatures couldn't be verified\nE: The repository 'https://repository.example.com stable InRelease' is not signed.\n"
        self.assertEqual(patches.sources(other), (["repository.example.com"], False))
        self.assertEqual(patches.sources("W: Failed to fetch http://security.ubuntu.com/ubuntu/dists/noble-security/InRelease  Could not resolve"), (["security.ubuntu.com"], True))
        self.assertEqual(patches.sources("Err:1 http://security.ubuntu.com/ubuntu noble-security InRelease\n  Could not resolve\n"), (["security.ubuntu.com"], True))
        self.assertEqual(patches.sources("Hit:1 http://archive.ubuntu.com/ubuntu noble InRelease\nAll packages are up to date."), ([], False))
        self.assertIn("update || true;", patches.GET)


class OwnList(unittest.TestCase):
    """The easy addresses in /etc/hosts of the computer. Everything else in that file belongs to the person."""

    TEXT = "127.0.0.1\tlocalhost\n127.0.1.1  box\n\n# my own\n192.0.2.9 nas.home # the old one\n"

    def test_only_its_own_lines_change(self):
        one = ownlist.filled(self.TEXT, {"sonarr.home": "192.0.2.5", "nas.home": "192.0.2.5", "bad name; rm": "192.0.2.5"})
        self.assertTrue(one.startswith(self.TEXT))
        self.assertIn("\n192.0.2.5 sonarr.home\n", one)
        self.assertEqual(one.count("nas.home"), 1, "a name of the person stays theirs")
        self.assertNotIn("rm", one)
        self.assertEqual(ownlist.filled(one, {"sonarr.home": "192.0.2.5", "nas.home": "192.0.2.5"}), one, "nothing to do the second time")
        two = ownlist.filled(one + "192.0.2.7 later.home\n", {"radarr.home": "192.0.2.6"})
        self.assertNotIn("sonarr", two)
        self.assertIn("later.home", two)
        self.assertEqual(ownlist.filled(one, {}), self.TEXT)

    def test_a_lost_end_mark_takes_nothing_away(self):
        one = ownlist.filled(self.TEXT, {"sonarr.home": "192.0.2.5"}).replace(ownlist.LAST + "\n", "") + "10.0.0.1  printer\n::1 six\n"
        self.assertEqual(ownlist.filled(one, {}), self.TEXT + "10.0.0.1  printer\n::1 six\n")

    def write(self, before, new, seen=None):
        with tempfile.TemporaryDirectory() as d:
            at = os.path.join(d, "hosts")
            with open(at, "w") as f:
                f.write(before)
            os.chmod(at, 0o644)
            mark = lambda t: hashlib.sha256(t.encode()).hexdigest()  # noqa: E731
            got = subprocess.run(["sh", "-c", ownlist.PUT.format(file=at, mark=mark(seen or before), after=mark(new), text=base64.b64encode(new.encode()).decode())], capture_output=True, check=False)
            with open(at) as f:
                return got.returncode, f.read(), os.listdir(d), oct(os.stat(at).st_mode & 0o777)

    def test_writing(self):
        new = ownlist.filled(self.TEXT, {"sonarr.home": "192.0.2.5"})
        self.assertEqual(self.write(self.TEXT, new), (0, new, ["hosts"], "0o644"))
        code, now, *_ = self.write(self.TEXT, new, seen="something else")
        self.assertEqual((code, now), (4, self.TEXT), "somebody changed it in the meantime")

    def test_the_whole_way(self):
        """From what OneClickarr knows to the file, and less and less often where it does not work."""
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "etc"))
            at, ran, works = os.path.join(d, "etc/hosts"), [], [False]

            class One(ownlist.OwnList):
                state = {"names": {"told": {"sonarr.home": "192.0.2.5"}}}
                on = True
                nas_system = staticmethod(lambda: None)
                care = lambda self, _: {"on": self.on}  # noqa: E731

                def on_host(self, script, _):
                    ran.append(script)
                    got = subprocess.run(["sh", "-c", script.replace("/etc/hosts", at)], capture_output=True, text=True, check=False) if works[0] else None
                    return (got.returncode == 0, got.stderr) if got else (False, "no")
            with open(at, "w") as f:
                f.write(self.TEXT)
            one = One()
            with mock.patch.object(ownlist, "HOST", d), self.assertLogs("helper"):
                one.keep_own_list()
                one.keep_own_list()
                self.assertEqual(len(ran), 1, "it waits after a failure")
                one.list_due, works[0] = 0, True
                one.keep_own_list()
                one.keep_own_list()
                self.assertEqual(len(ran), 2, "nothing to do when all is right")
                with open(at) as f:
                    self.assertIn("192.0.2.5 sonarr.home", f.read())
                one.on = False
                one.keep_own_list()
                with open(at) as f:
                    self.assertEqual(f.read(), self.TEXT)
                one.on, one.nas_system = True, lambda: "UGOS"
                one.keep_own_list()
                self.assertEqual(len(ran), 3, "on a NAS its maker keeps the list")

    def test_back_to_adguard(self):
        """Linux stays with the spare server after one slow moment."""
        for now, back in (("192.0.2.5", ""), ("192.0.2.5#x", ""), ("", ""), ("9.9.9.9#dns.quad9.net", "back"), ("192.0.2.55", "back")):
            with tempfile.TemporaryDirectory() as d:
                for name, body in (("resolvectl", f"printf 'Global\\n  Current DNS Server: {now}\\n  DNS Servers: 192.0.2.5 9.9.9.9\\n\\nLink 2 (eth0)\\nCurrent DNS Server: 192.0.2.1\\n'"), ("systemctl", "exit 0")):
                    with open(os.path.join(d, name), "w") as f:
                        f.write("#!/bin/sh\n" + body + "\n")
                    os.chmod(os.path.join(d, name), 0o755)
                got = subprocess.run(["sh", "-c", dns.BACK.format(at="192.0.2.5")], env={"PATH": d + ":" + os.environ["PATH"]}, capture_output=True, text=True, check=False)
            self.assertEqual(got.stdout.strip(), back, now)


class Growing(unittest.TestCase):
    """What apps add to OneClickarr, and how they are linked."""

    def setUp(self):
        order, self.apps = catalog.load()
        self.view = catalog.client_view(order, self.apps)

    def test_features_name_real_apps_and_places(self):
        f = self.view["features"]
        for one in f["adds"]:
            self.assertTrue(one["by"] and set(one["by"]) <= set(self.apps), one["id"])
            self.assertTrue(one["to"].startswith("#/"))
        self.assertEqual({a for one in f["adds"] if one["id"] == "accounts" for a in one["by"]}, set(people.PEOPLE))
        for app, box in brings.BOX.items():
            self.assertIn(app, next(one["by"] for one in f["adds"] if one["id"] == box))
        self.assertEqual(set(brings.BOX), set(brings.BRINGS))
        for app in feeds.FEEDS:
            self.assertTrue(any(app in one["by"] for one in f["adds"]), app)

    def test_links_have_a_word(self):
        for a, b, why in self.view["links"]:
            self.assertIn(why, self.view["features"]["why"], f"{a} {b}")
            self.assertTrue({a, b} <= set(self.apps))

    def test_apps_that_need_another_are_linked_to_it(self):
        linked = {frozenset((a, b)) for a, b, _ in self.view["links"]} | {frozenset(("vaultwarden", "proxy"))}
        for a, spec in self.apps.items():
            for one_of in spec.get("needs", []):
                self.assertTrue(any(frozenset((a, b)) in linked for b in one_of), a)

    def test_one_message_when_uptime_kuma_says_it_too(self):
        with tempfile.TemporaryDirectory() as d:
            file = f"{d}/kuma.db"
            db = sqlite3.connect(file)
            db.executescript("""create table monitor (id integer, active int, description text);
                create table notification (id integer, name text, active int); create table monitor_notification (monitor_id int, notification_id int);
                create table heartbeat (id integer primary key, monitor_id int, status int, time text);
                insert into monitor values (1, 1, 'Added by OneClickarr (radarr)'), (2, 1, 'Added by OneClickarr (sonarr)'), (3, 0, 'Added by OneClickarr (lidarr)');
                insert into notification values (5, 'ntfy (OneClickarr)', 1); insert into monitor_notification values (1, 5), (3, 5);
                insert into heartbeat (monitor_id, status, time) values (1, 1, datetime('now', '-60 seconds')), (1, 0, datetime('now')), (2, 0, datetime('now')), (3, 0, datetime('now'));""")
            db.commit()
            desk = types.SimpleNamespace(state={"apps": {"uptime-kuma": {}}}, health={"uptime-kuma": {"state": "running"}}, brought=lambda a: False, care=lambda p: {"kuma": True}, box=lambda: types.SimpleNamespace(file=lambda a, f: file))
            tells = lambda a, down=True: care.Care.kuma_tells(desk, a, down)  # noqa: E731
            self.assertTrue(tells("radarr"))
            self.assertFalse(tells("radarr", False))  # Kuma has not seen yet that it is back
            self.assertFalse(tells("sonarr"))  # no longer linked to ntfy there
            self.assertFalse(tells("lidarr"))  # paused there
            self.assertFalse(tells("bazarr"))  # Kuma does not know it
            db.execute("update heartbeat set time = datetime('now', '-20 minutes')")
            db.commit()
            self.assertFalse(tells("radarr"))  # Kuma itself stopped looking
            db.close()

    def test_coming_up(self):
        soon = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2)
        old = soon - datetime.timedelta(days=200)
        with mock.patch.object(connect, "arr", return_value=[{"title": "A", "inCinemas": old.isoformat(), "digitalRelease": soon.isoformat(), "hasFile": False}, {"title": "B", "inCinemas": old.isoformat()}]):
            got = brings.brought("radarr", None)
        self.assertEqual([(r["name"], r["text"]) for r in got["rows"]], [("A", "Online")])
        with mock.patch.object(connect, "arr", side_effect=net.Refused(500, "no")):
            self.assertIsNone(brings.brought("radarr", None), "no answer is not the same as nothing")


class LivePage(unittest.TestCase):
    """The page only gets what changed, and the apps are asked as little as possible."""

    def desk(self, view):
        desk = live.Live()
        desk.begin_live()
        desk.view, desk.jobs = lambda: json.loads(json.dumps(view)), []
        return desk

    def test_only_what_is_new(self):
        view = {"machine": {"cpu": 1}, "apps": {"radarr": {"state": "running"}, "sonarr": {"state": "running"}}, "jobs": [{"id": "a", "steps": []}], "others": [], "mail": {"host": "x"}}
        desk = self.desk(view)
        first = desk.op_state({"mark": ""})
        self.assertIsNone(first["since"])
        self.assertEqual(first["new"]["apps"], ["radarr", "sonarr"])
        self.assertEqual(desk.news(first["mark"]), {"mark": first["mark"], "since": first["mark"], "new": {}})
        view["apps"]["radarr"]["state"] = "stopped"
        second = desk.news(first["mark"])
        self.assertEqual(second["new"], {"apps/radarr": {"state": "stopped"}})
        view["machine"]["cpu"] = 2
        view["apps"].pop("sonarr")
        view.pop("mail")
        self.assertEqual(desk.news(second["mark"])["new"], {"machine": {"cpu": 2}, "apps": ["radarr"], "mail": None})
        self.assertEqual(set(desk.news(first["mark"])["new"]), {"apps/radarr", "machine", "apps", "mail"})  # whoever missed one gets both
        for wrong in ("x.1", first["mark"].split(".")[0] + ".999", "nonsense"):  # from before a restart
            self.assertIsNone(desk.news(wrong)["since"])
        self.assertIn("apps", desk.op_state({}))  # a page from an older version still gets everything

    def test_the_answer_waits_for_something_new(self):
        view = {"machine": {"cpu": 1}, "apps": {}, "jobs": [], "others": []}
        desk = self.desk(view)
        mark = desk.op_state({"mark": ""})["mark"]
        began = time.time()
        self.assertEqual(desk.op_state({"mark": mark, "wait": 0.2})["new"], {})
        self.assertGreater(time.time() - began, 0.15)

        def later():
            time.sleep(0.1)
            view["machine"]["cpu"] = 9
            desk.changed()
        threading.Thread(target=later).start()
        began = time.time()
        self.assertEqual(desk.op_state({"mark": mark, "wait": 20})["new"], {"machine": {"cpu": 9}})
        self.assertLess(time.time() - began, 3)

    def test_an_app_that_is_silent_for_a_moment(self):
        desk, good = self.desk({}), ([{"label": "Titles", "value": "3"}], [])
        desk.picks = lambda a: {}
        desk.box, desk.numbers, desk.health, desk.state = lambda: None, {}, {"sonarr": {"state": "running"}}, {"apps": {"sonarr": {}}}
        for answer, want in ((good, "3"), (None, "3"), (None, "3"), (None, None), (good, "3")):
            with mock.patch.object(connect, "facts", **({"return_value": answer} if answer else {"side_effect": net.Refused(0, "no")})), mock.patch.object(brings, "brought", return_value={"box": "soon", "rows": []}):
                desk.ask_app("sonarr")
            self.assertEqual(next((n["value"] for n in desk.numbers["sonarr"]["show"]), None), want)

    def test_what_the_kernel_says(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.object(live, "GROUPS", home):
            self.assertIsNone(live.kernel_says("abc"))
            for path, files in (("system.slice/docker-abc.scope", {"cpu.stat": "usage_usec 5000\nuser_usec 1\n", "memory.current": "900\n", "memory.stat": "anon 1\ninactive_file 200\n"}),
                                ("cpuacct/docker/old", {"cpuacct.usage": "77\n"}), ("memory/docker/old", {"memory.usage_in_bytes": "50\n", "memory.stat": "inactive_file 1\ntotal_inactive_file 20\n"})):
                os.makedirs(f"{home}/{path}")
                for name, text in files.items():
                    with open(f"{home}/{path}/{name}", "w", encoding="ascii") as f:
                        f.write(text)
            self.assertEqual(live.kernel_says("abc"), (5000000, 700))
            self.assertEqual(live.kernel_says("old"), (77, 30))

    def test_a_long_answer_is_kept_longer(self):
        connect.kept.clear()
        asked = []
        for empty, times in ((True, 1), (False, 3)):
            asked.clear()
            for _ in range(3):
                connect.rarely(("x", empty), lambda: asked.append(1) or 0, empty=empty)
            self.assertEqual(len(asked), times)

    def test_torrents_come_in_pieces(self):
        answers = [(403, {}), (200, {"rid": 1, "full_update": True, "torrents": {"a": {"name": "A", "state": "downloading", "eta": 30, "amount_left": 5e6, "dlspeed": 1e6, "progress": 0.5, "added_on": 2, "ratio": 1}, "b": {"name": "B", "state": "uploading", "progress": 1}, "c": {"name": "C", "state": "queuedDL", "eta": 8640000, "amount_left": 9e6, "dlspeed": 0, "progress": 0, "added_on": 1}}, "server_state": {"dl_info_speed": 1048576, "up_info_speed": 0}}),
                   (200, {"rid": 2, "torrents": {"a": {"progress": 0.6}}, "torrents_removed": ["b"]})]
        paths = []

        def call(path, ok=True):
            paths.append(path)
            status, data = answers.pop(0)
            return net.Answer(status, [], json.dumps(data))
        box = types.SimpleNamespace(url=lambda a: "http://q", login=lambda a: ("u", "p"))
        connect.loads.clear()
        with mock.patch.object(connect, "qbit", return_value=call) as signed:
            connect.kept.clear()
            rows = brings.brought("qbittorrent", box)["rows"]
            self.assertEqual([(r["key"], r["part"], r["word"]) for r in rows], [("a", 0.5, ""), ("c", 0, "In line")])
            self.assertIn("less than a minute to go", rows[0]["text"])
            self.assertEqual(connect.facts("qbittorrent", box)[0][:2], [{"label": "Torrents", "value": "3"}, {"label": "Download", "value": "1.0 MB/s"}])
            connect.kept.clear()
            self.assertEqual([r["part"] for r in brings.brought("qbittorrent", box)["rows"]], [0.6, 0])
            self.assertEqual(connect.facts("qbittorrent", box)[0][0]["value"], "2")
        self.assertEqual((signed.call_count, paths), (2, ["sync/maindata?rid=0", "sync/maindata?rid=0", "sync/maindata?rid=1"]))
        connect.loads.clear()
        connect.kept.clear()


class Safe(unittest.TestCase):
    """What a person changed has to be there after a power cut."""

    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "state.json")

    def test_the_file_before_helps_when_one_is_broken(self):
        safe.write(self.path, json.dumps({"n": 1}))
        safe.write(self.path, json.dumps({"n": 2}))
        self.assertEqual(safe.read(self.path), {"n": 2})
        for broken in ("", '{"n": 2'):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(broken)
            self.assertEqual(safe.read(self.path), {"n": 1})
        safe.write(self.path, json.dumps({"n": 3}))
        self.assertEqual(safe.read(self.path), {"n": 3})
        with open(self.path + ".old", encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"n": 1})  # the broken one never took its place

    def test_it_is_on_the_disk_before_it_takes_the_place(self):
        done = []
        with mock.patch("os.fsync", lambda f: done.append("disk")), mock.patch("os.replace", lambda a, b: done.append("place")):
            safe.write(self.path, "{}")
        self.assertEqual(done, ["disk", "place", "disk"])

    def test_nothing_there_yet(self):
        with self.assertRaises(FileNotFoundError):
            safe.read(self.path)

    def test_only_the_owner_reads_it(self):
        safe.write(self.path, "{}")
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)


class Looks(unittest.TestCase):
    def setUp(self):
        self.desk = type("D", (look.Look,), {"save": lambda s: None})()
        self.desk.lock, self.desk.state, self.desk.file = threading.RLock(), {}, os.path.join(tempfile.mkdtemp(), "state.json")

    def do(self, **ask_):
        return self.desk.op_look(ask_)["look"]

    def test_only_what_differs_is_kept(self):
        self.assertEqual(self.do(style={"accent": "#d6318f", "text": 120})["style"], {"accent": "#d6318f", "text": 120})
        self.assertEqual(self.do(style={"text": None})["style"], {"accent": "#d6318f"})

    def test_nothing_odd_gets_in(self):
        for bad in ({"accent": "red;}"}, {"accent": "#D6318F0"}, {"text": 500}, {"text": True}, {"open": 1}, {"menu": "top"}, {"unknown": "x"}):
            with self.subTest(bad), self.assertRaises(look.No):
                self.do(style=bad)
        for bad in ({"links": [{"name": "x", "url": "javascript:alert(1)"}]}, {"links": [{"name": "", "url": "http://a"}]}, {"links": [{"name": "x", "url": 'http://a/"><script>'}]}, {"menu": {"hide": ["#/nothing"]}}, {"start": "https://example.com"}, {"css": "x" * 40000}, {"apps": {"../x": {"name": "y"}}}, {"other": 1}):
            with self.subTest(bad), self.assertRaises(look.No):
                self.do(shared=bad)
        self.assertEqual(self.desk.state, {})

    def test_links_get_what_is_missing(self):
        self.assertEqual(self.do(shared={"links": [{"name": " Router ", "url": "192.0.2.1"}]})["links"], [{"name": "Router", "url": "http://192.0.2.1", "icon": "globe", "color": "#1d6fd1", "menu": False}])

    def test_the_way_back_always_stays(self):
        self.assertEqual(self.do(shared={"menu": {"hide": ["#/settings", "#/files"]}})["menu"]["hide"], ["#/files"])

    def test_one_device_can_be_different(self):
        self.do(style={"mode": "dark"})
        self.do(what="own", device="a" * 16, on=True)
        now = self.do(style={"mode": "light"}, device="a" * 16)
        self.assertEqual((now["style"]["mode"], now["devices"]["a" * 16]["mode"]), ("dark", "light"))
        self.assertEqual(self.do(style={"text": 90}, device="b" * 16)["style"], {"mode": "dark", "text": 90})
        now = self.do(what="load", device="a" * 16, style={"accent": "#123456"})
        self.assertEqual((now["style"]["mode"], now["devices"]["a" * 16]["accent"]), ("dark", "#123456"))
        self.assertNotIn("a" * 16, self.do(what="own", device="a" * 16, on=False)["devices"])

    def test_start_over_can_be_taken_back(self):
        before = self.do(style={"accent": "#d6318f"}, shared={"apps": {"plex": {"name": "Movies", "hide": True}}})
        now = self.do(what="reset", part="all")
        self.assertEqual((now.get("style"), now.get("apps"), now["back"]), (None, None, True))
        now = self.do(what="back")
        self.assertEqual((now["style"], now["apps"], now["back"]), (before["style"], before["apps"], False))

    def test_only_pictures(self):
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nrest").decode()
        self.assertEqual(len(self.desk.op_picture({"set": png})["look"]["picture"]), 12)
        self.assertEqual(self.desk.op_picture({})["picture"], png)
        with self.assertRaises(look.No):
            self.desk.op_picture({"set": base64.b64encode(b"<svg onload=alert(1)>").decode()})
        self.assertNotIn("picture", self.desk.op_picture({"set": ""})["look"])

    def test_page_and_helper_know_the_same(self):
        standard = re.search(r"const STANDARD = \{(.*?)\};", text_of("static", "look.js")).group(1)
        self.assertEqual(set(re.findall(r"(\w+): ", standard)), set(look.STYLE))
        for key, values in re.findall(r'choose\("(\w+)", "[^"]+", \[(\[.*?\])\]', text_of("static", "custom.js")):
            for v in re.findall(r'\["(\w+)", ', values):
                with self.subTest(key=key, v=v):
                    self.assertTrue(look.STYLE[key](v))
        self.assertEqual({p for p in look.MENU}, set(re.findall(r'\["(#/\w*)", ', text_of("static", "app.js").split("export const PLACES")[1].split("];")[0])))


class Fits(unittest.TestCase):
    """The warning before an install: not too early and not too late."""

    def on(self, gb, free, new, cores=4, uses=None, room=100, **more):
        now = {"all": gb * 10**9, "free": int(free * 10**9), "swap": 0, "uses": {a: hardware.USE[a]["rest"] * 10**6 for a in uses or []}, "mine": 0, "theirs": 0, "own": 0, "strange": 0, "coming": 0, "cores": cores, "load": 0.2, "modern": True, "chip": True, "room": room * 10**9,
               "there": set(), "packed": {}, "keeps": False, "names": {a: s["name"] for a, s in APPS.items()}, "fetching": 0, **more}
        return hardware.judge(new, now, [APPS[a]["name"] for a in new])["level"]

    def test_every_app_is_known(self):
        self.assertEqual(set(hardware.USE), set(APPS))

    def test_no_warning_without_a_reason(self):
        stack = ["jellyfin", "sonarr", "radarr", "prowlarr", "bazarr", "seerr", "qbittorrent"]
        self.assertEqual(self.on(8, 6.8, stack), "ok")
        self.assertEqual(self.on(16, 13, list(APPS)[:12]), "ok")
        self.assertEqual(self.on(4, 3.1, ["jellyfin"]), "ok")
        self.assertEqual(self.on(2, 1.3, ["adguard", "ntfy", "vaultwarden"]), "ok")
        self.assertEqual(self.on(32, 27, ["immich", "paperless", "nextcloud"], cores=8), "ok")
        self.assertEqual(self.on(1, 0.45, ["ntfy"]), "ok")

    def test_a_warning_when_it_is_needed(self):
        self.assertEqual(self.on(4, 3.1, ["immich"]), "warn")
        self.assertEqual(self.on(2, 1.3, ["immich"]), "bad")
        self.assertEqual(self.on(1, 0.6, ["nextcloud"]), "warn")
        self.assertEqual(self.on(1, 0.6, ["paperless"]), "bad")
        self.assertEqual(self.on(8, 0.5, ["paperless"]), "bad")  # large, but full of other things
        self.assertEqual(self.on(2, 1.3, ["paperless", "homeassistant", "romm"]), "bad")
        self.assertEqual(self.on(16, 12, ["jellyfin"], room=3), "bad")
        self.assertEqual(self.on(16, 12, ["ntfy"], room=3), "warn")
        self.assertEqual(self.on(8, 6, ["jellyfin"], cores=2, chip=False), "warn")
        self.assertEqual(self.on(8, 6, ["jellyfin"], cores=2, chip=True), "ok")
        self.assertEqual(self.on(8, 6, ["immich"], modern=False), "bad")
        self.assertEqual(self.on(8, 6, ["tdarr"], load=3.9), "warn")
        self.assertEqual(self.on(8, 6, ["ntfy"], load=3.9), "ok")

    def test_what_runs_already_counts(self):
        self.assertEqual(self.on(8, 6, ["komga"]), "ok")
        self.assertEqual(self.on(8, 1.9, ["komga"], uses=["immich"]), "warn")  # when Immich looks for faces, both do not fit
        self.assertEqual(self.on(8, 1.0, ["komga"], coming=800 * 10**6), "bad")  # something else is still starting

    def test_a_small_app_is_not_blamed_for_what_was_tight_before(self):
        self.assertEqual(self.on(8, 1.6, ["ntfy"], uses=["immich"]), "ok")


class Asked(unittest.TestCase):
    """Whether somebody wants the widget of a new app, and changes their mind."""

    def test_no_now_and_yes_later(self):
        d = helper.Desk.__new__(helper.Desk)
        d.lock, d.state, d.save = threading.RLock(), {"apps": {"tdarr": {}}, "board": {"quiet": ["x"]}}, lambda: None
        d.place_widgets(["tdarr"], {"tdarr": False})
        self.assertIn("feed:tdarr", d.state["board"]["away"])
        self.assertEqual(d.state["board"]["quiet"], ["x"])
        d.place_widgets(["tdarr"], {"tdarr": True})
        self.assertNotIn("feed:tdarr", d.state["board"]["away"])

    def test_nobody_asked(self):
        d = helper.Desk.__new__(helper.Desk)
        d.lock, d.state, d.save = threading.RLock(), {"apps": {}}, lambda: self.fail("nothing to save")
        d.place_widgets(["tdarr"], None)


class SecurityUpdates(unittest.TestCase):
    def linux(self, text, *there):
        root = tempfile.mkdtemp()
        for name, words in {"/etc/os-release": text, **dict.fromkeys(there, "")}.items():
            os.makedirs(os.path.dirname(root + name), exist_ok=True)
            with open(root + name, "w", encoding="utf-8") as f:
                f.write(words)
        with unittest.mock.patch.object(patches, "HOST", root):
            now = patches.about()
            return now, patches.way(now)[0]

    def test_the_right_place_for_each_linux(self):
        for text, base, code in (("ID=ubuntu\nUBUNTU_CODENAME=noble", "ubuntu", "noble"), ('ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_CODENAME=zena\nUBUNTU_CODENAME=noble', "ubuntu", "noble"),
                                 ("ID=debian\nVERSION_CODENAME=trixie", "debian", "trixie"), ("ID=linuxmint\nID_LIKE=debian\nVERSION_CODENAME=gigi\nDEBIAN_CODENAME=trixie", "debian", "trixie")):
            with self.subTest(text):
                now, way = self.linux(text, "/usr/bin/apt-get")
                self.assertEqual((now["base"], now["code"], way), (base, code, "apt"))
                self.assertTrue(patches.covers(patches.config(now), now), "what is written has to let the updates in")

    def test_leaves_a_nas_alone(self):
        for there in ("/etc/synoinfo.conf", "/etc/unraid-version", "/etc/config/uLinux.conf", "/usr/bin/midclt"):
            with self.subTest(there):
                self.assertIsNone(self.linux("ID=debian\nVERSION_CODENAME=trixie", "/usr/bin/apt-get", there)[1])

    def test_mint_is_not_covered_by_the_usual_settings(self):
        usual = 'Unattended-Upgrade::Allowed-Origins { "${distro_id}:${distro_codename}-security"; };'
        self.assertFalse(patches.covers(usual, {"id": "linuxmint", "base": "ubuntu", "code": "noble"}))
        self.assertTrue(patches.covers(usual, {"id": "ubuntu", "base": "ubuntu", "code": "noble"}))

    def test_the_last_value_counts(self):
        self.assertEqual(patches.value('APT::Periodic::Unattended-Upgrade "1";\nAPT::Periodic { Unattended-Upgrade "0"; };', "Unattended-Upgrade"), "0")
        self.assertEqual(patches.value("", "Unattended-Upgrade"), "0")


class Bells(unittest.TestCase):
    def setUp(self):
        self.on, d = True, type("D", (bell.Bell,), {})
        self.desk = d.__new__(d)
        self.desk.care = lambda part: {"on": self.on}
        self.desk.state, self.desk.rung = {"apps": {}}, {"a": {"id": "a", "time": 10}, "b": {"id": "b", "time": 20}, "c": {"id": "c", "time": 30}}

    def test_only_with_ntfy_and_when_switched_on(self):
        self.assertIsNone(self.desk.bell_view())
        self.desk.state["apps"]["ntfy"] = {"port": 1}
        self.assertEqual([m["id"] for m in self.desk.bell_view()["list"]], ["c", "b", "a"])
        self.on = False
        self.assertIsNone(self.desk.bell_view())

    def test_what_was_put_away_stays_away(self):
        self.desk.state.update(apps={"ntfy": {"port": 1}}, bell={"gone": ["c"], "cleared": 10})
        self.assertEqual([m["id"] for m in self.desk.bell_view()["list"]], ["b"])


class Topics(unittest.TestCase):
    def test_each_is_random_and_long(self):
        some = {connect.new_topic() for _ in range(200)}
        self.assertEqual(len(some), 200)
        self.assertTrue(all(re.fullmatch(r"[A-Za-z0-9_-]{16,64}", t) for t in some))

    def test_needs_the_password(self):
        d = type("D", (care.Care,), {"channel": lambda s: {"topic": "x"}})
        desk = d.__new__(d)
        desk.state = {"apps": {"ntfy": {}}}
        for what in ("new", "online", "set"):
            with self.subTest(what), self.assertRaisesRegex(care.No, "password"):
                desk.op_topic({"what": what, "topic": "abcdefghijklmnop"})


class SwitchedOff(unittest.TestCase):
    def test_no_warning_about_the_computer(self):
        d = type("D", (hardware.Hardware,), {"care": lambda s, part: {"on": False}})
        self.assertEqual(d.__new__(d).op_fits({}), {"apps": {}})
        self.assertEqual(d.__new__(d).op_fits({"apps": ["immich"]}), {"all": {"level": "ok"}})


class AnyContainer(unittest.TestCase):
    """What is made of containers that are not in the App store."""
    def test_known_by_the_whole_name_of_the_image(self):
        for image, title in (("ghcr.io/gethomepage/homepage:latest", "Homepage"), ("lscr.io/linuxserver/heimdall", "Heimdall"), ("requarks/wiki:2", "Wiki.js"), ("goauthentik/server:1", "authentik"), ("registry.example.com:5000/team/gitea@sha256:" + "0" * 64, "Gitea")):
            with self.subTest(image):
                self.assertEqual(others.called("x", image, {}, "")["title"], title)
        for image in ("someone/server", "someone/homepage-old", "someone/wiki", "someone/recipes", "notgitea"):
            with self.subTest(image):
                self.assertEqual(others.called("my-thing", image, {}, "")["title"], "My thing")

    def test_none_is_in_the_app_store_as_well(self):
        for image in others.known()[0]:
            with self.subTest(image):
                self.assertIsNone(others.same_app(image, APPS))

    def test_the_labels_count_and_can_do_no_harm(self):
        self.assertEqual(others.called("a", "x/y", {"homepage.name": "Shop", "homepage.href": "https://shop.example.com/"}, "")["link"], "https://shop.example.com/")
        for bad in ("javascript:alert(1)", "http://a@b.example.com", 'http://x/"><script>', "//x", "http://", "http://[::1", None):
            with self.subTest(bad):
                self.assertEqual(others.called("a", "x/y", {"homepage.href": bad}, "")["link"], "")

    def test_names(self):
        for name, project, said in (("media-my_app-1", "media", "My app"), ("my-app-1", "", "My app 1"), ("web", "shop", "Web"), ("shop-1", "shop", "Shop"), ("-", "", "-")):
            with self.subTest(name):
                self.assertEqual(others.spoken_name(name, project), said)

    def test_how_one_ended(self):
        self.assertTrue(others.crashed("Exited (1) 3 minutes ago"))
        for fine in ("Exited (0) 2 days ago", "Exited (137) 1 minute ago", "Exited (143) 1 minute ago", "Created", "Up 3 hours"):
            self.assertFalse(others.crashed(fine), fine)
        for status, said in (("Up 9 minutes", False), ("Up 10 minutes", True), ("Up About a minute", False), ("Up About an hour (healthy)", True), ("Up 50 seconds", False), ("Up 2 days", True), ("Up Less than a second", False), ("Exited (0) 2 days ago", False)):
            self.assertEqual(others.long_up(status), said, status)

    def test_a_message_only_for_one_that_worked(self):
        from oneclickarr import monitor
        cls = next(c for c in vars(monitor).values() if isinstance(c, type) and hasattr(c, "others_fail"))
        d = type("D", (cls,), {"save": lambda s: None})
        desk = d.__new__(d)
        desk.lock, desk.state = threading.RLock(), {}
        def now(**some):
            desk.others = {n: {"name": n, "title": n, "state": s, "status": t} for n, (s, t) in some.items()}
            return {k[1]: v[0] for k, v in desk.others_fail().items()}
        self.assertEqual(now(a=("running", "Up 2 hours"), sick=("problem", "Up 2 days (unhealthy)")), {})
        self.assertEqual(now(a=("running", "Up 2 hours"), sick=("problem", "Up 2 days (unhealthy)")), {"a": False})
        self.assertEqual(now(a=("problem", "Restarting (1) 3 seconds ago"), sick=("problem", "Up 2 days (unhealthy)")), {"a": True})
        self.assertEqual(now(a=("stopped", "Exited (0) 1 minute ago")), {"a": False})
        self.assertEqual(now(a=("stopped", "Exited (1) 1 minute ago")), {"a": True})
        desk.state["unseen"] = ["a"]
        self.assertEqual(now(a=("problem", "Restarting (1) 3 seconds ago")), {})


class Sending(unittest.TestCase):
    def test_packed_only_for_who_can_open_it(self):
        big = b'{"a": "' + b"x" * 5000 + b'"}'
        for says, yes in (("gzip, deflate, br", True), ("gzip;q=0.5", True), ("gzip;q=0", False), ("br", False), ("", False)):
            with self.subTest(says):
                self.assertEqual(serve.packed(big, {"Accept-Encoding": says})[0] != big, yes)
        self.assertEqual(serve.packed(b"small", {"Accept-Encoding": "gzip"}), (b"small", []))

    def test_a_file_the_browser_has_is_not_sent_again(self):
        status, body, kind, more = serve.file("app.js", {})
        tag = dict(more)["ETag"]
        self.assertEqual((status, bool(body), kind), (200, True, "text/javascript; charset=utf-8"))
        self.assertEqual(serve.file("app.js", {"If-None-Match": tag})[:2], (304, b""))
        self.assertEqual(serve.file("app.js", {"If-None-Match": 'W/"other"'})[0], 200)



class HomeKey(unittest.TestCase):
    """Certificates that the server makes itself."""

    def setUp(self):
        from oneclickarr import x509
        self.x509, self.spot = x509, tempfile.mkdtemp()
        self.ca = x509.authority("Home", ["mybox"])

    def tearDown(self):
        shutil.rmtree(self.spot)

    def shake(self, names, asked):
        """A real start of a lock in memory. True when the visitor accepts it."""
        import ssl
        cert, key = self.x509.for_names(self.ca, names)
        for name, body in (("c", cert + self.ca[0]), ("k", key)):
            with open(f"{self.spot}/{name}", "wb") as f:
                f.write(body)
        server, client = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), ssl.create_default_context(cadata=self.ca[0].decode())
        server.load_cert_chain(f"{self.spot}/c", f"{self.spot}/k")
        a, b = ssl.MemoryBIO(), ssl.MemoryBIO()
        one, two = client.wrap_bio(a, b, server_hostname=asked), server.wrap_bio(b, a, server_side=True)
        for _ in range(6):
            for side in (one, two):
                try:
                    side.do_handshake()
                except ssl.SSLWantReadError:
                    pass
                except ssl.SSLError:
                    return False
        return one.getpeercert() is not None

    def test_home_names_and_numbers_are_accepted(self):
        names = ["jellyfin.home", "mybox", "192.168.1.5", "server.tail1234.ts.net"]
        for n in names:
            self.assertTrue(self.shake(names, n), n)
        self.assertFalse(self.shake(names, "other.home"))

    def test_it_can_not_vouch_for_a_website(self):
        for n in ("www.example.com", "8.8.8.8", "home.example.com"):
            self.assertFalse(self.x509.may_vouch(n, ["mybox"]), n)
            self.assertFalse(self.shake([n], n), n)

    def test_what_is_in_it_can_be_read(self):
        cert, _ = self.x509.for_names(self.ca, ["a.home", "10.0.0.2"], days=390)
        got = self.x509.facts(cert, self.spot)
        self.assertEqual(got["names"], ["10.0.0.2", "a.home"])
        self.assertAlmostEqual((got["until"] - time.time()) / 86400, 390, delta=1)

    def test_one_port_answers_with_and_without_the_lock(self):
        import http.server
        import ssl
        from oneclickarr.doors import Keys, Server
        cert, key = self.x509.for_names(self.ca, ["127.0.0.1"])
        with open(f"{self.spot}/both.pem", "wb") as f:
            f.write(key + cert + self.ca[0])

        class Hello(http.server.BaseHTTPRequestHandler):
            log_message = lambda *_: None  # noqa: E731

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")
        door = Server(("127.0.0.1", 0), Hello)
        door.keys = Keys(f"{self.spot}/both.pem")
        threading.Thread(target=door.serve_forever, daemon=True).start()
        port, trust = door.server_address[1], ssl.create_default_context(cadata=self.ca[0].decode())
        try:
            for link in (http.client.HTTPConnection("127.0.0.1", port, timeout=5), http.client.HTTPSConnection("127.0.0.1", port, timeout=5, context=trust)):
                link.request("GET", "/")
                self.assertEqual(link.getresponse().read(), b"ok")
                link.close()
            os.remove(f"{self.spot}/both.pem")  # switched off: without the lock it goes on
            link = http.client.HTTPSConnection("127.0.0.1", port, timeout=5, context=trust)
            self.assertRaises(OSError, link.request, "GET", "/")
        finally:
            door.shutdown()
            door.server_close()

    def test_doors_of_nginx(self):
        from oneclickarr import proxy
        mine = "# my own\nlimit_req_zone $binary_remote_addr zone=a:1m rate=1r/s;\n"
        text = proxy.with_doors(mine, {8222: "http://vaultwarden:80"})
        self.assertTrue(text.startswith(mine))
        self.assertIn("listen 28222 ssl;", text)
        self.assertIn("set $to http://vaultwarden:80;", text)
        self.assertEqual(text.count("{"), text.count("}"))
        self.assertEqual(proxy.with_doors(text, {8222: "http://vaultwarden:80"}), text)
        self.assertIn("listen 28300 ssl;", proxy.with_doors(text, {8300: "http://vaultwarden:80"}))
        self.assertNotIn("28222", proxy.with_doors(text, {8300: "http://vaultwarden:80"}))
        self.assertEqual(proxy.with_doors(text, {}), mine)
        self.assertEqual(proxy.with_doors("", {}), "")

    def test_https_only_app_goes_through_nginx(self):
        apps = catalog.load()[1]
        common = {"folder": "/opt/x", "data": "/srv/media", "places": {}, "timezone": "UTC", "uid": 1, "gid": 1, "host": "h", "graphics": [], "seal": True, "drives": [], "ipv4_only": "", "login.user": "u", "login.password": "p", "login.email": "e@example.com"}
        one = {"port": 8222, "options": {"signups": True}, "secrets": {}, "locked": True}
        text = catalog.compose(apps, {"vaultwarden": one, "proxy": {"port": 8181, "options": {}, "secrets": {}, "without": [443]}}, common, set())
        self.assertIn('"0.0.0.0:8222:28222"', text)
        self.assertNotIn("8222:80", text)
        self.assertIn("80:80/tcp", text)
        self.assertNotIn("443:443", text)
        self.assertIn("8222:80/tcp", catalog.compose(apps, {"vaultwarden": {**one, "locked": False}}, common, set()))

    def test_own_name_for_a_file_kind(self):
        import plistlib
        from oneclickarr import trust
        got = plistlib.loads(trust.profile(self.x509.der(self.ca[0]), "My server"))
        self.assertEqual(got["PayloadContent"][0]["PayloadContent"], self.x509.der(self.ca[0]))
        self.assertEqual(got, plistlib.loads(trust.profile(self.x509.der(self.ca[0]), "My server")))  # the same again, so a device does not get it twice


class InstallLine(unittest.TestCase):
    """The order of the apps that are being installed"""

    def desk(self, *groups, installed=(), running=False):
        box = helper.Desk.__new__(helper.Desk)
        box.apps, box.state, box.jobs = APPS, {"apps": {a: {} for a in installed}, "settings": {"x": 1}}, []
        box.lock = threading.RLock()
        box.wake, box.save, box.changed = threading.Condition(box.lock), lambda: None, lambda: None
        for names in groups:
            box.queue_install({a: {"vpn": True} for a in names})
        if running:
            box.jobs[0]["state"] = "running"
            box.coming(box.jobs[0])
        return box

    order = staticmethod(lambda box: [a for j in box.jobs for a in j.get("left", [])])

    def test_no_part_of_the_helper_hides_another(self):
        seen = {}
        for part in helper.Desk.__mro__[:-1]:
            for name in vars(part):
                if not name.startswith("__"):
                    self.assertNotIn(name, seen, f"{part.__name__} and {seen.get(name)}")
                    seen[name] = part.__name__
        for part in helper.Desk.__mro__[:-1]:  # nor a value that is kept under the name of something it does
            with open(sys.modules[part.__module__].__file__, encoding="utf-8") as f:
                for name in set(re.findall(r"self\.(\w+)(?:, self\.\w+)* = ", f.read())):
                    self.assertFalse(callable(getattr(helper.Desk, name, None)), f"{name} in {part.__module__}")

    def test_the_vpn_is_first_and_nothing_is_lost(self):
        box = self.desk(["sonarr", "qbittorrent", "vpn"], *[[a] for a in list(APPS)[:45] if a not in ("sonarr", "qbittorrent", "vpn")])
        self.assertEqual(self.order(box)[:3], ["vpn", "sonarr", "qbittorrent"])
        self.assertGreater(len(box.jobs), 40)

    def test_now_interrupts_the_download(self):
        box = self.desk(["sonarr", "radarr", "lidarr"], ["dozzle"], running=True)
        box.op_line({"what": "now", "app": "dozzle"})
        self.assertTrue(box.jobs[0]["skip"])
        self.assertEqual(self.order(box), ["dozzle", "sonarr", "radarr", "lidarr"])
        self.assertEqual((len(box.jobs), box.jobs[0]["title"]), (1, "Installing 4 apps"))
        self.assertEqual(box.coming(box.jobs[0]), "dozzle")
        self.assertNotIn("skip", box.jobs[0])

    def test_now_lets_a_setup_finish(self):
        box = self.desk(["sonarr", "radarr", "lidarr"], running=True)
        box.jobs[0]["phase"] = "setup"
        box.op_line({"what": "now", "app": "lidarr"})
        self.assertNotIn("skip", box.jobs[0])
        self.assertEqual(self.order(box), ["lidarr", "sonarr", "radarr"])

    def test_next(self):
        box = self.desk(["sonarr", "radarr", "lidarr"], running=True)
        box.op_line({"what": "next", "app": "lidarr"})
        self.assertEqual(self.order(box), ["sonarr", "lidarr", "radarr"])
        self.assertNotIn("skip", box.jobs[0])

    def test_a_download_app_never_passes_the_vpn(self):
        box = self.desk(["sonarr", "vpn", "qbittorrent"], running=True)
        box.op_line({"what": "now", "app": "qbittorrent"})  # the VPN is being downloaded right now
        self.assertEqual((self.order(box), "skip" in box.jobs[0]), (["vpn", "qbittorrent", "sonarr"], False))
        box = self.desk(["sonarr"], ["vpn", "qbittorrent"], running=True)
        box.op_line({"what": "now", "app": "qbittorrent"})
        self.assertEqual(self.order(box), ["vpn", "qbittorrent", "sonarr"])
        with self.assertRaisesRegex(line.No, "needs Gluetun"):
            box.op_line({"what": "out", "app": "vpn"})
        box.no_tunnel()
        with self.assertRaisesRegex(line.No, "without the VPN"):
            box.ready_for("qbittorrent", box.in_line("qbittorrent")["plan"]["qbittorrent"])
        box.ready_for("sonarr", box.in_line("sonarr")["plan"]["sonarr"])

    def test_what_an_app_needs_comes_along(self):
        box = self.desk(["sonarr"], ["jellyfin", "jellystat"], running=True)
        box.op_line({"what": "now", "app": "jellystat"})
        self.assertEqual(self.order(box), ["jellyfin", "jellystat", "sonarr"])
        with self.assertRaisesRegex(line.No, "Jellystat needs Jellyfin"):
            box.op_line({"what": "out", "app": "jellyfin"})
        box.op_line({"what": "out", "app": "jellystat"})
        box.op_line({"what": "out", "app": "jellyfin"})
        self.assertEqual(self.order(box), ["sonarr"])

    def test_pause_lets_small_things_through(self):
        box = self.desk(["sonarr", "radarr"])
        box.op_line({"what": "hold"})
        self.assertIsNone(box.next_job())
        self.assertFalse(box.active())
        box.queue("Restarting ntfy", None, ["ntfy"])
        self.assertEqual(box.next_job()["title"], "Restarting ntfy")
        box.jobs.pop()
        box.op_line({"what": "now", "app": "radarr"})
        self.assertEqual((box.next_job()["left"], self.order(box)), (["radarr"], ["radarr", "sonarr"]))

    def test_a_plugin_waits_for_its_app_and_leaves_with_it(self):
        box = self.desk(["sonarr"], ["jellyfin"])
        box.queue_plugins([("jellyfin", p) for p in APPS["jellyfin"]["plugins"]["list"] if p["id"] == "moonfin"])
        self.assertEqual(box.next_job()["left"], ["sonarr"])
        self.assertEqual(box.state["line"][1]["plugins"], [["jellyfin", "moonfin"]])
        box.op_line({"what": "out", "app": "jellyfin"})
        self.assertEqual(len(box.jobs), 1)

    def test_taking_all_out_keeps_the_one_at_work(self):
        box = self.desk(["sonarr", "radarr"], ["lidarr"], running=True)
        box.op_line({"what": "clear"})
        self.assertEqual(self.order(box), ["sonarr"])
        box = self.desk(["sonarr", "radarr"], ["lidarr"])
        box.op_line({"what": "hold"})
        box.op_line({"what": "clear"})
        self.assertEqual((box.jobs, box.state["line_waits"], box.state["line"]), ([], False, []))

    def test_it_goes_on_after_a_power_cut(self):
        box = self.desk(["sonarr", "radarr", "lidarr"], ["dozzle"], running=True)
        with box.lock:
            box.jobs[0]["left"].remove("sonarr")
            box.state["apps"]["sonarr"] = {}
            box.save_line()
        saved = json.loads(json.dumps(box.state))
        again = self.desk()
        again.state = saved
        again.resume_line()
        self.assertEqual([j["title"] for j in again.jobs], ["Finishing what was interrupted", "Installing 2 apps", "Installing Dozzle"])
        self.assertEqual(again.next_job()["apps"], ["sonarr"])



class Https(unittest.TestCase):
    """An app only opens with https where that works: on the server (try_named) and on the device (secure.js, which may ask what serve.front lets it)."""

    def desk(self, **care):
        d = helper.Desk.__new__(helper.Desk)
        d.apps = {a: {"open": "/web/"} if a == "jellyfin" else {} for a in ("jellyfin", "adguard", "proxy", "homeassistant")}
        d.state = {"apps": {a: {"port": 1} for a in d.apps}, "care": {"names": {"on": True, **care}}, "names": {"locked": True, "hosts": {f"{a}.home": n for n, a in enumerate(d.apps, 1)}}}
        d.health, d.by_name = {a: {"state": "running"} for a in d.apps}, {}
        d.gateway, d.changed, d.box = lambda: "gate", lambda: None, lambda: types.SimpleNamespace(url=lambda a: f"http://{a}:1")
        return d

    def test_which_name_a_device_tries(self):
        self.assertEqual(self.desk().safe_doors(), ["adguard.home"])
        self.assertEqual(self.desk(lock=False).safe_doors(), [])
        d = self.desk()
        d.state["names"]["locked"] = False
        self.assertEqual(d.safe_doors(), [])
        d.state["locks"] = {"mine": {"jellyfin.example.org": 5}}
        self.assertEqual(d.safe_doors(), ["jellyfin.example.org"])
        d.state["names"]["locked"] = True
        self.assertEqual(d.safe_doors(), ["jellyfin.example.org", "adguard.home"])

    def test_an_app_that_refuses_its_name_keeps_its_number(self):
        d, asked = self.desk(), []

        def answer(url, headers=None, **_):
            asked.append(url)
            name = headers.get("Host")
            if name == "proxy.home":
                raise net.Refused(0, "no answer")
            return types.SimpleNamespace(status=400 if name == "homeassistant.home" else 401 if "adguard" in (name or url) else 200)
        with mock.patch.object(more, "ask", answer):
            d.try_named()
            self.assertEqual(d.more_named(), ["adguard", "jellyfin"])
            self.assertIn("http://gate/web/", asked)
            before = len(asked)
            d.try_named()  # only the one without an answer is asked again
            self.assertEqual(len(asked) - before, 2)
            d.state["names"]["hosts"].pop("jellyfin.home")
            d.try_named()
            self.assertEqual(d.more_named(), ["adguard"])

    def test_the_page_may_only_ask_what_the_helper_wrote_down(self):
        with tempfile.TemporaryDirectory() as spot:
            rules = "default-src 'none'; connect-src 'self'; form-action 'none'"
            said = lambda: dict(serve.front("index.html", {"If-None-Match": "*"}, rules, spot)[3])["Content-Security-Policy"]  # noqa: E731
            self.assertEqual(said(), rules)
            with open(f"{spot}/safe", "w") as f:
                f.write("adguard.home evil.org;script-src x_y")
            self.assertEqual(said(), "default-src 'none'; connect-src 'self' https://adguard.home http://adguard.home; form-action 'none'")


class Guard(unittest.TestCase):
    """The helper is started again when it is stuck, and only then."""

    def run_it(self, stuck):
        with tempfile.TemporaryDirectory() as spot:
            code = f"""
import sys, threading, time, socketserver
sys.path.insert(0, {os.path.dirname(os.path.dirname(os.path.abspath(__file__)))!r})
from oneclickarr import pulse
lock = threading.Lock()
class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        self.rfile.readline()
        with lock:
            self.wfile.write(b'{{"ok": false, "error": "x"}}\\n')
class Door(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
door = Door({spot!r} + "/s", Talk)
threading.Thread(target=door.serve_forever, daemon=True).start()
pulse.watch({spot!r} + "/s", every=0.1, limit=1)
time.sleep(0.5)
def holds_it():
    lock.acquire(); time.sleep(60)
if {stuck}:
    threading.Thread(target=holds_it, daemon=True).start()
time.sleep(3)
print("still there")
"""
            return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)

    def test_a_stuck_one_ends_and_says_where(self):
        got = self.run_it(True)
        self.assertNotEqual(got.returncode, 0)
        self.assertNotIn("still there", got.stdout)
        self.assertIn("holds_it", got.stderr)

    def test_a_healthy_one_goes_on(self):
        got = self.run_it(False)
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "still there"), got.stderr)


class Entering(unittest.TestCase):
    def test_a_click_does_not_wait_for_a_slow_app(self):
        d, asked, go = types.SimpleNamespace(entering={}), [], threading.Event()
        d.sign_in_for = lambda a, origin, who: (asked.append(a), go.wait(5), {"cookies": ["x=1"]})[2]
        soon = lambda: enter.Enter.sign_in_soon(d, "kavita", "http://x", None)  # noqa: E731
        with mock.patch.object(enter, "PATIENCE", 0.1):
            for _ in range(2):
                with self.assertRaises(TimeoutError):
                    soon()
        self.assertEqual(asked, ["kavita"])  # the second click waited for the same one
        go.set()
        self.assertEqual(soon(), {"cookies": ["x=1"]})


if __name__ == "__main__":
    unittest.main()
