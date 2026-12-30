"""Apps that somebody adds: reading a setup, keeping a stranger's text harmless, the app file, picked numbers."""
import json
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from oneclickarr import anyapp, catalog, mine, pick  # noqa: E402
from oneclickarr.drives import No  # noqa: E402
from oneclickarr.net import Answer  # noqa: E402

FACTS = lambda image: {"config": {"ExposedPorts": {"3000/tcp": {}}}, "size": 5e7, "fits": True}  # noqa: E731
TWO = """
services:
  # extends: nothing, this is only a note
  web:
    image: team/notes:2
    ports: ["8099:3000"]
    environment:
      DATABASE_URL: postgres://notes:notes@db/notes
      APP_SECRET: ${APP_SECRET}
      BASE_URL: http://localhost:8099
      TZ: Europe/Paris
    volumes: ["./data:/app/data", "/path/to/movies:/movies:ro", "/etc/localtime:/etc/localtime:ro"]
    depends_on: [db]
  db:
    image: postgres:17
    environment: {POSTGRES_USER: notes, POSTGRES_PASSWORD: notes}
    volumes: ["pg:/var/lib/postgresql/data"]
volumes: {pg: {}}
"""


class Typed(unittest.TestCase):
    def test_what_somebody_can_paste(self):
        for text, want in (("linuxserver/heimdall", "image"), ("docker pull ghcr.io/a/b:1", "image"), ("https://hub.docker.com/r/linuxserver/heimdall", "image"), ("https://hub.docker.com/_/nginx", "image"), ("github.com/a/b", "github"), ("https://github.com/a/b/blob/main/compose.yaml", "github"),
                           ("services:\n  a:\n    image: b", "compose"), ("```yaml\nservices:\n  a:\n    image: b\n```", "compose"), ("a:\n  image: b\n  ports: ['80:80']", "compose"), ("sudo docker run -d -p 80:80 a/b", "run"), ('{"oneclickarr": 1, "app": {}}', "file")):
            self.assertEqual(anyapp.typed(text)[0], want, text)
        for text in ("", "two words", "https://example.com/setup", "{broken", "https://github.com/a/../b"):
            self.assertRaises(No, anyapp.typed, text)

    def test_docker_run(self):
        s = anyapp.from_run("docker run -dp 8080:80 \\\n  --name=my-app -e KEY='two words' \\\n -v /home/x:/config:ro --device /dev/dri --privileged --restart unless-stopped team/app:3 serve --fast")["services"]["my-app"]
        self.assertEqual((s["image"], s["ports"], s["environment"], s["volumes"], s["privileged"], s["command"]), ("team/app:3", ["8080:80"], ["KEY=two words"], ["/home/x:/config:ro"], True, ["serve", "--fast"]))


@unittest.skipUnless(shutil.which("docker"), "needs Docker Compose to read a setup")
class Setup(unittest.TestCase):
    def read(self, text=TWO, **more):
        services, open_, _ = anyapp.parse(text)
        return anyapp.describe(services, FACTS, set(), open_=open_, **more)

    def test_a_setup_with_a_database(self):
        app_id, app, draft = self.read()
        self.assertEqual((app_id, app["port"], app["inside"], set(app["services"])), ("notes", 8099, 3000, {"notes", "db"}))
        web, db = app["services"]["notes"], app["services"]["db"]
        self.assertEqual(web["env"]["BASE_URL"], "http://{host}:{port}")
        self.assertNotIn("TZ", web["env"])
        self.assertRegex(web["env"]["DATABASE_URL"], r"^postgres://notes:\{secret\.s\d\}@db/notes$")
        self.assertIn(db["env"]["POSTGRES_PASSWORD"], web["env"]["DATABASE_URL"])
        self.assertNotEqual(web["env"]["APP_SECRET"], db["env"]["POSTGRES_PASSWORD"])
        self.assertEqual([(f["target"], f["kind"], f["ro"]) for f in draft["folders"]], [("/movies", "movies", True)])
        self.assertFalse(any("/path/to" in v or "localtime" in v for v in web["volumes"]))

    def test_it_ends_in_a_compose_file(self):
        app_id, app, draft = self.read()
        app = {**anyapp.placed(app, draft["folders"], {"0": "movies"}), "id": app_id}
        common = {"dns_at": [], "folder": "/opt/x", "data": "/srv/media", "places": {}, "timezone": "UTC", "uid": 1000, "gid": 1000, "host": "home.lan", "listen": "", "graphics": [], "selinux": False, "seal": False, "network": [], "drives": {}, "volumes": [], "ipv4_only": "", "login.user": "u", "login.password": "p", "login.email": "e"}
        made = catalog.compose({app_id: app}, {app_id: {"port": 8099, "options": {}, "secrets": {"s1": "one1", "s2": "two2"}}}, common, [])
        self.assertIn("/srv/media/media/movies:/movies:ro", made)
        self.assertIn("http://home.lan:8099", made)
        self.assertIn("oneclickarr-own-notes", made)

    def test_a_stranger_cannot_read_files(self):
        for bad in ("services:\n  a:\n    image: b\n    extends: {file: /etc/x.yaml, service: a}", "include: [/etc/x.yaml]\nservices: {}", '{"services": {"a": {"image": "b", "extends": {"file": "/x"}}}}', "services:\n  a:\n    image: b\n    label_file: /etc/passwd"):
            self.assertRaises(No, anyapp.parse, bad)
        services = anyapp.parse("services:\n  a:\n    image: b\n    env_file: [/etc/passwd]")[0]
        self.assertNotIn("root", json.dumps(services))

    def test_what_reaches_further_is_said(self):
        for line, key in (("privileged: true", "privileged"), ("network_mode: host", "network"), ("volumes: ['/var/run/docker.sock:/var/run/docker.sock']", "docker"), ("volumes: ['/:/rootfs:ro']", "look"), ("pid: host", "deep"), ("cap_add: [SYS_ADMIN]", "deep"), ("devices: ['/dev/ttyUSB0:/dev/ttyUSB0']", "device")):
            *_, draft = self.read(f"services:\n  a:\n    image: b/c\n    {line}")
            self.assertIn(key, [r["key"] for r in draft["risks"]], line)
        *_, draft = self.read("services:\n  a:\n    image: b/c\n    cap_add: [NET_BIND_SERVICE]")
        self.assertEqual(draft["risks"], [])

    def test_there_and_back(self):
        """An app file sets the same app up again."""
        app_id, app, draft = self.read()
        file = mine.clean({"name": "Notes", "setup": mine.back_to_setup(app_id, anyapp.placed(app, draft["folders"], {}))}, [])
        with mock.patch.object(anyapp, "registry", FACTS):
            new, again, _ = anyapp.from_file(json.loads(json.dumps(file)), set())
        self.assertEqual((new, set(again["services"]), again["port"]), ("notes", {"notes", "db"}, 8099))
        self.assertIn(again["services"]["db"]["env"]["POSTGRES_PASSWORD"], again["services"]["notes"]["env"]["DATABASE_URL"])


class Folders(unittest.TestCase):
    def test_guesses(self):
        for paths, want in ((("/movies",), "movies"), (("/data/tvshows",), "tv"), (("/media",), "media"), (("/data", "./library"), None), (("/usr/src/paperless/media",), None), (("/config",), None), (("/x", "/mnt/audiobooks"), "audiobooks"), (("/app/media",), None)):
            self.assertEqual(anyapp.guess(*paths), want, paths)

    def test_the_system_is_not_handed_out(self):
        app = {"services": {"a": {"volumes": ["@0"]}}}
        for bad in ("/", "/etc", "/etc/", "/data/../etc", "/a:b", "{config}"):
            self.assertRaises(No, anyapp.placed, app, [{"target": "/x", "kind": "own", "sub": "x", "ro": False}], {"0": bad})

    def test_what_is_worth_keeping(self):
        self.assertEqual(mine.worth_keeping(["/config", "/config/app.db", "/tmp/x.db", "/var/cache/a.sqlite", "/root/.cache/x.db"], []), ["/config"])
        self.assertEqual(mine.worth_keeping(["/data", "/data/a.db"], ["/data"]), [])


class File(unittest.TestCase):
    def test_nothing_private_goes_along(self):
        app = {"name": "X", "setup": {"web": {"image": "a/b", "container_name": "annas-web", "environment": {"DB_PASSWORD": "hunter2pw", "DATABASE_URL": "postgres://wiki:hunter2pw@db/wiki", "TMDB_API_KEY": "abcd1234", "ADMIN_USER": "anna", "MAIL_FROM": "anna@home.invalid", "URL": "http://192.168.1.20:80", "SITE": "https://books.annahome.org", "PLEX_CLAIM": "claim-xyz", "TZ": "Europe/Rome", "MODE": "fast", "BIND": "0.0.0.0"},
                                              "volumes": [{"type": "bind", "source": "/home/anna/x", "target": "/config"}, {"type": "volume", "source": "annas_data", "target": "/data"}], "command": ["serve", "--host", "192.168.1.20"]}, "db": {"image": "postgres:16", "environment": {"POSTGRES_PASSWORD": "hunter2pw", "POSTGRES_USER": "wiki"}}}}
        out = json.dumps(mine.clean(app, ["annahome.org"]))
        for word in ("anna", "hunter2pw", "abcd1234", "192.168", "claim-xyz", "Rome"):
            self.assertNotIn(word, out)
        again = json.loads(out)["setup"]
        self.assertEqual((again["web"]["environment"]["MODE"], again["web"]["environment"]["BIND"]), ("fast", "0.0.0.0"))
        self.assertIn(again["db"]["environment"]["POSTGRES_PASSWORD"], again["web"]["environment"]["DATABASE_URL"])


class Numbers(unittest.TestCase):
    said = Answer(200, [], json.dumps({"stats": {"total_watches": 12, "disk_used": 3.4e9, "version": 3, "api_key": 77, "last_check": 1790000000, "uptime": 90000}, "items": [1, 2, 3], "word": "x"}))

    def test_what_an_app_offers(self):
        got = {pick.spoken(p): pick.written(v, pick.unit(p, v)) for p, v in pick.read(self.said)}
        self.assertEqual(got, {"Total watches": "12", "Disk used": "3.4 GB", "Uptime": "1 day", "Items": "3"})
        for path, value in pick.read(self.said):
            self.assertEqual(pick.follow(self.said, path), value)
        self.assertIsNone(pick.follow(self.said, ["gone"]))

    def test_prometheus_and_pages(self):
        text = '# TYPE jobs gauge\njobs{queue="mail"} 4\njobs_created 1.7e9\n'
        self.assertEqual(pick.read(Answer(200, [], text)), [(['jobs{queue="mail"}'], 4.0)])
        self.assertEqual(pick.follow(Answer(200, [], text), ['jobs{queue="mail"}']), 4.0)
        self.assertEqual(pick.spoken(['jobs{queue="mail"}']), "Jobs mail")
        self.assertIsNone(pick.read(Answer(200, [], "<html>")))

    def test_only_addresses_that_read(self):
        book = {"paths": {"/api/stats": {"get": {}}, "/api/restart": {"get": {}}, "/api/item/{id}": {"get": {}}, "/api/status": {"post": {}}, "/api/count": {"get": {"parameters": [{"required": True}]}}}}
        self.assertEqual(pick.described(Answer(200, [], json.dumps(book))), ["api/stats"])


if __name__ == "__main__":
    unittest.main()
